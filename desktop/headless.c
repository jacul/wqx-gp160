/*
 * Headless runner for debugging the core without a window. Run without arguments for options.
 */
#include "gp160.h"
#include "png.h"
#include "export.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int io_log;
static double io_log_from; /* --io-log-from SECS: start logging later */
static double now;
static unsigned long io_count;

static void on_io(void *user, int is_write, uint8_t port, uint8_t value, uint16_t pc) {
    (void)user;
    if (now >= io_log_from) io_count++;
    if (io_log && now >= io_log_from && io_count < 200000)
        printf("%c $%02X %02X  pc=%04X\n", is_write ? 'W' : 'R', port, value, pc);
}

static void on_link_log(void *user, const char *line) {
    (void)user;
    printf("[%9.4f] %s\n", now, line);
}

static const char *link_receive_dir;
static void on_link_file(void *user, const gp160_file *file) {
    (void)user;
    char name[128];
    export_utf8(file->name, name, sizeof name);
    if (!link_receive_dir) { printf("link: received %s, %zu bytes (no --link-receive, not saved)\n", name, file->size); return; }
    printf("link: received %s, %zu bytes -> %s\n", name, file->size, export_file(link_receive_dir, file) ? "could not save" : link_receive_dir);
}

static int flash_log;
static gp160 *g_machine;
static int watch_value = -1;   /* --after-flash VALUE N: trace N targets after the first program of VALUE */
static int watch_hit;
static void on_flash(void *user, char op, uint32_t off, uint8_t value, uint16_t pc) {
    (void)user;
    if (op == 'P' && (int)value == watch_value) watch_hit = 1;
    if (flash_log)
        printf("%c nor+%05X=%02X pc=%04X bank=%02X bbs=%X\n", op, off, value, pc, gp160_io(g_machine, 0), gp160_io(g_machine, 0x0A) & 0xF);
}

static uint8_t *read_file(const char *path, size_t *size) {
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint8_t *buf = malloc((size_t)n);
    if (buf && fread(buf, 1, (size_t)n, f) != (size_t)n) { free(buf); buf = NULL; }
    fclose(f);
    *size = (size_t)n;
    return buf;
}

/* Mono 16-bit WAV of everything the emulator played. */
static void write_wav(const char *path, const int16_t *samples, size_t n, unsigned rate) {
    FILE *f = fopen(path, "wb");
    if (!f) { perror(path); return; }
    uint32_t data = (uint32_t)(n * 2), riff = 36 + data, fmt_size = 16, byte_rate = rate * 2;
    uint16_t pcm = 1, channels = 1, align = 2, bits = 16;
    fwrite("RIFF", 1, 4, f); fwrite(&riff, 4, 1, f); fwrite("WAVEfmt ", 1, 8, f);
    fwrite(&fmt_size, 4, 1, f); fwrite(&pcm, 2, 1, f); fwrite(&channels, 2, 1, f);
    fwrite(&rate, 4, 1, f); fwrite(&byte_rate, 4, 1, f); fwrite(&align, 2, 1, f); fwrite(&bits, 2, 1, f);
    fwrite("data", 1, 4, f); fwrite(&data, 4, 1, f); fwrite(samples, 2, n, f);
    fclose(f);
}

typedef struct { int x, y; double t0, t1; } touch_event;
typedef struct { int key; double t0, t1; } key_event;

int main(int argc, char **argv) {
    if (argc < 2) {
        fprintf(stderr,
            "usage: %s IMAGE [options]\n"
            "  --seconds N           emulated time to run (default 3)\n"
            "  --nor FILE            load saved NOR flash before reset\n"
            "  --load-state FILE     resume from a save state instead of resetting\n"
            "  --save-state FILE     write a save state at the end\n"
            "  --touch X,Y,T0,T1     pen down at (X,Y) from T0 to T1 seconds (repeatable)\n"
            "  --power T0,T1         hold the power key from T0 to T1 (repeatable)\n"
            "  --key NAME,T0,T1      hold a side key (confirm, cancel, up, down) from T0 to T1 (repeatable)\n"
            "  --install FILE,T      direct install of a .bin package or plain file at T seconds (repeatable)\n"
            "  --export DIR,T        copy every file out of the GP160 into DIR at T seconds\n"
            "  --restore DIR,T       put back the files --export saved in DIR at T seconds\n"
            "  --link-send FILE,T   queue a .bin package or plain program at T seconds for a link install through 接收资料\n"
            "  --link-receive DIR    save files the GP160 sends from 发送资料 into DIR\n"
            "  --link-log            print the infrared link's frames and events\n"
            "  --png FILE            screenshot at the end; --png-at T1,T2,... for extra shots\n"
            "  --wav FILE            save the sound (44.1 kHz mono)\n"
            "  --io-log              print every IO register access (first 200000)\n"
            "  --io-log-from SECS    start the IO log at this time\n"
            "  --flash-log           print flash commands, programs and erases\n"
            "  --hot N               print the N most frequently sampled PCs\n"
            "  --trace-last N        print the last N control-flow targets before halting\n"
            "  --stop-at PC          stop tracing when PC is reached (with --stop-after SECS)\n"
            "  --after-flash VAL N   trace N targets after the first flash program of VAL\n"
            "  --dump FILE           write the CPU's 64 KiB view of memory\n"
            "  --dump-nor FILE       write the NOR flash contents\n", argv[0]);
        return 2;
    }
    double seconds = 3;
    const char *png = NULL;
    const char *wav = NULL;
    int hot = 0;
    touch_event touches[16];
    int ntouch = 0;
    key_event keys[16];
    int nkey = 0;
    double power_t0[16], power_t1[16];
    int npower = 0;
    const char *png_at_list = NULL;
    const char *dump = NULL;
    const char *dump_nor = NULL;
    const char *load_nor = NULL;
    const char *load_state = NULL, *save_state = NULL;
    int trace_last = 0;
    int stop_at = -1;
    double stop_after = 0;
    int after_flash_n = 0;
    char install_path[16][512];
    double install_at[16];
    int ninstall = 0;
    char export_dir[512] = "", restore_dir[512] = "";
    char link_send_path[512] = "";
    double link_send_at = -1;
    int link_log = 0;
    double export_at = -1, restore_at = -1;
    for (int i = 2; i < argc; i++) {
        if (!strcmp(argv[i], "--seconds") && i + 1 < argc) seconds = atof(argv[++i]);
        else if (!strcmp(argv[i], "--png") && i + 1 < argc) png = argv[++i];
        else if (!strcmp(argv[i], "--wav") && i + 1 < argc) wav = argv[++i];
        else if (!strcmp(argv[i], "--io-log")) io_log = 1;
        else if (!strcmp(argv[i], "--io-log-from") && i + 1 < argc) { io_log = 1; io_log_from = atof(argv[++i]); }
        else if (!strcmp(argv[i], "--flash-log")) flash_log = 1;
        else if (!strcmp(argv[i], "--after-flash") && i + 2 < argc) { watch_value = (int)strtol(argv[i + 1], NULL, 16); after_flash_n = atoi(argv[i + 2]); i += 2; trace_last = after_flash_n; }
        else if (!strcmp(argv[i], "--power") && i + 1 < argc && npower < 16) {
            if (sscanf(argv[++i], "%lf,%lf", &power_t0[npower], &power_t1[npower]) != 2) { fprintf(stderr, "bad --power\n"); return 2; }
            npower++;
        }
        else if (!strcmp(argv[i], "--png-at") && i + 1 < argc) png_at_list = argv[++i];
        else if (!strcmp(argv[i], "--dump") && i + 1 < argc) dump = argv[++i];
        else if (!strcmp(argv[i], "--dump-nor") && i + 1 < argc) dump_nor = argv[++i];
        else if (!strcmp(argv[i], "--nor") && i + 1 < argc) load_nor = argv[++i];
        else if (!strcmp(argv[i], "--load-state") && i + 1 < argc) load_state = argv[++i];
        else if (!strcmp(argv[i], "--save-state") && i + 1 < argc) save_state = argv[++i];
        else if (!strcmp(argv[i], "--trace-last") && i + 1 < argc) trace_last = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--stop-at") && i + 1 < argc) stop_at = (int)strtol(argv[++i], NULL, 16);
        else if (!strcmp(argv[i], "--stop-after") && i + 1 < argc) stop_after = atof(argv[++i]);
        else if (!strcmp(argv[i], "--hot") && i + 1 < argc) hot = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--export") && i + 1 < argc) {
            if (sscanf(argv[++i], "%511[^,],%lf", export_dir, &export_at) != 2) { fprintf(stderr, "bad --export\n"); return 2; }
        }
        else if (!strcmp(argv[i], "--restore") && i + 1 < argc) {
            if (sscanf(argv[++i], "%511[^,],%lf", restore_dir, &restore_at) != 2) { fprintf(stderr, "bad --restore\n"); return 2; }
        }
        else if (!strcmp(argv[i], "--link-send") && i + 1 < argc) {
            if (sscanf(argv[++i], "%511[^,],%lf", link_send_path, &link_send_at) != 2) { fprintf(stderr, "bad --link-send\n"); return 2; }
        }
        else if (!strcmp(argv[i], "--link-receive") && i + 1 < argc) link_receive_dir = argv[++i];
        else if (!strcmp(argv[i], "--link-log")) link_log = 1;
        else if (!strcmp(argv[i], "--install") && i + 1 < argc && ninstall < 16) {
            if (sscanf(argv[++i], "%511[^,],%lf", install_path[ninstall], &install_at[ninstall]) != 2) { fprintf(stderr, "bad --install\n"); return 2; }
            ninstall++;
        }
        else if (!strcmp(argv[i], "--touch") && i + 1 < argc && ntouch < 16) {
            touch_event *t = &touches[ntouch++];
            if (sscanf(argv[++i], "%d,%d,%lf,%lf", &t->x, &t->y, &t->t0, &t->t1) != 4) { fprintf(stderr, "bad --touch\n"); return 2; }
        } else if (!strcmp(argv[i], "--key") && i + 1 < argc && nkey < 16) {
            key_event *k = &keys[nkey++];
            char name[16];
            if (sscanf(argv[++i], "%15[a-z],%lf,%lf", name, &k->t0, &k->t1) != 3) { fprintf(stderr, "bad --key\n"); return 2; }
            if (!strcmp(name, "confirm")) k->key = GP160_KEY_CONFIRM;
            else if (!strcmp(name, "cancel")) k->key = GP160_KEY_CANCEL;
            else if (!strcmp(name, "up")) k->key = GP160_KEY_UP;
            else if (!strcmp(name, "down")) k->key = GP160_KEY_DOWN;
            else { fprintf(stderr, "unknown key %s\n", name); return 2; }
        } else { fprintf(stderr, "unknown option %s\n", argv[i]); return 2; }
    }

    size_t size;
    uint8_t *image = read_file(argv[1], &size);
    if (!image) { perror(argv[1]); return 1; }
    gp160 *m = gp160_create();
    if (gp160_load_ggv_image(m, image, size) != 0) { fprintf(stderr, "not a GP160 GGV image (%zu bytes)\n", size); return 1; }
    free(image);
    if (load_nor) {
        size_t nsz, fsz;
        uint8_t *nor = gp160_nor(m, &nsz);
        uint8_t *saved = read_file(load_nor, &fsz);
        if (!saved || fsz != nsz) { fprintf(stderr, "bad NOR file %s\n", load_nor); return 1; }
        memcpy(nor, saved, nsz);
        free(saved);
    }
    gp160_set_io_hook(m, on_io, NULL);
    g_machine = m;
    gp160_set_flash_hook(m, on_flash, NULL);
    if (load_state) {
        size_t n;
        uint8_t *st = read_file(load_state, &n);
        if (!st || gp160_load_state(m, st, n) != 0) { fprintf(stderr, "%s is not a save state for this image\n", load_state); return 1; }
        free(st);
    } else {
        gp160_reset(m);
    }

    gp160_set_link_receiver(m, on_link_file, NULL);
    if (link_log) gp160_set_link_log(m, on_link_log, NULL);
    gp160_link_status link_was;
    gp160_get_link_status(m, &link_was);

    static unsigned long pc_hits[0x10000];
    size_t wav_len = 0, wav_cap = 0;
    int16_t *wav_buf = NULL;
    const uint32_t slice = GP160_CPU_HZ / 1000; /* 1 ms */
    long total_ms = (long)(seconds * 1000);
    int pen = 0;
    for (long ms = 0; ms < total_ms; ms++) {
        double t = ms / 1000.0;
        now = t;
        int want = 0, tx = 0, ty = 0;
        for (int k = 0; k < ntouch; k++)
            if (t >= touches[k].t0 && t < touches[k].t1) { want = 1; tx = touches[k].x; ty = touches[k].y; }
        if (want != pen) { gp160_touch(m, want, tx, ty); pen = want; }
        for (int k = 0; k < nkey; k++) {
            if (ms == (long)(keys[k].t0 * 1000)) gp160_key(m, keys[k].key, 1);
            if (ms == (long)(keys[k].t1 * 1000)) gp160_key(m, keys[k].key, 0);
        }
        for (int k = 0; k < ninstall; k++) {
            if (ms != (long)(install_at[k] * 1000)) continue;
            gp160_file file;
            int got = export_file_to_install(install_path[k], &file);
            if (got != GP160_FILE_PACKAGE && got != GP160_FILE_PLAIN) { fprintf(stderr, "%s: can't install that\n", install_path[k]); return 1; }
            int r = gp160_put_file(m, file.folder, file.name, file.type, file.data, file.size);
            printf("install %s at %.3fs: %zu bytes, type %04X -> %s\n", install_path[k], t, file.size, file.type,
                   (const char *[]){"ok", "busy", "full", "failed"}[r]);
            free(file.data);
        }
        if (link_send_at >= 0 && ms == (long)(link_send_at * 1000)) {
            gp160_file file;
            int got = export_file_to_install(link_send_path, &file);
            if (got != GP160_FILE_PACKAGE && got != GP160_FILE_PLAIN) { fprintf(stderr, "%s: can't install that\n", link_send_path); return 1; }
            int r = gp160_link_send(m, &file);
            printf("link: queued %s at %.3fs: %s\n", link_send_path, t, r ? "the link can't carry it (not an app)" : "ok");
            free(file.data);
        }
        {
            gp160_link_status st;
            gp160_get_link_status(m, &st);
            if (st.state != link_was.state) {
                static const char *names[] = {"idle", "GP160 waiting for a file", "file queued", "sending", "receiving"};
                printf("link: %s at %.3fs\n", names[st.state], t);
            }
            if (st.finished != link_was.finished) {
                char name[128];
                export_utf8(st.name, name, sizeof name);
                printf("link: %s %s at %.3fs\n", st.last == GP160_LINK_SENT ? "sent" : st.last == GP160_LINK_RECEIVED ? "received" : "failed:", name, t);
            }
            link_was = st;
        }
        if (export_at >= 0 && ms == (long)(export_at * 1000)) {
            int count, in_use, r = export_files(m, export_dir, &count, &in_use);
            printf("export to %s at %.3fs: %d files, %d in use -> %s\n", export_dir, t, count, in_use, (const char *[]){"ok", "busy", "full", "failed"}[r]);
        }
        if (restore_at >= 0 && ms == (long)(restore_at * 1000)) {
            int count, in_use, r = export_restore(m, restore_dir, &count, &in_use);
            printf("restore from %s at %.3fs: %d files, %d in use -> %s\n", restore_dir, t, count, in_use,
                   r < 0 ? "no index" : (const char *[]){"ok", "busy", "full", "failed"}[r]);
        }
        for (int k = 0; k < npower; k++) {
            if (ms == (long)(power_t0[k] * 1000)) gp160_power_key(m, 1);
            if (ms == (long)(power_t1[k] * 1000)) gp160_power_key(m, 0);
        }
        if (png_at_list && png) {
            /* --png-at 1,2.5,4 : extra screenshots named <png>.<ms>.png */
            const char *p = png_at_list;
            while (*p) {
                double at = atof(p);
                if ((long)(at * 1000) == ms) {
                    char name[512];
                    snprintf(name, sizeof name, "%s.%ld.png", png, ms);
                    uint8_t px[GP160_LCD_WIDTH * GP160_LCD_HEIGHT];
                    gp160_get_lcd(m, px);
                    write_lcd_png(name, px, GP160_LCD_WIDTH, GP160_LCD_HEIGHT, 2);
                }
                while (*p && *p != ',') p++;
                if (*p == ',') p++;
            }
        }

        if (trace_last) {
            /* Single-step and remember where control flow went (repeats collapsed), stopping at the first halt. */
            static uint32_t ring[1 << 16]; /* bank << 16 | pc */
            static uint32_t reps[1 << 16];
            static unsigned head;
            gp160_cpu_state st;
            gp160_get_cpu_state(m, &st);
            uint64_t end = st.cycles + slice;
            uint16_t prev = st.pc;
            int stopped = 0;
            while (st.cycles < end && !st.halted) {
                gp160_run_cycles(m, 1);
                gp160_get_cpu_state(m, &st);
                if (st.pc == stop_at && t >= stop_after) { stopped = 1; break; }
                if (watch_hit && after_flash_n && head >= (unsigned)after_flash_n) { stopped = 1; break; }
                if (watch_value >= 0 && !watch_hit) { prev = st.pc; head = 0; continue; }
                if (st.pc < prev || st.pc > prev + 3) { /* branch/jump/call taken */
                    uint32_t key = (uint32_t)gp160_io(m, 0x00) << 16 | st.pc;
                    if (st.pc >= 0xC000) key = (uint32_t)((gp160_io(m, 0x0A) & 0x0F) | 0x100) << 16 | st.pc; /* BIOS window: show BBS */
                    unsigned last = (head - 1) & 0xFFFF;
                    unsigned last2 = (head - 2) & 0xFFFF;
                    if (head && ring[last] == key) reps[last]++;
                    else if (head > 1 && ring[last2] == key) reps[last2]++; /* two-target loop */
                    else { ring[head & 0xFFFF] = key; reps[head & 0xFFFF] = 1; head++; }
                }
                prev = st.pc;
            }
            if (st.halted || stopped) {
                printf("%s at %.3fs; last control-flow targets (oldest first):\n", stopped ? "reached stop PC" : "halted", ms / 1000.0);
                unsigned n = (unsigned)trace_last < head ? (unsigned)trace_last : head;
                for (unsigned k = n, col = 0; k > 0; k--) {
                    unsigned i = (head - k) & 0xFFFF;
                    uint32_t e = ring[i];
                    uint16_t pc = (uint16_t)e;
                    unsigned tag = e >> 16;
                    if (pc < 0x4000) printf("%04X", pc);
                    else if (pc >= 0xE000) printf("%04X", pc);
                    else if (pc >= 0xC000) printf("b%X:%04X", tag & 0xF, pc);
                    else printf("%02X:%04X", tag & 0xFF, pc);
                    if (reps[i] > 1) printf("x%u ", reps[i]); else printf(" ");
                    if (++col % 16 == 0) printf("\n");
                }
                printf("\n");
                break;
            }
            continue;
        }
        if (hot) {
            /* Sample the PC every ~200 cycles to find where time is spent. */
            for (uint32_t c = 0; c < slice; c += 200) {
                gp160_run_cycles(m, 200);
                gp160_cpu_state st;
                gp160_get_cpu_state(m, &st);
                pc_hits[st.pc]++;
            }
        } else {
            gp160_run_cycles(m, slice);
        }
        if (wav) {
            if (wav_cap - wav_len < 4096) {
                wav_cap = wav_cap * 2 + 65536;
                wav_buf = realloc(wav_buf, wav_cap * sizeof *wav_buf);
            }
            wav_len += gp160_read_audio(m, wav_buf + wav_len, wav_cap - wav_len);
        }
    }
    if (wav) write_wav(wav, wav_buf, wav_len, 44100);
    free(wav_buf);

    gp160_cpu_state st;
    gp160_get_cpu_state(m, &st);
    printf("after %.2fs: pc=%04X a=%02X x=%02X y=%02X s=%02X p=%02X halted=%d io_accesses=%lu\n",
           seconds, st.pc, st.a, st.x, st.y, st.s, st.p, st.halted, io_count);
    printf("io: 00=%02X 0A=%02X 0D=%02X 05=%02X 06=%02X 0C=%02X 04=%02X\n",
           gp160_io(m, 0), gp160_io(m, 0x0A), gp160_io(m, 0x0D), gp160_io(m, 0x05),
           gp160_io(m, 0x06), gp160_io(m, 0x0C), gp160_io(m, 0x04));

    gp160_stats stats;
    gp160_get_stats(m, &stats);
    printf("flash: programs=%u sector_erases=%u chip_erases=%u bad=%u (last bad: addr=%04X value=%02X state=%u)\n",
           stats.flash_programs, stats.flash_sector_erases, stats.flash_chip_erases, stats.flash_bad_sequences,
           stats.last_bad_addr, stats.last_bad_value, stats.last_bad_state);

    if (hot) {
        printf("hottest PCs:\n");
        for (int n = 0; n < hot; n++) {
            unsigned long best = 0; int bi = -1;
            for (int a = 0; a < 0x10000; a++) if (pc_hits[a] > best) { best = pc_hits[a]; bi = a; }
            if (bi < 0) break;
            printf("  %04X  %lu\n", bi, best);
            pc_hits[bi] = 0;
        }
    }

    if (png) {
        uint8_t px[GP160_LCD_WIDTH * GP160_LCD_HEIGHT];
        gp160_get_lcd(m, px);
        if (write_lcd_png(png, px, GP160_LCD_WIDTH, GP160_LCD_HEIGHT, 3) != 0) fprintf(stderr, "failed to write %s\n", png);
    }
    if (dump) {
        /* 64 KiB snapshot of the CPU's current view of memory (IO shows last written values). */
        FILE *f = fopen(dump, "wb");
        if (f) {
            for (unsigned a = 0; a < 0x10000; a++) fputc(gp160_peek(m, (uint16_t)a), f);
            fclose(f);
        }
    }
    if (save_state) {
        size_t n = gp160_state_size(m);
        uint8_t *st = malloc(n);
        FILE *f = fopen(save_state, "wb");
        if (st && f && gp160_save_state(m, st, n) == 0) fwrite(st, 1, n, f);
        if (f) fclose(f);
        free(st);
    }
    if (dump_nor) {
        size_t nsz;
        uint8_t *nor = gp160_nor(m, &nsz);
        FILE *f = fopen(dump_nor, "wb");
        if (f) { fwrite(nor, 1, nsz, f); fclose(f); }
    }
    gp160_destroy(m);
    return 0;
}
