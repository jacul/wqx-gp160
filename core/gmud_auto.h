/*
 * GMUD playing itself, for views that show the game with nobody playing it: a widget, a screen
 * saver. A player answers the game as a person would, tapping the map and turning and pressing the
 * dial at a person's pace, and reads the game's memory to know where the character is and what is
 * on the screen. It never writes to the game's memory, so what happens is what a person playing
 * the same way would see.
 *
 * It does the side quests that need no fighting: 村长's visits and 中年妇人's errands, collecting
 * 顾炎武's reward for them (he pays for 平一指's task too, so it takes that and leaves it, being a
 * fight); 老婆婆's chores while she still asks; the trades that need no fight
 * (小顽童's 老花镜, 老裁缝's 精制布衣, 厨师's 菜刀, 食野太郎's 惊天刀谱, 荷西's 青锋剑). Along the way
 * it buys what they take, fishes, eats and drinks before 食物 and 饮水 run out, and sells fish when
 * money runs short.
 */
#ifndef GMUD_AUTO_H
#define GMUD_AUTO_H

#include "gp160.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct gmud_auto gmud_auto;

/* Start playing the GMUD that m runs (from a save state, say), with seed for the player's own
   choices, such as how long it looks at a message. Returns NULL when GMUD isn't running or its
   world can't be read from the flash. The machine stays the caller's; run it with gmud_auto_run
   while this plays. */
gmud_auto *gmud_auto_create(gp160 *m, uint32_t seed);
void gmud_auto_destroy(gmud_auto *a);

/* Run the machine for a number of CPU cycles (GP160_CPU_HZ a second), playing as it goes. */
void gmud_auto_run(gmud_auto *a, uint32_t cycles);

/* What the player is about, for a caption. */
enum {
    GMUD_DOING_NOTHING,
    GMUD_DOING_TAKE_TASK, /* going to 村长 or 中年妇人 for a task */
    GMUD_DOING_VISIT,     /* going to the one 村长 said to visit */
    GMUD_DOING_REPORT,    /* back to 村长 to say it's done */
    GMUD_DOING_CLAIM,     /* to 顾炎武 for the reward */
    GMUD_DOING_STUCK,     /* can't get where it wants to go */
    GMUD_DOING_HAND_IN,   /* bringing 中年妇人 the item she asked for */
    GMUD_DOING_BUY,       /* to a shop to buy the item */
    GMUD_DOING_SELL,      /* to 葛朗台 to sell the item */
    GMUD_DOING_TRADE,     /* to someone who swaps the item for what they want */
    GMUD_DOING_CHORE,     /* asking 老婆婆 for a chore, or doing it */
    GMUD_DOING_EAT,       /* eating the item */
    GMUD_DOING_DRINK,     /* drinking at the well */
    GMUD_DOING_WEAR,      /* putting the item on (the 钓杆, to fish) */
    GMUD_DOING_FISH,      /* fishing in the pond */
};
typedef struct gmud_auto_status {
    int doing;
    char who[13];    /* the NPC it is going to, or for a chore 老婆婆 (GB2312); "" for none, or the well */
    char item[13];   /* the item it is about (GB2312), "" for none */
    char where[17];  /* the room the character is in (GB2312) */
    uint32_t tasks;  /* tasks done and paid for since it started */
} gmud_auto_status;
void gmud_auto_get_status(const gmud_auto *a, gmud_auto_status *out);

/* A line of text for each thing that happens (with GB2312 names in it), for a log. */
typedef void (*gmud_auto_log_fn)(void *user, const char *line);
void gmud_auto_set_log(gmud_auto *a, gmud_auto_log_fn fn, void *user);

#ifdef __cplusplus
}
#endif

#endif
