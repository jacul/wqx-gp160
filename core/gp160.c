/*
 * GP160 machine: memory map, IO registers, NOR flash, RTC/interrupts,
 * speech-DSP handshake, LCD, touch input, buttons, the beeper and the infrared UART (whose far
 * end is link.c).
 *
 * Hardware summary (from the firmware and GGV's simulator):
 *   CPU      6502 at 4.9152 MHz inside a Sunplus SoC (the BIOS note table is in tune at this clock).
 *   0000-003F  IO registers.
 *   0040-007F  zero-page window selected by IO $0F.
 *   0080-1FFF  RAM (LCD frame buffer at $1060, 160x160 1bpp).
 *   2000-3FFF  RAM, or the alternate "RAMB" bank when IO $0D bit 2 is set.
 *   4000-BFFF  32 KiB bank selected by IO $00 (NOR page, or mask-ROM page >= $80
 *              from the volume chosen by IO $0D bits 0-1). Bank 0 maps RAM at 4000-7FFF.
 *   C000-DFFF  8 KiB BIOS window selected by IO $0A bits 0-3.
 *   E000-FFFF  fixed: NOR page 0, offset $6000.
 *   Within a 32 KiB page the CPU sees offset $0000 at $8000 and offset $4000 at $4000.
 */
#include "gp160.h"
#include "cpu6502.h"
#include "link.h"

#include <stdlib.h>
#include <string.h>
#include <time.h>

#define PAGE_SIZE 0x8000u
#define NOR_PAGES 0x20u
#define NOR_SIZE (NOR_PAGES * PAGE_SIZE)
#define ROM_VOLUMES 2
#define LCD_BYTES (GP160_LCD_WIDTH * GP160_LCD_HEIGHT / 8)
#define BATTERY_LEVEL 11 /* comparator level of fresh batteries */
#define AUDIO_BUFFER 16384 /* samples kept for the frontend: about 0.37 s at 44.1 kHz */
#define AUDIO_AMPLITUDE 12000.0f

/* IO $05 bits 5-7 (CKS) slow the CPU clock down by these factors; 7 stops it. */
static const uint8_t clock_divider[8] = {8, 4, 2, 1, 64, 32, 16, 0};

/* Interrupt status bits in IO $01. */
#define INT_TIMEBASE 0x08
#define INT_TIMER0 0x10
#define INT_TIMER1 0x20

/* Interrupt-vector sources reported through IO $3D, lowest number wins. */
enum { IV_2HZ = 0, IV_SAMPLE = 1, IV_ALARM = 2, IV_NONE = 0x1F };

/* Extended registers behind the $3E (index) / $3F (data) pair. */
enum {
    EXT_SEC = 0x00, EXT_MIN = 0x01, EXT_HOUR = 0x02, EXT_DAY = 0x03, EXT_TICK = 0x04,
    EXT_ALARM_SEC = 0x05, EXT_ALARM_MIN = 0x06, EXT_ALARM_HOUR = 0x07,
    EXT_RCR0 = 0x0A, EXT_RCR1 = 0x0B,
};
#define RCR0_2HZ 0x01
#define RCR0_ALARM 0x02
/* Clock registers: seconds and minutes count in bits 0-5 and the hour (0-23) in bits 0-4. The
   bits above are flags; the firmware sets hour bit 6 once the clock has been set. */
#define RTC_MS_MASK 0x3F
#define RTC_HOUR_MASK 0x1F
#define RTC_HOUR_SET 0x40
/* With the host's time reported, the clock counts a second once it owes at least half of one, so
   it stays within half a second of real time either way. */
#define CLOCK_IN_STEP 0.5
/* After a pause it jumps ahead once it is this many seconds behind; smaller lags it keeps. */
#define CLOCK_CATCH_UP 2
/* A save state whose clock was ahead of real time waits for real time to catch up, unless it was
   further ahead than this (the host's clock must have been set back). */
#define CLOCK_MAX_WAIT 3600

enum page_kind { KIND_NONE, KIND_RAM, KIND_NOR, KIND_ROM };

/*
 * Buttons. Port $08 bits 2-4 select three lines. Each line has one button read back through
 * $08 bit 1 (1 = pressed) and one read back through $0B bit 0 (0 = pressed); a button only
 * reads as pressed while its line is selected. Selecting no line selects all of them, which
 * is how the firmware checks for any $0B button before scanning the lines one at a time.
 *
 * The left side has a jog dial and a 取消 (Esc) button. The dial's three directions are the
 * $08-side buttons: pressing it in is 确认 and turning it is up and down. The firmware's key
 * table also has a $0B-side button on line $08 that opens the link screen ($21); the GP160
 * has no button for it that we know of, so it is not wired up.
 *
 * The system's key scanner fixes this polarity. The cold-boot "clear flash?" prompt assumes
 * the opposite one for the $0B side, so in that prompt 取消 reads as "keep the data". We
 * follow the scanner because everything after boot uses it.
 */
#define KEY_LINES 0x1C
enum { KEY_POWER = GP160_KEY_DOWN + 1, KEY_COUNT };
static const struct { uint8_t line, port0b; } key_wiring[KEY_COUNT] = {
    [GP160_KEY_CONFIRM] = {0x04, 0}, /* firmware key code $0D */
    [GP160_KEY_UP]      = {0x08, 0}, /* $14 */
    [GP160_KEY_DOWN]    = {0x10, 0}, /* $15 */
    [GP160_KEY_CANCEL]  = {0x10, 1}, /* $1B */
    [KEY_POWER]   = {0x04, 1}, /* $18: turn off */
};

/* NOR flash command state. */
enum { FLASH_IDLE, FLASH_UNLOCK1, FLASH_UNLOCK2, FLASH_CMD, FLASH_ERASE_UNLOCK1, FLASH_ERASE_UNLOCK2, FLASH_STATUS };

struct gp160 {
    cpu6502 cpu;
    uint64_t cycles;   /* emulated time, in ticks of the full-speed clock (GP160_CPU_HZ) */
    uint64_t run_until; /* where the last gp160_run_cycles call was asked to stop */
    uint8_t clock_div; /* full-speed ticks per CPU cycle at the current CKS setting */
    int halted;        /* CPU clock stopped (IO $05 CKS = 7) */
    int clock_unset;   /* started cold: the firmware's first clock setting is replaced with the host's */
    /* Keeping the clock on real time (gp160_sync_clock). */
    int clock_synced;  /* the frontend reports the host's time */
    double clock_host; /* the host time it last reported */
    double clock_lag;  /* seconds of real time the clock has yet to count; CLOCK_IN_STEP when in step */

    uint8_t *image; /* whole GGV image; mask ROM is read from it */
    uint32_t image_sum; /* checksum of it, so a save state only loads into the same firmware */
    uint8_t nor[NOR_SIZE];
    uint8_t ram[0x8000];
    uint8_t ramb[0x2000];
    uint8_t blank[0x2000]; /* reads from unmapped space */

    uint8_t *map[8];
    uint8_t kind[8];
    uint8_t *zp40;

    uint8_t io[0x40];
    uint8_t int_enable;
    uint8_t int_status;
    struct timer {        /* timers 0 and 1; their counts are mirrored in io[0x02] and io[0x03] */
        int run;
        uint8_t reload;   /* the value last written to the count register */
        unsigned start;   /* the value the current count started from */
        unsigned since;   /* counts since then */
        int answered;     /* the current count's start value is known (see timer_settle) */
        uint32_t ticks;   /* CPU cycles not yet turned into counts */
    } timer[2];
    uint8_t ext[256];
    uint8_t iv_pending; /* bit n set = IV n pending */
    uint8_t uart_bank;  /* low 2 bits of $3D select which register set $3A-$3D show */
    uint8_t uart_regs[4][4];
    /* The infrared line from the far end (link.c): bytes on their way to the device, each
       readable once the line has carried it at the speed the device set. */
    uint8_t ir[2048];
    unsigned ir_head, ir_tail;
    uint64_t ir_ready; /* when the byte at ir_head has fully arrived */
    irlink *link;

    /* Speech DSP (status at $30, reply at $31, data at $32/$33). */
    uint8_t dsp_sleep;
    uint8_t dsp_echo; /* "transparent" test mode entered with command $7004 */
    int dsp_reply;    /* -1 when nothing to read */
    uint8_t dsp_low;

    uint8_t flash_state;
    uint8_t flash_cmd;
    uint8_t flash_info[256];

    uint64_t next_rtc_tick;
    uint64_t next_timebase;
    uint64_t next_sample;
    uint64_t next_event; /* earliest of the above */

    int touch_down, touch_x, touch_y;
    uint64_t pen_down_since;  /* cycle count when the pen went down */
    int pen_release_pending;  /* release arrived too soon; apply it later */
    int pen_unseen;           /* down, but the firmware's pen handler hasn't noticed yet */
    uint8_t key_down[KEY_COUNT];
    uint8_t key_release_pending[KEY_COUNT];
    uint64_t key_down_since[KEY_COUNT];

    /* Sound: the beeper is a speaker line the firmware toggles in software. */
    int speaker;
    unsigned audio_rate;
    uint64_t audio_time;  /* emulated time the sound has been made up to */
    uint64_t audio_fill;  /* progress through the current sample, in ticks x audio_rate */
    uint64_t audio_high;  /* the part of it with the speaker line high, same units */
    float dc_in, dc_out;  /* DC-blocking filter: the speaker is driven through a capacitor */
    int16_t audio[AUDIO_BUFFER];
    size_t audio_head, audio_count;

    gp160_stats stats;
    gp160_flash_hook flash_hook;
    void *flash_hook_user;
    gp160_io_hook io_hook;
    void *io_hook_user;
};

/* ------------------------------------------------------------------------ */
/* Memory map                                                               */

static uint8_t *rom_page(gp160 *m, unsigned volume, unsigned bank) {
    if (!m->image || volume >= ROM_VOLUMES) return NULL;
    return m->image + ((size_t)volume * 0x100u + bank) * PAGE_SIZE;
}

static void set_page(gp160 *m, int slot, uint8_t *ptr, enum page_kind kind) {
    if (!ptr) { ptr = m->blank; kind = KIND_NONE; }
    m->map[slot] = ptr;
    m->kind[slot] = (uint8_t)kind;
}

static void remap(gp160 *m) {
    uint8_t bank = m->io[0x00];
    uint8_t bbs = m->io[0x0A] & 0x0F;
    uint8_t vol = m->io[0x0D];

    set_page(m, 0, m->ram, KIND_RAM);
    set_page(m, 1, (vol & 0x04) ? m->ramb : m->ram + 0x2000, KIND_RAM);

    uint8_t *page = NULL;
    enum page_kind kind = KIND_NONE;
    if (bank < NOR_PAGES) {
        page = m->nor + bank * PAGE_SIZE;
        kind = KIND_NOR;
    } else if (bank >= 0x80) {
        page = rom_page(m, (vol & 0x03) == 1 ? 1 : (vol & 0x03) == 2 ? 2 : 0, bank);
        kind = KIND_ROM;
    }
    if (page) {
        set_page(m, 2, page + 0x4000, kind);
        set_page(m, 3, page + 0x6000, kind);
        set_page(m, 4, page + 0x0000, kind);
        set_page(m, 5, page + 0x2000, kind);
    } else {
        for (int i = 2; i <= 5; i++) set_page(m, i, NULL, KIND_NONE);
    }
    if (bank == 0) {
        set_page(m, 2, m->ram + 0x4000, KIND_RAM);
        set_page(m, 3, m->ram + 0x4000, KIND_RAM);
    }

    static const uint16_t bbs_offset[4] = {0x4000, 0x6000, 0x0000, 0x2000};
    if (bbs == 1)
        set_page(m, 6, m->ram + 0x4000, KIND_RAM);
    else
        set_page(m, 6, m->nor + (bbs >> 2) * PAGE_SIZE + bbs_offset[bbs & 3], KIND_NOR);
    set_page(m, 7, m->nor + 0x6000, KIND_NOR);

    uint8_t zp = m->io[0x0F] & 0x07;
    if (zp == 0) m->zp40 = m->ram + 0x40;
    else if (zp < 4) m->zp40 = m->ram;
    else m->zp40 = m->ram + 0x200 + 0x40 * (zp - 4);
}

/* ------------------------------------------------------------------------ */
/* NOR flash (SST-style command sequences at $5555/$AAAA)                    */

static int flash_read(gp160 *m, uint16_t addr, uint8_t *out) {
    if (m->flash_state == FLASH_STATUS) {
        *out = 0x88; /* operation complete */
        return 1;
    }
    if (m->flash_state == FLASH_CMD && m->flash_cmd == 0x78) { /* info block read */
        *out = m->flash_info[addr & 0xFF];
        return 1;
    }
    if (m->flash_state == FLASH_CMD && m->flash_cmd == 0x90) { /* software ID */
        *out = (addr & 1) ? 0xD7 : 0xC7;
        return 1;
    }
    return 0;
}

static void flash_event(gp160 *m, char op, uint16_t addr, uint8_t value) {
    if (!m->flash_hook) return;
    const uint8_t *p = &m->map[addr >> 13][addr & 0x1FFF];
    uint32_t off = (p >= m->nor && p < m->nor + sizeof m->nor) ? (uint32_t)(p - m->nor) : 0xFFFFFFFFu;
    m->flash_hook(m->flash_hook_user, op, off, value, m->cpu.pc);
}

static void flash_bad(gp160 *m, uint16_t addr, uint8_t value) {
    m->stats.flash_bad_sequences++;
    m->stats.last_bad_addr = addr;
    m->stats.last_bad_value = value;
    m->stats.last_bad_state = m->flash_state;
    m->flash_state = FLASH_IDLE;
}

static void flash_write(gp160 *m, uint16_t addr, uint8_t value) {
    int is5555 = addr == 0x5555 || addr == 0xD555;
    if (m->flash_hook) m->flash_hook(m->flash_hook_user, 'w', addr, value, m->cpu.pc); /* raw command write */
    /* $F0 resets the chip, except as the data byte of a program command. */
    int awaiting_data = m->flash_state == FLASH_CMD && (m->flash_cmd == 0xA0 || m->flash_cmd == 0xA8);
    if (value == 0xF0 && !awaiting_data) { m->flash_state = FLASH_IDLE; return; }

    switch (m->flash_state) {
    case FLASH_IDLE:
    case FLASH_STATUS:
        if (is5555 && value == 0xAA) m->flash_state = FLASH_UNLOCK1; else flash_bad(m, addr, value);
        return;
    case FLASH_UNLOCK1:
        if (addr == 0xAAAA && value == 0x55) m->flash_state = FLASH_UNLOCK2; else flash_bad(m, addr, value);
        return;
    case FLASH_UNLOCK2:
        if (is5555 && (value == 0x90 || value == 0xA0 || value == 0x80 || value == 0xA8 ||
                       value == 0x88 || value == 0x78 || value == 0x70)) {
            m->flash_cmd = value;
            m->flash_state = value == 0x70 ? FLASH_STATUS : FLASH_CMD;
        } else {
            flash_bad(m, addr, value);
        }
        return;
    case FLASH_CMD:
        if (m->flash_cmd == 0xA0) {        /* byte program: bits can only go 1 -> 0 */
            m->map[addr >> 13][addr & 0x1FFF] &= value;
            m->stats.flash_programs++;
            flash_event(m, 'P', addr, value);
            m->flash_state = FLASH_STATUS;
        } else if (m->flash_cmd == 0xA8) { /* info block program */
            m->flash_info[addr & 0xFF] &= value;
            m->flash_state = FLASH_STATUS;
        } else if ((m->flash_cmd == 0x80 || m->flash_cmd == 0x88) && is5555 && value == 0xAA) {
            m->flash_state = FLASH_ERASE_UNLOCK1;
        } else {
            flash_bad(m, addr, value);
        }
        return;
    case FLASH_ERASE_UNLOCK1:
        if (addr == 0xAAAA && value == 0x55) m->flash_state = FLASH_ERASE_UNLOCK2; else flash_bad(m, addr, value);
        return;
    case FLASH_ERASE_UNLOCK2:
        if (is5555 && value == 0x10) {          /* whole-chip erase */
            memset(m->nor, 0xFF, sizeof m->nor);
            m->stats.flash_chip_erases++;
            if (m->flash_cmd == 0x88) memset(m->flash_info, 0xFF, sizeof m->flash_info);
            m->flash_state = FLASH_STATUS;
        } else if (value == 0x30) {
            if (m->flash_cmd == 0x80) {         /* 2 KiB sector erase */
                memset(&m->map[addr >> 13][addr & 0x1800], 0xFF, 0x800);
                m->stats.flash_sector_erases++;
                flash_event(m, 'S', addr & 0xF800, 0xFF);
            }
            else
                memset(m->flash_info, 0xFF, sizeof m->flash_info);
            m->flash_state = FLASH_STATUS;
        } else {
            flash_bad(m, addr, value);
        }
        return;
    }
}

/* ------------------------------------------------------------------------ */
/* Interrupts                                                               */

static void update_irq(gp160 *m) {
    m->cpu.irq = (uint8_t)(((m->int_status & 0x3F) != 0) || m->iv_pending);
}

static void raise_iv(gp160 *m, int iv) {
    m->iv_pending |= (uint8_t)(1u << iv);
    update_irq(m);
}

static uint8_t current_iv(const gp160 *m) {
    for (int i = 0; i < 5; i++)
        if (m->iv_pending & (1u << i)) return (uint8_t)i;
    return IV_NONE;
}

/* ------------------------------------------------------------------------ */
/* Speech DSP: enough of the command protocol for the firmware's self-test.  */

static uint8_t dsp_status(const gp160 *m) {
    uint8_t s = 0;
    if (m->dsp_sleep) s |= 0x80;
    if (m->dsp_reply >= 0) s |= 0x40;
    return s;
}

static void dsp_command(gp160 *m, uint8_t high) {
    uint16_t cmd = (uint16_t)(high << 8 | m->dsp_low);
    if (cmd == 0xFFFF) { m->dsp_echo = 0; return; }
    if (cmd == 0x8000) { m->dsp_sleep = 1; return; }
    if (m->dsp_echo) { m->dsp_reply = m->dsp_low; return; }
    if (cmd == 0x7004) { m->dsp_echo = 1; return; }
    if (high == 0x70 && (m->dsp_low == 0x01 || m->dsp_low == 0x02)) { m->dsp_reply = 0x06; return; }
    if (high == 0xD0) { m->dsp_reply = 0x5A; return; }
    /* Speech data and other commands are accepted and ignored for now. */
}

/* ------------------------------------------------------------------------ */
/* Buttons                                                                  */

static int key_reads_pressed(const gp160 *m, int port0b) {
    uint8_t lines = m->io[0x08] & KEY_LINES;
    if (!lines) lines = KEY_LINES;
    for (int k = 0; k < KEY_COUNT; k++)
        if (m->key_down[k] && key_wiring[k].port0b == port0b && (key_wiring[k].line & lines)) return 1;
    return 0;
}

/* ------------------------------------------------------------------------ */
/* Sound                                                                    */

static void push_sample(gp160 *m, int16_t v) {
    if (m->audio_count == AUDIO_BUFFER) { /* the frontend fell behind: drop the oldest */
        m->audio_head = (m->audio_head + 1) % AUDIO_BUFFER;
        m->audio_count--;
    }
    m->audio[(m->audio_head + m->audio_count) % AUDIO_BUFFER] = v;
    m->audio_count++;
}

/* Turn the speaker level since the last call into samples. Each sample is the average level over its span. */
static void audio_advance(gp160 *m) {
    uint64_t units = (m->cycles - m->audio_time) * m->audio_rate;
    m->audio_time = m->cycles;
    while (units) {
        uint64_t take = GP160_CPU_HZ - m->audio_fill;
        if (take > units) take = units;
        if (m->speaker) m->audio_high += take;
        m->audio_fill += take;
        units -= take;
        if (m->audio_fill == GP160_CPU_HZ) {
            float x = (float)m->audio_high / GP160_CPU_HZ;
            m->dc_out = x - m->dc_in + 0.995f * m->dc_out;
            m->dc_in = x;
            float v = m->dc_out * AUDIO_AMPLITUDE;
            push_sample(m, (int16_t)(v > 32767.0f ? 32767.0f : v < -32768.0f ? -32768.0f : v));
            m->audio_fill = m->audio_high = 0;
        }
    }
}

static void update_speaker(gp160 *m) {
    /* $18 bit 7 drives the speaker while $07 bit 7 makes that pin an output. */
    int level = (m->io[0x07] & 0x80) && (m->io[0x18] & 0x80);
    if (level == m->speaker) return;
    audio_advance(m);
    m->speaker = level;
}

/* ------------------------------------------------------------------------ */
/* Timers 0 and 1                                                           */

/*
 * Timers 0 and 1 count up in IO $02 and $03 at a fraction of the CPU clock: IO $0C bits 4-5 and
 * 2-3 set the prescalers. On overflow a timer raises an interrupt and counts on from the value
 * last written to its register. Only $0C mode 1 (bits 6-7 = 01, two 8-bit timers) is emulated;
 * it is the only mode this firmware sets.
 *
 * The tone handler writes each next start value about 200 cycles after the overflow it is
 * answering, sometimes after the previous count has already run out. The BIOS note table is in
 * tune only if that delay costs nothing, so a value written in answer to an overflow counts from
 * the overflow itself. Until the answer arrives the next overflow is left undecided; if none
 * comes within a full count, the timer carries on from the old value.
 */
static void timer_settle(gp160 *m, int i) {
    struct timer *t = &m->timer[i];
    for (;;) {
        unsigned v = t->start + t->since;
        if (v <= 0xFF || (!t->answered && t->since < 0x100)) {
            m->io[0x02 + i] = (uint8_t)v;
            return;
        }
        m->int_status |= i ? INT_TIMER1 : INT_TIMER0;
        t->since = v - 0x100;
        t->start = t->reload;
        t->answered = 0;
    }
}

static void timer_write(gp160 *m, int i, uint8_t v) {
    struct timer *t = &m->timer[i];
    t->reload = v;
    if (!t->run) { m->io[0x02 + i] = v; return; }
    if (t->answered) return; /* takes effect at the next overflow */
    t->start = v;
    t->answered = 1;
    timer_settle(m, i);
    update_irq(m);
}

static uint8_t timer_start_stop(gp160 *m, int i, int run) {
    struct timer *t = &m->timer[i];
    if (run && !t->run) {
        t->start = m->io[0x02 + i];
        t->since = t->ticks = 0;
        t->answered = 1;
    }
    t->run = run;
    return m->io[0x02 + i];
}

static void step_timers(gp160 *m, unsigned cpu_cycles) {
    uint8_t ctrl = m->io[0x0C];
    const unsigned shift[2] = {1 + ((ctrl >> 4) & 3), 2 * (((ctrl >> 2) & 3) + 1)};
    for (int i = 0; i < 2; i++) {
        struct timer *t = &m->timer[i];
        if (!t->run) continue;
        t->ticks += cpu_cycles;
        unsigned counts = t->ticks >> shift[i];
        if (!counts) continue;
        t->ticks -= counts << shift[i];
        t->since += counts;
        timer_settle(m, i);
    }
    if (m->int_status & (INT_TIMER0 | INT_TIMER1)) update_irq(m);
}

/* ------------------------------------------------------------------------ */
/* IO registers                                                             */

static void set_clock_to_host(gp160 *m);

/* ------------------------------------------------------------------------ */
/* Infrared line                                                            */

/* Bank 1's $3A holds the line speed the firmware sets: 5 = 9600 baud for finding the other end,
   then the speed both ends agreed on (1 = 115200, the fastest). A byte is 10 bits on the line. */
static uint32_t ir_byte_cycles(void *machine) {
    static const uint32_t baud[] = {9600, 115200, 57600, 38400, 19200, 9600};
    const gp160 *m = machine;
    unsigned code = m->uart_regs[1][0];
    return GP160_CPU_HZ * 10u / (code < 6 ? baud[code] : 9600u);
}

static void ir_send(void *machine, const uint8_t *data, size_t n) {
    gp160 *m = machine;
    if (m->ir_head == m->ir_tail) m->ir_ready = m->cycles + ir_byte_cycles(m);
    for (size_t i = 0; i < n; i++) {
        unsigned next = (m->ir_tail + 1) % sizeof m->ir;
        if (next == m->ir_head) break; /* overrun */
        m->ir[m->ir_tail] = data[i];
        m->ir_tail = next;
    }
}

static int ir_available(const gp160 *m) {
    return m->ir_head != m->ir_tail && m->cycles >= m->ir_ready;
}

static void ir_clear(gp160 *m) {
    m->ir_head = m->ir_tail = 0;
}

/* The far end may want to act sooner than anything else pending. */
static void link_schedule(gp160 *m) {
    uint64_t due = link_due(m->link);
    if (due < m->next_event) m->next_event = due;
}

static uint8_t io_read(gp160 *m, uint8_t port) {
    uint8_t v = m->io[port];
    switch (port) {
    case 0x01: v = m->int_status; m->int_status &= 0xC0; update_irq(m); break;
    /* Reading $04/$05 stops/starts timer 0 and $06/$07 timer 1; each returns the timer's count. */
    case 0x04: case 0x05: v = timer_start_stop(m, 0, port & 1); break;
    case 0x06: case 0x07: v = timer_start_stop(m, 1, port & 1); break;
    case 0x08: v = (uint8_t)((v & ~0x02) | (key_reads_pressed(m, 0) ? 0x02 : 0)); break;
    case 0x0B: if (key_reads_pressed(m, 1)) v &= (uint8_t)~0x01; break;
    case 0x1C:
        /* Battery comparator: bit 5 reads 1 when the voltage is at or below the level written to bits 0-4. */
        v = (uint8_t)(((m->io[0x1C] & 0x1F) >= BATTERY_LEVEL) ? (m->io[0x1C] | 0x20) : (m->io[0x1C] & ~0x20));
        break;
    case 0x30: v = dsp_status(m); break;
    case 0x31: v = m->dsp_reply >= 0 ? (uint8_t)m->dsp_reply : 0xFF; m->dsp_reply = -1; break;
    case 0x3D:
        v = m->uart_bank == 0 ? (uint8_t)(current_iv(m) << 3 | (m->uart_regs[0][3] & 0x04))
                              : (uint8_t)(m->uart_regs[m->uart_bank][3] | m->uart_bank);
        break;
    case 0x3A: case 0x3B: case 0x3C:
        v = m->uart_regs[m->uart_bank][port - 0x3A];
        if (m->uart_bank == 0 && port == 0x3B) {
            /* Line status: bit 0 = a byte has arrived; bits 5-6 = the transmitter is free (it
               always is: what the device sends reaches the far end at once). */
            v = (uint8_t)(0x60 | ir_available(m));
            link_device_polled(m->link, m->cycles);
            link_schedule(m);
        } else if (m->uart_bank == 0 && port == 0x3A && ir_available(m)) {
            v = m->ir[m->ir_head];
            m->ir_head = (m->ir_head + 1) % sizeof m->ir;
            m->ir_ready += ir_byte_cycles(m);
            if (m->ir_ready < m->cycles) m->ir_ready = m->cycles;
        }
        break;
    case 0x3F: v = m->ext[m->io[0x3E]]; break;
    }
    if (m->io_hook) m->io_hook(m->io_hook_user, 0, port, v, m->cpu.pc);
    return v;
}

static void io_write(gp160 *m, uint8_t port, uint8_t v) {
    if (m->io_hook) m->io_hook(m->io_hook_user, 1, port, v, m->cpu.pc);
    switch (port) {
    case 0x01: m->int_enable = v; return;
    case 0x05:
        m->io[0x05] = v;
        m->clock_div = clock_divider[v >> 5];
        if (!m->clock_div) m->halted = 1; /* clock off: sleep until an interrupt */
        return;
    case 0x30:
        if (v & 0xC0) { m->dsp_sleep = 0; }
        if (v & 0x40) { m->dsp_reply = -1; m->dsp_echo = 0; }
        return;
    case 0x02: case 0x03: timer_write(m, port - 0x02, v); return;
    case 0x32: m->dsp_low = v; return;
    case 0x33: dsp_command(m, v); return;
    case 0x3A: case 0x3B: case 0x3C:
        m->uart_regs[m->uart_bank][port - 0x3A] = v;
        if (m->uart_bank == 0 && port == 0x3A) {
            link_from_device(m->link, v, m->cycles);
            link_schedule(m);
        }
        return;
    case 0x3D:
        m->uart_regs[m->uart_bank][3] = v & 0xFC;
        m->uart_bank = v & 0x03;
        return;
    case 0x3F: {
        uint8_t idx = m->io[0x3E];
        m->io[0x3F] = v;
        if (idx == EXT_RCR1) {
            /* Writing 1 to bits 0-2 acknowledges the 2 Hz / sample / alarm interrupts. */
            if (v & 0x01) m->iv_pending &= (uint8_t)~(1u << IV_2HZ);
            if (v & 0x02) m->iv_pending &= (uint8_t)~(1u << IV_ALARM);
            if (v & 0x04) m->iv_pending &= (uint8_t)~(1u << IV_SAMPLE);
            m->ext[EXT_RCR1] = v & 0xF8;
            update_irq(m);
            return;
        }
        if (idx < 7 && (m->ext[EXT_RCR1] & 0x80)) return; /* clock registers write-protected */
        int now_set = idx == EXT_HOUR && (v & RTC_HOUR_SET) && !(m->ext[idx] & RTC_HOUR_SET);
        /* Setting the time starts the clock afresh, in step with real time. */
        if (idx <= EXT_HOUR && ((v ^ m->ext[idx]) & (idx == EXT_HOUR ? RTC_HOUR_MASK : RTC_MS_MASK)))
            m->clock_lag = CLOCK_IN_STEP;
        m->ext[idx] = v;
        if (now_set && m->clock_unset) {
            m->clock_unset = 0;
            set_clock_to_host(m);
        }
        return;
    }
    }
    m->io[port] = v;
    if (port == 0x00 || port == 0x0A || port == 0x0D || port == 0x0F) remap(m);
    if (port == 0x07 || port == 0x18) update_speaker(m);
}

/* ------------------------------------------------------------------------ */
/* CPU bus                                                                  */

static uint8_t bus_read(void *ctx, uint16_t addr) {
    gp160 *m = ctx;
    if (addr < 0x40) return io_read(m, (uint8_t)addr);
    if (addr < 0x80) return m->zp40[addr - 0x40];
    int slot = addr >> 13;
    /* While a flash command is active, the data window returns status/ID bytes. The BIOS
       area (C000-FFFF) keeps reading normally: the firmware runs its flash routines from there. */
    if (m->flash_state != FLASH_IDLE && slot >= 2 && slot <= 5 && m->kind[slot] == KIND_NOR) {
        uint8_t v;
        if (flash_read(m, addr, &v)) return v;
    }
    return m->map[slot][addr & 0x1FFF];
}

static void bus_write(void *ctx, uint16_t addr, uint8_t v) {
    gp160 *m = ctx;
    if (addr < 0x40) { io_write(m, (uint8_t)addr, v); return; }
    if (addr < 0x80) { m->zp40[addr - 0x40] = v; return; }
    int slot = addr >> 13;
    switch (m->kind[slot]) {
    case KIND_RAM: m->map[slot][addr & 0x1FFF] = v; break;
    case KIND_NOR: flash_write(m, addr, v); break;
    default: break;
    }
}

/* ------------------------------------------------------------------------ */
/* Timers                                                                   */

#define RTC_TICK_CYCLES (GP160_CPU_HZ / 256u)
#define TIMEBASE_CYCLES (GP160_CPU_HZ / 185u)
/* Frontends run the core in bursts, so a quick tap can start and end while emulated time is
   frozen and the firmware never sees it. Hold every tap at least this long. This stands in for
   the real panel's pen-down latch, which the GGV zero-page shortcut bypasses. */
#define MIN_PEN_CYCLES (GP160_CPU_HZ / 20u)
/* Same for buttons: the firmware scans each one about 23 times a second, so hold it for two scans. */
#define MIN_KEY_CYCLES (GP160_CPU_HZ / 10u)

/* Count a clock register up, leaving its flag bits alone. Returns 1 when it wraps. */
static int rtc_tick(uint8_t *r, uint8_t mask, unsigned limit) {
    unsigned v = (*r & mask) + 1u;
    int wrap = v >= limit;
    *r = (uint8_t)((*r & ~mask) | (wrap ? 0 : v));
    return wrap;
}

static void rtc_second(gp160 *m) {
    uint8_t *e = m->ext;
    if (rtc_tick(&e[EXT_SEC], RTC_MS_MASK, 60) && rtc_tick(&e[EXT_MIN], RTC_MS_MASK, 60) &&
        rtc_tick(&e[EXT_HOUR], RTC_HOUR_MASK, 24))
        e[EXT_DAY]++; /* the firmware clears this when it moves its date on at midnight */
}

/*
 * This firmware keeps the date in RAM: $0482 the year minus 1881 (up to 2031), $0483 the month
 * (0-11), $0484 the day of the month (0-30) and $0485 the day of the week (0 = Sunday). It moves
 * the date on itself when its midnight alarm goes off.
 */
static void write_date(gp160 *m, const struct tm *t) {
    int year = t->tm_year + 1900;
    if (year < 1881 || year > 2031) return;
    m->ram[0x482] = (uint8_t)(year - 1881);
    m->ram[0x483] = (uint8_t)t->tm_mon;
    m->ram[0x484] = (uint8_t)(t->tm_mday - 1);
    m->ram[0x485] = (uint8_t)t->tm_wday;
}

/* The time of day the clock shows, in seconds since midnight. */
static unsigned clock_seconds(const gp160 *m) {
    const uint8_t *e = m->ext;
    return (e[EXT_SEC] & RTC_MS_MASK) + 60u * (e[EXT_MIN] & RTC_MS_MASK) + 3600u * (e[EXT_HOUR] & RTC_HOUR_MASK);
}

/* Whether the alarm compares true at a time of day (seconds since midnight). Bit 7 of each alarm
   register makes that field take part. */
static int alarm_matches_at(const gp160 *m, unsigned t) {
    const uint8_t *e = m->ext;
    int any = 0;
    if (e[EXT_ALARM_HOUR] & 0x80) { any = 1; if ((e[EXT_ALARM_HOUR] & 0x1F) != t / 3600) return 0; }
    if (e[EXT_ALARM_MIN] & 0x80)  { any = 1; if ((e[EXT_ALARM_MIN] & 0x3F) != t / 60 % 60) return 0; }
    if (e[EXT_ALARM_SEC] & 0x80)  { any = 1; if ((e[EXT_ALARM_SEC] & 0x3F) != t % 60) return 0; }
    return any;
}

static int alarm_matches(const gp160 *m) { return alarm_matches_at(m, clock_seconds(m)); }

/* The firmware keeps the alarm on its next event, the 闹钟 time or midnight (when it moves the date
   on and sets the alarm up again), and counts on seeing every match. A jump that passes the alarm's
   time would leave it waiting for a time already gone, and the date would stop at the next
   midnight: point it at midnight instead. A 闹钟 inside the jump doesn't ring. Nor does the 闹钟
   on the day a jump runs into, as the firmware sets that up at midnight; from the next day on it
   rings again. */
static void jump_alarm(gp160 *m, unsigned now, uint64_t secs) {
    uint64_t span = secs < 86400 ? secs : 86400;
    for (uint64_t d = 1; d <= span; d++) {
        if (alarm_matches_at(m, (unsigned)((now + d) % 86400))) {
            m->ext[EXT_ALARM_HOUR] = m->ext[EXT_ALARM_MIN] = m->ext[EXT_ALARM_SEC] = 0x80;
            return;
        }
    }
}

/* Move the clock and the date on by the given number of seconds. */
static void clock_advance(gp160 *m, uint64_t secs) {
    uint8_t *e = m->ext;
    jump_alarm(m, clock_seconds(m), secs);
    uint64_t t = clock_seconds(m) + secs;
    e[EXT_SEC] = (uint8_t)((e[EXT_SEC] & ~RTC_MS_MASK) | t % 60);
    e[EXT_MIN] = (uint8_t)((e[EXT_MIN] & ~RTC_MS_MASK) | t / 60 % 60);
    e[EXT_HOUR] = (uint8_t)((e[EXT_HOUR] & ~RTC_HOUR_MASK) | t / 3600 % 24);
    if (t < 86400) return;
    struct tm d = {0};
    d.tm_year = 1881 + m->ram[0x482] - 1900;
    d.tm_mon = m->ram[0x483];
    d.tm_mday = m->ram[0x484] + 1 + (int)(t / 86400);
    d.tm_hour = 12; /* keeps daylight-saving changes from moving the date */
    d.tm_isdst = -1;
    if (mktime(&d) != (time_t)-1) write_date(m, &d);
}

/* After a cold start the firmware sets the clock to noon on 1 January 2003. We use the host's local time instead. */
static void set_clock_to_host(gp160 *m) {
    time_t now = time(NULL);
    struct tm *t = localtime(&now);
    if (!t) return;
    uint8_t *e = m->ext;
    e[EXT_SEC] = (uint8_t)((e[EXT_SEC] & ~RTC_MS_MASK) | (t->tm_sec > 59 ? 59 : t->tm_sec));
    e[EXT_MIN] = (uint8_t)((e[EXT_MIN] & ~RTC_MS_MASK) | t->tm_min);
    e[EXT_HOUR] = (uint8_t)((e[EXT_HOUR] & ~RTC_HOUR_MASK) | t->tm_hour);
    write_date(m, t);
    m->clock_lag = CLOCK_IN_STEP;
}

/* A second of emulated time has passed. Count it, unless the clock follows the host's time and is
   ahead of it (as after fast-forward); first jump ahead if it has fallen behind (as after a
   pause). Returns 1 if the clock moved on. */
static int clock_second(gp160 *m) {
    if (!m->clock_synced) {
        rtc_second(m);
        return 1;
    }
    if (m->clock_lag >= CLOCK_IN_STEP + CLOCK_CATCH_UP) {
        uint64_t behind = (uint64_t)(m->clock_lag - CLOCK_IN_STEP);
        clock_advance(m, behind);
        m->clock_lag -= (double)behind;
    }
    if (m->clock_lag < CLOCK_IN_STEP) return 0;
    m->clock_lag -= 1;
    rtc_second(m);
    return 1;
}

static uint32_t sample_period(const gp160 *m) {
    unsigned n = m->ext[EXT_RCR0] >> 4;
    if (n == 0 || n == 0x0F) return 0;
    return GP160_CPU_HZ / (1u << (n - 1));
}

static void wake(gp160 *m) {
    /* Leaving clock-off restarts the CPU at the reset vector, with CKS cleared. */
    m->halted = 0;
    m->io[0x05] &= 0x1F;
    m->clock_div = clock_divider[0];
    /* The wake-up code runs the alarm handler itself, so the interrupt that woke the CPU must not
       stay pending: at the firmware's midnight alarm the date would advance twice. */
    m->iv_pending = 0;
    m->int_status = 0;
    update_irq(m);
    /* The firmware goes to sleep with one key line selected, but right after waking it checks
       port $0B for the button that woke it before selecting any line. So we assume waking
       deselects the key lines, which selects all of them. */
    m->io[0x08] &= (uint8_t)~KEY_LINES;
    cpu6502_reset(&m->cpu);
}

/* GGV's firmware build reads the pen from zero page: $EA state (1 = down), $EB y, $EC x. Its
   pen handler sets bit 2 of $0990 when it first sees the pen down. */
#define PEN_STATE 0xEA
#define PEN_FLAGS 0x0990
#define PEN_FLAG_SEEN 0x04

static void write_pen(gp160 *m) {
    m->ram[PEN_STATE] = m->touch_down ? 1 : 0;
    m->ram[0xEB] = (uint8_t)m->touch_y;
    m->ram[0xEC] = (uint8_t)m->touch_x;
}

/* The pen handler runs from the timebase interrupt and zeroes $EA whenever it reads "up". A press
   that arrives between that read and that write is wiped out, and about one tap in 50 was lost
   that way. So until the handler has seen the press, put it back before each run. */
static void keep_pen_down(gp160 *m) {
    if (!m->pen_unseen) return;
    if (!m->touch_down || (m->ram[PEN_FLAGS] & PEN_FLAG_SEEN)) m->pen_unseen = 0;
    else if (m->ram[PEN_STATE] != 1) write_pen(m);
}

static void run_timers(gp160 *m) {
    if (m->pen_release_pending && m->cycles - m->pen_down_since >= MIN_PEN_CYCLES) {
        m->pen_release_pending = 0;
        m->touch_down = 0;
        write_pen(m);
    }
    for (int k = 0; k < KEY_COUNT; k++) {
        if (m->key_release_pending[k] && m->cycles - m->key_down_since[k] >= MIN_KEY_CYCLES) {
            m->key_release_pending[k] = 0;
            m->key_down[k] = 0;
        }
    }
    while (m->cycles >= m->next_rtc_tick) {
        m->next_rtc_tick += RTC_TICK_CYCLES;
        uint8_t tick = ++m->ext[EXT_TICK];
        int counted = tick == 0 && clock_second(m); /* a held second must not ring its alarm again */
        if ((tick & 0x7F) == 0) {
            if (counted && (m->ext[EXT_RCR0] & RCR0_ALARM) && alarm_matches(m)) raise_iv(m, IV_ALARM);
            if (m->ext[EXT_RCR0] & RCR0_2HZ) raise_iv(m, IV_2HZ);
        }
        if ((tick & 0x7F) == 0x40 && !(m->int_enable & 0x10)) m->cpu.nmi = 1;
    }
    while (m->cycles >= m->next_timebase) {
        m->next_timebase += TIMEBASE_CYCLES;
        keep_pen_down(m);
        if (m->io[0x04] & 0x0F) { m->int_status |= INT_TIMEBASE; update_irq(m); }
    }
    m->next_event = m->next_rtc_tick < m->next_timebase ? m->next_rtc_tick : m->next_timebase;
    uint32_t sp = sample_period(m);
    if (sp) {
        if (m->next_sample + sp < m->cycles) m->next_sample = m->cycles + sp; /* just enabled */
        while (m->cycles >= m->next_sample) { m->next_sample += sp; raise_iv(m, IV_SAMPLE); }
        if (m->next_sample < m->next_event) m->next_event = m->next_sample;
    }
    if (m->cycles >= link_due(m->link)) link_run(m->link, m->cycles);
    link_schedule(m);
    if (m->halted && (m->cpu.irq || m->cpu.nmi)) wake(m);
}

/* ------------------------------------------------------------------------ */
/* Public API                                                               */

gp160 *gp160_create(void) {
    gp160 *m = calloc(1, sizeof *m);
    if (!m) return NULL;
    memset(m->blank, 0xFF, sizeof m->blank);
    memset(m->nor, 0xFF, sizeof m->nor);
    cpu6502_init(&m->cpu, m, bus_read, bus_write);
    m->link = link_create((link_host){m, ir_send, ir_byte_cycles});
    if (!m->link) { free(m); return NULL; }
    m->clock_div = clock_divider[0];
    m->clock_lag = CLOCK_IN_STEP;
    m->audio_rate = 44100;
    remap(m);
    return m;
}

void gp160_destroy(gp160 *m) {
    if (!m) return;
    link_destroy(m->link);
    free(m->image);
    free(m);
}

int gp160_load_ggv_image(gp160 *m, const uint8_t *data, size_t size) {
    if (size != GP160_GGV_IMAGE_SIZE) return -1;
    uint8_t *copy = malloc(size);
    if (!copy) return -1;
    memcpy(copy, data, size);
    free(m->image);
    m->image = copy;
    m->image_sum = 2166136261u; /* FNV-1a */
    for (size_t i = 0; i < size; i++) m->image_sum = (m->image_sum ^ copy[i]) * 16777619u;
    /* The image holds the NOR contents in banks $00-$1F. */
    memcpy(m->nor, copy, NOR_SIZE);
    /* Info block: maker and model identification read back with flash command $78. */
    memset(m->flash_info, 0xFF, sizeof m->flash_info);
    remap(m);
    return 0;
}

void gp160_reset(gp160 *m) {
    memset(m->io, 0, sizeof m->io);
    memset(m->ext + 8, 0, sizeof m->ext - 8); /* keep the clock */
    m->int_enable = m->int_status = 0;
    memset(m->timer, 0, sizeof m->timer);
    m->iv_pending = 0;
    m->uart_bank = 0;
    memset(m->uart_regs, 0, sizeof m->uart_regs);
    ir_clear(m);
    link_reset(m->link);
    m->dsp_sleep = 0; m->dsp_echo = 0; m->dsp_reply = -1; m->dsp_low = 0;
    m->flash_state = FLASH_IDLE;
    m->halted = 0;
    m->clock_div = clock_divider[0];
    audio_advance(m);
    m->speaker = 0;
    m->clock_unset = 1;
    m->clock_lag = CLOCK_IN_STEP;

    m->next_rtc_tick = m->cycles + RTC_TICK_CYCLES;
    m->next_timebase = m->cycles + TIMEBASE_CYCLES;
    m->next_sample = m->cycles;
    m->next_event = m->cycles;
    remap(m);
    update_irq(m);
    cpu6502_reset(&m->cpu);
}

void gp160_run_cycles(gp160 *m, uint32_t cycles) {
    /* The last instruction usually runs past the target; count that against this call so time doesn't drift. */
    m->run_until += cycles;
    uint64_t end = m->run_until;
    while (m->cycles < end) {
        if (m->halted)
            m->cycles = m->next_event < end ? m->next_event : end; /* skip to the next timer event */
        else {
            unsigned c = (unsigned)cpu6502_step(&m->cpu);
            m->cycles += (uint64_t)c * m->clock_div;
            if (m->timer[0].run | m->timer[1].run) step_timers(m, c);
        }
        if (m->cycles >= m->next_event) run_timers(m);
    }
    audio_advance(m);
}

void gp160_sync_clock(gp160 *m, double now) {
    /* The host's clock going back (set by hand) moves nothing. */
    if (m->clock_synced && now > m->clock_host) m->clock_lag += now - m->clock_host;
    m->clock_synced = 1;
    m->clock_host = now;
}

void gp160_set_audio_rate(gp160 *m, unsigned hz) {
    if (hz < 8000) hz = 8000;
    if (hz > 192000) hz = 192000;
    audio_advance(m);
    m->audio_rate = hz;
    m->audio_fill = m->audio_high = 0;
    m->audio_head = m->audio_count = 0;
}

size_t gp160_read_audio(gp160 *m, int16_t *out, size_t max) {
    size_t n = m->audio_count < max ? m->audio_count : max;
    for (size_t i = 0; i < n; i++) out[i] = m->audio[(m->audio_head + i) % AUDIO_BUFFER];
    m->audio_head = (m->audio_head + n) % AUDIO_BUFFER;
    m->audio_count -= n;
    return n;
}

void gp160_touch(gp160 *m, int down, int x, int y) {
    if (x < 0) x = 0;
    if (x >= GP160_LCD_WIDTH) x = GP160_LCD_WIDTH - 1;
    if (y < 0) y = 0;
    if (y >= GP160_TOUCH_HEIGHT) y = GP160_TOUCH_HEIGHT - 1;
    m->touch_x = x;
    m->touch_y = y;
    if (down) {
        if (!m->touch_down) { m->pen_down_since = m->cycles; m->pen_unseen = 1; }
        m->touch_down = 1;
        m->pen_release_pending = 0;
    } else if (m->touch_down && m->cycles - m->pen_down_since < MIN_PEN_CYCLES) {
        m->pen_release_pending = 1; /* keep it down until the firmware has seen it */
        return;
    } else {
        m->touch_down = 0;
    }
    write_pen(m);
}

static void set_key(gp160 *m, int key, int down) {
    if (down) {
        if (!m->key_down[key]) m->key_down_since[key] = m->cycles;
        m->key_down[key] = 1;
        m->key_release_pending[key] = 0;
    } else if (m->key_down[key] && m->cycles - m->key_down_since[key] < MIN_KEY_CYCLES) {
        m->key_release_pending[key] = 1; /* keep it down until the firmware has scanned it */
    } else {
        m->key_down[key] = 0;
    }
}

void gp160_power_key(gp160 *m, int down) {
    set_key(m, KEY_POWER, down);
    if (down && m->halted) wake(m);
}

void gp160_key(gp160 *m, int key, int down) {
    if (key >= 0 && key < KEY_POWER) set_key(m, key, down);
}

int gp160_get_lcd(const gp160 *m, uint8_t *pixels) {
    const uint8_t *fb = m->ram + 0x1060;
    for (int i = 0; i < LCD_BYTES; i++)
        for (int b = 0; b < 8; b++)
            pixels[i * 8 + b] = (fb[i] >> (7 - b)) & 1;
    return !m->halted;
}

uint8_t *gp160_nor(gp160 *m, size_t *size) {
    if (size) *size = sizeof m->nor;
    return m->nor;
}

uint8_t *gp160_ram(gp160 *m, size_t *size) {
    if (size) *size = sizeof m->ram;
    return m->ram;
}

const uint8_t *gp160_rom_bank(gp160 *m, unsigned bank) {
    return bank < 0x100 ? rom_page(m, 0, bank) : NULL;
}

/* ------------------------------------------------------------------------ */
/* File transfer                                                            */

/*
 * The PC link software copied files into the device's storage and back out. We do it the way
 * GGV's simulator did, through the firmware's own file functions. Once the firmware sits waiting
 * for a key (or is off, or turning off), the clock stops, the functions run one at a time, and
 * then the CPU and the memory we borrowed are put back, so the firmware carries on as if nothing
 * happened.
 */
#define FS_GROUP 0x98 /* system call group of the file functions (mask ROM bank $98) */
enum {
    FS_CREATE = 0x01, FS_OPEN = 0x02, FS_READ = 0x04, FS_WRITE = 0x05, FS_CLOSE = 0x07,
    FS_ENTER = 0x08, FS_ENTRY = 0x09, FS_DELETE = 0x0B, FS_TOP = 0x1C,
};
/* Their parameter block. */
#define FS_DATA 0x1D0D   /* buffer address, 2 bytes */
#define FS_LENGTH 0x1D0F /* 2 bytes */
#define FS_MODE 0x1D14   /* how FS_OPEN opens a file: 0 = to read, 2 = to read and write */
#define FS_ERROR 0x1D15  /* error code after a failed call */
#define FS_INDEX 0x1D18  /* which entry of the current folder FS_ENTRY reads */
#define FS_FLAGS 0x1D19
#define FS_TYPE 0x1D1A   /* 2 bytes */
#define FS_NAME 0x1D1C   /* 16 bytes, padded with spaces */
#define FS_HANDLE 0x1D96 /* the open file the read and write functions work on */
#define FS_SIZE 0x1DA3   /* + handle, 3 bytes: the open file's size, which reads are held to */
#define FS_NOT_FOUND 3
#define FS_FULL 9  /* FS_CREATE's error when there is no room */
#define FS_KEPT 12 /* FS_DELETE's error for a file the system keeps, such as 设定信息 */
#define FS_NEW_FLAGS 0x61   /* what GGV's simulator passes when creating folders and files */
#define FS_FOLDER_FLAGS 0x02 /* what the built-in programs pass for their folders (记事) */
#define FOLDER_TYPE 0xFFF0
/* A folder entry as FS_ENTRY copies it out: the 2-byte type (the low byte has bits 4-5 cleared
   once the entry is in use; folders have a low nibble of 0), the name, and the size at byte 24. */
#define ENTRY_BYTES 32
#define ENTRY_NAME 2
#define ENTRY_SIZE 24
#define ENTRY_NUMBER 27 /* the file's number, 2 bytes */
#define ENTRY_IN_USE 0x30
/* The flash's table of its 4 KiB blocks, in one of them: "WQXFlashSX", then from byte 16 four
   bytes a block: the file's number, the block's state, which piece of the file it is, and its
   kind, which is twice the code the file was made with (FS_FLAGS). The table's own block is
   tagged FF 5F FF 03. */
#define BLOCK_BYTES 0x1000
#define BLOCK_TAGS 16
#define BLOCK_IN_USE 0x5E
/* What the file functions were working on for the firmware: the parameter block, the open file's
   directory entry, which open file is current, and the current folder. These are put back
   afterwards; their allocation tables are not, as a new file now lives in them. */
static const struct { uint16_t start, end; } fs_view[] = {
    {0x1D00, 0x1D2C}, {FS_HANDLE, FS_HANDLE + 1}, {0x1DD6, 0x1DF8}, {0x1ED8, 0x1EE0},
};
#define FS_VIEW_BYTES ((0x1D2C - 0x1D00) + 1 + (0x1DF8 - 0x1DD6) + (0x1EE0 - 0x1ED8))
/* Memory borrowed while the transfer runs (slot 1 RAM, as GGV's simulator used it). */
#define XFER_BUFFER 0x2000
#define XFER_CHUNK 0x1000
#define XFER_CALL (XFER_BUFFER + XFER_CHUNK) /* BRK fn group, then a jump to itself */
#define XFER_BORROWED (XFER_CHUNK + 6)
/* The BIOS waits for keys in a loop it copies to RAM. */
#define KEY_WAIT_LOOP 0x04C8
static const uint8_t key_wait_code[] = {0xA5, 0xC7, 0x30, 0x12}; /* LDA $C7 / BMI */
/* When turning itself off, the BIOS resets the stack and then spends about 14 seconds in a delay
   loop before it sleeps. No program is running then, so that is as good a moment as being off. */
#define POWER_OFF_DELAY 0xE1C8
#define POWER_OFF_DELAY_END 0xE218
static const uint8_t power_off_delay_code[] = {0xAE, 0x00, 0x30}; /* LDX $3000 */
#define XFER_WAIT_CYCLES GP160_CPU_HZ /* how long to run on for that: 1 second */
#define XFER_CALL_STEPS 20000000L     /* a file function that runs longer has hung */

/* Whether the firmware is somewhere it can be paused for a transfer. */
static int can_transfer(const gp160 *m) {
    uint16_t pc = m->cpu.pc;
    if (m->halted) return 1;
    if (pc == KEY_WAIT_LOOP) return !memcmp(&m->ram[KEY_WAIT_LOOP], key_wait_code, sizeof key_wait_code);
    return pc >= POWER_OFF_DELAY && pc < POWER_OFF_DELAY_END &&
           !memcmp(&m->map[7][POWER_OFF_DELAY & 0x1FFF], power_off_delay_code, sizeof power_off_delay_code);
}

/* Run on, as gp160_run_cycles does, until the firmware can be paused. */
static int run_to_pause(gp160 *m, uint64_t limit) {
    uint64_t end = m->cycles + limit;
    while (!can_transfer(m)) {
        if (m->cycles >= end) return 0;
        unsigned c = (unsigned)cpu6502_step(&m->cpu);
        m->cycles += (uint64_t)c * m->clock_div;
        if (m->timer[0].run | m->timer[1].run) step_timers(m, c);
        if (m->cycles >= m->next_event) run_timers(m);
    }
    if (m->run_until < m->cycles) m->run_until = m->cycles;
    return 1;
}

static uint8_t *xfer_mem(gp160 *m, uint16_t addr) { return &m->map[addr >> 13][addr & 0x1FFF]; }

static void fs_set_word(gp160 *m, uint16_t addr, unsigned v) {
    m->ram[addr] = (uint8_t)v;
    m->ram[addr + 1] = (uint8_t)(v >> 8);
}

static void fs_set_name(gp160 *m, const char *name) {
    size_t n = strlen(name);
    memset(&m->ram[FS_NAME], ' ', 16);
    memcpy(&m->ram[FS_NAME], name, n);
}

/* Run one file function to completion with the clock stopped and interrupts held off.
   Returns 0 if it succeeded. */
static int fs_call(gp160 *m, uint8_t fn) {
    uint8_t *call = xfer_mem(m, XFER_CALL);
    const uint16_t back = XFER_CALL + 3;
    call[0] = 0x00; call[1] = fn; call[2] = FS_GROUP;
    call[3] = 0x4C; call[4] = (uint8_t)back; call[5] = (uint8_t)(back >> 8);
    m->cpu.pc = XFER_CALL;
    for (long n = 0; n < XFER_CALL_STEPS; n++) {
        if (m->cpu.pc == back) return (m->cpu.p & CPU_FLAG_C) ? -1 : 0;
        m->cpu.irq = m->cpu.nmi = 0;
        cpu6502_step(&m->cpu);
    }
    return -1;
}

/* Write the whole of f over the open file, from its start, and close it. */
static int write_file(gp160 *m, const gp160_file *f) {
    for (size_t pos = 0; pos < f->size; pos += XFER_CHUNK) {
        size_t n = f->size - pos < XFER_CHUNK ? f->size - pos : XFER_CHUNK;
        memcpy(xfer_mem(m, XFER_BUFFER), f->data + pos, n);
        fs_set_word(m, FS_DATA, XFER_BUFFER);
        fs_set_word(m, FS_LENGTH, (unsigned)n);
        if (fs_call(m, FS_WRITE)) {
            fs_call(m, FS_CLOSE);
            return GP160_XFER_FULL;
        }
    }
    return fs_call(m, FS_CLOSE) ? GP160_XFER_FAILED : GP160_XFER_OK;
}

/* Make file f in its folder (made too if there is none) and write it. With replace, a file of the
   same name goes first: the firmware replaces an app, but won't make some other kinds of file over
   one of the same name. A file the system won't let go (设定信息) is written over in place instead,
   as the system itself changes it. */
static int put_file(gp160 *m, const gp160_file *f, int replace) {
    if (fs_call(m, FS_TOP)) return GP160_XFER_FAILED;
    if (f->folder[0]) {
        fs_set_name(m, f->folder);
        if (fs_call(m, FS_ENTER)) {
            if (m->ram[FS_ERROR] != FS_NOT_FOUND) return GP160_XFER_FAILED;
            fs_set_word(m, FS_TYPE, f->folder_type ? f->folder_type : FOLDER_TYPE);
            m->ram[FS_FLAGS] = (uint8_t)(f->folder_flags ? f->folder_flags : FS_NEW_FLAGS);
            if (fs_call(m, FS_CREATE) || fs_call(m, FS_ENTER)) return GP160_XFER_FAILED;
        }
    }
    fs_set_name(m, f->name);
    if (replace) {
        m->ram[FS_MODE] = 0;
        if (fs_call(m, FS_OPEN) == 0) {
            if (fs_call(m, FS_CLOSE)) return GP160_XFER_FAILED;
            if (fs_call(m, FS_DELETE)) {
                if (m->ram[FS_ERROR] != FS_KEPT) return GP160_XFER_FAILED;
                m->ram[FS_MODE] = 2;
                return fs_call(m, FS_OPEN) ? GP160_XFER_FAILED : write_file(m, f);
            }
        } else if (m->ram[FS_ERROR] != FS_NOT_FOUND) {
            return GP160_XFER_IN_USE; /* a program on the device has it open */
        }
    }
    fs_set_word(m, FS_TYPE, f->type);
    m->ram[FS_FLAGS] = (uint8_t)(f->flags ? f->flags : FS_NEW_FLAGS);
    if (fs_call(m, FS_CREATE)) return m->ram[FS_ERROR] == FS_FULL ? GP160_XFER_FULL : GP160_XFER_FAILED;
    int r = write_file(m, f);
    if (r == GP160_XFER_FULL) fs_call(m, FS_DELETE); /* don't leave half a file behind */
    return r;
}

/* Pause the firmware, run op, then put the CPU and the memory it used back. */
static int paused(gp160 *m, int (*op)(gp160 *m, void *arg), void *arg) {
    if (!run_to_pause(m, XFER_WAIT_CYCLES)) return GP160_XFER_BUSY;

    cpu6502 cpu = m->cpu;
    int halted = m->halted;
    uint8_t borrowed[XFER_BORROWED], view[FS_VIEW_BYTES], *v = view;
    memcpy(borrowed, xfer_mem(m, XFER_BUFFER), sizeof borrowed);
    for (size_t i = 0; i < sizeof fs_view / sizeof fs_view[0]; i++) {
        memcpy(v, &m->ram[fs_view[i].start], fs_view[i].end - fs_view[i].start);
        v += fs_view[i].end - fs_view[i].start;
    }

    int result = op(m, arg);

    v = view;
    for (size_t i = 0; i < sizeof fs_view / sizeof fs_view[0]; i++) {
        memcpy(&m->ram[fs_view[i].start], v, fs_view[i].end - fs_view[i].start);
        v += fs_view[i].end - fs_view[i].start;
    }
    memcpy(xfer_mem(m, XFER_BUFFER), borrowed, sizeof borrowed);
    m->cpu = cpu;
    m->halted = halted;
    remap(m);
    update_irq(m);
    return result;
}

struct put_args { const gp160_file *file; int replace; };

static int put_op(gp160 *m, void *arg) {
    const struct put_args *a = arg;
    return put_file(m, a->file, a->replace);
}

int gp160_put_file(gp160 *m, const char *folder, const char *name, unsigned type, const uint8_t *data, size_t size) {
    if (!m->image || !*folder || !*name || strlen(folder) > 16 || strlen(name) > 16 || !size || size > 0xFFFFFF)
        return GP160_XFER_FAILED;
    gp160_file f = {.type = type, .data = (uint8_t *)data, .size = size};
    strcpy(f.folder, folder);
    strcpy(f.name, name);
    struct put_args a = {&f, 0};
    return paused(m, put_op, &a);
}

/* Whether name ends in .raw, as the built-in programs' record files do. */
static int raw_name(const char *name) {
    size_t n = strlen(name);
    return n > 4 && !strcmp(name + n - 4, ".raw");
}

int gp160_restore_file(gp160 *m, const gp160_file *file) {
    if (!m->image || !file->name[0] || strlen(file->folder) > 16 || strlen(file->name) > 16 || file->size > 0xFFFFFF ||
        (file->size && !file->data))
        return GP160_XFER_FAILED;
    /* Only the codes the firmware itself uses are made again: a program that left the code out
       made files and folders of kinds the next cold start drops (LAVA's interpreter once did). */
    gp160_file f = *file;
    if (!raw_name(f.name)) f.flags = FS_NEW_FLAGS;
    if (f.folder_flags != FS_FOLDER_FLAGS) f.folder_flags = FS_NEW_FLAGS;
    struct put_args a = {&f, 1};
    return paused(m, put_op, &a);
}

/* Read entry index of the current folder. Returns 0 if there is one. */
static int read_entry(gp160 *m, unsigned index, uint8_t entry[ENTRY_BYTES]) {
    fs_set_word(m, FS_DATA, XFER_BUFFER);
    fs_set_word(m, FS_LENGTH, ENTRY_BYTES);
    m->ram[FS_INDEX] = (uint8_t)index;
    if (fs_call(m, FS_ENTRY)) return -1;
    memcpy(entry, xfer_mem(m, XFER_BUFFER), ENTRY_BYTES);
    return 0;
}

static void entry_name(char out[17], const uint8_t *entry) {
    int n = 16;
    while (n > 0 && (entry[ENTRY_NAME + n - 1] == ' ' || entry[ENTRY_NAME + n - 1] == 0)) n--;
    memcpy(out, entry + ENTRY_NAME, (size_t)n);
    out[n] = 0;
}

/* The names, types, sizes and numbers of what the current folder holds. Returns how many. */
struct listing { char name[17]; unsigned type, number; size_t size; int folder; };

static int list_folder(gp160 *m, struct listing *out, int max) {
    uint8_t e[ENTRY_BYTES];
    int n = 0;
    for (unsigned i = 0; n < max && read_entry(m, i, e) == 0; i++, n++) {
        entry_name(out[n].name, e);
        out[n].type = (unsigned)((e[0] | ENTRY_IN_USE) | e[1] << 8);
        out[n].size = e[ENTRY_SIZE] | e[ENTRY_SIZE + 1] << 8 | (size_t)e[ENTRY_SIZE + 2] << 16;
        out[n].number = (unsigned)(e[ENTRY_NUMBER] | e[ENTRY_NUMBER + 1] << 8);
        out[n].folder = (e[0] & 0x0F) == 0;
    }
    return n;
}

/* The built-in programs keep their data, such as 记事's notes in 速记.raw, in .raw files holding a
   list of records: a marker byte (FC), a 2-byte length, the data and the length again, followed by
   erased flash. Their size field isn't a byte count, so they are read up to the end of the space
   they have, and kept up to the last record. Returns how many bytes of buf are records. */
static int is_record_file(const char *name) {
    size_t n = strlen(name);
    return n > 4 && !memcmp(name + n - 4, ".raw", 4);
}

static size_t records_length(const uint8_t *buf, size_t len) {
    size_t pos = 0;
    while (pos + 5 <= len && buf[pos] != 0xFF) {
        size_t n = buf[pos + 1] | buf[pos + 2] << 8;
        if (pos + 5 + n > len || buf[pos + 3 + n] != buf[pos + 1] || buf[pos + 4 + n] != buf[pos + 2]) break;
        pos += 5 + n;
    }
    return pos;
}

#define RECORD_CHUNK 0x200 /* small enough to end exactly where a record file's space does */

/* Read a file of the current folder: an ordinary file up to its size, asking for exactly what is
   left (asking for more fails), or a record file as above. Returns 0 on success. */
static int read_file(gp160 *m, const struct listing *f, uint8_t **data, size_t *size) {
    int records = is_record_file(f->name);
    size_t cap = records ? XFER_CHUNK : (f->size ? f->size : 1), len = 0;
    uint8_t *out = malloc(cap);
    if (!out) return -1;
    fs_set_name(m, f->name);
    m->ram[FS_MODE] = 0;
    if (fs_call(m, FS_OPEN)) { free(out); return -1; } /* a program on the device may have it open */
    if (records) memset(&m->ram[FS_SIZE + m->ram[FS_HANDLE]], 0xFF, 3);
    int ok = 1;
    while (records ? len < NOR_SIZE : len < f->size) {
        size_t n = records ? RECORD_CHUNK : (f->size - len < XFER_CHUNK ? f->size - len : XFER_CHUNK);
        if (len + n > cap) {
            uint8_t *grown = realloc(out, cap *= 2);
            if (!grown) { ok = 0; break; }
            out = grown;
        }
        fs_set_word(m, FS_DATA, XFER_BUFFER);
        fs_set_word(m, FS_LENGTH, (unsigned)n);
        if (fs_call(m, FS_READ)) { ok = records; break; } /* a record file ends where its space does */
        memcpy(out + len, xfer_mem(m, XFER_BUFFER), n);
        len += n;
    }
    if (fs_call(m, FS_CLOSE)) ok = 0;
    if (!ok) { free(out); return -1; }
    if (records) {
        size_t used = records_length(out, len);
        len = used || !len || out[0] == 0xFF ? used : (f->size < len ? f->size : len); /* not records after all */
    }
    *data = out;
    *size = len;
    return 0;
}

/* Block n of the flash (in the CPU's view, which swaps the halves of each 32 KiB). */
static const uint8_t *flash_block(const gp160 *m, unsigned n) {
    return &m->nor[(n >> 3) * 0x8000 + ((n & 7) ^ 4) * BLOCK_BYTES];
}

/* The code file number was made with, from the kind of its first block; 0 if it isn't found. */
static unsigned file_flags(const gp160 *m, unsigned number) {
    for (unsigned t = 0; t < NOR_SIZE / BLOCK_BYTES; t++) {
        const uint8_t *table = flash_block(m, t);
        if (memcmp(table, "WQXFlashSX", 10) || memcmp(table + BLOCK_TAGS + 4 * t, "\xFF\x5F\xFF\x03", 4))
            continue; /* not the table, or an old copy of it */
        for (unsigned n = 0; n < NOR_SIZE / BLOCK_BYTES; n++) {
            const uint8_t *tag = table + BLOCK_TAGS + 4 * n;
            if (tag[0] == (number & 0xFF) && tag[1] == BLOCK_IN_USE && tag[2] == 0) return tag[3] >> 1;
        }
    }
    return 0;
}

/* Read one file of the current folder and hand it over, with no data if it can't be read (a
   program on the device may have it open). */
static void get_file(gp160 *m, const struct listing *folder, const struct listing *f, gp160_file_fn fn, void *user) {
    uint8_t *data = NULL;
    size_t size = 0;
    int ok = read_file(m, f, &data, &size) == 0;
    gp160_file file = {.type = f->type, .data = ok ? data : NULL, .size = ok ? size : 0, .flags = file_flags(m, f->number)};
    if (folder) {
        strcpy(file.folder, folder->name);
        file.folder_type = folder->type;
        file.folder_flags = file_flags(m, folder->number);
    }
    strcpy(file.name, f->name);
    fn(user, &file);
    free(data);
}

struct get_args { gp160_file_fn fn; void *user; };

#define MAX_ENTRIES 256 /* FS_INDEX is one byte */

static int get_all(gp160 *m, const struct get_args *a, struct listing *top, struct listing *inside) {
    if (fs_call(m, FS_TOP)) return GP160_XFER_FAILED;
    int ntop = list_folder(m, top, MAX_ENTRIES);
    for (int i = 0; i < ntop; i++)
        if (!top[i].folder) get_file(m, NULL, &top[i], a->fn, a->user);
    for (int i = 0; i < ntop; i++) {
        if (!top[i].folder) continue;
        if (fs_call(m, FS_TOP)) return GP160_XFER_FAILED;
        fs_set_name(m, top[i].name);
        if (fs_call(m, FS_ENTER)) return GP160_XFER_FAILED;
        int n = list_folder(m, inside, MAX_ENTRIES);
        for (int k = 0; k < n; k++) /* the firmware keeps one level of folders */
            if (!inside[k].folder) get_file(m, &top[i], &inside[k], a->fn, a->user);
    }
    return GP160_XFER_OK;
}

static int get_op(gp160 *m, void *arg) {
    struct listing *top = malloc(2 * MAX_ENTRIES * sizeof *top);
    if (!top) return GP160_XFER_FAILED;
    int result = get_all(m, arg, top, top + MAX_ENTRIES);
    free(top);
    return result;
}

int gp160_get_files(gp160 *m, gp160_file_fn fn, void *user) {
    if (!m->image) return GP160_XFER_FAILED;
    struct get_args a = {fn, user};
    return paused(m, get_op, &a);
}

/* ------------------------------------------------------------------------ */
/* Save states                                                              */

/*
 * A save state holds what the machine needs to carry on where it left off: CPU, memory, flash,
 * IO, timers and clock. It doesn't hold the firmware image, only a checksum of it. Inputs come
 * back released and the sound starts afresh. Every value is stored little-endian, and one field
 * list (state_fields) drives both saving and loading.
 */
#define STATE_MAGIC "GP160ST"
#define STATE_VERSION 1

typedef struct {
    uint8_t *out;      /* where to save, or NULL to measure */
    const uint8_t *in; /* where to load from */
    size_t n;
} state_io;

static void st_bytes(state_io *s, void *v, size_t len) {
    if (s->in) memcpy(v, s->in + s->n, len);
    else if (s->out) memcpy(s->out + s->n, v, len);
    s->n += len;
}

static void st_u64(state_io *s, uint64_t *v) {
    uint8_t b[8];
    for (int i = 0; i < 8; i++) b[i] = (uint8_t)(*v >> (8 * i));
    st_bytes(s, b, sizeof b);
    if (s->in) {
        *v = 0;
        for (int i = 0; i < 8; i++) *v |= (uint64_t)b[i] << (8 * i);
    }
}

static void st_u8(state_io *s, uint8_t *v) { st_bytes(s, v, 1); }
static void st_u16(state_io *s, uint16_t *v) { uint64_t t = *v; st_u64(s, &t); *v = (uint16_t)t; }
static void st_u32(state_io *s, uint32_t *v) { uint64_t t = *v; st_u64(s, &t); *v = (uint32_t)t; }
static void st_uint(state_io *s, unsigned *v) { uint64_t t = *v; st_u64(s, &t); *v = (unsigned)t; }
static void st_int(state_io *s, int *v) { uint64_t t = (uint64_t)(int64_t)*v; st_u64(s, &t); *v = (int)(int64_t)t; }

static void state_fields(gp160 *m, state_io *s) {
    cpu6502 *c = &m->cpu;
    st_u16(s, &c->pc); st_u8(s, &c->a); st_u8(s, &c->x); st_u8(s, &c->y); st_u8(s, &c->s); st_u8(s, &c->p);
    st_u8(s, &c->irq); st_u8(s, &c->nmi);
    st_u64(s, &m->cycles); st_u64(s, &m->run_until); st_u8(s, &m->clock_div); st_int(s, &m->halted);
    st_bytes(s, m->nor, sizeof m->nor);
    st_bytes(s, m->ram, sizeof m->ram);
    st_bytes(s, m->ramb, sizeof m->ramb);
    st_bytes(s, m->io, sizeof m->io);
    st_u8(s, &m->int_enable); st_u8(s, &m->int_status);
    for (int i = 0; i < 2; i++) {
        struct timer *t = &m->timer[i];
        st_int(s, &t->run); st_u8(s, &t->reload); st_uint(s, &t->start); st_uint(s, &t->since);
        st_int(s, &t->answered); st_u32(s, &t->ticks);
    }
    st_bytes(s, m->ext, sizeof m->ext);
    st_u8(s, &m->iv_pending); st_u8(s, &m->uart_bank); st_bytes(s, m->uart_regs, sizeof m->uart_regs);
    st_u8(s, &m->dsp_sleep); st_u8(s, &m->dsp_echo); st_int(s, &m->dsp_reply); st_u8(s, &m->dsp_low);
    st_u8(s, &m->flash_state); st_u8(s, &m->flash_cmd); st_bytes(s, m->flash_info, sizeof m->flash_info);
    st_u64(s, &m->next_rtc_tick); st_u64(s, &m->next_timebase); st_u64(s, &m->next_sample); st_u64(s, &m->next_event);
}

/* Header: magic, version, firmware checksum, and the host time the clock had reached: the time it
   was saved at, unless the clock was off real time then. */
static void state_header(state_io *s, char magic[8], uint64_t *version, uint64_t *sum, uint64_t *clock_at) {
    st_bytes(s, magic, 8); st_u64(s, version); st_u64(s, sum); st_u64(s, clock_at);
}

size_t gp160_state_size(const gp160 *m) {
    state_io s = {NULL, NULL, 0};
    char magic[8] = STATE_MAGIC;
    uint64_t version = 0, sum = 0, clock_at = 0;
    state_header(&s, magic, &version, &sum, &clock_at);
    state_fields((gp160 *)m, &s); /* measuring only reads */
    return s.n;
}

int gp160_save_state(const gp160 *m, uint8_t *buf, size_t size) {
    if (!m->image || size < gp160_state_size(m)) return -1;
    state_io s = {buf, NULL, 0};
    char magic[8] = STATE_MAGIC;
    /* Seconds the clock is behind real time (negative: ahead, as after fast-forward). */
    double behind = m->clock_lag - CLOCK_IN_STEP;
    int64_t whole = (int64_t)(behind < 0 ? behind - 0.5 : behind + 0.5);
    uint64_t version = STATE_VERSION, sum = m->image_sum, clock_at = (uint64_t)((int64_t)time(NULL) - whole);
    state_header(&s, magic, &version, &sum, &clock_at);
    state_fields((gp160 *)m, &s); /* saving only reads */
    return 0;
}

int gp160_load_state(gp160 *m, const uint8_t *buf, size_t size) {
    if (!m->image || size != gp160_state_size(m)) return -1;
    state_io s = {NULL, buf, 0};
    char magic[8];
    uint64_t version, sum, clock_at;
    state_header(&s, magic, &version, &sum, &clock_at);
    if (memcmp(magic, STATE_MAGIC, sizeof magic) || version != STATE_VERSION || sum != m->image_sum) return -1;
    state_fields(m, &s);
    remap(m);
    m->clock_unset = 0;

    /* Nothing is pressed now. */
    m->touch_down = m->pen_release_pending = m->pen_unseen = 0;
    m->touch_x = m->ram[0xEC];
    m->touch_y = m->ram[0xEB];
    write_pen(m);
    memset(m->key_down, 0, sizeof m->key_down);
    memset(m->key_release_pending, 0, sizeof m->key_release_pending);

    m->audio_time = m->cycles;
    m->audio_fill = m->audio_high = 0;
    m->audio_head = m->audio_count = 0;
    m->dc_in = m->dc_out = 0;
    m->speaker = (m->io[0x07] & 0x80) && (m->io[0x18] & 0x80);

    /* A link session doesn't survive: the device gives up on it, as when the far end goes away. */
    ir_clear(m);
    link_reset(m->link);

    /* The real device's clock keeps running while it is put away. One that was ahead of real time
       holds back until real time catches up, if the frontend reports the host's time. */
    uint64_t now = (uint64_t)time(NULL);
    m->clock_lag = CLOCK_IN_STEP;
    if (now > clock_at) clock_advance(m, now - clock_at);
    else if (clock_at - now <= CLOCK_MAX_WAIT) m->clock_lag -= (double)(clock_at - now);
    update_irq(m);
    return 0;
}

void gp160_get_cpu_state(const gp160 *m, gp160_cpu_state *out) {
    out->pc = m->cpu.pc; out->a = m->cpu.a; out->x = m->cpu.x; out->y = m->cpu.y;
    out->s = m->cpu.s; out->p = m->cpu.p; out->cycles = m->cycles; out->halted = m->halted;
}

uint8_t gp160_peek(const gp160 *m, uint16_t addr) {
    if (addr < 0x40) return m->io[addr];
    if (addr < 0x80) return m->zp40[addr - 0x40];
    return m->map[addr >> 13][addr & 0x1FFF];
}

void gp160_get_stats(const gp160 *m, gp160_stats *out) { *out = m->stats; }

uint8_t gp160_io(const gp160 *m, uint8_t port) { return m->io[port & 0x3F]; }

void gp160_set_flash_hook(gp160 *m, gp160_flash_hook hook, void *user) {
    m->flash_hook = hook;
    m->flash_hook_user = user;
}

void gp160_get_link_status(const gp160 *m, gp160_link_status *out) { link_status(m->link, m->cycles, out); }

int gp160_link_send(gp160 *m, const gp160_file *file) {
    int r = link_send(m->link, file);
    link_schedule(m);
    return r;
}

void gp160_link_cancel(gp160 *m) { link_cancel(m->link); }
void gp160_set_link_receiver(gp160 *m, gp160_file_fn fn, void *user) { link_set_receiver(m->link, fn, user); }
void gp160_set_link_log(gp160 *m, gp160_link_log_fn fn, void *user) { link_set_log(m->link, fn, user); }

void gp160_set_io_hook(gp160 *m, gp160_io_hook hook, void *user) {
    m->io_hook = hook;
    m->io_hook_user = user;
}
