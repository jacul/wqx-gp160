/* Files between the device and this computer (desktop frontends): saving the device's files to
   a folder, and reading one to install. */
#ifndef EXPORT_H
#define EXPORT_H

#include "gp160.h"

/* Copy every file in the device into dir (created if needed), one subfolder per device folder,
   with the names turned from GB2312 into UTF-8, and an index of them (EXPORT_INDEX) that
   export_restore puts them back by. Returns a GP160_XFER_ code; *count gets the number of files
   saved and *in_use the number skipped because a program on the device has them open. */
#define EXPORT_INDEX "GP160 backup index.txt" /* longer than a device name can be */
int export_files(gp160 *m, const char *dir, int *count, int *in_use);

/* Put back the files export_files saved in dir, each file its index lists that is still there
   (so files deleted from a backup are left out). Returns a GP160_XFER_ code, or -1 if dir has no
   index; *count gets the number of files restored and *in_use the number left because a program
   on the device has them open. */
int export_restore(gp160 *m, const char *dir, int *count, int *in_use);

/* Save one file into dir (created if needed), in a subfolder for its device folder. Returns 0 on
   success. */
int export_file(const char *dir, const gp160_file *file);

/* A device name (GB2312) in UTF-8, with anything that won't convert written as hex. */
void export_utf8(const char *gb, char *out, size_t size);

/* The file at path, to install: gp160_file_to_install with its name turned into GB2312.
   Returns a GP160_FILE_ code, or -1 if the file can't be read. */
int export_file_to_install(const char *path, gp160_file *file);

#endif
