/*
 * GGV's .bin packages: the form its PC software and simulator took software for download in.
 *
 *   0             n, the length of the per-file key (8-24)
 *   1 .. n        the key, XORed with the n bytes at `split` (below)
 *   n+1, n+2      16-bit length L, little-endian; split = L + n + 0x51
 *   n+3 ..        three 26-byte records, each an 8-byte tag, 16 bytes of text and 2 spare bytes:
 *                 "ggvroot/" folder, "ggvfile/" file name, "ggvattr/" file type and size
 *   n+0x51 ..     the file
 *
 * Every byte from the records on is scrambled except the n bytes at `split`, which are stored
 * as they are. A scrambled byte goes through one of 256 substitution tables, chosen by the key
 * byte that comes next in turn. The tables are GGV's, 64 KiB of random permutations (ggv_tables.h).
 *
 * GGV's simulator replaced the first 3 bytes of the file with AA A5 5A. That is what small apps
 * hold there anyway: the firmware copies them into RAM at $2000 and jumps to $2007. Apps of
 * 32 KiB and up hold AE EE EA instead and run in place from flash, each 32 KiB filling one bank
 * in order; the firmware maps the first at $4000 and jumps to $4007. If the file doesn't lie
 * that way, the first run moves it there (装载中). The firmware goes by those 3 bytes alone, so
 * a large app marked AA A5 5A is never moved: its first 8 KiB are copied to $2000 like a small
 * app's, and the jump at $2007 lands in the $4000 window, which still shows the firmware's own
 * code. Where it lands decides what follows: the main menu (金矿探宝), a return to the list
 * (GMUD), or an unrelated routine run on nonsense input (泡泡龙). So we keep the package's bytes.
 */
#include "gp160.h"
#include "ggv_tables.h"
#include "link.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define RECORDS 0x4E
#define PROGRAM_TYPE 0xDFF8 /* the programs in 应用程序 */
#define LAVA_TYPE 0xDFF9    /* LAVA's programs and the files they make */

/* The device's own names for folders that GGV's packages and the infrared link name in English. */
static const char *const folder_names[][2] = {
    {"Application", "\xD3\xA6\xD3\xC3\xB3\xCC\xD0\xF2"}, /* 应用程序 */
    {"TextFile", "\xCE\xC4\xB1\xBE\xCE\xC4\xBC\xFE"},    /* 文本文件 */
    {"HandSetData", "\xCA\xD6\xBB\xFA\xCE\xC4\xBC\xFE"}, /* 手机文件 */
    {"OpenUpDisplay", "\xBF\xAA\xBB\xFA\xBB\xAD\xC3\xE6"}, /* 开机画面 */
    {"BASIC File", "GVBASIC"},
    {"C File", "C\xB5\xB5"},                             /* C档 */
    {"DictData", "\xD7\xD6\xB5\xE4\xCA\xFD\xBE\xDD"},    /* 字典数据 */
};

const char *gp160_device_folder(const char *name) {
    for (size_t i = 0; i < sizeof folder_names / sizeof folder_names[0]; i++)
        if (!strcmp(name, folder_names[i][0])) return folder_names[i][1];
    return name;
}

/* 16 bytes of space-padded text, as a C string without the padding. */
static void take_text(char out[17], const uint8_t *in) {
    int n = 16;
    while (n > 0 && (in[n - 1] == ' ' || in[n - 1] == 0)) n--;
    memcpy(out, in, (size_t)n);
    out[n] = 0;
}

int gp160_unpack_bin(const uint8_t *bin, size_t size, gp160_file *file) {
    memset(file, 0, sizeof *file);
    if (size < 0x5A) return -1;
    size_t n = bin[0];
    if (n < 8 || n > 24 || size < n + 3 + RECORDS) return -1;
    size_t split = (size_t)(bin[n + 1] | bin[n + 2] << 8) + n + 0x51;
    if (split + n > size) return -1;

    uint8_t (*unscramble)[256] = malloc(256 * 256);
    uint8_t *data = malloc(size);
    if (!unscramble || !data) { free(unscramble); free(data); return -1; }
    for (int t = 0; t < 256; t++)
        for (int i = 0; i < 256; i++) unscramble[t][ggv_tables[t][i]] = (uint8_t)i;

    uint8_t file_key[24];
    for (size_t i = 0; i < n; i++) file_key[i] = bin[1 + i] ^ bin[split + i];
    size_t turn = 0;
#define UNSCRAMBLE(b) unscramble[file_key[turn++ % n]][b]

    uint8_t records[RECORDS];
    for (size_t i = 0; i < RECORDS; i++) records[i] = UNSCRAMBLE(bin[n + 3 + i]);
    static const char tags[3][9] = {"ggvroot/", "ggvfile/", "ggvattr/"};
    for (int r = 0; r < 3; r++)
        if (memcmp(records + 26 * r, tags[r], 8)) { free(unscramble); free(data); return -1; }
    const uint8_t *attr = records + 2 * 26 + 8;

    size_t len = 0;
    for (size_t pos = n + 3 + RECORDS; pos < size; ) {
        if (pos == split) {
            memcpy(data + len, bin + pos, n);
            len += n;
            pos += n;
        } else {
            data[len++] = UNSCRAMBLE(bin[pos]);
            pos++;
        }
    }
#undef UNSCRAMBLE
    free(unscramble);

    take_text(file->folder, records + 8);
    const char *folder = gp160_device_folder(file->folder);
    if (folder != file->folder) snprintf(file->folder, sizeof file->folder, "%s", folder);
    take_text(file->name, records + 26 + 8);
    file->type = (unsigned)(attr[0] | attr[1] << 8);
    file->data = data;
    file->size = len;
    return 0;
}

static int ends_with(const char *name, const char *end) {
    size_t n = strlen(name), e = strlen(end);
    if (n < e) return 0;
    for (size_t i = 0; i < e; i++)
        if ((name[n - e + i] | 0x20) != end[i]) return 0;
    return 1;
}

int gp160_file_to_install(const char *name, const uint8_t *data, size_t size, gp160_file *file) {
    if (gp160_unpack_bin(data, size, file) == 0) return GP160_FILE_PACKAGE;
    memset(file, 0, sizeof *file);
    const char *folder;
    if (size >= 16 && (!memcmp(data, "\xAA\xA5\x5A", 3) || !memcmp(data, "\xAE\xEE\xEA", 3))) {
        folder = gp160_device_folder("Application");
        file->type = PROGRAM_TYPE;
    } else if (size >= 16 && !memcmp(data, "LAV\x12", 4)) {
        folder = "LAVA";
        file->type = LAVA_TYPE;
    } else if (ends_with(name, ".dat")) {
        folder = "LavaData";
        file->type = LAVA_TYPE;
    } else {
        return GP160_FILE_UNKNOWN;
    }
    if (!*name || strlen(name) > 16) return GP160_FILE_LONG_NAME;
    if (!(file->data = malloc(size ? size : 1))) return GP160_FILE_UNKNOWN;
    memcpy(file->data, data, size);
    file->size = size;
    snprintf(file->folder, sizeof file->folder, "%s", folder);
    snprintf(file->name, sizeof file->name, "%s", name);
    return GP160_FILE_PLAIN;
}
