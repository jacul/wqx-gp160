/* Tiny PNG writer for LCD screenshots (uses zlib). */
#ifndef GP160_PNG_H
#define GP160_PNG_H

#include <stdint.h>

/* pixels: width*height bytes, 0 = blank, nonzero = dark. Each pixel is drawn scale x scale. */
int write_lcd_png(const char *path, const uint8_t *pixels, int width, int height, int scale);

#endif
