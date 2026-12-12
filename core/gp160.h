/*
 * GP160 emulator core.
 *
 * Plain C with no dependencies so it can be embedded in any frontend
 * (SDL on the desktop, Swift on iOS). All state lives in one gp160 object.
 */
#ifndef GP160_H
#define GP160_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define GP160_LCD_WIDTH 160
#define GP160_LCD_HEIGHT 160
/* The touch panel covers the LCD plus a strip of printed soft keys below it. */
#define GP160_TOUCH_HEIGHT 178
/* Full-speed CPU clock (a 14.7456 MHz crystal divided by 3). The firmware slows it down when idle. */
#define GP160_CPU_HZ 4915200u

/* Size of the firmware image shipped inside GGV's official GP160 PC simulator ("obj"). */
#define GP160_GGV_IMAGE_SIZE (16u * 1024u * 1024u)

typedef struct gp160 gp160;

gp160 *gp160_create(void);
void gp160_destroy(gp160 *m);

/* Returns 0 on success. The data is copied. */
int gp160_load_ggv_image(gp160 *m, const uint8_t *data, size_t size);

/* Power-on reset. */
void gp160_reset(gp160 *m);

/* Run for the given number of CPU cycles. */
void gp160_run_cycles(gp160 *m, uint32_t cycles);

/* Keep the GP160's clock on real time. Call this as the emulator runs (once a frame is plenty)
   with the host's time in seconds: Unix time, or any clock that keeps counting while the app is
   suspended and the computer sleeps. The clock then keeps real time whatever speed the emulator
   runs at: during fast-forward it ticks at the real rate, and after a pause or a stall it jumps
   ahead, moving the date on if midnight has passed. Without these calls, as in the headless
   runner, the clock counts emulated time. */
void gp160_sync_clock(gp160 *m, double now);

/* Pen input in LCD pixel coordinates (y may extend into the soft-key strip). */
void gp160_touch(gp160 *m, int down, int x, int y);

/* The power button. It wakes a sleeping device; while running, the firmware reads it as "turn off". */
void gp160_power_key(gp160 *m, int down);

/* The buttons on the left side: a jog dial (press it in to confirm, turn it up or down) and 取消 (Esc). */
enum { GP160_KEY_CONFIRM, GP160_KEY_CANCEL, GP160_KEY_UP, GP160_KEY_DOWN };
void gp160_key(gp160 *m, int key, int down);

/* Fill pixels[160*160] with 0 (blank) or 1 (dark). Returns 0 if the LCD is off. */
int gp160_get_lcd(const gp160 *m, uint8_t *pixels);

/* Sound: mono 16-bit samples made as the emulator runs, at 44100 Hz unless changed. */
void gp160_set_audio_rate(gp160 *m, unsigned hz);
/* Copy up to max waiting samples into out and return how many were copied. Read them every
   frame: samples are dropped once about 0.37 s (at 44.1 kHz) have piled up. */
size_t gp160_read_audio(gp160 *m, int16_t *out, size_t max);

/* NOR flash contents (the system area plus user files), for saving to disk. */
uint8_t *gp160_nor(gp160 *m, size_t *size);

/* The main RAM (32 KiB at $0000-$7FFF) as programs keep it, whatever the CPU sees there at the
   moment. For tools that look at a running program's data, such as GMUD's things carried. */
uint8_t *gp160_ram(gp160 *m, size_t *size);

/* A 32 KiB bank of the mask ROM as the firmware image holds it, for tools that read data a game
   keeps there, such as GMUD's NPC names: the CPU sees address A ($4000-$BFFF) of it at offset
   A & $7FFF. NULL without a firmware image. */
const uint8_t *gp160_rom_bank(gp160 *m, unsigned bank);

/* Save states: the whole machine, flash included, so a frontend can resume where it left off.
   A state loads only into the firmware image it was saved from (load that first). Both return
   0 on success; loading fails, leaving the machine untouched, for any other state. */
size_t gp160_state_size(const gp160 *m);
int gp160_save_state(const gp160 *m, uint8_t *buf, size_t size);
int gp160_load_state(gp160 *m, const uint8_t *buf, size_t size);

/* File transfer: copy a file into the device's storage, as the PC link software did. An app of
   the same name is replaced; the firmware won't make some other kinds of file (GMUD's save is
   one) over one of the same name, and that comes back as FAILED. It happens while the firmware
   waits for a key or is turned off;
   the emulator runs on for up to a second to find such a moment (BUSY if there is none, as in
   some games), and the firmware carries on afterwards. folder and name are GB2312 text of up to
   16 bytes, and type is the firmware's 16-bit file type. FULL means there was no room. */
enum { GP160_XFER_OK, GP160_XFER_BUSY, GP160_XFER_FULL, GP160_XFER_FAILED, GP160_XFER_IN_USE };
int gp160_put_file(gp160 *m, const char *folder, const char *name, unsigned type, const uint8_t *data, size_t size);

/* Unpack one of GGV's .bin packages, the form games and other downloads came in, for
   gp160_put_file. Returns 0 on success; free(file->data) afterwards. */
typedef struct gp160_file {
    char folder[17], name[17]; /* GB2312 */
    unsigned type;
    uint8_t *data;
    size_t size;
    /* The code the firmware makes a file with, which marks its kind: 0x61 an ordinary file or
       folder, others the record files of the built-in programs (名片 04, 行程 05, 绘图 0F...). 0
       here means ordinary, as does a folder_type of 0 (an ordinary folder, FFF0). */
    unsigned flags, folder_type, folder_flags;
} gp160_file;
int gp160_unpack_bin(const uint8_t *bin, size_t size, gp160_file *file);
/* A file to install, from its name (GB2312, without folders) and contents: a .bin package,
   unpacked, or a plain file, which goes by what it is, as GGV's and LAVA's packages place them:
   a program (its header) into 应用程序, a LAVA program into LAVA, a LAVA data file (.dat) into
   LavaData, under its own name. Returns a GP160_FILE_ code; free(file->data) after one of the
   first two. */
enum { GP160_FILE_PACKAGE, GP160_FILE_PLAIN, GP160_FILE_UNKNOWN, GP160_FILE_LONG_NAME };
int gp160_file_to_install(const char *name, const uint8_t *data, size_t size, gp160_file *file);

/* Copying files out: hand each file in the device's storage to fn in turn, as the PC link
   software's upload did, with the firmware paused as for gp160_put_file. file->folder is "" for
   a file outside any folder, and file->data is only valid during the call. A file that can't be
   read, as when a program on the device has it open, comes with data NULL. Files the built-in
   programs keep as records (such as 记事's notes) come in the layout the device stores them in,
   and every file with its type and kind and its folder's, for gp160_restore_file.
   Returns a GP160_XFER_ code. */
typedef void (*gp160_file_fn)(void *user, const gp160_file *file);
int gp160_get_files(gp160 *m, gp160_file_fn fn, void *user);
/* Putting back a file that gp160_get_files copied out, as it was: made in its folder (and the
   folder made, if need be) with its type and kind, in place of any file of the same name. Empty
   files are made too. IN_USE means a program on the device has the file open, and it is left. */
int gp160_restore_file(gp160 *m, const gp160_file *file);

/* The infrared link, as the device's 通讯 screen uses it. The emulator plays the other end while
   it runs, at the speed the two ends agree on:
   - When the device waits in 接收资料 it is sent the file queued with gp160_link_send, the way
     GGV's PC link software did it.
   - When the device sends a file from 发送资料 the emulator takes it as another GP160 would, and
     hands it to the function set with gp160_set_link_receiver. */
enum {
    GP160_LINK_IDLE,      /* nothing going on */
    GP160_LINK_WAITING,   /* the device waits in 接收资料 and no file is queued */
    GP160_LINK_QUEUED,    /* a file waits for the device to open 接收资料 */
    GP160_LINK_SENDING,   /* sending the queued file to the device */
    GP160_LINK_RECEIVING, /* taking a file the device sends */
};
/* How the last transfer ended. */
enum { GP160_LINK_NONE, GP160_LINK_SENT, GP160_LINK_RECEIVED, GP160_LINK_FAILED };
typedef struct gp160_link_status {
    int state;
    size_t done, total;  /* bytes of the file moved so far, and its size (0 while not known) */
    char name[17];       /* GB2312 name of the file moving, or of the last one */
    int last;            /* GP160_LINK_SENT and so on */
    unsigned finished;   /* goes up by one each time a transfer ends */
} gp160_link_status;
void gp160_get_link_status(const gp160 *m, gp160_link_status *out);
/* Queue a file (an app, as gp160_unpack_bin gives it) for the device's 接收资料, replacing any
   file already queued. It goes as soon as the device waits for it, which may be at once; if the
   device stops waiting before the two ends connect, the file stays queued for the next time.
   Returns 0, or -1 if the device can't take it this way: the link carries apps only. The data
   is copied. */
int gp160_link_send(gp160 *m, const gp160_file *file);
/* Drop the queued file. */
void gp160_link_cancel(gp160 *m);
/* Called, while the emulator runs, with each file the device sends from 发送资料; file->data is
   only valid during the call. */
void gp160_set_link_receiver(gp160 *m, gp160_file_fn fn, void *user);

/* ---- Debugging ---- */

typedef struct gp160_cpu_state {
    uint16_t pc;
    uint8_t a, x, y, s, p;
    uint64_t cycles;
    int halted;
} gp160_cpu_state;

void gp160_get_cpu_state(const gp160 *m, gp160_cpu_state *out);
/* Read memory as the CPU would see it, without side effects on IO registers. */
uint8_t gp160_peek(const gp160 *m, uint16_t addr);
/* Current value of an IO register as last written. */
uint8_t gp160_io(const gp160 *m, uint8_t port);
typedef struct gp160_stats {
    uint32_t flash_programs;
    uint32_t flash_sector_erases;
    uint32_t flash_chip_erases;
    uint32_t flash_bad_sequences; /* writes to flash that were not part of a valid command */
    uint16_t last_bad_addr;
    uint8_t last_bad_value;
    uint8_t last_bad_state;
} gp160_stats;
void gp160_get_stats(const gp160 *m, gp160_stats *out);

/* Called for every completed flash program/erase (op: 'P' program, 'S' sector erase, 'C' chip erase)
   and for every raw write into flash space (op 'w', nor_offset = CPU address). */
typedef void (*gp160_flash_hook)(void *user, char op, uint32_t nor_offset, uint8_t value, uint16_t pc);
void gp160_set_flash_hook(gp160 *m, gp160_flash_hook hook, void *user);

/* Called for every IO register access when set. */
typedef void (*gp160_io_hook)(void *user, int is_write, uint8_t port, uint8_t value, uint16_t pc);
void gp160_set_io_hook(gp160 *m, gp160_io_hook hook, void *user);

/* Called with a line of text for every infrared frame and link event when set. */
typedef void (*gp160_link_log_fn)(void *user, const char *line);
void gp160_set_link_log(gp160 *m, gp160_link_log_fn fn, void *user);

#ifdef __cplusplus
}
#endif

#endif
