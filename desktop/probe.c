/*
 * Scripted runner for finding out what the firmware or a game does: it reads commands, one a line,
 * and can stop anywhere to look. Made for tracing, so the core is built into this file and the
 * commands see its insides.
 *
 *   build/gp160-probe IMAGE < commands
 *
 *   run SECS             run for that much emulated time
 *   stall SECS           advance hardware clocks with CPU registers held (preemption test)
 *   battery LEVEL        the batteries at that comparator level (11 fresh; lower is weaker)
 *   profile start BANK   count cycles by instruction address (the flash window's while BANK is
 *                        in, the BIOS window's while its RAM is; the rest apart)
 *   profile stop FILE    stop, and write "prog|sys ADDR CYCLES COUNT" lines
 *   clock [H M S]        set the clock chip's time of day (to make an alarm go off); without
 *                        a time, show its registers: second, minute, hour, day, tick, alarm
 *   flash FILE           load a flash image (.nor) and start cold
 *   load FILE            resume from a save state
 *   save FILE            write a save state, to come back to with load
 *   tap X Y [SECS]       pen down at (X, Y), up after SECS (0.12), then 0.4 s more
 *   pen DOWN X Y         set pen position and contact (0 or 1), without advancing time
 *   key NAME [SECS]      press confirm, cancel, up or down, and let go after SECS (0.15)
 *   power                press the power key
 *   png FILE             screenshot
 *   snap                 remember the screen; sheet FILE writes the remembered ones side by side
 *   install FILE         direct install of a .bin package or plain file
 *   put FOLDER NAME TYPE FILE  put a plain file in a folder (made if need be) with the type (hex)
 *   export DIR           copy every file out of the GP160
 *   restore DIR          put back the files export saved in DIR
 *   peek ADDR N          show N bytes of memory as the CPU sees it (numbers in hex but N)
 *   poke ADDR VALUE      write a byte
 *   dump FILE            write the CPU's 64 KiB view of memory
 *   dumpramb FILE        write the separate 8 KiB RAM bank, without changing the mapping
 *   dumpflash FILE       write the flash
 *   cpu                  show the registers, the bank and the time
 *   watch r|w LO HI      log reads or writes of LO-HI with the instruction's address (watch off)
 *   calls 0|1            log system calls (BRK function group) with A, X and Y
 *   files 0|1            log file function calls (group $98) with their parameter block
 *   pcrange LO HI        log only what instructions in LO-HI do
 *   maxlog N             stop logging after N lines (4000), counting from now
 *   timestamps 0|1       append full-speed cycle count and CPU divider to bus watches
 *   trace [N]            show the last N instructions run (64), with the bank, up to 65536
 *   tracestop ADDR       stop remembering instructions once one at ADDR runs (to see what led there)
 *
 * Lines starting with # are skipped. A state saved here loads in the frontends, and theirs here.
 */
#include "gp160.c"
#include "png.h"
#include "export.h"

#include <stdio.h>

static gp160 *M;
static uint8_t image[GP160_GGV_IMAGE_SIZE];

static int read_lo = -1, read_hi = -1, write_lo = -1, write_hi = -1, pc_lo = 0, pc_hi = 0xFFFF;
static int log_calls, log_files, log_timestamps;
static unsigned long logged, max_log = 4000;
static uint16_t pc; /* of the instruction running */

#define TRACE 65536
static uint16_t trace_pc[TRACE];
static uint8_t trace_bank[TRACE];
static unsigned trace_at;
static int trace_stop = -1, trace_frozen;

#define MAX_SNAPS 24
#define CELL (GP160_LCD_WIDTH + 4)
static uint8_t snaps[MAX_SNAPS][GP160_LCD_WIDTH * GP160_LCD_HEIGHT];
static int nsnaps;

static uint8_t *read_file_bytes(const char *path, size_t *size) {
    FILE *f = fopen(path, "rb");
    if (!f) { perror(path); return NULL; }
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint8_t *buf = malloc((size_t)n + 1);
    if (buf && fread(buf, 1, (size_t)n, f) != (size_t)n) { free(buf); buf = NULL; }
    fclose(f);
    *size = (size_t)n;
    return buf;
}

static void write_file_bytes(const char *path, const uint8_t *data, size_t size) {
    FILE *f = fopen(path, "wb");
    if (!f) { perror(path); return; }
    fwrite(data, 1, size, f);
    fclose(f);
}

static int logging(void) {
    if (pc < pc_lo || pc > pc_hi || logged >= max_log) return 0;
    logged++;
    return 1;
}

static int battery = -1; /* the battery's comparator level, -1 for fresh batteries (BATTERY_LEVEL) */

static uint8_t watched_read(void *ctx, uint16_t addr) {
    uint8_t v = bus_read(ctx, addr);
    if (addr == 0x1C && battery >= 0)
        v = (uint8_t)(((M->io[0x1C] & 0x1F) >= battery) ? (M->io[0x1C] | 0x20) : (M->io[0x1C] & ~0x20));
    if (addr >= read_lo && addr <= read_hi && logging()) {
        printf("R %04X=%02X pc=%04X bank=%02X", addr, v, pc, M->io[0]);
        if (log_timestamps) printf(" cycles=%llu div=%u", (unsigned long long)M->cycles, M->clock_div);
        putchar('\n');
    }
    return v;
}

static void watched_write(void *ctx, uint16_t addr, uint8_t v) {
    if (addr >= write_lo && addr <= write_hi && logging()) {
        printf("W %04X=%02X pc=%04X bank=%02X", addr, v, pc, M->io[0]);
        if (log_timestamps) printf(" cycles=%llu div=%u", (unsigned long long)M->cycles, M->clock_div);
        putchar('\n');
    }
    bus_write(ctx, addr, v);
}

static unsigned word(uint16_t addr) { return M->ram[addr] | M->ram[addr + 1] << 8; }

/* A BRK about to run, unless an interrupt will be taken first. */
static void log_call(void) {
    if (bus_read(M, pc) != 0x00 || (M->cpu.irq && !(M->cpu.p & CPU_FLAG_I))) return;
    uint8_t fn = bus_read(M, pc + 1), group = bus_read(M, pc + 2);
    if (log_calls && logging())
        printf("BRK %02X %02X pc=%04X bank=%02X A=%02X X=%02X Y=%02X\n", fn, group, pc, M->io[0], M->cpu.a, M->cpu.x, M->cpu.y);
    if (log_files && group == FS_GROUP) {
        printf("FILE %02X buf=%04X len=%04X mode=%02X err=%02X idx=%02X flags=%02X type=%04X name=", fn, word(FS_DATA),
               word(FS_LENGTH), M->ram[FS_MODE], M->ram[FS_ERROR], M->ram[FS_INDEX], M->ram[FS_FLAGS], word(FS_TYPE));
        for (int i = 0; i < 16; i++) printf("%02X", M->ram[FS_NAME + i]);
        printf(" pc=%04X bank=%02X", pc, M->io[0]);
        if (log_timestamps) printf(" cycles=%llu", (unsigned long long)M->cycles);
        putchar('\n');
    }
}

/* Cycle profile: for each instruction address, the cycles spent and instructions run there.
   Addresses in the flash window count as the program's only while its bank (prof_bank) is in,
   the BIOS window only while its RAM is (the low bits of port 0A 1), so the system's code at the
   same addresses goes to the other table. */
static int prof_on, prof_bank;
static uint64_t prof_cycles[2][65536], prof_count[2][65536];

static void profile(unsigned at, unsigned bank, unsigned bios, unsigned c) {
    int other = (at >= 0x4000 && at < 0xC000 && bank != (unsigned)prof_bank) ||
                (at >= 0xC000 && at < 0xE000 && (bios & 0x0F) != 1);
    prof_cycles[other][at] += c;
    prof_count[other][at]++;
}

static void profile_write(const char *path) {
    FILE *f = fopen(path, "w");
    if (!f) { perror(path); return; }
    for (int t = 0; t < 2; t++)
        for (int i = 0; i < 65536; i++)
            if (prof_count[t][i]) fprintf(f, "%s %04X %llu %llu\n", t ? "sys" : "prog", i,
                                          (unsigned long long)prof_cycles[t][i], (unsigned long long)prof_count[t][i]);
    fclose(f);
}

/* gp160_run_cycles, with the instruction's address kept for the logs. */
static void run(double seconds) {
    uint64_t end = M->cycles + (uint64_t)(seconds * GP160_CPU_HZ);
    M->run_until = end;
    while (M->cycles < end) {
        if (M->halted)
            M->cycles = M->next_event < end ? M->next_event : end;
        else {
            pc = M->cpu.pc;
            if (pc == trace_stop) trace_frozen = 1;
            if (!trace_frozen) {
                trace_pc[trace_at % TRACE] = pc;
                trace_bank[trace_at++ % TRACE] = M->io[0];
            }
            if (log_calls || log_files) log_call();
            unsigned bank = M->io[0], bios = M->io[0x0A];
            unsigned c = (unsigned)cpu6502_step(&M->cpu);
            M->cycles += (uint64_t)c * M->clock_div;
            if (prof_on) profile(pc, bank, bios, c * M->clock_div);
            if (M->timer[0].run | M->timer[1].run) step_timers(M, c);
        }
        if (M->cycles >= M->next_event) run_timers(M);
    }
}

/* Model time spent in a handler that restores the program's registers. Keep the RTC and
   pending interrupts running, without executing the suspended program. */
static void stall(double seconds) {
    uint64_t end = M->cycles + (uint64_t)(seconds * GP160_CPU_HZ);
    M->run_until = end;
    while (M->cycles < end) {
        M->cycles = M->next_event < end ? M->next_event : end;
        if (M->cycles >= M->next_event) run_timers(M);
    }
    if (log_timestamps) printf("STALL cycles=%llu\n", (unsigned long long)M->cycles);
}

static void watch_bus(void) {
    M->cpu.read = watched_read;
    M->cpu.write = watched_write;
}

static void sheet(const char *path) {
    if (!nsnaps) return;
    int cols = nsnaps < 4 ? nsnaps : 4, rows = (nsnaps + cols - 1) / cols;
    int w = cols * CELL, h = rows * CELL;
    uint8_t *px = malloc((size_t)w * h);
    if (!px) return;
    for (int i = 0; i < w * h; i++) px[i] = (i % w) % CELL >= GP160_LCD_WIDTH || (i / w) % CELL >= GP160_LCD_HEIGHT;
    for (int s = 0; s < nsnaps; s++)
        for (int y = 0; y < GP160_LCD_HEIGHT; y++)
            memcpy(px + ((s / cols) * CELL + y) * w + (s % cols) * CELL, snaps[s] + y * GP160_LCD_WIDTH, GP160_LCD_WIDTH);
    write_lcd_png(path, px, w, h, 2);
    free(px);
    nsnaps = 0;
}

static int key_named(const char *name) {
    static const char *const names[] = {"confirm", "cancel", "up", "down"};
    static const int keys[] = {GP160_KEY_CONFIRM, GP160_KEY_CANCEL, GP160_KEY_UP, GP160_KEY_DOWN};
    for (int i = 0; i < 4; i++)
        if (!strcmp(name, names[i])) return keys[i];
    return -1;
}

static void command(const char *cmd, const char *args) {
    char a[512] = "";
    unsigned u1 = 0, u2 = 0;
    int i1 = 0, i2 = 0, i3 = 0;
    double d = 0;
    size_t n;
    uint8_t *b;
    sscanf(args, "%511s", a);

    if (!strcmp(cmd, "run") && sscanf(args, "%lf", &d) == 1) run(d);
    else if (!strcmp(cmd, "stall") && sscanf(args, "%lf", &d) == 1 && d >= 0) stall(d);
    else if (!strcmp(cmd, "battery") && sscanf(args, "%d", &i1) == 1) battery = i1;
    else if (!strcmp(cmd, "profile") && sscanf(args, " start %x", &u1) == 1) {
        memset(prof_cycles, 0, sizeof prof_cycles);
        memset(prof_count, 0, sizeof prof_count);
        prof_bank = (int)u1;
        prof_on = 1;
    } else if (!strcmp(cmd, "profile") && sscanf(args, " stop %511s", a) == 1) {
        prof_on = 0;
        profile_write(a);
    }
    else if (!strcmp(cmd, "clock") && sscanf(args, "%d %d %d", &i1, &i2, &i3) != 3) {
        printf("clock");
        for (int i = 0; i <= EXT_ALARM_HOUR; i++) printf(" %02X", M->ext[i]);
        printf("\n");
    } else if (!strcmp(cmd, "clock")) {
        M->ext[EXT_HOUR] = (uint8_t)((M->ext[EXT_HOUR] & ~RTC_HOUR_MASK) | (i1 & RTC_HOUR_MASK));
        M->ext[EXT_MIN] = (uint8_t)((M->ext[EXT_MIN] & ~RTC_MS_MASK) | (i2 & RTC_MS_MASK));
        M->ext[EXT_SEC] = (uint8_t)((M->ext[EXT_SEC] & ~RTC_MS_MASK) | (i3 & RTC_MS_MASK));
    }
    else if (!strcmp(cmd, "flash")) {
        if ((b = read_file_bytes(a, &n)) && n == NOR_SIZE) { memcpy(M->nor, b, n); gp160_reset(M); }
        else printf("flash: not a flash image\n");
        free(b);
    } else if (!strcmp(cmd, "load")) {
        if (!(b = read_file_bytes(a, &n)) || gp160_load_state(M, b, n)) printf("load: failed\n");
        free(b);
        watch_bus();
    } else if (!strcmp(cmd, "save")) {
        n = gp160_state_size(M);
        if ((b = malloc(n)) && !gp160_save_state(M, b, n)) write_file_bytes(a, b, n);
        free(b);
    } else if (!strcmp(cmd, "pen") && sscanf(args, "%d %d %d", &i1, &i2, &i3) == 3) {
        gp160_touch(M, i1 != 0, i2, i3);
    } else if (!strcmp(cmd, "tap") && sscanf(args, "%d %d %lf", &i1, &i2, &d) >= 2) {
        gp160_touch(M, 1, i1, i2);
        run(d > 0 ? d : 0.12);
        gp160_touch(M, 0, i1, i2);
        run(0.4);
    } else if (!strcmp(cmd, "key") && key_named(a) >= 0) {
        sscanf(args, "%*s %lf", &d);
        gp160_key(M, key_named(a), 1);
        run(d > 0 ? d : 0.15);
        gp160_key(M, key_named(a), 0);
        run(0.35);
    } else if (!strcmp(cmd, "power")) {
        gp160_power_key(M, 1);
        run(0.2);
        gp160_power_key(M, 0);
        run(0.5);
    } else if (!strcmp(cmd, "png")) {
        uint8_t px[GP160_LCD_WIDTH * GP160_LCD_HEIGHT];
        if (!gp160_get_lcd(M, px)) printf("png: the LCD is off\n");
        write_lcd_png(a, px, GP160_LCD_WIDTH, GP160_LCD_HEIGHT, 3);
    } else if (!strcmp(cmd, "snap")) {
        if (nsnaps < MAX_SNAPS) gp160_get_lcd(M, snaps[nsnaps++]);
    } else if (!strcmp(cmd, "sheet")) sheet(a);
    else if (!strcmp(cmd, "install")) {
        gp160_file f;
        int r = export_file_to_install(a, &f);
        if (r != GP160_FILE_PACKAGE && r != GP160_FILE_PLAIN) printf("install: can't unpack\n");
        else {
            printf("install: %d\n", gp160_put_file(M, f.folder, f.name, f.type, f.data, f.size));
            free(f.data);
        }
    } else if (!strcmp(cmd, "put")) {
        char folder[64], name[64], path[512];
        b = NULL;
        if (sscanf(args, "%63s %63s %x %511s", folder, name, &u1, path) == 4 && (b = read_file_bytes(path, &n)))
            printf("put: %d\n", gp160_put_file(M, folder, name, u1, b, n));
        else printf("put: can't read it\n");
        free(b);
    } else if (!strcmp(cmd, "trace")) {
        if (sscanf(args, "%d", &i1) != 1 || i1 <= 0) i1 = 64;
        if (i1 > TRACE) i1 = TRACE;
        if ((unsigned)i1 > trace_at) i1 = (int)trace_at;
        for (unsigned i = trace_at - (unsigned)i1; i != trace_at; i++)
            printf("T %04X bank=%02X\n", trace_pc[i % TRACE], trace_bank[i % TRACE]);
    } else if (!strcmp(cmd, "tracestop") && sscanf(args, "%x", &u1) == 1) {
        trace_stop = (int)u1;
        trace_frozen = 0;
    } else if (!strcmp(cmd, "export")) {
        int count = 0, in_use = 0;
        int result = export_files(M, a, &count, &in_use);
        printf("export: %d, %d files, %d in use\n", result, count, in_use);
    } else if (!strcmp(cmd, "restore")) {
        int count = 0, in_use = 0;
        int result = export_restore(M, a, &count, &in_use);
        printf("restore: %d, %d files, %d in use\n", result, count, in_use);
    } else if (!strcmp(cmd, "peek") && sscanf(args, "%x %d", &u1, &i2) == 2) {
        for (int i = 0; i < i2; i++) {
            if (i % 16 == 0) printf("%s%04X:", i ? "\n" : "", (u1 + i) & 0xFFFF);
            printf(" %02X", gp160_peek(M, (uint16_t)(u1 + i)));
        }
        printf("\n");
    } else if (!strcmp(cmd, "poke") && sscanf(args, "%x %x", &u1, &u2) == 2) bus_write(M, (uint16_t)u1, (uint8_t)u2);
    else if (!strcmp(cmd, "dump")) {
        uint8_t *mem = malloc(0x10000);
        if (!mem) return;
        for (int i = 0; i < 0x10000; i++) mem[i] = gp160_peek(M, (uint16_t)i);
        write_file_bytes(a, mem, 0x10000);
        free(mem);
    } else if (!strcmp(cmd, "dumpramb")) write_file_bytes(a, M->ramb, sizeof M->ramb);
    else if (!strcmp(cmd, "dumpflash")) write_file_bytes(a, M->nor, NOR_SIZE);
    else if (!strcmp(cmd, "cpu"))
        printf("pc=%04X a=%02X x=%02X y=%02X s=%02X p=%02X halted=%d bank=%02X bbs=%02X t=%.2f\n", M->cpu.pc, M->cpu.a,
               M->cpu.x, M->cpu.y, M->cpu.s, M->cpu.p, M->halted, M->io[0], M->io[0x0A], (double)M->cycles / GP160_CPU_HZ);
    else if (!strcmp(cmd, "watch") && !strcmp(a, "off")) read_lo = read_hi = write_lo = write_hi = -1;
    else if (!strcmp(cmd, "watch") && sscanf(args, " r %x %x", &u1, &u2) == 2) { read_lo = (int)u1; read_hi = (int)u2; }
    else if (!strcmp(cmd, "watch") && sscanf(args, " w %x %x", &u1, &u2) == 2) { write_lo = (int)u1; write_hi = (int)u2; }
    else if (!strcmp(cmd, "pcrange") && sscanf(args, "%x %x", &u1, &u2) == 2) { pc_lo = (int)u1; pc_hi = (int)u2; }
    else if (!strcmp(cmd, "calls") && sscanf(args, "%d", &i1) == 1) log_calls = i1;
    else if (!strcmp(cmd, "files") && sscanf(args, "%d", &i1) == 1) log_files = i1;
    else if (!strcmp(cmd, "maxlog") && sscanf(args, "%d", &i1) == 1) { max_log = (unsigned long)i1; logged = 0; }
    else if (!strcmp(cmd, "timestamps") && sscanf(args, "%d", &i1) == 1) log_timestamps = i1;
    else printf("? %s%s", cmd, args);
}

int main(int argc, char **argv) {
    if (argc < 2) {
        fprintf(stderr, "usage: %s IMAGE < commands   (the commands are listed in desktop/probe.c)\n", argv[0]);
        return 2;
    }
    size_t n;
    uint8_t *b = read_file_bytes(argv[1], &n);
    if (!b || n != sizeof image) { fprintf(stderr, "%s: not a GP160 firmware image\n", argv[1]); return 1; }
    memcpy(image, b, n);
    free(b);
    M = gp160_create();
    if (!M || gp160_load_ggv_image(M, image, sizeof image)) return 1;
    watch_bus();
    gp160_reset(M);

    char line[1024], cmd[32];
    int used;
    while (fgets(line, sizeof line, stdin)) {
        if (line[0] == '#' || sscanf(line, "%31s%n", cmd, &used) != 1) continue;
        command(cmd, line + used);
    }
    gp160_destroy(M);
    return 0;
}
