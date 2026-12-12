/*
 * Inside the core: the far end of the infrared link (link.c), driven by the machine (gp160.c).
 * Frontends use the gp160_link_ calls in gp160.h instead.
 */
#ifndef GP160_LINK_INTERNAL_H
#define GP160_LINK_INTERNAL_H

#include "gp160.h"

#define LINK_NEVER UINT64_MAX

typedef struct irlink irlink;

/* What the link needs from the machine: a way to put bytes on the line to the device, and how
   long the line takes per byte at the device's current speed (in emulated cycles). */
typedef struct link_host {
    void *machine;
    void (*send)(void *machine, const uint8_t *data, size_t n);
    uint32_t (*byte_cycles)(void *machine);
} link_host;

irlink *link_create(link_host host);
void link_destroy(irlink *l);
/* Drop any session, as after loading a save state or a reset. A queued file stays queued. */
void link_reset(irlink *l);

/* The device sent a byte. */
void link_from_device(irlink *l, uint8_t byte, uint64_t now);
/* The device looked at its receiver: it is listening for the other end. */
void link_device_polled(irlink *l, uint64_t now);
/* Act on anything due by now; link_due says when that next is (LINK_NEVER for not at all). */
void link_run(irlink *l, uint64_t now);
uint64_t link_due(const irlink *l);

int link_send(irlink *l, const gp160_file *file);
void link_cancel(irlink *l);
void link_set_receiver(irlink *l, gp160_file_fn fn, void *user);
void link_set_log(irlink *l, gp160_link_log_fn fn, void *user);
void link_status(const irlink *l, uint64_t now, gp160_link_status *out);

/* The device's name for a folder that GGV's packages and the link name in English, such as
   "Application" for 应用程序; other names come back unchanged (gp160_bin.c). */
const char *gp160_device_folder(const char *name);

#endif
