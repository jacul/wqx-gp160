/* Tiny animated GIF writer for LCD recordings. */
#ifndef GP160_GIF_H
#define GP160_GIF_H

#include <stdint.h>

typedef struct gif_writer gif_writer;

/* A GIF of width x height LCD pixels, each drawn scale x scale, looping forever; NULL if the file
   can't be made. */
gif_writer *gif_open(const char *path, int width, int height, int scale);
/* Add a frame (0 = blank, nonzero = dark) shown for centiseconds (at least 2). Only the part that
   changed since the last frame is stored. */
void gif_frame(gif_writer *g, const uint8_t *pixels, int centiseconds);
/* Finish the file; returns 0 if everything was written. */
int gif_close(gif_writer *g);

#endif
