/*
 * Desktop frontend (SDL2).
 *
 *   gp160 firmware/gp160.obj [--reset]
 *
 * Mouse = stylus. The strip under the screen is the row of printed soft keys.
 * Keys: the side buttons are Up/Down (turn the jog dial), Enter (press it, 确认) and Esc (取消);
 *       F12 power; F1 目录, F2 名片, F3 发音, F4 热键, PgUp/PgDn (soft keys); Tab (hold) fast-forward.
 * On exit the machine is saved to <image>.state and the next run resumes from it; --reset
 * starts afresh instead. User files are also kept in <image>.nor next to the firmware image.
 * Drop a .bin package (a game or other download) on the window to install it: a link install,
 * over the infrared link, while the GP160 waits in 通讯 → 接收资料, else a direct install. A
 * plain file installs too: a program, a LAVA program (.lav) or a LAVA data file (.dat).
 * F5 copies every file out of the GP160 into a new dated folder next to the firmware image; drop
 * such a folder on the window to put its files back as they were.
 * A file the GP160 sends from 通讯 → 发送资料 is saved in "GP160 received" next to the
 * firmware image. Link transfers run at fast-forward speed.
 */
#include "gp160.h"
#include "export.h"

#include <SDL.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>

#define SCALE 3
#define AUDIO_RATE 44100
#define AUDIO_MAX_QUEUED (AUDIO_RATE / 8) /* samples; more than this means we are running ahead */
#define STRIP_ROWS (GP160_TOUCH_HEIGHT - GP160_LCD_HEIGHT)
#define WIN_W (GP160_LCD_WIDTH * SCALE)
#define WIN_H (GP160_TOUCH_HEIGHT * SCALE)

/* The printed soft keys below the LCD. 发音 opens the dictionary and 热键 the app chosen as the
   hot key (a game at first). The cells are 16 pixels wide except 热键 (12) and 跳出 (20); these are
   the firmware's own boundaries. */
enum { KEY_MENU, KEY_CARD, KEY_SPEAK, KEY_HOTKEY, KEY_ESC, KEY_ENTER, KEY_PGUP, KEY_PGDN, KEY_UP, KEY_DOWN, SOFT_KEYS };
static const int soft_key_edge[SOFT_KEYS + 1] = {0, 16, 32, 48, 60, 80, 96, 112, 128, 144, 160};

static uint8_t *read_file(const char *path, size_t *size) {
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint8_t *buf = malloc((size_t)n);
    if (buf && fread(buf, 1, (size_t)n, f) != (size_t)n) { free(buf); buf = NULL; }
    fclose(f);
    *size = (size_t)n;
    return buf;
}

/* A dropped .bin package or plain file: a link install if the GP160 waits in 接收资料 for a
   file, else a direct install. Returns a message for the user, or NULL when it worked. */
static const char *install(gp160 *m, const char *path) {
    gp160_file file;
    switch (export_file_to_install(path, &file)) {
    case GP160_FILE_PACKAGE: case GP160_FILE_PLAIN: break;
    case GP160_FILE_LONG_NAME: return "The GP160 takes names of up to 16 bytes (8 Chinese characters). Rename the file and try again.";
    case GP160_FILE_UNKNOWN: return "That file is neither a .bin package nor a program, LAVA program (.lav) or LAVA data file (.dat).";
    default: return "Could not read that file.";
    }
    gp160_link_status link;
    gp160_get_link_status(m, &link);
    if (link.state == GP160_LINK_WAITING) {
        int sent = gp160_link_send(m, &file);
        free(file.data);
        return sent == 0 ? NULL : "A link install takes only apps. Leave 通讯 on the GP160, then drop this file again for a direct install.";
    }
    if (link.state == GP160_LINK_SENDING || link.state == GP160_LINK_RECEIVING) {
        free(file.data);
        return "The GP160 is busy with a link transfer. Try again when it has finished.";
    }
    int r = gp160_put_file(m, file.folder, file.name, file.type, file.data, file.size);
    free(file.data);
    switch (r) {
    case GP160_XFER_OK: return NULL;
    case GP160_XFER_BUSY: return "The GP160 is busy. Go back to its main menu and try again.";
    case GP160_XFER_FULL: return "There is not enough room on the GP160. Delete something and try again.";
    default: return "The GP160 could not save the file.";
    }
}

/* Copy every file out of the GP160 into a new folder next to the firmware image. Puts a
   message for the user in msg; returns 0 if it worked. */
static int copy_files_out(gp160 *m, const char *image_path, char *msg, size_t size) {
    char dir[1024], stamp[64];
    time_t now = time(NULL);
    strftime(stamp, sizeof stamp, "%Y-%m-%d %H.%M.%S", localtime(&now));
    const char *slash = strrchr(image_path, '/');
    int len = slash ? (int)(slash - image_path + 1) : 0;
    snprintf(dir, sizeof dir, "%.*sGP160 files %s", len, image_path, stamp);
    int count, in_use;
    switch (export_files(m, dir, &count, &in_use)) {
    case GP160_XFER_OK:
        if (in_use) snprintf(msg, size, "GP160 - copied %d files to \"GP160 files %s\"; %d open on the GP160 were skipped", count, stamp, in_use);
        else snprintf(msg, size, "GP160 - copied %d files to \"GP160 files %s\"", count, stamp);
        return 0;
    case GP160_XFER_BUSY:
        snprintf(msg, size, "The GP160 is busy. Go back to its main menu and try again.");
        return -1;
    default:
        snprintf(msg, size, "The files could not be copied to %s.", dir);
        return -1;
    }
}

/* Put back the files in a folder F5 made. Puts a message for the user in msg. */
static void restore_files(gp160 *m, const char *dir, char *msg, size_t size) {
    int count, in_use;
    switch (export_restore(m, dir, &count, &in_use)) {
    case GP160_XFER_OK:
        if (in_use) snprintf(msg, size, "GP160 - put back %d files; %d open on the GP160 were left", count, in_use);
        else snprintf(msg, size, "GP160 - put back %d files", count);
        break;
    case GP160_XFER_BUSY: snprintf(msg, size, "The GP160 is busy. Go back to its main menu and try again."); break;
    case GP160_XFER_FULL: snprintf(msg, size, "There is not enough room on the GP160: %d files were put back. Delete something and try again.", count); break;
    case -1: snprintf(msg, size, "That folder has no " EXPORT_INDEX ": it isn't a copy of the GP160's files, or one made before files could be put back."); break;
    default: snprintf(msg, size, "The files could not be put back (%d were).", count); break;
    }
}

/* Files the GP160 sends from 发送资料 go into "GP160 received" next to the firmware image. */
struct received { char dir[1024]; int failed; };

static void save_received(void *user, const gp160_file *file) {
    struct received *r = user;
    r->failed = export_file(r->dir, file) != 0;
}

/* The window title follows the link: what it is doing, then how it ended. */
static void link_title(SDL_Window *win, const gp160_link_status *now, const gp160_link_status *was, const struct received *r) {
    char name[128], title[512];
    export_utf8(now->name, name, sizeof name);
    if (now->finished != was->finished) {
        if (now->last == GP160_LINK_SENT) snprintf(title, sizeof title, "GP160 - installed %s (link install); find it under 网络 → 应用程序", name);
        else if (now->last == GP160_LINK_RECEIVED && r->failed) snprintf(title, sizeof title, "GP160 - received %s but could not save it in %s", name, r->dir);
        else if (now->last == GP160_LINK_RECEIVED) snprintf(title, sizeof title, "GP160 - received %s, saved in \"GP160 received\"", name);
        else snprintf(title, sizeof title, "GP160 - the link transfer failed");
        SDL_SetWindowTitle(win, title);
        return;
    }
    int pct = now->total ? (int)(now->done * 100 / now->total) : 0, was_pct = was->total ? (int)(was->done * 100 / was->total) : 0;
    if (now->state == was->state && pct == was_pct) return;
    switch (now->state) {
    case GP160_LINK_WAITING: SDL_SetWindowTitle(win, "GP160 - waiting in 接收资料: drop a .bin game on this window for a link install"); break;
    case GP160_LINK_QUEUED: snprintf(title, sizeof title, "GP160 - %s waits for a link install: choose 通讯 → 接收资料 on the GP160", name); SDL_SetWindowTitle(win, title); break;
    case GP160_LINK_SENDING: snprintf(title, sizeof title, "GP160 - installing %s by link, %d%%", name, pct); SDL_SetWindowTitle(win, title); break;
    case GP160_LINK_RECEIVING:
        if (now->total) snprintf(title, sizeof title, "GP160 - receiving %s, %d%%", name, pct);
        else snprintf(title, sizeof title, "GP160 - receiving a file");
        SDL_SetWindowTitle(win, title);
        break;
    default:
        if (was->state == GP160_LINK_WAITING || was->state == GP160_LINK_QUEUED) SDL_SetWindowTitle(win, "GP160");
    }
}

static void soft_key_point(int key, int *x, int *y) {
    *x = (soft_key_edge[key] + soft_key_edge[key + 1]) / 2;
    *y = GP160_LCD_HEIGHT + STRIP_ROWS / 2;
}

static int soft_key_for(SDL_Keycode k) {
    switch (k) {
    case SDLK_F1: return KEY_MENU;
    case SDLK_F2: return KEY_CARD;
    case SDLK_F3: return KEY_SPEAK;
    case SDLK_F4: return KEY_HOTKEY;
    case SDLK_PAGEUP: return KEY_PGUP;
    case SDLK_PAGEDOWN: return KEY_PGDN;
    default: return -1;
    }
}

int main(int argc, char **argv) {
    int cold = argc == 3 && !strcmp(argv[2], "--reset");
    if (argc < 2 || (argc == 3 && !cold) || argc > 3) {
        fprintf(stderr, "usage: %s IMAGE [--reset]\n", argv[0]);
        return 2;
    }
    size_t size;
    uint8_t *image = read_file(argv[1], &size);
    if (!image) { perror(argv[1]); return 1; }
    gp160 *m = gp160_create();
    if (gp160_load_ggv_image(m, image, size) != 0) {
        fprintf(stderr, "%s is not a GP160 GGV image\n", argv[1]);
        return 1;
    }
    free(image);

    char nor_path[1024], state_path[1024];
    snprintf(nor_path, sizeof nor_path, "%s.nor", argv[1]);
    snprintf(state_path, sizeof state_path, "%s.state", argv[1]);
    size_t nor_size, saved_size;
    uint8_t *nor = gp160_nor(m, &nor_size);
    int resumed = 0;
    if (!cold) {
        uint8_t *state = read_file(state_path, &saved_size);
        resumed = state && gp160_load_state(m, state, saved_size) == 0;
        free(state);
    }
    if (!resumed) {
        uint8_t *saved = read_file(nor_path, &saved_size);
        if (saved && saved_size == nor_size) memcpy(nor, saved, nor_size);
        free(saved);
        gp160_reset(m);
    }

    if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_AUDIO) != 0) { fprintf(stderr, "SDL_Init: %s\n", SDL_GetError()); return 1; }
    SDL_AudioSpec want = {0}, have;
    want.freq = AUDIO_RATE;
    want.format = AUDIO_S16SYS;
    want.channels = 1;
    want.samples = 1024;
    SDL_AudioDeviceID audio = SDL_OpenAudioDevice(NULL, 0, &want, &have, 0);
    if (audio) SDL_PauseAudioDevice(audio, 0);
    else fprintf(stderr, "no sound: %s\n", SDL_GetError());
    gp160_set_audio_rate(m, AUDIO_RATE);
    struct received received = {"", 0};
    {
        const char *slash = strrchr(argv[1], '/');
        int len = slash ? (int)(slash - argv[1] + 1) : 0;
        snprintf(received.dir, sizeof received.dir, "%.*sGP160 received", len, argv[1]);
    }
    gp160_set_link_receiver(m, save_received, &received);
    gp160_link_status link, link_was;
    gp160_get_link_status(m, &link_was);
    SDL_Window *win = SDL_CreateWindow("GP160", SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED, WIN_W, WIN_H, SDL_WINDOW_ALLOW_HIGHDPI);
    SDL_Renderer *ren = SDL_CreateRenderer(win, -1, SDL_RENDERER_ACCELERATED | SDL_RENDERER_PRESENTVSYNC);
    SDL_RenderSetLogicalSize(ren, WIN_W, WIN_H);
    SDL_Texture *tex = SDL_CreateTexture(ren, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STREAMING, GP160_LCD_WIDTH, GP160_LCD_HEIGHT);

    uint8_t pixels[GP160_LCD_WIDTH * GP160_LCD_HEIGHT];
    uint32_t argb[GP160_LCD_WIDTH * GP160_LCD_HEIGHT];
    int16_t samples[4096];
    int running = 1, fast = 0, mouse_down = 0, key_touch = -1;
    uint64_t last = SDL_GetPerformanceCounter();
    double freq = (double)SDL_GetPerformanceFrequency();
    double cycle_debt = 0;

    while (running) {
        SDL_Event e;
        while (SDL_PollEvent(&e)) {
            switch (e.type) {
            case SDL_QUIT: running = 0; break;
            case SDL_DROPFILE: {
                struct stat st;
                if (stat(e.drop.file, &st) == 0 && S_ISDIR(st.st_mode)) {
                    char msg[512];
                    restore_files(m, e.drop.file, msg, sizeof msg);
                    if (!strncmp(msg, "GP160 - ", 8)) SDL_SetWindowTitle(win, msg);
                    else SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_WARNING, "GP160", msg, win);
                    SDL_free(e.drop.file);
                    last = SDL_GetPerformanceCounter();
                    break;
                }
                const char *error = install(m, e.drop.file);
                if (error) {
                    SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_WARNING, "GP160", error, win);
                } else {
                    gp160_get_link_status(m, &link);
                    if (link.state == GP160_LINK_IDLE) { /* a direct install; a link install shows its own title */
                        const char *name = strrchr(e.drop.file, '/');
                        char title[512];
                        snprintf(title, sizeof title, "GP160 - installed %s (direct install)", name ? name + 1 : e.drop.file);
                        SDL_SetWindowTitle(win, title);
                    }
                }
                SDL_free(e.drop.file);
                last = SDL_GetPerformanceCounter(); /* don't count the install as emulated time */
                break;
            }
            case SDL_MOUSEBUTTONDOWN:
            case SDL_MOUSEBUTTONUP:
            case SDL_MOUSEMOTION: {
                int x = (e.type == SDL_MOUSEMOTION ? e.motion.x : e.button.x) / SCALE;
                int y = (e.type == SDL_MOUSEMOTION ? e.motion.y : e.button.y) / SCALE;
                if (e.type == SDL_MOUSEBUTTONDOWN && e.button.button == SDL_BUTTON_LEFT) mouse_down = 1;
                if (e.type == SDL_MOUSEBUTTONUP && e.button.button == SDL_BUTTON_LEFT) mouse_down = 0;
                if (e.type != SDL_MOUSEMOTION || mouse_down) gp160_touch(m, mouse_down, x, y);
                break;
            }
            case SDL_KEYDOWN:
            case SDL_KEYUP: {
                int down = e.type == SDL_KEYDOWN;
                SDL_Keycode k = e.key.keysym.sym;
                if (k == SDLK_TAB) { fast = down; break; }
                if (k == SDLK_F5) {
                    if (down && !e.key.repeat) {
                        char msg[512];
                        if (copy_files_out(m, argv[1], msg, sizeof msg) == 0) SDL_SetWindowTitle(win, msg);
                        else SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_WARNING, "GP160", msg, win);
                        last = SDL_GetPerformanceCounter();
                    }
                    break;
                }
                int side = k == SDLK_RETURN ? GP160_KEY_CONFIRM : k == SDLK_ESCAPE ? GP160_KEY_CANCEL
                         : k == SDLK_UP ? GP160_KEY_UP : k == SDLK_DOWN ? GP160_KEY_DOWN : -1;
                if (e.key.repeat && (side >= 0 || k == SDLK_F12)) break;
                if (k == SDLK_F12) { gp160_power_key(m, down); break; }
                if (side >= 0) { gp160_key(m, side, down); break; }
                int sk = soft_key_for(k);
                if (sk >= 0 && !e.key.repeat && !mouse_down) {
                    int x, y;
                    soft_key_point(sk, &x, &y);
                    if (down) { gp160_touch(m, 1, x, y); key_touch = sk; }
                    else if (key_touch == sk) { gp160_touch(m, 0, x, y); key_touch = -1; }
                }
                break;
            }
            }
        }

        /* Run the emulated time that has passed (capped so a stall does not cause a burst). */
        uint64_t now = SDL_GetPerformanceCounter();
        double dt = (now - last) / freq;
        last = now;
        if (dt > 0.1) dt = 0.1;
        /* Link transfers run at fast-forward speed: the real line was slow. */
        int busy = link_was.state == GP160_LINK_SENDING || link_was.state == GP160_LINK_RECEIVING;
        cycle_debt += dt * GP160_CPU_HZ * (fast || busy ? 8 : 1);
        uint32_t cycles = (uint32_t)cycle_debt;
        cycle_debt -= cycles;
        struct timespec host; /* the GP160's clock keeps real time, whatever the speed */
        timespec_get(&host, TIME_UTC);
        gp160_sync_clock(m, (double)host.tv_sec + host.tv_nsec / 1e9);
        gp160_run_cycles(m, cycles);
        gp160_get_link_status(m, &link);
        link_title(win, &link, &link_was, &received);
        link_was = link;

        /* Queue the sound. When fast-forwarding, or if the queue has grown, drop it rather than lag behind. */
        size_t n;
        while ((n = gp160_read_audio(m, samples, sizeof samples / sizeof samples[0])) > 0)
            if (audio && !fast && !busy && SDL_GetQueuedAudioSize(audio) < AUDIO_MAX_QUEUED * sizeof samples[0])
                SDL_QueueAudio(audio, samples, (Uint32)(n * sizeof samples[0]));

        int on = gp160_get_lcd(m, pixels);
        for (int i = 0; i < GP160_LCD_WIDTH * GP160_LCD_HEIGHT; i++)
            argb[i] = (on && pixels[i]) ? 0xFF202818u : 0xFF9CB46Au;
        SDL_UpdateTexture(tex, NULL, argb, GP160_LCD_WIDTH * 4);

        SDL_SetRenderDrawColor(ren, 0x60, 0x6C, 0x48, 0xFF);
        SDL_RenderClear(ren);
        SDL_Rect lcd = {0, 0, WIN_W, GP160_LCD_HEIGHT * SCALE};
        SDL_RenderCopy(ren, tex, NULL, &lcd);
        /* Soft-key strip: outline each cell; highlight the one being pressed from the keyboard. */
        for (int k = 0; k < SOFT_KEYS; k++) {
            int w = soft_key_edge[k + 1] - soft_key_edge[k];
            SDL_Rect cell = {soft_key_edge[k] * SCALE + 1, GP160_LCD_HEIGHT * SCALE + 1, w * SCALE - 2, STRIP_ROWS * SCALE - 2};
            if (k == key_touch) { SDL_SetRenderDrawColor(ren, 0x30, 0x38, 0x20, 0xFF); SDL_RenderFillRect(ren, &cell); }
            SDL_SetRenderDrawColor(ren, 0x9C, 0xB4, 0x6A, 0xFF);
            SDL_RenderDrawRect(ren, &cell);
        }
        SDL_RenderPresent(ren);
    }

    FILE *f = fopen(nor_path, "wb");
    if (f) { fwrite(nor, 1, nor_size, f); fclose(f); }
    size_t state_size = gp160_state_size(m);
    uint8_t *state = malloc(state_size);
    if (state && gp160_save_state(m, state, state_size) == 0 && (f = fopen(state_path, "wb"))) {
        fwrite(state, 1, state_size, f);
        fclose(f);
    }
    free(state);

    if (audio) SDL_CloseAudioDevice(audio);
    SDL_DestroyTexture(tex);
    SDL_DestroyRenderer(ren);
    SDL_DestroyWindow(win);
    SDL_Quit();
    gp160_destroy(m);
    return 0;
}
