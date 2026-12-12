/*
 * Files between the device and this computer (desktop frontends): saving the device's files to
 * a folder, and reading one to install.
 */
#include "export.h"

#include <errno.h>
#include <iconv.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

/* The device's names are GB2312. Anything iconv can't turn into UTF-8 is written as hex. */
void export_utf8(const char *gb, char *out, size_t size) {
    iconv_t cd = iconv_open("UTF-8", "GB18030");
    int ok = 0;
    if (cd != (iconv_t)-1) {
        char *in = (char *)gb, *o = out;
        size_t inleft = strlen(gb), outleft = size - 1;
        ok = iconv(cd, &in, &inleft, &o, &outleft) != (size_t)-1 && inleft == 0;
        *o = 0;
        iconv_close(cd);
    }
    if (!ok) {
        out[0] = 0;
        for (const unsigned char *p = (const unsigned char *)gb; *p && strlen(out) + 3 < size; p++) {
            char hex[4];
            snprintf(hex, sizeof hex, *p < 0x80 ? "%c" : "%02X", *p);
            strcat(out, hex);
        }
    }
    for (char *p = out; *p; p++)
        if (*p == '/') *p = '_';
}

int export_file_to_install(const char *path, gp160_file *file) {
    FILE *f = fopen(path, "rb");
    if (!f) return -1;
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint8_t *data = n >= 0 ? malloc((size_t)n + 1) : NULL;
    int ok = data && fread(data, 1, (size_t)n, f) == (size_t)n;
    fclose(f);
    if (!ok) { free(data); return -1; }

    const char *base = strrchr(path, '/');
    base = base ? base + 1 : path;
    char gb[64] = "";
    iconv_t cd = iconv_open("GB18030", "UTF-8");
    if (cd != (iconv_t)-1) {
        char *in = (char *)base, *o = gb;
        size_t inleft = strlen(base), outleft = sizeof gb - 1;
        if (iconv(cd, &in, &inleft, &o, &outleft) == (size_t)-1 || inleft) o = gb; /* won't convert */
        *o = 0;
        iconv_close(cd);
    }
    int r = gp160_file_to_install(gb, data, (size_t)n, file);
    free(data);
    return r;
}

static int make_dir(const char *path) {
    return mkdir(path, 0755) == 0 || errno == EEXIST ? 0 : -1;
}

/* Where file goes under a backup folder: its device folder, if any, then its name. */
static void relative_path(const gp160_file *file, char *out, size_t size) {
    char folder[128], name[128];
    export_utf8(file->name, name, sizeof name);
    if (file->folder[0]) {
        export_utf8(file->folder, folder, sizeof folder);
        snprintf(out, size, "%s/%s", folder, name);
    } else {
        snprintf(out, size, "%s", name);
    }
}

int export_file(const char *dir, const gp160_file *file) {
    char rel[300], path[1024];
    if (make_dir(dir)) return -1;
    if (file->folder[0]) {
        char folder[128];
        export_utf8(file->folder, folder, sizeof folder);
        snprintf(path, sizeof path, "%s/%s", dir, folder);
        if (make_dir(path)) return -1;
    }
    relative_path(file, rel, sizeof rel);
    snprintf(path, sizeof path, "%s/%s", dir, rel);
    FILE *f = fopen(path, "wb");
    int ok = f && fwrite(file->data, 1, file->size, f) == file->size;
    if (f) fclose(f);
    return ok ? 0 : -1;
}

struct export { const char *dir; FILE *index; int count, failed, in_use; };

static void hex(FILE *f, const char *text) {
    if (!*text) fputc('-', f);
    for (const unsigned char *p = (const unsigned char *)text; *p; p++) fprintf(f, "%02X", *p);
}

/* One line of the index: where the file is, its folder and name as the device has them (GB2312,
   in hex; - for none), its type and kind, and its folder's. */
static void index_line(FILE *f, const gp160_file *file) {
    char rel[300];
    relative_path(file, rel, sizeof rel);
    fprintf(f, "%s\t", rel);
    hex(f, file->folder);
    fputc('\t', f);
    hex(f, file->name);
    fprintf(f, "\t%04X %02X\t%04X %02X\n", file->type, file->flags, file->folder_type, file->folder_flags);
}

static void save_one(void *user, const gp160_file *file) {
    struct export *e = user;
    if (!file->data) { e->in_use++; return; }
    if (export_file(e->dir, file)) { e->failed = 1; return; }
    index_line(e->index, file);
    e->count++;
}

int export_files(gp160 *m, const char *dir, int *count, int *in_use) {
    char path[1024];
    struct export e = {dir, NULL, 0, 0, 0};
    *count = *in_use = 0;
    if (make_dir(dir)) return GP160_XFER_FAILED;
    snprintf(path, sizeof path, "%s/" EXPORT_INDEX, dir);
    if (!(e.index = fopen(path, "w"))) return GP160_XFER_FAILED;
    fputs("# The GP160's files in this folder, to put back as they were: where each is here, its folder and\n"
          "# name on the GP160 (GB2312 in hex), its type and kind, and its folder's type and kind.\n", e.index);
    int r = gp160_get_files(m, save_one, &e);
    if (fclose(e.index)) e.failed = 1;
    *count = e.count;
    *in_use = e.in_use;
    return r != GP160_XFER_OK ? r : e.failed ? GP160_XFER_FAILED : GP160_XFER_OK;
}

/* Hex as written by hex() into text (at most 16 bytes). Returns 0 if it is well formed. */
static int unhex(const char *in, char out[17]) {
    size_t n = 0;
    if (!strcmp(in, "-")) { out[0] = 0; return 0; }
    for (; in[0] && in[1] && n < 16; in += 2) {
        unsigned b;
        if (sscanf(in, "%2X", &b) != 1 || !b) return -1;
        out[n++] = (char)b;
    }
    out[n] = 0;
    return *in ? -1 : 0;
}

int export_restore(gp160 *m, const char *dir, int *count, int *in_use) {
    char path[1024], line[1024];
    *count = *in_use = 0;
    snprintf(path, sizeof path, "%s/" EXPORT_INDEX, dir);
    FILE *index = fopen(path, "r");
    if (!index) return -1;
    int result = GP160_XFER_OK;
    while (result == GP160_XFER_OK && fgets(line, sizeof line, index)) {
        char rel[512], folder_hex[40], name_hex[40];
        gp160_file f = {0};
        if (line[0] == '#' ||
            sscanf(line, "%511[^\t]\t%39s\t%39s\t%x %x\t%x %x", rel, folder_hex, name_hex, &f.type, &f.flags,
                   &f.folder_type, &f.folder_flags) != 7 ||
            unhex(folder_hex, f.folder) || unhex(name_hex, f.name))
            continue;
        snprintf(path, sizeof path, "%s/%s", dir, rel);
        FILE *in = fopen(path, "rb");
        if (!in) continue; /* left out of the backup */
        fseek(in, 0, SEEK_END);
        long n = ftell(in);
        fseek(in, 0, SEEK_SET);
        f.data = n >= 0 ? malloc((size_t)n + 1) : NULL;
        int ok = f.data && fread(f.data, 1, (size_t)n, in) == (size_t)n;
        fclose(in);
        f.size = ok ? (size_t)n : 0;
        int r = ok ? gp160_restore_file(m, &f) : GP160_XFER_FAILED;
        free(f.data);
        if (r == GP160_XFER_OK) (*count)++;
        else if (r == GP160_XFER_IN_USE) (*in_use)++;
        else result = r;
    }
    fclose(index);
    return result;
}
