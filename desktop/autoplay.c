/*
 * GMUD playing itself on the desktop (core/gmud_auto.h), for trying out the player: it plays from
 * a save state with GMUD running, prints what happens, and can record the screen as a GIF.
 * Run without arguments for options.
 */
#include "gp160.h"
#include "gmud_auto.h"
#include "export.h"
#include "gif.h"
#include "png.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define FRAME (GP160_CPU_HZ / 20u) /* the screen is looked at 20 times a second */

static double clock_now; /* seconds played */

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

static void on_log(void *user, const char *line) {
    (void)user;
    char text[400];
    export_utf8(line, text, sizeof text);
    printf("%3d:%02d  %s\n", (int)clock_now / 60, (int)clock_now % 60, text);
}

static const char *const doing_text[] = {
    "-", "taking a task from", "visiting", "reporting to", "claiming from", "stuck going to", "handing in",
    "buying", "selling", "trading for", "on a chore for", "eating", "drinking", "putting on", "fishing for",
};

static void usage(void) {
    fprintf(stderr,
            "usage: gmud-auto FIRMWARE STATE MINUTES [options]\n"
            "  Plays the GMUD running in STATE (a save state of FIRMWARE) for MINUTES of game time.\n"
            "  --gif OUT.gif      record the screen as an animated GIF\n"
            "  --speed N          and play the GIF back N times as fast (default 1)\n"
            "  --scale N          GIF pixels per LCD pixel (default 2)\n"
            "  --png-every S DIR  save the screen every S seconds into DIR as NNNN.png\n"
            "  --save OUT.state   save the machine at the end\n"
            "  --seed N           the player's own choices (default 1)\n");
    exit(2);
}

int main(int argc, char **argv) {
    if (argc < 4) usage();
    const char *gif_path = NULL, *save_path = NULL, *png_dir = NULL;
    double speed = 1, png_every = 0;
    int scale = 2;
    uint32_t seed = 1;
    for (int i = 4; i < argc; i++) {
        if (!strcmp(argv[i], "--gif") && i + 1 < argc) gif_path = argv[++i];
        else if (!strcmp(argv[i], "--speed") && i + 1 < argc) speed = atof(argv[++i]);
        else if (!strcmp(argv[i], "--scale") && i + 1 < argc) scale = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--png-every") && i + 2 < argc) { png_every = atof(argv[++i]); png_dir = argv[++i]; }
        else if (!strcmp(argv[i], "--save") && i + 1 < argc) save_path = argv[++i];
        else if (!strcmp(argv[i], "--seed") && i + 1 < argc) seed = (uint32_t)strtoul(argv[++i], NULL, 0);
        else usage();
    }
    if (speed <= 0 || scale < 1) usage();
    size_t image_size, state_size;
    uint8_t *image = read_file(argv[1], &image_size), *state = read_file(argv[2], &state_size);
    if (!image) { fprintf(stderr, "can't read %s\n", argv[1]); return 1; }
    if (!state) { fprintf(stderr, "can't read %s\n", argv[2]); return 1; }
    gp160 *m = gp160_create();
    if (!m || gp160_load_ggv_image(m, image, image_size)) { fprintf(stderr, "%s is no firmware image\n", argv[1]); return 1; }
    if (gp160_load_state(m, state, state_size)) { fprintf(stderr, "%s is no save state of that firmware\n", argv[2]); return 1; }
    gmud_auto *a = gmud_auto_create(m, seed);
    if (!a) { fprintf(stderr, "GMUD isn't running in %s\n", argv[2]); return 1; }
    gmud_auto_set_log(a, on_log, NULL);

    gif_writer *gif = NULL;
    if (gif_path && !(gif = gif_open(gif_path, GP160_LCD_WIDTH, GP160_LCD_HEIGHT, scale))) {
        fprintf(stderr, "can't write %s\n", gif_path);
        return 1;
    }
    static uint8_t shown[GP160_LCD_WIDTH * GP160_LCD_HEIGHT], lcd[sizeof shown];
    double shown_since = 0, next_png = 0;
    int pngs = 0;
    long frames = (long)(atof(argv[3]) * 60 * 20);
    clock_t started = clock();
    gp160_get_lcd(m, shown);
    for (long f = 0; f < frames; f++) {
        gmud_auto_run(a, FRAME);
        clock_now = (f + 1) / 20.0;
        gp160_get_lcd(m, lcd);
        if (gif && memcmp(lcd, shown, sizeof lcd)) {
            gif_frame(gif, shown, (int)((clock_now - shown_since) * 100 / speed + 0.5));
            memcpy(shown, lcd, sizeof lcd);
            shown_since = clock_now;
        }
        if (png_dir && clock_now >= next_png) {
            char path[1024];
            snprintf(path, sizeof path, "%s/%04d.png", png_dir, pngs++);
            write_lcd_png(path, lcd, GP160_LCD_WIDTH, GP160_LCD_HEIGHT, 2);
            next_png += png_every;
        }
        if ((f + 1) % (20 * 60) == 0) {
            gmud_auto_status s;
            char who[64], item[64], where[64];
            gmud_auto_get_status(a, &s);
            export_utf8(s.who, who, sizeof who);
            export_utf8(s.item, item, sizeof item);
            export_utf8(s.where, where, sizeof where);
            printf("%3d:00  -- in %s, %s", (int)clock_now / 60, where, doing_text[s.doing]);
            if (*item) printf(" %s", item);
            if (*who) printf(*item ? " (%s)" : " %s", who);
            printf("; %u tasks paid so far\n", s.tasks);
        }
    }
    double took = (double)(clock() - started) / CLOCKS_PER_SEC;
    if (gif) {
        gif_frame(gif, shown, (int)((clock_now - shown_since) * 100 / speed + 0.5) + 100);
        if (gif_close(gif)) fprintf(stderr, "couldn't finish %s\n", gif_path);
    }
    gmud_auto_status s;
    gmud_auto_get_status(a, &s);
    printf("played %.0f s in %.1f s (%.0fx); %u tasks paid\n", clock_now, took, clock_now / took, s.tasks);
    if (save_path) {
        size_t n = gp160_state_size(m);
        uint8_t *buf = malloc(n);
        FILE *out = fopen(save_path, "wb");
        if (!buf || !out || gp160_save_state(m, buf, n) || fwrite(buf, 1, n, out) != n) fprintf(stderr, "can't save %s\n", save_path);
        if (out) fclose(out);
        free(buf);
    }
    gmud_auto_destroy(a);
    gp160_destroy(m);
    return 0;
}
