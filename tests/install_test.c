/*
 * Tests of what the core makes of a file to install (gp160_file_to_install in core/gp160_bin.c):
 * a .bin package, scrambled here with GGV's tables, or a plain file of each kind it takes.
 *
 *   build/install-test
 *
 * No firmware is needed: the files are made up here, and installing them is the firmware's part.
 */
#include "gp160.h"
#include "ggv_tables.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int failures, checks;

static void check(const char *what, int ok) {
    checks++;
    if (!ok) failures++;
    printf("%s  %s\n", ok ? "ok  " : "FAIL", what);
}

/* A package of data for folder and name, as GGV's PC software made them, with a key of 8. */
static size_t package(uint8_t *out, const char *folder, const char *name, unsigned type, const uint8_t *data, size_t size) {
    static const uint8_t key[8] = {3, 141, 59, 26, 53, 58, 97, 93};
    const size_t n = sizeof key, split = n + 0x51; /* the 16-bit length is 0: the file's first bytes */
    uint8_t records[0x4E] = {0};
    memcpy(records, "ggvroot/", 8);
    memcpy(records + 26, "ggvfile/", 8);
    memcpy(records + 52, "ggvattr/", 8);
    memset(records + 8, ' ', 16);
    memset(records + 34, ' ', 16);
    memcpy(records + 8, folder, strlen(folder));
    memcpy(records + 34, name, strlen(name));
    records[60] = type & 0xFF, records[61] = type >> 8;
    records[68] = size & 0xFF, records[69] = size >> 8 & 0xFF, records[70] = size >> 16 & 0xFF;

    size_t len = 0, turn = 0;
    out[len++] = n;
    len += n;
    out[len++] = 0, out[len++] = 0;
    for (size_t i = 0; i < sizeof records; i++) out[len++] = ggv_tables[key[turn++ % n]][records[i]];
    for (size_t k = 0; k < size; k++, len++)
        out[len] = len >= split && len < split + n ? data[k] : ggv_tables[key[turn++ % n]][data[k]];
    for (size_t i = 0; i < n; i++) out[1 + i] = key[i] ^ out[split + i];
    return len;
}

static int placed(const gp160_file *f, const char *folder, const char *name, unsigned type, const uint8_t *data, size_t size) {
    return !strcmp(f->folder, folder) && !strcmp(f->name, name) && f->type == type && f->size == size &&
           !memcmp(f->data, data, size);
}

int main(void) {
    static uint8_t small[4096], large[32768], lava[600], dat[300], text[100], bin[40000];
    const char *apps = "\xD3\xA6\xD3\xC3\xB3\xCC\xD0\xF2"; /* 应用程序 */
    memcpy(small, "\xAA\xA5\x5A\x00\x10\x00\x20\x4C", 8);
    memcpy(large, "\xAE\xEE\xEA\x00\x20\x00\x20\x4C", 8);
    memcpy(lava, "LAV\x12", 4);
    for (size_t i = 8; i < sizeof large; i++) large[i] = (uint8_t)(i * 7);
    for (size_t i = 8; i < sizeof small; i++) small[i] = (uint8_t)i;
    for (size_t i = 0; i < sizeof dat; i++) dat[i] = (uint8_t)(i * 13);
    memset(text, 'x', sizeof text);
    gp160_file f;

    size_t len = package(bin, "Application", "\xC9\xF1\xBC\xFD\xCA\xD6.bin", 0xDFF8, small, sizeof small);
    check("a package is unpacked, into its own folder and name",
          gp160_file_to_install("anything.bin", bin, len, &f) == GP160_FILE_PACKAGE &&
          placed(&f, apps, "\xC9\xF1\xBC\xFD\xCA\xD6.bin", 0xDFF8, small, sizeof small));
    free(f.data);
    len = package(bin, "LAVA", "lavac.lav", 0xDFF9, lava, sizeof lava);
    check("a LAVA program's package goes where it says",
          gp160_file_to_install("x.bin", bin, len, &f) == GP160_FILE_PACKAGE && placed(&f, "LAVA", "lavac.lav", 0xDFF9, lava, sizeof lava));
    free(f.data);

    check("a plain small program goes to 应用程序 under its own name",
          gp160_file_to_install("\xC9\xF1\xBC\xFD\xCA\xD6.bin", small, sizeof small, &f) == GP160_FILE_PLAIN &&
          placed(&f, apps, "\xC9\xF1\xBC\xFD\xCA\xD6.bin", 0xDFF8, small, sizeof small));
    free(f.data);
    check("so does a large one",
          gp160_file_to_install("GMUD.bin", large, sizeof large, &f) == GP160_FILE_PLAIN && placed(&f, apps, "GMUD.bin", 0xDFF8, large, sizeof large));
    free(f.data);
    check("a LAVA program goes to LAVA",
          gp160_file_to_install("lavac.lav", lava, sizeof lava, &f) == GP160_FILE_PLAIN && placed(&f, "LAVA", "lavac.lav", 0xDFF9, lava, sizeof lava));
    free(f.data);
    check("a LAVA data file goes to LavaData",
          gp160_file_to_install("GameSource.DAT", dat, sizeof dat, &f) == GP160_FILE_PLAIN &&
          placed(&f, "LavaData", "GameSource.DAT", 0xDFF9, dat, sizeof dat));
    free(f.data);
    check("other files are left alone", gp160_file_to_install("notes.txt", text, sizeof text, &f) == GP160_FILE_UNKNOWN);
    check("a name over 16 bytes is turned down", gp160_file_to_install("seventeen_bytes.lav", lava, sizeof lava, &f) == GP160_FILE_LONG_NAME);
    check("and so is no name", gp160_file_to_install("", lava, sizeof lava, &f) == GP160_FILE_LONG_NAME);

    printf("\n%d of %d checks passed\n", checks - failures, checks);
    return failures != 0;
}
