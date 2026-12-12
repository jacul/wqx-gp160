/*
 * The character in GMUD's save (英雄坛说, the one game that saves), for frontends that let the
 * player change it. tools/gmud_save.py does the same for files and describes the save. GMUD
 * reads its save only when it starts and a running game saves over it, so changes to the save are
 * for when it isn't running; things carried, which the save doesn't hold, are the other way round.
 */
#ifndef GMUD_H
#define GMUD_H

#include "gp160.h"

#ifdef __cplusplus
extern "C" {
#endif

/* The stats that can be changed. */
enum {
    GMUD_STRENGTH, GMUD_AGILITY, GMUD_INSIGHT, GMUD_CONSTITUTION, GMUD_LOOKS, /* 膂力 敏捷 悟性 根骨 容貌 */
    GMUD_HP, GMUD_HP_MAX,       /* 生命 */
    GMUD_FORCE, GMUD_FORCE_MAX, /* 内力 */
    GMUD_MANA, GMUD_MANA_MAX,   /* 法力, which the game shows only for 茅山派 */
    GMUD_FOOD, GMUD_FOOD_MAX,   /* 食物 */
    GMUD_WATER, GMUD_WATER_MAX, /* 饮水 */
    GMUD_EXP, GMUD_POTENTIAL, GMUD_MONEY, /* 经验 潜能 金钱 */
    GMUD_AGE,
    GMUD_FORTUNE,               /* 福缘, which the game never shows: 顾炎武's tasks are rolled from it */
    GMUD_STATS
};
#define GMUD_ATTRIBUTES 5 /* the first five: one byte each, raised by skills */
#define GMUD_MOUNT_MAO 8  /* 茅山派 */

/* A skill the character has: its number in the game's list of 54 (0 基本内功 ... 53 灵通心诀) and
   its level, 1 and up. */
typedef struct gmud_skill {
    uint8_t number, level;
} gmud_skill;
#define GMUD_SKILL_NUMBERS 54
#define GMUD_MAX_SKILLS 20

typedef struct gmud_character {
    char name[9];               /* GB2312 */
    int sect;                   /* 门派: 0 普通百姓, 1 八卦门, 2 花间派, 3 红莲教, 4 尹贺谷, 5 太极门, 6 雪山剑派, 7 兽王派, 8 茅山派 */
    int female;
    uint32_t stat[GMUD_STATS];  /* the attributes as the character was made */
    uint8_t raised[GMUD_ATTRIBUTES]; /* what the game adds to each attribute for a basic skill */
    uint32_t hp_most;           /* the most 生命 can be: it grows with the 内力 limit and with age up to 25 */
    int skills;                 /* how many skills, up to GMUD_MAX_SKILLS */
    gmud_skill skill[GMUD_MAX_SKILLS];
} gmud_character;

/* Read the character from the GP160's flash (gp160_nor). Returns 0, or -1 if the flash holds no
   save the game would take. */
int gmud_read(const uint8_t *flash, size_t size, gmud_character *out);

/* Keeping a save and putting it back. gmud_get_save copies the save out of the flash as the game
   stored it, and gmud_read_save reads the character in such a copy; both return 0, or -1 when
   there is no save the game would take. gmud_put_save makes a copy GMUD's save again, in place of
   any the GP160 has, through the firmware's own file functions as gp160_put_file does, and
   returns a GP160_XFER_ code (FAILED too for bytes that are no save). */
#define GMUD_SAVE_SIZE 276
int gmud_get_save(const uint8_t *flash, size_t size, uint8_t save[GMUD_SAVE_SIZE]);
int gmud_read_save(const uint8_t save[GMUD_SAVE_SIZE], gmud_character *out);
int gmud_put_save(gp160 *m, const uint8_t save[GMUD_SAVE_SIZE]);

/* Set the stats that differ from the save's, make the skills the ones given, and write the save
   back where it lies. Each stat is held to what its place in the save can take, and 生命 to what
   the game allows. The skills the character keeps stay in the save's order, a changed level
   starting its progress again, and new ones follow in the order given; one left out or given
   level 0 is taken away, and so is no longer the skill in use. The game works some values out
   again whenever it loads, and so does this, so read the character again to see what came of it.
   Returns 0, or -1 if there is no save. */
int gmud_write(uint8_t *flash, size_t size, const gmud_character *want);

/*
 * Things carried. GMUD doesn't save them: every start of the game hands out the same few again.
 * So these work on the game while it runs, in the GP160's memory, and what they change lasts
 * until GMUD next starts (a save state keeps it). The game has 20 places, each an item's number
 * (1-91 in the game's list) and how many; food and medicine stack in one place, anything else
 * takes a place each. An item worn or wielded has its number's top bit set and its bonuses added
 * to the character, so these leave worn things as they are.
 */
#define GMUD_ITEM_NUMBERS 92
#define GMUD_MAX_ITEMS 20
#define GMUD_OWN_WEAPON 0x4D /* items the game names from the save, not its list: never added here */
#define GMUD_OWN_ARMOUR 0x4E
enum { GMUD_FOOD_ITEM, GMUD_MEDICINE, GMUD_WEAPON, GMUD_ARMOUR, GMUD_BOOK, GMUD_OTHER_ITEM };

typedef struct gmud_item {
    uint8_t number, count;
    uint8_t worn; /* worn or wielded: shown, never changed here */
} gmud_item;

/* An item's kind (GMUD_FOOD_ITEM ...), or -1 for a number outside the game's list. The game shows
   books and other things together, under 其它. */
int gmud_item_kind(unsigned number);

/* What an item does, from the game's table. Food and drink fill 食物 and 饮水; medicine heals 生命 or
   raises the 内力 limit; a weapon wielded and armour worn add their numbers to the character's
   fighting values (攻击 for a weapon, 防御 for armour, and to both kinds 命中 and 闪避, which can be
   less than 0). Anything else does nothing by itself. Returns -1 for a number outside the list. */
typedef struct gmud_item_stats {
    int kind;      /* GMUD_FOOD_ITEM ... */
    int weapon;    /* for a weapon: 1 刀, 6 剑, 7 杖, 9 鞭 (as the skills' table has them); else 0 */
    int attack, defense, hit, dodge;
    int food, water, hp, force_max;
} gmud_item_stats;
int gmud_item_info(unsigned number, gmud_item_stats *out);

/* Whether GMUD is what the GP160 runs. The game can only be left by its own quit (its soft keys
   and the power key are game keys), and quitting wipes the character from memory, so the
   character's mark there says it runs. */
int gmud_running(gp160 *m);

/* The things carried, place by place, into out; returns how many, or -1 when GMUD isn't running. */
int gmud_get_items(gp160 *m, gmud_item out[GMUD_MAX_ITEMS]);

/* Make what is carried, besides anything worn, the items given: each a number and how many in all
   (worn pieces don't count). Places already held keep their order and new ones follow in the
   order given; food and medicine go in one place of up to 255 (the game counts one more past 255
   as none), anything else one place each. Numbers outside the list, the GMUD_OWN_ ones (kept only
   if already there and still wanted) and whatever finds no free place are left out. Returns how
   many places are used, or -1 when GMUD isn't running. */
int gmud_set_items(gp160 *m, const gmud_item *want, int n);

/*
 * The weapon and armour of the character's own (GMUD_OWN_WEAPON, GMUD_OWN_ARMOUR), which the game
 * names from the save. A weapon of one's own is made at 干匠's forge, which only the copy of the
 * game that tools/gmud_gold.py writes has, and only that copy adds its bonuses when it is
 * wielded: the game as it came names the item and leaves it at that.
 */
typedef struct gmud_own_item {
    char name[9];   /* GB2312; "" while it has none */
    int weapon;     /* the weapon's kind: 1 刀, 6 剑, 7 杖, 9 鞭 (0 for the armour) */
    int level;      /* how many times the forge has upgraded it */
    int attack, hit, dodge, poison; /* what wielding it adds: 攻击, 命中, 闪避, and the 毒 its blows leave */
    int attribute;  /* the attribute wielding it raises (GMUD_STRENGTH ...), or -1 */
    int raise;      /* and by how much */
    int bonuses;    /* 1 when the game in the flash is gmud_gold.py's, which adds the above */
} gmud_own_item;

/* Fill out for item number (GMUD_OWN_WEAPON or GMUD_OWN_ARMOUR) from the running game's memory;
   the bonuses are 0 unless the game adds them. Returns 0, or -1 for another number or when GMUD
   isn't running. */
int gmud_get_own_item(gp160 *m, unsigned number, gmud_own_item *out);

/* Which version of tools/gmud_gold.py made the GMUD in the flash (it leaves a mark there), or 0
   for the game as it came. */
int gmud_gold_version(const uint8_t *flash, size_t size);

/*
 * Play time, in the running game. GMUD counts it in ticks, about 44 a minute, and keeps it in the
 * save: the age follows it (a year for 43,200 ticks) and so do the tasks' timers, which is what
 * passing time here is for. A save made afterwards keeps the time passed.
 */
#define GMUD_TICKS_PER_MINUTE 44
/* The play time into ticks; returns 0, or -1 when GMUD isn't running. */
int gmud_get_play_time(gp160 *m, uint32_t *ticks);
/* Move the play time on by ticks, as if that much had been played; returns 0, or -1 when GMUD
   isn't running. */
int gmud_pass_time(gp160 *m, uint32_t ticks);

/* A stat (GMUD_STRENGTH ...) of the character in the running game, as it is now: the attributes
   with what skills add. Returns 0, or -1 when GMUD isn't running. */
int gmud_get_stat(gp160 *m, int stat, uint32_t *value);

/* 捕快's bounty, which the game holds only while it runs. One is given at a time, and runs out
   GMUD_BOUNTY_TICKS after being given if the villain isn't killed: asking 捕快 again then gives a
   new one a level lower (not under 1). After a kill he gives the next, a level higher, once
   GMUD_BOUNTY_REST ticks have passed since the last was given. */
#define GMUD_BOUNTY_TICKS 1200
#define GMUD_BOUNTY_REST 300
enum { GMUD_BOUNTY_NONE, GMUD_BOUNTY_RUNNING, GMUD_BOUNTY_RAN_OUT, GMUD_BOUNTY_KILLED };
typedef struct gmud_bounty {
    int state;          /* GMUD_BOUNTY_NONE ... */
    char name[5];       /* the villain's, GB2312: 孙五, 王八 ... */
    int level;          /* 1-10 */
    uint32_t given;     /* the play time it was given at */
    uint32_t reward;    /* paid on the kill as 经验, with a quarter of it as 潜能 */
} gmud_bounty;
/* Fill out from the running game's memory; returns 0, or -1 when GMUD isn't running. */
int gmud_get_bounty(gp160 *m, gmud_bounty *out);

/* The tasks 顾炎武 pays for, which the game also holds only while it runs: 村长's (visit someone),
   中年妇人's (bring something) and 平一指's (defeat someone), one of each at a time. A task's worth
   is rolled as it is given: a random amount below 福缘 and another below 悟性, or from 200 on,
   200 and the 福缘 part again. Once a task is reported to its giver, 顾炎武 adds up the worth of
   every task that counts and pays three times that, 70% of the time as 经验, otherwise half of it
   as 潜能. A task counts while its stamp is under GMUD_TASK_WINDOW ticks old, whether reported
   or not: the time of the report, or for one not yet reported whatever the stamp was copied from
   as it was given, usually far ahead (see GMUD.md). A claim also leaves a paid task's worth and
   stamp behind, so it can count again. */
#define GMUD_TASKS 3
#define GMUD_TASK_WINDOW 1200
enum { GMUD_TASK_VISIT, GMUD_TASK_BRING, GMUD_TASK_DEFEAT }; /* 村长's, 中年妇人's, 平一指's */
enum { GMUD_TASK_NONE, GMUD_TASK_GIVEN, GMUD_TASK_DONE, GMUD_TASK_REPORTED };
typedef struct gmud_task {
    int state;                /* GMUD_TASK_NONE ... */
    int target;               /* while given: the NPC to visit or defeat, or the item to bring */
    uint32_t worth;           /* what it adds to a claim, before the tripling */
    int counts;               /* whether 顾炎武 would add it now (also for a task already paid) */
    uint32_t counts_until;    /* the play time it counts up to */
} gmud_task;
typedef struct gmud_tasks {
    gmud_task task[GMUD_TASKS];
    int fortune, insight;     /* 福缘 and 悟性 now, which a new task's worth is rolled from */
    int claimable;            /* a task has been reported, so 顾炎武 pays */
    uint32_t claim;           /* what he would pay now: three times the worth of the tasks that count */
} gmud_tasks;
/* Fill out from the running game's memory; returns 0, or -1 when GMUD isn't running. */
int gmud_get_tasks(gp160 *m, gmud_tasks *out);

/* An NPC's name (GB2312) from the GMUD part of the GP160's mask ROM, for a task's target; returns
   0, or -1 for a number with no name or without the firmware image. */
int gmud_npc_name(gp160 *m, unsigned number, char name[13]);

/* An item's name (GB2312) from the game in the GP160's flash, for 中年妇人's task; returns 0, or -1
   for a number outside the game's list or when the flash holds no GMUD. The character's own
   weapon and armour (GMUD_OWN_WEAPON, GMUD_OWN_ARMOUR) are named by gmud_get_own_item instead. */
int gmud_item_name(gp160 *m, unsigned number, char name[13]);

#ifdef __cplusplus
}
#endif

#endif
