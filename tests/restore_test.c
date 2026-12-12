/*
 * Tests of putting copied-out files back (gp160_restore_file), on a GP160 started afresh.
 *
 *   build/restore-test firmware/gp160.obj
 *
 * Needs the firmware image (not in the repository); without it the tests are skipped. The files
 * are made up here: a 绘图 record file as the built-in program keeps it, the system's settings,
 * and a LAVA file with the kind a program once gave by mistake.
 */
#include "gp160.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static uint8_t image[GP160_GGV_IMAGE_SIZE];
static int failures, checks;

static void check(const char *what, int ok) {
    checks++;
    if (!ok) failures++;
    printf("%s  %s\n", ok ? "ok  " : "FAIL", what);
}

static void run(gp160 *m, double secs) {
    for (long f = 0; f < (long)(secs * 100 + 0.5); f++) gp160_run_cycles(m, GP160_CPU_HZ / 100);
}

/* What gp160_get_files handed over, kept. */
#define MAX_FILES 32
static gp160_file got[MAX_FILES];
static int ngot;

static void keep(void *user, const gp160_file *file) {
    if (ngot == MAX_FILES || !file->data) return;
    got[ngot] = *file;
    got[ngot].data = malloc(file->size ? file->size : 1);
    memcpy(got[ngot].data, file->data, file->size);
    ngot++;
}

static void copy_out(gp160 *m) {
    for (int i = 0; i < ngot; i++) free(got[i].data);
    ngot = 0;
    gp160_get_files(m, keep, NULL);
}

static const gp160_file *found(const char *folder, const char *name) {
    for (int i = 0; i < ngot; i++)
        if (!strcmp(got[i].folder, folder) && !strcmp(got[i].name, name)) return &got[i];
    return NULL;
}

#define JISHI "\xBC\xC7\xCA\xC2"                      /* 记事 */
#define HUITU "\xBB\xE6\xCD\xBC.raw"                  /* 绘图.raw */
#define GEREN "\xB8\xF6\xC8\xCB\xCE\xC4\xB5\xB5"      /* 个人文档 */
#define SHEDING "\xC9\xE8\xB6\xA8\xD0\xC5\xCF\xA2"    /* 设定信息 */

/* A record file of n records of len bytes, each filled with fill + its number. */
static size_t records(uint8_t *out, int n, int len, int fill) {
    size_t at = 0;
    for (int r = 0; r < n; r++) {
        out[at++] = 0xFC;
        out[at++] = (uint8_t)len, out[at++] = (uint8_t)(len >> 8);
        memset(out + at, fill + r, (size_t)len);
        at += (size_t)len;
        out[at++] = (uint8_t)len, out[at++] = (uint8_t)(len >> 8);
    }
    return at;
}

int main(int argc, char **argv) {
    const char *path = argc > 1 ? argv[1] : "firmware/gp160.obj";
    FILE *f = fopen(path, "rb");
    if (!f) {
        printf("restore tests skipped: no firmware image at %s\n", path);
        return 0;
    }
    size_t size = fread(image, 1, sizeof image, f);
    fclose(f);
    gp160 *m = gp160_create();
    if (size != sizeof image || gp160_load_ggv_image(m, image, size)) {
        printf("%s is not a GP160 firmware image\n", path);
        return 1;
    }
    gp160_reset(m);
    run(m, 30);
    gp160_touch(m, 1, 80, 80); /* the start-up animation away, to the main menu */
    run(m, 0.2);
    gp160_touch(m, 0, 80, 80);
    run(m, 3);

    static uint8_t data[4096], big[0x64000]; /* more than the 352 KiB files can have */
    size_t len = records(data, 2, 100, 'a');
    gp160_file drawing = {.folder = JISHI, .name = HUITU, .type = 0xDFF9, .flags = 0x0F,
                          .folder_type = 0xF7F0, .folder_flags = 0x02, .data = data, .size = len};
    check("a 绘图 record file is put back", gp160_restore_file(m, &drawing) == GP160_XFER_OK);
    copy_out(m);
    const gp160_file *back = found(JISHI, HUITU);
    check("and comes out again as it was: records, type and kind, and 记事's type and kind",
          back && back->size == len && !memcmp(back->data, data, len) && back->type == 0xDFF9 && back->flags == 0x0F &&
          back->folder_type == 0xF7F0 && back->folder_flags == 0x02);

    len = records(data, 3, 50, 'x');
    drawing.size = len;
    check("putting back an older copy replaces what is there", gp160_restore_file(m, &drawing) == GP160_XFER_OK);
    copy_out(m);
    back = found(JISHI, HUITU);
    check("with the copy's records only", back && back->size == len && !memcmp(back->data, data, len));

    const gp160_file *settings = found(GEREN, SHEDING);
    check("the settings come out", settings && settings->size > 20);
    if (settings) {
        gp160_file changed = *settings;
        changed.data = malloc(settings->size);
        memcpy(changed.data, settings->data, settings->size);
        changed.data[settings->size - 1] ^= 0x5A;
        check("changed settings are put back, though the system won't let the file go",
              gp160_restore_file(m, &changed) == GP160_XFER_OK);
        copy_out(m);
        settings = found(GEREN, SHEDING);
        check("written over in place", settings && settings->size == changed.size &&
              !memcmp(settings->data, changed.data, changed.size));
        free(changed.data);
    }

    memset(data, 'L', 600);
    gp160_file lava = {.folder = "LAVA", .name = "game.lav", .type = 0xDFF9, .flags = 0x42,
                       .folder_type = 0xFFF0, .folder_flags = 0x42, .data = data, .size = 600};
    check("a file and folder of a kind the next cold start drops are put back",
          gp160_restore_file(m, &lava) == GP160_XFER_OK);
    copy_out(m);
    back = found("LAVA", "game.lav");
    check("as ordinary ones", back && back->flags == 0x61 && back->folder_flags == 0x61);

    gp160_file empty = {.folder = JISHI, .name = "\xC8\xD5\xBC\xC7.raw", .type = 0xFFF9, .flags = 0x04,
                        .folder_type = 0xF7F0, .folder_flags = 0x02}; /* 日记.raw */
    check("an empty file is made too", gp160_restore_file(m, &empty) == GP160_XFER_OK);
    copy_out(m);
    check("and comes out empty", (back = found(JISHI, "\xC8\xD5\xBC\xC7.raw")) && back->size == 0);

    gp160_file huge = {.folder = "LavaData", .name = "huge.dat", .type = 0xDFF9, .data = big, .size = sizeof big};
    int r = gp160_restore_file(m, &huge);
    check("a file bigger than the room left says so", r == GP160_XFER_FULL);
    copy_out(m);
    check("and leaves nothing behind", !found("LavaData", "huge.dat"));

    for (int i = 0; i < ngot; i++) free(got[i].data);
    gp160_destroy(m);
    printf("\n%d of %d checks passed\n", checks - failures, checks);
    return failures != 0;
}
