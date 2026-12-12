/*
 * Clock tests: the GP160's clock against made-up host times.
 *
 *   build/clock-test firmware/gp160.obj
 *
 * Needs the firmware image (not in the repository); without it the tests are skipped. The core is
 * built into this file so the tests can pretend the host clock reads any time and look at the
 * clock registers and the date the firmware keeps in RAM.
 */
#include <time.h>
static time_t fake_now; /* what the host's clock reads, as far as the core can tell */
static time_t fake_time(time_t *t) {
    if (t) *t = fake_now;
    return fake_now;
}
#define time fake_time
#include "gp160.c"
#undef time

#include <stdio.h>

static uint8_t image[GP160_GGV_IMAGE_SIZE];
static size_t image_size;
static double host; /* the made-up host time, in seconds */
static int failures, checks;

/* ------------------------------------------------------------------------ */
/* Reading the clock                                                        */

/* Days from 1 March of year 0 to a date (month 1-12), counting leap years the Gregorian way. */
static long day_number(long y, long mon, long d) {
    if (mon < 3) { y--; mon += 12; }
    return 365 * y + y / 4 - y / 100 + y / 400 + (153 * (mon - 3) + 2) / 5 + d;
}

/* The clock in seconds, from the date the firmware keeps in RAM and the clock registers. */
static long clock_now(const gp160 *m) {
    long day = day_number(1881 + m->ram[0x482], m->ram[0x483] + 1, m->ram[0x484] + 1);
    return day * 86400 + (long)clock_seconds(m);
}

static const char *clock_text(const gp160 *m) {
    static char buf[48];
    static const char *weekday[] = {"Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"};
    snprintf(buf, sizeof buf, "%04d-%02d-%02d %s %02u:%02u:%02u", 1881 + m->ram[0x482], m->ram[0x483] + 1,
             m->ram[0x484] + 1, m->ram[0x485] < 7 ? weekday[m->ram[0x485]] : "?",
             clock_seconds(m) / 3600, clock_seconds(m) / 60 % 60, clock_seconds(m) % 60);
    return buf;
}

static void check(const char *what, int ok, const char *detail) {
    checks++;
    if (!ok) failures++;
    printf("%s  %-62s %s\n", ok ? "ok  " : "FAIL", what, detail);
}

static void check_moved(const char *what, long moved, long want) {
    char detail[64];
    snprintf(detail, sizeof detail, "moved %ld s, expected %ld", moved, want);
    check(what, moved >= want - 1 && moved <= want + 1, detail);
}

/* ------------------------------------------------------------------------ */
/* Running                                                                  */

/* What happened during a run. */
struct seen {
    int halted, woke;       /* the GP160 turned itself off, then woke */
    long woke_at;           /* clock when it woke */
    int toggles;            /* speaker changes seen, sampled every 10 ms */
};

/* Run for host seconds at a speed (emulated seconds per host second), 10 ms at a time, reporting
   the host's time to the core when sync is set, as the apps do. */
static void run(gp160 *m, double secs, double speed, int sync, struct seen *s) {
    for (long f = 0; f < (long)(secs * 100 + 0.5); f++) {
        host += 0.01;
        if (sync) gp160_sync_clock(m, host);
        int halted = m->halted, speaker = m->speaker;
        gp160_run_cycles(m, (uint32_t)(GP160_CPU_HZ / 100 * speed));
        if (!s) continue;
        if (!halted && m->halted) s->halted = 1;
        if (halted && !m->halted && !s->woke) { s->woke = 1; s->woke_at = clock_now(m); }
        if (m->speaker != speaker) s->toggles++;
    }
}

static void tap(gp160 *m, int x, int y, double wait, int sync) {
    gp160_touch(m, 1, x, y);
    run(m, 0.2, 1, sync, NULL);
    gp160_touch(m, 0, x, y);
    run(m, wait, 1, sync, NULL);
}

/* Start afresh with the host's clock reading local time `when`, run until the firmware has set
   its clock from it, and tap the start-up animation away to reach the main menu. */
static gp160 *boot(const char *when, int sync) {
    struct tm t = {0};
    sscanf(when, "%d-%d-%d %d:%d:%d", &t.tm_year, &t.tm_mon, &t.tm_mday, &t.tm_hour, &t.tm_min, &t.tm_sec);
    t.tm_year -= 1900;
    t.tm_mon -= 1;
    t.tm_isdst = -1;
    fake_now = mktime(&t);
    host = (double)fake_now;
    gp160 *m = gp160_create();
    gp160_load_ggv_image(m, image, image_size);
    gp160_reset(m);
    run(m, 30, 1, sync, NULL);
    tap(m, 80, 80, 3, sync);
    if (m->ram[0x482] + 1881 != 1900 + t.tm_year) {
        printf("FAIL  the firmware did not set its clock from the host (%s)\n", clock_text(m));
        failures++;
    }
    return m;
}

/* Jump the clock ahead to a time of day, as the catch-up after a pause does. */
static void jump_to(gp160 *m, int hh, int mm, int ss) {
    long target = hh * 3600L + mm * 60L + ss, now = (long)clock_seconds(m);
    long d = target - now;
    if (d <= 0) d += 86400;
    clock_advance(m, (uint64_t)d);
}

/* ------------------------------------------------------------------------ */
/* Tests                                                                    */

/* The clock keeps real time whatever speed the emulator runs at, when the app reports the
   host's time (gp160_sync_clock). */
static void real_time(void) {
    printf("\nKeeping real time\n");
    gp160 *m = boot("2026-10-08 10:00:00", 1);
    long a = clock_now(m);
    run(m, 120, 1, 1, NULL);
    check_moved("normal speed for 2 minutes", clock_now(m) - a, 120);
    a = clock_now(m);
    run(m, 60, 8, 1, NULL);
    check_moved("fast-forward 8x for 1 minute", clock_now(m) - a, 60);
    a = clock_now(m);
    host += 3600;
    run(m, 2, 1, 1, NULL);
    check_moved("app away for an hour, then 2 s", clock_now(m) - a, 3602);
    a = clock_now(m);
    for (int i = 0; i < 30; i++) { /* stalls: a second passes, the emulator runs 0.1 s */
        host += 1.0;
        gp160_sync_clock(m, host);
        gp160_run_cycles(m, GP160_CPU_HZ / 10);
    }
    run(m, 3, 1, 1, NULL);
    check_moved("30 one-second stalls, then 3 s", clock_now(m) - a, 33);
    a = clock_now(m);
    host -= 600;
    run(m, 10, 1, 1, NULL);
    check_moved("host clock set back 10 minutes, then 10 s", clock_now(m) - a, 10);
    gp160_destroy(m);

    m = boot("2026-10-08 23:58:00", 1);
    a = clock_now(m);
    run(m, 180, 8, 1, NULL);
    check_moved("fast-forward across midnight for 3 minutes", clock_now(m) - a, 180);
    gp160_destroy(m);

    m = boot("2026-10-08 23:00:00", 1);
    a = clock_now(m);
    host += 2 * 3600 + 30;
    run(m, 5, 1, 1, NULL);
    check_moved("away 2 hours across midnight, then 5 s", clock_now(m) - a, 7235);
    a = clock_now(m);
    run(m, 120, 1, 1, NULL);
    check_moved("then 2 minutes more (the date moves on only once)", clock_now(m) - a, 120);

    /* Save, close for 10 minutes, reopen. */
    size_t size = gp160_state_size(m);
    uint8_t *state = malloc(size);
    fake_now = (time_t)host;
    gp160_save_state(m, state, size);
    a = clock_now(m);
    gp160 *again = gp160_create();
    gp160_load_ggv_image(again, image, image_size);
    fake_now += 600;
    host += 600;
    gp160_load_state(again, state, size);
    run(again, 5, 1, 1, NULL);
    check_moved("closed 10 minutes, reopened, 5 s", clock_now(again) - a, 605);
    gp160_destroy(again);

    /* A session saved while the clock ran 30 s ahead waits for real time when reopened. */
    m->clock_lag = CLOCK_IN_STEP - 30;
    fake_now = (time_t)host;
    gp160_save_state(m, state, size);
    a = clock_now(m);
    again = gp160_create();
    gp160_load_ggv_image(again, image, image_size);
    fake_now += 10;
    host += 10;
    gp160_load_state(again, state, size);
    run(again, 25, 1, 1, NULL);
    check_moved("saved 30 s ahead, reopened after 10 s, then 25 s", clock_now(again) - a, 5);
    gp160_destroy(again);
    free(state);
    gp160_destroy(m);

    /* Without the host's time (the headless runner) the clock counts emulated time. */
    m = boot("2026-10-08 10:00:00", 0);
    a = clock_now(m);
    run(m, 60, 8, 0, NULL);
    check_moved("no host time: 8x for 1 minute counts 8 minutes", clock_now(m) - a, 480);
    gp160_destroy(m);
}

/* The firmware moves the date on at midnight: month ends, leap years, the year's end and the
   end of its calendar (after 2031 it starts again at 1932). */
static void calendar(void) {
    static const struct { const char *day, *next; } cases[] = {
        {"2026-04-30", "2026-05-01 Fri"},
        {"2027-02-28", "2027-03-01 Mon"},
        {"2028-02-28", "2028-02-29 Tue"},
        {"2026-12-31", "2027-01-01 Fri"},
        {"2031-12-31", "1932-01-01 Fri"},
    };
    printf("\nCalendar\n");
    for (size_t i = 0; i < sizeof cases / sizeof cases[0]; i++) {
        char when[32], what[80];
        snprintf(when, sizeof when, "%s 23:59:00", cases[i].day);
        gp160 *m = boot(when, 0);
        run(m, 70, 1, 0, NULL); /* past midnight */
        const char *now = clock_text(m);
        snprintf(what, sizeof what, "midnight after %s", cases[i].day);
        check(what, !strncmp(now, cases[i].next, strlen(cases[i].next)), now);
        gp160_destroy(m);
    }
}

/* Set the 闹钟 to 09:05 AM on Thursdays and Fridays through its screen (时间 → 闹钟). */
static void set_alarm(gp160 *m) {
    tap(m, 77, 77, 3, 0);    /* 时间 */
    tap(m, 131, 45, 2, 0);   /* 闹钟 */
    tap(m, 23, 65, 1.5, 0);  /* hour 9 */
    tap(m, 36, 60, 1.5, 0);  /* AM */
    tap(m, 129, 43, 1.5, 0); /* minute 5 */
    tap(m, 110, 118, 1, 0);  /* 星期四 */
    tap(m, 6, 134, 1, 0);    /* 星期五 */
    tap(m, 133, 136, 2, 0);  /* 确定 */
}

static int alarm_points_at(const gp160 *m, int hh, int mm) {
    return m->ext[EXT_ALARM_HOUR] == (0x80 | hh) && m->ext[EXT_ALARM_MIN] == (0x80 | mm);
}

/* The clock's single alarm: the firmware points it at the 闹钟 or at midnight, and expects to see
   every match. When the clock jumps ahead (after a pause), it must not be left waiting for a time
   already gone. */
static void alarms(void) {
    char detail[96];
    printf("\nAlarms (2026-10-08 is a Thursday)\n");

    gp160 *m = boot("2026-10-08 09:00:00", 0);
    set_alarm(m);
    check("setting the 闹钟 points the clock's alarm at 09:05", alarm_points_at(m, 9, 5), clock_text(m));
    struct seen s = {0};
    run(m, 330, 1, 0, &s);
    snprintf(detail, sizeof detail, "off %d, woke %d at %02ld:%02ld:%02ld, %d speaker changes", s.halted, s.woke,
             s.woke_at % 86400 / 3600, s.woke_at % 3600 / 60, s.woke_at % 60, s.toggles);
    check("it turns itself off, wakes at 09:05:00 and rings", s.halted && s.woke && s.woke_at % 86400 == 9 * 3600 + 5 * 60 && s.toggles > 100, detail);
    check("then it points the alarm at midnight", alarm_points_at(m, 0, 0), clock_text(m));
    gp160_destroy(m);

    m = boot("2026-10-08 09:00:00", 0);
    set_alarm(m);
    jump_to(m, 9, 3, 0);
    memset(&s, 0, sizeof s);
    run(m, 150, 1, 0, &s);
    check("a jump that stops short of the alarm: it still rings", s.woke && s.woke_at % 86400 == 9 * 3600 + 5 * 60 && s.toggles > 100, clock_text(m));
    gp160_destroy(m);

    m = boot("2026-10-08 09:00:00", 0);
    set_alarm(m);
    jump_to(m, 10, 0, 0);
    check("a jump past the alarm points it at midnight", alarm_points_at(m, 0, 0), clock_text(m));
    jump_to(m, 23, 59, 0);
    run(m, 70, 1, 0, NULL);
    check("the date then still moves on at midnight", !strncmp(clock_text(m), "2026-10-09 Fri", 14), clock_text(m));
    check("and the firmware sets the alarm up again for Friday 09:05", alarm_points_at(m, 9, 5), clock_text(m));
    jump_to(m, 9, 4, 0);
    memset(&s, 0, sizeof s);
    run(m, 90, 1, 0, &s);
    check("which rings on Friday", s.woke && s.toggles > 100, clock_text(m));
    gp160_destroy(m);
}

int main(int argc, char **argv) {
    const char *path = argc > 1 ? argv[1] : "firmware/gp160.obj";
    FILE *f = fopen(path, "rb");
    if (!f) {
        printf("clock tests skipped: no firmware image at %s\n", path);
        return 0;
    }
    image_size = fread(image, 1, sizeof image, f);
    fclose(f);
    if (image_size != GP160_GGV_IMAGE_SIZE) {
        printf("%s is not a GP160 firmware image\n", path);
        return 1;
    }
    real_time();
    calendar();
    alarms();
    printf("\n%d of %d checks passed\n", checks - failures, checks);
    return failures != 0;
}
