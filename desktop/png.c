#include "png.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <zlib.h>

static void put32(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)(v >> 24); p[1] = (uint8_t)(v >> 16); p[2] = (uint8_t)(v >> 8); p[3] = (uint8_t)v;
}

static void chunk(FILE *f, const char *type, const uint8_t *data, uint32_t len) {
    uint8_t hdr[8];
    put32(hdr, len);
    memcpy(hdr + 4, type, 4);
    fwrite(hdr, 1, 8, f);
    if (len) fwrite(data, 1, len, f);
    uLong crc = crc32(0, (const Bytef *)type, 4);
    if (len) crc = crc32(crc, data, len);
    uint8_t c[4];
    put32(c, (uint32_t)crc);
    fwrite(c, 1, 4, f);
}

int write_lcd_png(const char *path, const uint8_t *pixels, int width, int height, int scale) {
    int w = width * scale, h = height * scale;
    size_t raw_len = (size_t)(w * 3 + 1) * (size_t)h;
    uint8_t *raw = malloc(raw_len);
    if (!raw) return -1;
    /* Greenish LCD background with dark pixels. */
    static const uint8_t on[3] = {0x20, 0x28, 0x18}, off[3] = {0x9C, 0xB4, 0x6A};
    uint8_t *p = raw;
    for (int y = 0; y < h; y++) {
        *p++ = 0; /* filter: none */
        for (int x = 0; x < w; x++) {
            const uint8_t *c = pixels[(y / scale) * width + x / scale] ? on : off;
            *p++ = c[0]; *p++ = c[1]; *p++ = c[2];
        }
    }
    uLongf zlen = compressBound((uLong)raw_len);
    uint8_t *z = malloc(zlen);
    if (!z || compress(z, &zlen, raw, (uLong)raw_len) != Z_OK) { free(raw); free(z); return -1; }

    FILE *f = fopen(path, "wb");
    if (!f) { free(raw); free(z); return -1; }
    static const uint8_t sig[8] = {0x89, 'P', 'N', 'G', '\r', '\n', 0x1A, '\n'};
    fwrite(sig, 1, 8, f);
    uint8_t ihdr[13];
    put32(ihdr, (uint32_t)w);
    put32(ihdr + 4, (uint32_t)h);
    ihdr[8] = 8; ihdr[9] = 2; ihdr[10] = 0; ihdr[11] = 0; ihdr[12] = 0; /* 8-bit RGB */
    chunk(f, "IHDR", ihdr, 13);
    chunk(f, "IDAT", z, (uint32_t)zlen);
    chunk(f, "IEND", NULL, 0);
    fclose(f);
    free(raw);
    free(z);
    return 0;
}
