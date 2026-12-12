/*
 * GMUD's 2D world: the map bank (the game's fourth) found in the flash, its rooms and doors, and
 * walks over them found breadth first.
 */
#include "gmud_world.h"

#include <stdlib.h>
#include <string.h>

#define PAGE 0x8000u
#define PAGES 32u
/* The map bank: from byte 7, word offsets (from $4000) to its records. Record 0 is the door table
   (6 bytes: a word, the room as a word, x, y), record 1 the NPC table (3 bytes: a picture word, the
   NPC number), records 2 on the rooms: width, height, 00 00, picture words, the name at +18, then
   width x height tile words at +34. */
#define RECORDS_AT 7
#define NAME_AT 18
#define TILES_AT 34
#define DOOR_BYTES 6
#define NPC_BYTES 3
/* A tile word's kind is in bits 10-12 and its table entry in the low byte; the bits above are
   drawing flags. */
#define TILE_WORD 0x1FFF
#define AVOID_MAX 16

/* The flash's file table, which says which 4 KiB blocks are in use (as gmud.c reads it). */
#define BLOCK 0x1000u
#define BLOCKS 256u
#define BLOCK_IN_USE 0x5E
static size_t block_at(unsigned n) { return (n >> 3) * PAGE + ((n & 7) ^ 4) * BLOCK; }

struct gmud_world {
    uint8_t bank[PAGE];   /* the map bank as the CPU sees it from $4000 */
    uint16_t record[2 + GMUD_WORLD_MAX_ROOMS];
    int rooms;
    unsigned base[GMUD_WORLD_MAX_ROOMS + 1]; /* each room's first place number in the searches */
    int32_t *came_from;   /* for each place: the place a search reached it from (-1 not yet) */
    uint8_t *came_dir;    /* and the step that did it: direction, + 4 through a door */
    int32_t *queue;
    gmud_place avoid[AVOID_MAX];
    int avoids;
};

static const int8_t dx[4] = {-1, 1, 0, 0}, dy[4] = {0, 0, -1, 1}; /* GMUD_LEFT ... GMUD_DOWN */

static unsigned word(const uint8_t *b, unsigned at) { return b[at] | b[at + 1] << 8; }

/* A 32 KiB page of the flash as the CPU sees it at $4000-$BFFF: the halves swapped. */
static void cpu_view(const uint8_t *flash, unsigned page, uint8_t *out) {
    memcpy(out, flash + page * PAGE + 0x4000, 0x4000);
    memcpy(out + 0x4000, flash + page * PAGE, 0x4000);
}

/* Read a candidate map bank's records; returns how many rooms, or 0 if it isn't one. */
static int read_records(gmud_world *w) {
    int n = 0;
    for (unsigned at = RECORDS_AT; n < 2 + GMUD_WORLD_MAX_ROOMS && at + 1 < PAGE; at += 2, n++) {
        unsigned o = word(w->bank, at);
        if (n && o <= w->record[n - 1]) break;
        if (o + TILES_AT >= PAGE) return 0;
        w->record[n] = (uint16_t)o;
    }
    if (n < 3) return 0;
    /* The first room is home, 家中. */
    static const uint8_t home[5] = {0xBC, 0xD2, 0xD6, 0xD0, 0};
    if (memcmp(w->bank + w->record[2] + NAME_AT, home, sizeof home)) return 0;
    for (int r = 2; r < n; r++) {
        const uint8_t *room = w->bank + w->record[r];
        if (!room[0] || !room[1] || w->record[r] + TILES_AT + 2u * room[0] * room[1] > PAGE) return 0;
    }
    return n - 2;
}

/* Whether the flash's file table has a page's first block in use (1 if there is no table). */
static int page_in_use(const uint8_t *flash, unsigned page) {
    int tables = 0;
    for (unsigned t = 0; t < BLOCKS; t++) {
        const uint8_t *table = flash + block_at(t);
        if (memcmp(table, "WQXFlashSX", 10)) continue;
        tables++;
        if (table[16 + 4 * (page * 8) + 1] == BLOCK_IN_USE) return 1;
    }
    return !tables;
}

gmud_world *gmud_world_create(const uint8_t *flash, size_t size) {
    if (size < PAGES * PAGE) return NULL;
    gmud_world *w = calloc(1, sizeof *w);
    if (!w) return NULL;
    /* An old copy of the game can linger in blocks no longer in use: take one in use. */
    int found = -1;
    for (unsigned page = 0; page < PAGES && found < 0; page++) {
        cpu_view(flash, page, w->bank);
        if (read_records(w) && page_in_use(flash, page)) found = (int)page;
    }
    if (found < 0) { free(w); return NULL; }
    cpu_view(flash, (unsigned)found, w->bank);
    w->rooms = read_records(w);
    for (int r = 0; r < w->rooms; r++) {
        const uint8_t *room = w->bank + w->record[2 + r];
        w->base[r + 1] = w->base[r] + room[0] * room[1];
    }
    unsigned places = w->base[w->rooms];
    w->came_from = malloc(places * sizeof *w->came_from);
    w->came_dir = malloc(places);
    w->queue = malloc(places * sizeof *w->queue);
    if (!w->came_from || !w->came_dir || !w->queue) { gmud_world_destroy(w); return NULL; }
    return w;
}

void gmud_world_destroy(gmud_world *w) {
    if (!w) return;
    free(w->came_from);
    free(w->came_dir);
    free(w->queue);
    free(w);
}

int gmud_world_rooms(const gmud_world *w) { return w->rooms; }

int gmud_world_room(const gmud_world *w, int room, int *width, int *height, char name[17]) {
    if (room < 0 || room >= w->rooms) return -1;
    const uint8_t *r = w->bank + w->record[2 + room];
    if (width) *width = r[0];
    if (height) *height = r[1];
    if (name) {
        memcpy(name, r + NAME_AT, 16);
        name[16] = 0;
    }
    return 0;
}

int gmud_world_tile(const gmud_world *w, int room, int x, int y, int *number) {
    if (room < 0 || room >= w->rooms) return GMUD_TILE_NONE;
    const uint8_t *r = w->bank + w->record[2 + room];
    if (x < 0 || y < 0 || x >= r[0] || y >= r[1]) return GMUD_TILE_NONE;
    unsigned t = word(r, TILES_AT + 2u * (unsigned)(y * r[0] + x)) & TILE_WORD;
    int kind = (int)(t >> 10) & 7, entry = (int)(t & 0xFF);
    if (kind > GMUD_TILE_NPC) return GMUD_TILE_OBJECT; /* not seen in the game: blocks, as objects do */
    if (number) *number = kind == GMUD_TILE_NPC ? w->bank[w->record[1] + NPC_BYTES * entry + 2] : entry;
    return kind;
}

int gmud_world_door(const gmud_world *w, int room, int x, int y, gmud_place *to) {
    int entry;
    if (gmud_world_tile(w, room, x, y, &entry) != GMUD_TILE_DOOR) return -1;
    const uint8_t *e = w->bank + w->record[0] + DOOR_BYTES * (unsigned)entry;
    *to = (gmud_place){(uint8_t)word(e, 2), e[4], e[5]};
    return to->room < w->rooms ? 0 : -1;
}

int gmud_world_find_npc(const gmud_world *w, int number, gmud_place *at) {
    for (int room = 0; room < w->rooms; room++) {
        int width, height, n;
        gmud_world_room(w, room, &width, &height, NULL);
        for (int y = 0; y < height; y++)
            for (int x = 0; x < width; x++)
                if (gmud_world_tile(w, room, x, y, &n) == GMUD_TILE_NPC && n == number) {
                    *at = (gmud_place){(uint8_t)room, (uint8_t)x, (uint8_t)y};
                    return 0;
                }
    }
    return -1;
}

void gmud_world_avoid(gmud_world *w, gmud_place place) {
    if (w->avoids < AVOID_MAX) w->avoid[w->avoids++] = place;
}

void gmud_world_clear_avoided(gmud_world *w) { w->avoids = 0; }

static int same(gmud_place a, gmud_place b) { return a.room == b.room && a.x == b.x && a.y == b.y; }

static int avoided(const gmud_world *w, gmud_place p) {
    for (int i = 0; i < w->avoids; i++)
        if (same(w->avoid[i], p)) return 1;
    return 0;
}

static int32_t place_number(const gmud_world *w, gmud_place p) {
    int width;
    gmud_world_room(w, p.room, &width, NULL, NULL);
    return (int32_t)(w->base[p.room] + (unsigned)(p.y * width + p.x));
}

static gmud_place place_at(const gmud_world *w, int32_t n) {
    int room = 0, width;
    while (room + 1 < w->rooms && w->base[room + 1] <= (unsigned)n) room++;
    gmud_world_room(w, room, &width, NULL, NULL);
    unsigned i = (unsigned)n - w->base[room];
    return (gmud_place){(uint8_t)room, (uint8_t)(i % (unsigned)width), (uint8_t)(i / (unsigned)width)};
}

int gmud_world_route(gmud_world *w, gmud_place from, const gmud_place *goals, int n, gmud_step *steps, int max) {
    if (gmud_world_tile(w, from.room, from.x, from.y, NULL) == GMUD_TILE_NONE) return -1;
    for (int g = 0; g < n; g++)
        if (same(from, goals[g])) return 0;
    unsigned places = w->base[w->rooms];
    for (unsigned i = 0; i < places; i++) w->came_from[i] = -1;
    int32_t start = place_number(w, from), found = -1;
    unsigned head = 0, tail = 0;
    w->came_from[start] = start;
    w->queue[tail++] = start;
    while (head < tail && found < 0) {
        int32_t s = w->queue[head++];
        gmud_place p = place_at(w, s);
        for (int d = 0; d < 4 && found < 0; d++) {
            gmud_place next = {p.room, (uint8_t)(p.x + dx[d]), (uint8_t)(p.y + dy[d])};
            int kind = gmud_world_tile(w, p.room, p.x + dx[d], p.y + dy[d], NULL), door = 0;
            if (avoided(w, next)) continue;
            if (kind == GMUD_TILE_DOOR) {
                if (gmud_world_door(w, p.room, next.x, next.y, &next)) continue;
                door = 1;
            } else if (kind != GMUD_TILE_FLOOR) {
                continue;
            }
            int32_t k = place_number(w, next);
            if (w->came_from[k] >= 0) continue;
            w->came_from[k] = s;
            w->came_dir[k] = (uint8_t)(d + 4 * door);
            w->queue[tail++] = k;
            for (int g = 0; g < n; g++)
                if (same(next, goals[g])) found = k;
        }
    }
    if (found < 0) return -1;
    /* Walk back from the goal, then hand out the first steps. */
    int length = 0;
    for (int32_t k = found; k != start; k = w->came_from[k]) w->queue[length++] = k;
    for (int i = 0; i < length && i < max; i++) {
        int32_t k = w->queue[length - 1 - i];
        steps[i].to = place_at(w, k);
        steps[i].dir = w->came_dir[k] & 3;
        steps[i].door = w->came_dir[k] >> 2;
    }
    return length;
}
