/*
 * GMUD's 2D world, read from the game in the GP160's flash: its rooms, the doors between them, the
 * NPCs standing in them, and the shortest walk from one place to another. GMUD.md ("The 2D world")
 * describes the map bank and how walking works; tools/gmud_walk.py does the same on the desktop.
 */
#ifndef GMUD_WORLD_H
#define GMUD_WORLD_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define GMUD_WORLD_MAX_ROOMS 64

/* A tile in a room. Rooms are numbered as the game numbers them (0 家中). */
typedef struct gmud_place {
    uint8_t room, x, y;
} gmud_place;

typedef struct gmud_world gmud_world;

/* Find GMUD in the flash (gp160_nor) and read its world; NULL when there is no GMUD there. */
gmud_world *gmud_world_create(const uint8_t *flash, size_t size);
void gmud_world_destroy(gmud_world *w);

int gmud_world_rooms(const gmud_world *w);
/* A room's size and name (GB2312); returns 0, or -1 for no such room. */
int gmud_world_room(const gmud_world *w, int room, int *width, int *height, char name[17]);

/* What a tile is. The step check (the game's second bank, $5248) lets the character onto floor
   and doors only. For an NPC tile *number is the NPC's number (room objects such as the broom are
   NPCs from $C8 on); for a door, its entry in the door table. */
enum { GMUD_TILE_NONE = -1, GMUD_TILE_FLOOR, GMUD_TILE_OBJECT, GMUD_TILE_DOOR, GMUD_TILE_NPC };
int gmud_world_tile(const gmud_world *w, int room, int x, int y, int *number);
/* Where stepping onto a door tile puts the character; returns 0, or -1 if it is no door. */
int gmud_world_door(const gmud_world *w, int room, int x, int y, gmud_place *to);
/* Where an NPC stands; returns 0, or -1 if no room has them. */
int gmud_world_find_npc(const gmud_world *w, int number, gmud_place *at);

/* Places the walk must keep off, such as where something stands that the map doesn't show (捕快's
   villain) or a tile the character couldn't reach. Up to 16; clearing forgets them all. */
void gmud_world_avoid(gmud_world *w, gmud_place place);
void gmud_world_clear_avoided(gmud_world *w);

/* One step of a walk: the direction taken and where it led, which for a step onto a door is the
   door's other end. */
enum { GMUD_LEFT, GMUD_RIGHT, GMUD_UP, GMUD_DOWN };
typedef struct gmud_step {
    gmud_place to;
    uint8_t dir;
    uint8_t door;  /* the step went onto a door tile (one step in the direction from where it was) */
} gmud_step;

/* The fewest steps from a place to the nearest of n goals. Fills steps with up to max of them,
   the first first, and returns how many the whole walk takes (0 when already at a goal), or -1
   when there is no way. */
int gmud_world_route(gmud_world *w, gmud_place from, const gmud_place *goals, int n, gmud_step *steps, int max);

#ifdef __cplusplus
}
#endif

#endif
