/*
 * The far end of the infrared link: what the device's 通讯 screen talks to.
 *
 * The GP160 speaks IrDA over its UART: SIR framing (C0 ... C1 with 7D escapes and a CRC-16),
 * IrLAP, IrLMP with its IAS directory, and TinyTP. GGV's PC software (wqxlink.exe) sat at the
 * other end. We play that end in one of two ways, chosen by what the device does:
 *
 *   接收资料: the device keeps quiet and polls its receiver. We play GGV's PC software: discover
 *   the device, connect, look up its OBEX:GGVPCAP service and push the file the way GGV did, as
 *   a header piece and then 250-byte pieces, each its own OBEX PUT.
 *
 *   发送资料: the device runs discovery itself. The firmware lets only another GP160 or a phone
 *   take files this way (it turns GGV's PC software away), so we answer as another GP160 and take
 *   the file over GGV:DataLink, the devices' own TinyTP channel.
 *
 * Both ends here use a window of one frame. Firmware quirks we have to respect:
 *   - After the UA the device wants a plain RR before any data, or it gives up (通信出错).
 *   - While it writes flash the device can take more than half a second to answer. Resending an
 *     unanswered I-frame then makes it see a duplicate and hang up, so we poll with RR instead
 *     and resend only when an answer shows the frame was lost.
 *   - The header piece must carry the device's identity bytes (FF at 8-14), or it says
 *     无足够内存.
 */
#include "link.h"

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MS(n) ((uint64_t)GP160_CPU_HZ * (n) / 1000u)
#define TURNAROUND MS(2)      /* our pause before answering the device */
#define REPLY_WAIT MS(500)    /* how long we wait for an answer (plus the frame's time on the line) */
#define MAX_POLLS 20          /* unanswered polls in a row before we give up */
/* How long the device must poll before we call it listening: in 发送资料 it polls too, for up to
   1.5 s between its calls. */
#define LISTEN_SETTLE MS(2000)
#define FRAME_MAX 300         /* the device takes at most 256 bytes after the address and control */

#define OUR_ADDRESS 0x4B4E494Cu /* our 32-bit IrLAP device address */
#define CONNECTION 0x2A          /* connection address we give the device */
#define IAS_LSAP 0x00
#define DATALINK_LSAP 0x01       /* where we offer GGV:DataLink */
#define IAS_CLIENT_LSAP 0x11
#define OBEX_CLIENT_LSAP 0x12
#define CREDIT 14                /* TinyTP credit we grant; the device doesn't count it anyway */

#define HEADER 48                /* folder, name and attributes ahead of the file in a push */
#define PIECE 250                /* file bytes per piece */

enum { ROLE_NONE, ROLE_PUSH, ROLE_TAKE };
enum { LAP_OFF, LAP_DISCOVER, LAP_CONNECT, LAP_NRM, LAP_CLOSE };
enum { CONN_IAS_SERVER = 1, CONN_IAS_CLIENT, CONN_OBEX, CONN_DATALINK };
/* Steps of a push, after the link is up. */
enum { PUSH_IAS, PUSH_TTP, PUSH_OBEX_CONNECT, PUSH_PUT, PUSH_DISCONNECT, PUSH_DONE };
/* Steps of a take: the sender's info block, then its two directory entries, then the file. */
enum { TAKE_INFO, TAKE_ENTRIES, TAKE_DATA, TAKE_DONE };

struct conn {
    int kind;                /* 0 = free */
    uint8_t ours, theirs;    /* LSAPs */
    uint8_t sdu[512];        /* a TinyTP SDU being put back together */
    size_t sdu_len;
};

struct irlink {
    link_host host;
    gp160_link_log_fn log;
    void *log_user;
    gp160_file_fn receiver;
    void *receiver_user;

    /* Bytes from the device, put back into frames. */
    uint8_t rx[FRAME_MAX + 8];
    size_t rx_len;
    int in_frame, escaped, too_long;

    /* What the device is doing. */
    uint64_t poll_first, poll_last; /* its current run of looking at the receiver */
    uint64_t heard;                 /* when it last sent anything (0 = never) */

    /* IrLAP */
    int role, lap;
    uint64_t due;
    uint32_t device;      /* the device's address */
    uint8_t ca;           /* connection address, shifted as it goes on the line (bit 0 clear) */
    int vs, vr;
    int slot, rounds, found, retries;
    int awaiting;         /* primary: we passed the poll bit and wait for the final bit */
    int our_turn;         /* secondary: the device passed us the poll bit */
    int first_poll;       /* primary: the device takes a plain RR first */
    int unacked, resend;  /* our I-frame at the head of the queue went out; it must go again */
    uint64_t last_frame;  /* when the device's last frame arrived */
    size_t device_max;    /* the most the device takes in one frame */
    uint8_t out[8][FRAME_MAX];
    size_t out_len[8];
    int out_head, out_count;

    /* IrLMP and the services on top of it */
    struct conn conn[4];
    int step;
    size_t obex_max;

    /* The file being pushed: HEADER bytes, then the file. */
    uint8_t *payload;
    size_t payload_len;
    char payload_name[17];
    int piece, pieces;
    uint8_t piece_buf[256];
    size_t piece_len, piece_sent;
    int sent;             /* every piece got through */

    /* The file being taken. */
    uint8_t info_reply[24];  /* our info block, held back a turn */
    int info_wait;           /* turns to wait before sending it; -1 = nothing held */
    gp160_file take;
    size_t take_got;
    int take_delivered;

    /* What the frontend sees. */
    char name[17];
    size_t done, total;
    int last;
    unsigned finished;
};

/* ------------------------------------------------------------------------ */
/* Logging                                                                  */

static void say(irlink *l, const char *fmt, ...) {
    if (!l->log) return;
    char line[600];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(line, sizeof line, fmt, ap);
    va_end(ap);
    l->log(l->log_user, line);
}

static void say_bytes(irlink *l, const char *what, const uint8_t *p, size_t n) {
    if (!l->log) return;
    char line[1200];
    int o = snprintf(line, sizeof line, "%s (%zu):", what, n);
    for (size_t i = 0; i < n && o < (int)sizeof line - 4; i++) o += snprintf(line + o, sizeof line - (size_t)o, " %02X", p[i]);
    l->log(l->log_user, line);
}

/* ------------------------------------------------------------------------ */
/* Frames                                                                   */

static uint16_t fcs16(const uint8_t *p, size_t n) {
    uint16_t f = 0xFFFF;
    while (n--) {
        f ^= *p++;
        for (int k = 0; k < 8; k++) f = (f & 1) ? (uint16_t)((f >> 1) ^ 0x8408) : (uint16_t)(f >> 1);
    }
    return f;
}

static void put_le32(uint8_t *p, uint32_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24); }
static uint32_t get_le32(const uint8_t *p) { return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24; }
static size_t put_be16(uint8_t *p, size_t v) { p[0] = (uint8_t)(v >> 8); p[1] = (uint8_t)v; return 2; }
static size_t text_len(const char *s, size_t max) { size_t n = 0; while (n < max && s[n]) n++; return n; }

/* Send one frame and return how long it takes on the line. */
static uint64_t send_frame(irlink *l, uint8_t a, uint8_t c, const uint8_t *info, size_t n) {
    uint8_t raw[FRAME_MAX + 4], line[2 * (FRAME_MAX + 4) + 2];
    size_t len = 0, o = 0;
    raw[len++] = a;
    raw[len++] = c;
    memcpy(raw + len, info, n);
    len += n;
    uint16_t f = (uint16_t)~fcs16(raw, len);
    raw[len++] = (uint8_t)f;
    raw[len++] = (uint8_t)(f >> 8);
    say_bytes(l, "  -> device", raw, len - 2);
    line[o++] = 0xC0;
    for (size_t i = 0; i < len; i++) {
        if (raw[i] == 0xC0 || raw[i] == 0xC1 || raw[i] == 0x7D) { line[o++] = 0x7D; line[o++] = raw[i] ^ 0x20; }
        else line[o++] = raw[i];
    }
    line[o++] = 0xC1;
    l->host.send(l->host.machine, line, o);
    return (uint64_t)o * l->host.byte_cycles(l->host.machine);
}

/* Our negotiation parameters: any speed up to 115200, 500 ms turnaround, frames up to 2048
   bytes, a window of one, no extra BOFs, 1 ms minimum turnaround, 3 s disconnect threshold. */
static const uint8_t params[] = {
    0x01, 0x01, 0x3F, 0x82, 0x01, 0x01, 0x83, 0x01, 0x3F, 0x84, 0x01, 0x01,
    0x85, 0x01, 0x80, 0x86, 0x01, 0x04, 0x08, 0x01, 0x01,
};

/* The device's parameters: we need only the largest frame it takes. */
static void read_params(irlink *l, const uint8_t *p, size_t n) {
    static const size_t sizes[] = {64, 128, 256, 512, 1024, 2048};
    l->device_max = 64;
    for (size_t i = 0; i + 2 <= n; i += 2u + p[i + 1]) {
        if (p[i] != 0x83 || i + 2 >= n) continue;
        for (int b = 5; b >= 0; b--)
            if (p[i + 2] & (1u << b)) { l->device_max = sizes[b]; break; }
    }
    if (l->device_max > 256) l->device_max = 256;
}

/* ------------------------------------------------------------------------ */
/* Ending a session                                                          */

static void clear_session(irlink *l) {
    l->role = ROLE_NONE;
    l->lap = LAP_OFF;
    l->due = LINK_NEVER;
    l->out_count = l->out_head = 0;
    l->unacked = l->resend = l->awaiting = l->our_turn = 0;
    memset(l->conn, 0, sizeof l->conn);
    free(l->take.data);
    memset(&l->take, 0, sizeof l->take);
    l->take_got = 0;
    l->take_delivered = 0;
    l->info_wait = -1;
    l->rx_len = 0;
    l->in_frame = 0;
}

static void drop_payload(irlink *l) {
    free(l->payload);
    l->payload = NULL;
    l->payload_len = 0;
}

static void finish(irlink *l, int outcome) {
    say(l, "link: %s", outcome == GP160_LINK_SENT ? "file sent" : outcome == GP160_LINK_RECEIVED ? "file received" : "transfer failed");
    if (l->role == ROLE_PUSH) drop_payload(l);
    l->last = outcome;
    l->finished++;
    clear_session(l);
}

/* The device let go of the link or stopped answering. */
static void lost(irlink *l) {
    if (l->role == ROLE_PUSH) finish(l, l->sent ? GP160_LINK_SENT : GP160_LINK_FAILED);
    else if (l->role == ROLE_TAKE) finish(l, l->take_delivered ? GP160_LINK_RECEIVED : GP160_LINK_FAILED);
}

/* ------------------------------------------------------------------------ */
/* IrLMP                                                                    */

static void queue_lm(irlink *l, const uint8_t *p, size_t n) {
    if (l->out_count == 8 || n > FRAME_MAX) { say(l, "link: send queue full"); return; }
    int i = (l->out_head + l->out_count++) % 8;
    memcpy(l->out[i], p, n);
    l->out_len[i] = n;
}

static void lm_control(irlink *l, uint8_t theirs, uint8_t ours, uint8_t op, uint8_t param, const uint8_t *data, size_t n) {
    uint8_t f[16];
    f[0] = (uint8_t)(0x80 | theirs);
    f[1] = ours;
    f[2] = op;
    f[3] = param;
    memcpy(f + 4, data, n);
    queue_lm(l, f, n + 4);
}

static void lm_data(irlink *l, const struct conn *c, const uint8_t *p, size_t n) {
    uint8_t f[FRAME_MAX];
    f[0] = c->theirs;
    f[1] = c->ours;
    memcpy(f + 2, p, n);
    queue_lm(l, f, n + 2);
}

/* A TinyTP data PDU: one byte of credit, then the data. */
static void ttp_data(irlink *l, const struct conn *c, const uint8_t *p, size_t n) {
    uint8_t f[FRAME_MAX];
    f[0] = 1;
    memcpy(f + 1, p, n);
    lm_data(l, c, f, n + 1);
}

static struct conn *find_conn(irlink *l, uint8_t ours, uint8_t theirs) {
    for (int i = 0; i < 4; i++)
        if (l->conn[i].kind && l->conn[i].ours == ours && l->conn[i].theirs == theirs) return &l->conn[i];
    return NULL;
}

/* A connection between these LSAPs, replacing one that was there: the device reuses its LSAP for
   the next connection without closing the last. */
static struct conn *open_conn(irlink *l, int kind, uint8_t ours, uint8_t theirs) {
    struct conn *c = find_conn(l, ours, theirs);
    for (int i = 0; !c && i < 4; i++)
        if (!l->conn[i].kind) c = &l->conn[i];
    if (!c) c = &l->conn[0];
    memset(c, 0, sizeof *c);
    c->kind = kind;
    c->ours = ours;
    c->theirs = theirs;
    return c;
}

/* ------------------------------------------------------------------------ */
/* Pushing a file: GGV's PC software into 接收资料                           */

/* The first piece: two bytes, then a 24-byte block the device checks against its own. Byte 0x11
   is the operation: E2 and EA store a file (we use EA, as GGV's software did by default). Bytes
   8-14 must match the device's identity, all FF on every device we know of. */
static void make_piece(irlink *l) {
    if (l->piece == 0) {
        static const uint8_t block[24] = {
            0x00, 0x70, 0x03, 0x02, 0x01, 0x00, 0x00, 0x00, 0xFF, 0xFF, 0xFF, 0xFF,
            0xFF, 0xFF, 0xFF, 0x16, 0x15, 0xEA, 0x00, 0x11, 0xFF, 0xFF, 0xFF, 0xFF,
        };
        memset(l->piece_buf, 0xCC, 256);
        l->piece_buf[0] = 0x01;
        l->piece_buf[1] = 0x00;
        memcpy(l->piece_buf + 2, block, sizeof block);
        l->piece_len = 256;
    } else {
        size_t at = (size_t)(l->piece - 1) * PIECE;
        l->piece_len = l->payload_len - at < PIECE ? l->payload_len - at : PIECE;
        memcpy(l->piece_buf, l->payload + at, l->piece_len);
    }
    l->piece_sent = 0;
}

/* Send the next OBEX PUT packet of the current piece. The first packet names the object; the
   name doesn't matter to the device, so it is GGV's. */
static void put_packet(irlink *l, const struct conn *c) {
    static const char name[] = "ggvpiece.tmp";
    uint8_t p[FRAME_MAX];
    size_t n = 3;
    if (l->piece_sent == 0) {
        p[n++] = 0x01;
        n += put_be16(p + n, 3 + 2 * sizeof name);
        for (size_t i = 0; i < sizeof name; i++) { p[n++] = 0; p[n++] = (uint8_t)name[i]; }
        p[n++] = 0xC3; /* Length, 4 bytes */
        p[n++] = 0;
        p[n++] = 0;
        n += put_be16(p + n, l->piece_len);
    }
    size_t room = l->device_max - 3 < l->obex_max ? l->device_max - 3 : l->obex_max;
    size_t chunk = l->piece_len - l->piece_sent;
    if (chunk > room - n - 3) chunk = room - n - 3;
    int last = l->piece_sent + chunk == l->piece_len;
    p[n++] = last ? 0x49 : 0x48;
    n += put_be16(p + n, chunk + 3);
    memcpy(p + n, l->piece_buf + l->piece_sent, chunk);
    n += chunk;
    l->piece_sent += chunk;
    p[0] = last ? 0x82 : 0x02;
    put_be16(p + 1, n);
    ttp_data(l, c, p, n);
}

static void push_progress(irlink *l) {
    size_t through = l->piece > 1 ? (size_t)(l->piece - 1) * PIECE : 0;
    l->done = through > HEADER ? through - HEADER : 0;
    if (l->done > l->total) l->done = l->total;
}

static void obex_answer(irlink *l, struct conn *c, const uint8_t *p, size_t n) {
    say_bytes(l, "link: OBEX answer", p, n < 16 ? n : 16);
    if (n < 3) return;
    switch (l->step) {
    case PUSH_OBEX_CONNECT:
        if (p[0] != 0xA0 || n < 7) { say(l, "link: OBEX connect refused"); finish(l, GP160_LINK_FAILED); return; }
        l->obex_max = (size_t)p[5] << 8 | p[6];
        if (l->obex_max < 64) l->obex_max = 64;
        l->step = PUSH_PUT;
        l->piece = 0;
        l->pieces = (int)(l->payload_len / PIECE) + 2;
        make_piece(l);
        put_packet(l, c);
        return;
    case PUSH_PUT:
        if (p[0] == 0x90 && l->piece_sent < l->piece_len) { put_packet(l, c); return; }
        if (p[0] != 0xA0 || l->piece_sent < l->piece_len) { say(l, "link: the device refused piece %d", l->piece); finish(l, GP160_LINK_FAILED); return; }
        if (++l->piece < l->pieces && (size_t)(l->piece - 1) * PIECE < l->payload_len) {
            push_progress(l);
            make_piece(l);
            put_packet(l, c);
            return;
        }
        l->sent = 1;
        l->done = l->total;
        l->step = PUSH_DISCONNECT;
        ttp_data(l, c, (const uint8_t[]){0x81, 0x00, 0x03}, 3);
        return;
    case PUSH_DISCONNECT: /* then IrLAP's DISC goes once this is through */
        lm_control(l, c->theirs, c->ours, 0x02, 0x01, NULL, 0);
        c->kind = 0;
        l->step = PUSH_DONE;
        return;
    }
}

static void push_connected(irlink *l, struct conn *c, const uint8_t *data, size_t n) {
    if (c->kind == CONN_IAS_CLIENT) {
        static const char cls[] = "OBEX:GGVPCAP", attr[] = "IrDA:TinyTP:LsapSel";
        uint8_t q[64];
        size_t qn = 0;
        q[qn++] = 0x84; /* GetValueByClass, last frame */
        q[qn++] = sizeof cls - 1;
        memcpy(q + qn, cls, sizeof cls - 1);
        qn += sizeof cls - 1;
        q[qn++] = sizeof attr - 1;
        memcpy(q + qn, attr, sizeof attr - 1);
        qn += sizeof attr - 1;
        lm_data(l, c, q, qn);
        return;
    }
    (void)data; (void)n;
    l->step = PUSH_OBEX_CONNECT;
    ttp_data(l, c, (const uint8_t[]){0x80, 0x00, 0x07, 0x10, 0x00, 0x01, 0x00}, 7);
}

static void ias_answer(irlink *l, struct conn *c, const uint8_t *p, size_t n) {
    lm_control(l, c->theirs, c->ours, 0x02, 0x01, NULL, 0);
    c->kind = 0;
    /* 84, return code 0, one object, its id, integer type 1, then the LSAP */
    if (n < 11 || p[1] != 0 || p[6] != 1) { say(l, "link: the device has no OBEX:GGVPCAP"); finish(l, GP160_LINK_FAILED); return; }
    struct conn *o = open_conn(l, CONN_OBEX, OBEX_CLIENT_LSAP, p[10] & 0x7F);
    l->step = PUSH_TTP;
    lm_control(l, o->theirs, o->ours, 0x01, 0x00, (const uint8_t[]){CREDIT}, 1);
}

/* ------------------------------------------------------------------------ */
/* Taking a file: another GP160 to 发送资料                                  */

static void ias_request(irlink *l, struct conn *c, const uint8_t *p, size_t n) {
    uint8_t r[48];
    size_t rn = 0;
    r[rn++] = 0x84;
    if (n < 3 || (p[0] & 0x3F) != 4 || (size_t)p[1] + 3 > n || (size_t)p[1] + 3 + p[2 + p[1]] > n) {
        r[rn++] = 0xFF;
        lm_data(l, c, r, rn);
        return;
    }
    char cls[64] = {0}, attr[64] = {0};
    size_t cl = p[1], al = p[2 + cl];
    memcpy(cls, p + 2, cl < 63 ? cl : 63);
    memcpy(attr, p + 3 + cl, al < 63 ? al : 63);
    say(l, "link: the device asks for %s %s", cls, attr);
    if (!strcmp(cls, "Device") && !strcmp(attr, "DeviceName")) {
        static const char name[] = "GGV GP";
        r[rn++] = 0;
        rn += put_be16(r + rn, 1);
        rn += put_be16(r + rn, 0);
        r[rn++] = 3; /* user string */
        r[rn++] = 0; /* ASCII */
        r[rn++] = sizeof name - 1;
        memcpy(r + rn, name, sizeof name - 1);
        rn += sizeof name - 1;
    } else if (!strcmp(cls, "GGV:DataLink") && !strcmp(attr, "IrDA:TinyTP:LsapSel")) {
        r[rn++] = 0;
        rn += put_be16(r + rn, 1);
        rn += put_be16(r + rn, 2);
        r[rn++] = 1; /* integer */
        put_le32(r + rn, 0);
        r[rn + 3] = DATALINK_LSAP;
        rn += 4;
    } else {
        r[rn++] = 1; /* no such class: the device then wants us on DataLink only */
    }
    lm_data(l, c, r, rn);
}

/* Both directory entries are 32 bytes: the type, the name (16 bytes, padded with spaces), the
   date, the size (3 bytes) at 24. In use, the type has bits 4-5 clear; the file functions take
   it with them set. */
static void read_entry_name(char out[17], const uint8_t *entry) {
    int n = 16;
    while (n > 0 && (entry[2 + n - 1] == ' ' || entry[2 + n - 1] == 0)) n--;
    memcpy(out, entry + 2, (size_t)n);
    out[n] = 0;
}

static void deliver(irlink *l) {
    if (l->take_delivered) return;
    l->take_delivered = 1;
    l->take.size = l->take_got < l->total ? l->take_got : l->total;
    l->done = l->take.size;
    if (l->receiver) l->receiver(l->receiver_user, &l->take);
}

static void datalink_sdu(irlink *l, struct conn *c, const uint8_t *p, size_t n) {
    if (n == 24 && (l->step == TAKE_INFO || l->step == TAKE_ENTRIES)) {
        /* The sender's info block. Ours goes back the same but for byte 0x10, which says which
           end receives. The operation at 0x11 must be E2 or EA, a file. A GP160 first only
           acknowledges the block and answers a turn later; answered at once, the sender misses
           the answer and sends its block again (which we then answer again). */
        if ((p[0x11] & 0xF0) != 0xE0) {
            say(l, "link: the device sends something other than a file (operation %02X)", p[0x11]);
            lm_control(l, c->theirs, c->ours, 0x02, 0x01, NULL, 0);
            c->kind = 0;
            finish(l, GP160_LINK_FAILED);
            return;
        }
        memcpy(l->info_reply, p, sizeof l->info_reply);
        l->info_reply[0x10] = 0x28;
        l->info_wait = 1;
        l->step = TAKE_ENTRIES;
        return;
    }
    if (l->step == TAKE_ENTRIES) {
        /* The folder's directory entry, the file's, and how many pieces follow. */
        if (n < 66) { say(l, "link: unexpected block from the device"); finish(l, GP160_LINK_FAILED); return; }
        const uint8_t *folder = p, *file = p + 32;
        char name[17];
        read_entry_name(name, folder);
        snprintf(l->take.folder, sizeof l->take.folder, "%s", gp160_device_folder(name));
        read_entry_name(l->take.name, file);
        l->take.type = (unsigned)(file[0] | file[1] << 8) | 0x30;
        l->total = (size_t)file[24] | (size_t)file[25] << 8 | (size_t)file[26] << 16;
        memcpy(l->name, l->take.name, sizeof l->name);
        l->take.data = malloc(l->total ? l->total : 1);
        if (!l->take.data) { finish(l, GP160_LINK_FAILED); return; }
        say(l, "link: taking %s, %zu bytes", l->take.name, l->total);
        l->step = TAKE_DATA;
        if (l->total == 0) deliver(l);
        return;
    }
    if (l->step == TAKE_DATA) {
        size_t room = l->total - l->take_got, take = n < room ? n : room;
        memcpy(l->take.data + l->take_got, p, take);
        l->take_got += take;
        l->done = l->take_got;
        if (l->take_got >= l->total) { l->step = TAKE_DONE; deliver(l); }
    }
}

/* ------------------------------------------------------------------------ */
/* IrLMP frames from the device                                             */

static void lm_frame(irlink *l, const uint8_t *p, size_t n) {
    if (n < 2) return;
    uint8_t ours = p[0] & 0x7F, theirs = p[1] & 0x7F;
    if (p[0] & 0x80) {
        if (n < 3) return;
        uint8_t op = p[2];
        struct conn *c = find_conn(l, ours, theirs);
        if (op == 0x01) { /* connect request */
            if (l->role == ROLE_TAKE && ours == IAS_LSAP) {
                open_conn(l, CONN_IAS_SERVER, ours, theirs);
                lm_control(l, theirs, ours, 0x81, 0x00, NULL, 0);
            } else if (l->role == ROLE_TAKE && ours == DATALINK_LSAP) {
                open_conn(l, CONN_DATALINK, ours, theirs);
                l->step = TAKE_INFO;
                lm_control(l, theirs, ours, 0x81, 0x00, (const uint8_t[]){0x02}, 1);
            } else {
                lm_control(l, theirs, ours, 0x02, 0x08, NULL, 0); /* nobody here */
            }
        } else if (op == 0x81 && c) { /* connect confirm */
            push_connected(l, c, p + 4, n > 4 ? n - 4 : 0);
        } else if (op == 0x02 && c) { /* disconnect */
            int kind = c->kind;
            c->kind = 0;
            if (kind == CONN_OBEX && l->step != PUSH_DONE) { say(l, "link: the device closed the transfer"); finish(l, l->sent ? GP160_LINK_SENT : GP160_LINK_FAILED); }
        } else if (op == 0x03) { /* access mode: say yes */
            lm_control(l, theirs, ours, 0x83, 0x00, NULL, 0);
        }
        return;
    }
    struct conn *c = find_conn(l, ours, theirs);
    if (!c) return;
    if (c->kind == CONN_IAS_SERVER) { ias_request(l, c, p + 2, n - 2); return; }
    if (c->kind == CONN_IAS_CLIENT) { ias_answer(l, c, p + 2, n - 2); return; }
    if (n < 3) return;
    /* TinyTP: the first byte holds the more-to-come bit and credit, which the device doesn't
       enforce, so neither do we. */
    size_t data = n - 3;
    if (c->sdu_len + data <= sizeof c->sdu) {
        memcpy(c->sdu + c->sdu_len, p + 3, data);
        c->sdu_len += data;
    }
    if (p[2] & 0x80) return;
    size_t len = c->sdu_len;
    c->sdu_len = 0;
    if (!len) return;
    if (c->kind == CONN_OBEX) obex_answer(l, c, c->sdu, len);
    else if (c->kind == CONN_DATALINK) datalink_sdu(l, c, c->sdu, len);
}

/* ------------------------------------------------------------------------ */
/* IrLAP                                                                    */

/* Sequence numbers in a frame from the device: does it acknowledge our I-frame, and is it an
   I-frame for us? */
static void nrm_frame(irlink *l, uint8_t c, const uint8_t *info, size_t n) {
    int nr = c >> 5;
    if (l->unacked) {
        if (nr == l->vs) {
            l->unacked = 0;
            l->out_head = (l->out_head + 1) % 8;
            l->out_count--;
        } else if (c & 0x10) {
            l->resend = 1;
        }
    }
    if (!(c & 1)) {
        if (((c >> 1) & 7) == l->vr) {
            l->vr = (l->vr + 1) & 7;
            lm_frame(l, info, n);
        }
    } else if ((c & 0x0F) == 0x05) {
        say(l, "link: the device is busy");
    }
}

static void xid_answer(irlink *l, const uint8_t *info) {
    /* As another GP160 would: its hint bytes and nickname. */
    static const uint8_t tail[] = {0x00, 0x82, 0x24, 0x00, 'G', 'G', 'V', ' ', 'G', 'P', 0x00};
    uint8_t r[32];
    size_t n = 0;
    r[n++] = 0x01;
    put_le32(r + n, OUR_ADDRESS);
    n += 4;
    put_le32(r + n, l->device);
    n += 4;
    r[n++] = info[9];  /* slots */
    r[n++] = info[10]; /* the slot it is in */
    memcpy(r + n, tail, sizeof tail);
    n += sizeof tail;
    send_frame(l, 0xFE, 0xBF, r, n);
}

static void take_frame(irlink *l, uint8_t a, uint8_t c, const uint8_t *info, size_t n, uint64_t now) {
    uint8_t u = c & 0xEF; /* without the poll/final bit */
    if (u == 0x2F && a == 0xFF && n >= 11 && info[0] == 0x01) { /* discovery */
        l->device = get_le32(info + 1);
        if (info[10] != 0xFF && l->lap == LAP_DISCOVER) xid_answer(l, info);
        return;
    }
    if (u == 0x83 && n >= 9 && get_le32(info + 4) == OUR_ADDRESS) { /* SNRM to us */
        l->device = get_le32(info);
        l->ca = info[8] & 0xFE;
        read_params(l, info + 9, n - 9);
        uint8_t r[32];
        put_le32(r, OUR_ADDRESS);
        put_le32(r + 4, l->device);
        memcpy(r + 8, params, sizeof params);
        send_frame(l, l->ca, 0x73, r, 8 + sizeof params);
        l->lap = LAP_NRM;
        l->vs = l->vr = 0;
        l->our_turn = 0;
        say(l, "link: connected; the device sends");
        return;
    }
    if (l->lap != LAP_NRM || (a & 0xFE) != l->ca) return;
    if (u == 0x43) { /* DISC */
        send_frame(l, l->ca, 0x73, NULL, 0);
        lost(l);
        return;
    }
    nrm_frame(l, c, info, n);
    if (l->role == ROLE_TAKE && (c & 0x10)) {
        l->our_turn = 1;
        l->due = now + TURNAROUND;
    }
}

static void push_frame(irlink *l, uint8_t a, uint8_t c, const uint8_t *info, size_t n, uint64_t now) {
    uint8_t u = c & 0xEF;
    (void)a;
    if (u == 0xAF) { /* answer to our discovery */
        if (l->lap == LAP_DISCOVER && n >= 10) { l->device = get_le32(info + 1); l->found = 1; }
        return;
    }
    if (u == 0x63) { /* UA */
        if (l->lap == LAP_CONNECT) {
            read_params(l, info + 8, n >= 8 ? n - 8 : 0);
            l->lap = LAP_NRM;
            l->vs = l->vr = 0;
            l->first_poll = 1;
            l->awaiting = 0;
            l->due = now + TURNAROUND;
            l->step = PUSH_IAS;
            open_conn(l, CONN_IAS_CLIENT, IAS_CLIENT_LSAP, IAS_LSAP);
            lm_control(l, IAS_LSAP, IAS_CLIENT_LSAP, 0x01, 0x00, NULL, 0);
            say(l, "link: connected; sending to the device");
        } else if (l->lap == LAP_CLOSE) {
            lost(l);
        }
        return;
    }
    if (u == 0x0F || u == 0x43) { /* DM or RD: the device wants out */
        if (l->lap == LAP_NRM || l->lap == LAP_CLOSE) {
            send_frame(l, (uint8_t)(l->ca | 1), 0x53, NULL, 0);
            lost(l);
        }
        return;
    }
    if (l->lap != LAP_NRM && l->lap != LAP_CLOSE) return;
    nrm_frame(l, c, info, n);
    if (l->role == ROLE_PUSH && (c & 0x10)) {
        l->awaiting = 0;
        l->retries = 0;
        l->due = now + TURNAROUND;
    }
}

static void frame_in(irlink *l, const uint8_t *f, size_t n, uint64_t now) {
    say_bytes(l, "device ->", f, n);
    l->last_frame = now;
    uint8_t a = f[0], c = f[1];
    if (l->role == ROLE_NONE) {
        /* The device runs discovery only in 发送资料: it wants to send. */
        if (a != 0xFF || (c & 0xEF) != 0x2F) return;
        clear_session(l);
        l->role = ROLE_TAKE;
        l->lap = LAP_DISCOVER;
        l->name[0] = 0;
        l->done = l->total = 0;
        l->due = now + MS(3000);
    }
    if (l->role == ROLE_TAKE) take_frame(l, a, c, f + 2, n - 2, now);
    else push_frame(l, a, c, f + 2, n - 2, now);
}

/* ------------------------------------------------------------------------ */
/* Timed actions                                                            */

/* Our discovery frames. The name we give matters: as "GGV_pcsoft" (what wqxlink calls itself
   elsewhere) the device in 接收资料 won't connect, while a name starting "GGV" works. */
static void send_xid(irlink *l, int slot) {
    static const uint8_t tail[] = {0x84, 0x20, 0x00, 'G', 'G', 'V', ' ', 'P', 'C'};
    uint8_t i[32];
    size_t n = 0;
    i[n++] = 0x01;
    put_le32(i + n, OUR_ADDRESS);
    n += 4;
    put_le32(i + n, 0xFFFFFFFFu);
    n += 4;
    i[n++] = 0x01; /* six slots */
    i[n++] = (uint8_t)slot;
    i[n++] = 0x00;
    if (slot == 0xFF) { memcpy(i + n, tail, sizeof tail); n += sizeof tail; }
    send_frame(l, 0xFF, 0x3F, i, n);
}

static int listening(const irlink *l, uint64_t now) {
    return l->poll_last + MS(50) >= now && now - l->poll_first >= LISTEN_SETTLE && (!l->heard || l->heard + MS(2000) <= now);
}

static void start_push(irlink *l, uint64_t now) {
    clear_session(l);
    l->role = ROLE_PUSH;
    l->lap = LAP_DISCOVER;
    l->slot = l->rounds = l->found = 0;
    l->sent = 0;
    l->ca = CONNECTION << 1;
    memcpy(l->name, l->payload_name, sizeof l->name);
    l->total = l->payload_len - HEADER;
    l->done = 0;
    l->due = now;
    say(l, "link: the device is waiting; sending %s", l->name);
}

/* Our turn as primary: data if we have some, else a poll. */
static void primary_turn(irlink *l, uint64_t now) {
    uint8_t a = (uint8_t)(l->ca | 1);
    uint64_t air;
    if (l->awaiting && ++l->retries > MAX_POLLS) { say(l, "link: the device stopped answering"); lost(l); return; }
    int data = !l->first_poll && !l->awaiting && l->out_count && (!l->unacked || l->resend);
    if (data) {
        int ns = l->unacked ? (l->vs - 1) & 7 : l->vs;
        air = send_frame(l, a, (uint8_t)(l->vr << 5 | 0x10 | ns << 1), l->out[l->out_head], l->out_len[l->out_head]);
        if (!l->unacked) { l->unacked = 1; l->vs = (l->vs + 1) & 7; }
        l->resend = 0;
    } else {
        air = send_frame(l, a, (uint8_t)(l->vr << 5 | 0x11), NULL, 0);
        l->first_poll = 0;
    }
    l->awaiting = 1;
    l->due = now + air + REPLY_WAIT;
}

static void secondary_turn(irlink *l, uint64_t now) {
    if (!l->our_turn) {
        /* The device holds the line; if it has gone quiet for long, it has gone. */
        if (now - l->last_frame >= MS(4000)) { say(l, "link: the device went quiet"); lost(l); return; }
        l->due = l->last_frame + MS(4000);
        return;
    }
    l->our_turn = 0;
    if (l->info_wait == 0) {
        for (int i = 0; i < 4; i++)
            if (l->conn[i].kind == CONN_DATALINK) ttp_data(l, &l->conn[i], l->info_reply, sizeof l->info_reply);
        l->info_wait = -1;
    } else if (l->info_wait > 0) {
        l->info_wait--;
    }
    if (l->out_count && (!l->unacked || l->resend)) {
        int ns = l->unacked ? (l->vs - 1) & 7 : l->vs;
        send_frame(l, l->ca, (uint8_t)(l->vr << 5 | 0x10 | ns << 1), l->out[l->out_head], l->out_len[l->out_head]);
        if (!l->unacked) { l->unacked = 1; l->vs = (l->vs + 1) & 7; }
        l->resend = 0;
    } else {
        send_frame(l, l->ca, (uint8_t)(l->vr << 5 | 0x11), NULL, 0);
    }
    l->due = now + MS(4000);
}

void link_run(irlink *l, uint64_t now) {
    if (now < l->due) return;
    l->due = LINK_NEVER;
    switch (l->role) {
    case ROLE_NONE:
        if (l->payload && listening(l, now)) start_push(l, now);
        else if (l->poll_last + MS(50) >= now) l->due = now + MS(100); /* look again while it polls */
        return;
    case ROLE_TAKE:
        if (l->lap == LAP_NRM) secondary_turn(l, now);
        else if (now - l->last_frame >= MS(3000)) clear_session(l); /* discovery that came to nothing */
        else l->due = l->last_frame + MS(3000);
        return;
    case ROLE_PUSH:
        switch (l->lap) {
        case LAP_DISCOVER:
            /* Nothing has reached the device yet: keep the file for the next time it waits. */
            if (l->poll_last + MS(1000) < now && !l->found) { say(l, "link: the device stopped waiting; the file stays queued"); clear_session(l); return; }
            if (l->slot < 6) { send_xid(l, l->slot++); l->due = now + MS(60); return; }
            send_xid(l, 0xFF);
            if (l->found) { l->lap = LAP_CONNECT; l->retries = 0; l->due = now + MS(20); return; }
            l->slot = 0;
            l->due = now + MS(300);
            return;
        case LAP_CONNECT: {
            if (l->retries++ >= 5) { say(l, "link: the device did not connect; the file stays queued"); clear_session(l); return; }
            uint8_t i[32];
            put_le32(i, OUR_ADDRESS);
            put_le32(i + 4, l->device);
            i[8] = l->ca;
            memcpy(i + 9, params, sizeof params);
            l->due = now + send_frame(l, 0xFF, 0x93, i, 9 + sizeof params) + REPLY_WAIT;
            return;
        }
        case LAP_NRM:
            if (l->step == PUSH_DONE && !l->out_count && !l->awaiting) { l->lap = LAP_CLOSE; l->retries = 0; }
            else { primary_turn(l, now); return; }
            /* fall through */
        case LAP_CLOSE:
            if (l->retries++ >= 2) { lost(l); return; }
            l->due = now + send_frame(l, (uint8_t)(l->ca | 1), 0x53, NULL, 0) + REPLY_WAIT;
            return;
        }
    }
}

uint64_t link_due(const irlink *l) { return l->due; }

/* ------------------------------------------------------------------------ */
/* From the machine                                                          */

void link_from_device(irlink *l, uint8_t b, uint64_t now) {
    l->heard = now;
    if (b == 0xC0) { l->in_frame = 1; l->rx_len = 0; l->escaped = l->too_long = 0; return; }
    if (!l->in_frame) return;
    if (b == 0xC1) {
        l->in_frame = 0;
        if (l->rx_len < 4 || l->too_long || fcs16(l->rx, l->rx_len) != 0xF0B8) return;
        frame_in(l, l->rx, l->rx_len - 2, now);
        return;
    }
    if (b == 0x7D) { l->escaped = 1; return; }
    if (l->escaped) { b ^= 0x20; l->escaped = 0; }
    if (l->rx_len < sizeof l->rx) l->rx[l->rx_len++] = b;
    else l->too_long = 1;
}

void link_device_polled(irlink *l, uint64_t now) {
    if (l->poll_last + MS(50) < now) l->poll_first = now;
    l->poll_last = now;
    if (l->role == ROLE_NONE && l->due == LINK_NEVER) l->due = l->poll_first + LISTEN_SETTLE;
}

/* ------------------------------------------------------------------------ */
/* From the frontend                                                         */

irlink *link_create(link_host host) {
    irlink *l = calloc(1, sizeof *l);
    if (!l) return NULL;
    l->host = host;
    l->due = LINK_NEVER;
    l->info_wait = -1;
    return l;
}

void link_destroy(irlink *l) {
    if (!l) return;
    clear_session(l);
    drop_payload(l);
    free(l);
}

void link_reset(irlink *l) {
    clear_session(l);
    l->poll_first = l->poll_last = l->heard = 0;
}

int link_send(irlink *l, const gp160_file *file) {
    /* The GP160 takes only apps this way: they start AA A5 5A, or AE EE EA for apps that run from flash. */
    static const uint8_t app[] = {0xAA, 0xA5, 0x5A}, large[] = {0xAE, 0xEE, 0xEA};
    if (file->size < 3 || file->size > 0xFFFFFF || (memcmp(file->data, app, 3) && memcmp(file->data, large, 3))) return -1;
    if (l->role == ROLE_PUSH) return -1; /* one at a time */
    uint8_t *p = malloc(HEADER + file->size);
    if (!p) return -1;
    /* The three text fields of a .bin package: folder, name, then type and size. */
    memset(p, ' ', 32);
    memcpy(p, file->folder, text_len(file->folder, 16));
    memcpy(p + 16, file->name, text_len(file->name, 16));
    memset(p + 32, 0xFF, 16);
    p[32] = (uint8_t)file->type;
    p[33] = (uint8_t)(file->type >> 8);
    p[40] = (uint8_t)file->size;
    p[41] = (uint8_t)(file->size >> 8);
    p[42] = (uint8_t)(file->size >> 16);
    memcpy(p + HEADER, file->data, file->size);
    drop_payload(l);
    l->payload = p;
    l->payload_len = HEADER + file->size;
    snprintf(l->payload_name, sizeof l->payload_name, "%s", file->name);
    if (l->role == ROLE_NONE && l->poll_last) l->due = 0; /* look at once: the device may be waiting */
    return 0;
}

void link_cancel(irlink *l) {
    if (l->role != ROLE_PUSH) drop_payload(l);
}

void link_set_receiver(irlink *l, gp160_file_fn fn, void *user) { l->receiver = fn; l->receiver_user = user; }
void link_set_log(irlink *l, gp160_link_log_fn fn, void *user) { l->log = fn; l->log_user = user; }

void link_status(const irlink *l, uint64_t now, gp160_link_status *out) {
    memset(out, 0, sizeof *out);
    if (l->role == ROLE_PUSH) out->state = GP160_LINK_SENDING;
    else if (l->role == ROLE_TAKE) out->state = GP160_LINK_RECEIVING;
    else if (l->payload) out->state = GP160_LINK_QUEUED;
    else if (listening(l, now)) out->state = GP160_LINK_WAITING;
    else out->state = GP160_LINK_IDLE;
    if (out->state == GP160_LINK_QUEUED) memcpy(out->name, l->payload_name, sizeof out->name);
    else memcpy(out->name, l->name, sizeof out->name);
    if (l->role != ROLE_NONE) { out->done = l->done; out->total = l->total; }
    out->last = l->last;
    out->finished = l->finished;
}
