/* Animated GIF writer: two colours, LZW, and each frame cut down to the rectangle that changed. */
#include "gif.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* The LCD's colours, as the app draws them. */
static const uint8_t palette[6] = {0x9B, 0xAE, 0x6A, 0x22, 0x2A, 0x14};

#define CODES 4096
#define HASH 5003

struct gif_writer {
    FILE *f;
    int width, height, scale, frames;
    uint8_t *last;            /* the frame before, scaled */
    uint8_t *now;
    /* LZW output */
    uint8_t block[256];
    int block_len;
    uint32_t bits;
    int nbits;
    int32_t keys[HASH];
    int16_t codes[HASH];
};

static void put16(FILE *f, int v) {
    fputc(v & 0xFF, f);
    fputc((v >> 8) & 0xFF, f);
}

gif_writer *gif_open(const char *path, int width, int height, int scale) {
    gif_writer *g = calloc(1, sizeof *g);
    if (!g) return NULL;
    g->f = fopen(path, "wb");
    g->width = width * scale;
    g->height = height * scale;
    g->scale = scale;
    g->last = calloc((size_t)g->width * g->height, 1);
    g->now = calloc((size_t)g->width * g->height, 1);
    if (!g->f || !g->last || !g->now) {
        if (g->f) fclose(g->f);
        free(g->last);
        free(g->now);
        free(g);
        return NULL;
    }
    fwrite("GIF89a", 1, 6, g->f);
    put16(g->f, g->width);
    put16(g->f, g->height);
    fputc(0x80, g->f); /* a global table of 2 colours */
    fputc(0, g->f);
    fputc(0, g->f);
    fwrite(palette, 1, sizeof palette, g->f);
    /* Loop forever. */
    fwrite("\x21\xFF\x0BNETSCAPE2.0\x03\x01\x00\x00\x00", 1, 19, g->f);
    return g;
}

static void flush_block(gif_writer *g) {
    if (!g->block_len) return;
    fputc(g->block_len, g->f);
    fwrite(g->block, 1, (size_t)g->block_len, g->f);
    g->block_len = 0;
}

static void put_code(gif_writer *g, int code, int size) {
    g->bits |= (uint32_t)code << g->nbits;
    g->nbits += size;
    while (g->nbits >= 8) {
        g->block[g->block_len++] = (uint8_t)g->bits;
        if (g->block_len == 255) flush_block(g);
        g->bits >>= 8;
        g->nbits -= 8;
    }
}

/* LZW with a minimum code size of 2 (the least GIF allows), as gifenc does it. */
static void lzw(gif_writer *g, const uint8_t *pixels, int n) {
    const int clear = 4, end = 5;
    int size = 3, next = 6;
    fputc(2, g->f);
    for (int i = 0; i < HASH; i++) g->keys[i] = -1;
    put_code(g, clear, size);
    int prefix = pixels[0];
    for (int i = 1; i < n; i++) {
        int k = pixels[i];
        int32_t key = prefix << 8 | k;
        int h = (int)(((uint32_t)key * 2654435761u) % HASH);
        while (g->keys[h] >= 0 && g->keys[h] != key) h = (h + 1) % HASH;
        if (g->keys[h] == key) {
            prefix = g->codes[h];
            continue;
        }
        put_code(g, prefix, size);
        if (next < CODES) {
            if (next == 1 << size) size++;
            g->keys[h] = key;
            g->codes[h] = (int16_t)next++;
        } else {
            put_code(g, clear, size);
            for (int j = 0; j < HASH; j++) g->keys[j] = -1;
            size = 3;
            next = 6;
        }
        prefix = k;
    }
    put_code(g, prefix, size);
    put_code(g, end, size);
    if (g->nbits) put_code(g, 0, 8 - g->nbits);
    flush_block(g);
    fputc(0, g->f);
    g->bits = 0;
    g->nbits = 0;
}

void gif_frame(gif_writer *g, const uint8_t *pixels, int centiseconds) {
    int w = g->width, h = g->height, s = g->scale;
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) g->now[y * w + x] = pixels[(y / s) * (w / s) + x / s] ? 1 : 0;
    /* The rectangle that changed (all of it for the first frame; one pixel if nothing did). */
    int x0 = 0, y0 = 0, x1 = w - 1, y1 = h - 1;
    if (g->frames) {
        x0 = w; y0 = h; x1 = -1; y1 = -1;
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++)
                if (g->now[y * w + x] != g->last[y * w + x]) {
                    if (x < x0) x0 = x;
                    if (x > x1) x1 = x;
                    if (y < y0) y0 = y;
                    if (y > y1) y1 = y;
                }
        if (x1 < 0) x0 = x1 = y0 = y1 = 0;
    }
    if (centiseconds < 2) centiseconds = 2;
    /* Graphic control: leave the frame in place, then this delay. */
    fwrite("\x21\xF9\x04\x04", 1, 4, g->f);
    put16(g->f, centiseconds);
    fputc(0, g->f);
    fputc(0, g->f);
    fputc(0x2C, g->f);
    put16(g->f, x0);
    put16(g->f, y0);
    put16(g->f, x1 - x0 + 1);
    put16(g->f, y1 - y0 + 1);
    fputc(0, g->f);
    int rw = x1 - x0 + 1, rh = y1 - y0 + 1;
    uint8_t *rect = malloc((size_t)rw * rh);
    if (!rect) return;
    for (int y = 0; y < rh; y++) memcpy(rect + y * rw, g->now + (y0 + y) * w + x0, (size_t)rw);
    lzw(g, rect, rw * rh);
    free(rect);
    memcpy(g->last, g->now, (size_t)w * h);
    g->frames++;
}

int gif_close(gif_writer *g) {
    fputc(0x3B, g->f);
    int bad = ferror(g->f) | fclose(g->f);
    free(g->last);
    free(g->now);
    free(g);
    return bad ? -1 : 0;
}
