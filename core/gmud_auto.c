/*
 * GMUD playing itself. Every few milliseconds of emulated time the player looks at the game: what
 * is on the screen, where the character stands and whether it is still walking, what it carries,
 * and the tasks. When the game waits for input and the player has taken a person's time over the
 * screen, it gives one input, held as long as a finger would hold it: a tap, a turn or press of
 * the dial, or 取消.
 *
 * What is on the screen comes from where the game waits. GMUD waits for input in one routine (its
 * first bank, $A646), which calls $A64C, which calls the system's key wait (in RAM at $04C8) from
 * $A674. While it waits, the stack holds those two return addresses and above them the place that
 * called $A646: the map ($4B38), a message ($5AAA), a yes/no question ($A165) or a menu ($91F2, in
 * the menu routine $91C6, whose own caller says which menu).
 *
 * Walking: a tap at (x, y) on the map's screen sends the character's sprite (32 x 48) to the
 * camera + (x - 16, y - 32) on an 8-pixel grid, and it walks there until something is in the way.
 * A tap on or near the sprite opens its own menu instead. The player taps the end of each straight
 * stretch of the shortest walk (gmud_world_route), waits until the character stops, and looks
 * again. To talk, it stands below the NPC or beside them, walks into them (the dial up, or a tap
 * on them), presses the dial once the game would take it (in_reach) and picks from their menu.
 * Things in rooms (the well, the broom, the pond) are walked into and pressed the same way, and
 * act at once.
 *
 * What to do next is worked out on the map, each time the character stands still (plan): the
 * reward and the report first, then drinking and eating, 中年妇人's item and taking tasks, the
 * chore 老婆婆 gave, a trade, a new chore (or once she has none, fishing) when 生命 is full, and
 * otherwise the visit. The menus on the way are answered for that job: which row of an NPC's menu,
 * what to buy or sell, which item to use, and whether to say yes to a question; any question but
 * the one the job is for gets a no (one of them, at the dead tree with a 麻绳, deletes the save).
 */
#include "gmud_auto.h"
#include "gmud.h"
#include "gmud_world.h"

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MS(n) ((uint64_t)GP160_CPU_HZ * (uint64_t)(n) / 1000u)
#define LOOK_EVERY (GP160_CPU_HZ / 100u)

/* Where the game waits (above). */
#define KEY_WAIT_FROM 0x04C0
#define KEY_WAIT_TO 0x04E0
static const uint8_t waiting[4] = {0x76, 0xA6, 0x48, 0xA6};
#define AT_MAP 0x4B3A
#define AT_MESSAGE 0x5AAC
#define AT_MORE 0x5A9E      /* a message too long for the box, at the end of a page: only 确认 turns it */
#define AT_KEY 0xEBA0       /* a wait for any key through a system call, from another bank: after a chore's pay */
#define AT_QUESTION 0xA167  /* "...吗?([输入]确认,[跳出]放弃)": 确认 says yes, 取消 no */
#define AT_ITEM_TEXT 0x871C /* an item list showing what the item on its row is; keys go on to the list */
#define AT_MENU 0x91F4
/* Menus, by the place that called the menu routine. */
#define MENU_NPC 0x5BC5        /* an NPC's: 交谈 查看 战斗 切搓, and a fifth row, 交易 for a seller */
#define MENU_OWN 0x4FEE        /* the character's own, across the top: 查看 物品 技能 功能 */
#define MENU_BUY 0x5F8F        /* a seller's goods */
#define MENU_SELL 0x5FCF       /* what 葛朗台 would buy: everything carried */
#define MENU_ITEM_KINDS 0x9B74 /* 物品: 食物 药物 武器 装备 其它 接收 */
#define MENU_FOOD 0x8588       /* the things of one kind: food or medicine, */
#define MENU_GEAR 0x85C8       /* weapons or armour, */
#define MENU_OTHER 0x8603      /* or the rest */
#define MENU_ITEM 0x8882       /* what to do with one: 使用 丢弃 发送 */
#define MENU_ROW 0x053B        /* the row a menu is on */
enum {
    SCREEN_BUSY, SCREEN_MAP, SCREEN_MESSAGE, SCREEN_QUESTION, SCREEN_NPC_MENU, SCREEN_OWN_MENU, SCREEN_BUY,
    SCREEN_SELL, SCREEN_ITEM_KINDS, SCREEN_ITEM_LIST, SCREEN_ITEM_ACTIONS, SCREEN_MENU, SCREEN_OTHER
};
enum { ROW_TALK = 0, ROW_TRADE = 4 }; /* 交谈, 交易 */
#define ROW_ITEMS 1                   /* 物品 in the character's own menu, tapped at its label: */
#define ITEMS_LABEL_X 68
#define ITEMS_LABEL_Y 7
#define ROW_USE 0                     /* 使用 */

/* Where the character is: the room; the camera, in tiles ($2034, $2036) and pixels ($2038, $203A);
   the sprite on the map's screen ($203F, $2041). The sprite's top left in the room is the camera +
   the sprite, and the tile under its feet ((x + 20) / 32, (y + 36) / 32), as the step check has it. */
#define ROOM 0x2005
#define CAMERA 0x2034
#define SPRITE_X 0x203F
#define SPRITE_Y 0x2041
/* The map's screen starts below the room's name, and the sprite is 32 x 48. */
#define MAP_TOP 16
#define SPRITE_W 32
#define SPRITE_H 48
/* The NPC or thing the character last walked into: room, x, y; and how near the sprite must be. */
#define MET 0x2054
#define TALK_REACH 24
/* What the menus show: the goods of the seller talked to (how many, then their numbers); 葛朗台's
   list (how many, then each place's item and count); the kind an item list was opened for. And
   老婆婆's chore: 1 扫地, 2 挑水, 3 劈柴, or 0. */
#define GOODS 0x2109
#define SELLING 0x206F
#define LIST_KIND 0x206D
#define CHORE 0x21A3

/* NPC numbers: the task givers, by kind of task, and the others the player goes to. */
#define VILLAGE_HEAD 0x06 /* 村长 */
#define WOMAN 0x0A        /* 中年妇人 */
#define OLD_WOMAN 0x19    /* 老婆婆 */
#define PAYMASTER 0x1F    /* 顾炎武 */
#define PAWNBROKER 0x0B   /* 葛朗台, who buys anything */
static const uint8_t giver[GMUD_TASKS] = {VILLAGE_HEAD, WOMAN, 0x1A}; /* and 平一指 */
/* Things in rooms, numbered as NPCs from $C8, each standing for a room action. */
#define WELL 0xCD /* 平安镇西's well: a drink, 饮水 +20 */
#define POND 0xCE /* 平安镇南郊: a cast of the line */
static const uint8_t chore_at[4] = {0, 0xCA, 0xCB, 0xCC}; /* the broom, the well to fetch from, the tree */
static const uint8_t chore_cost[4] = {0, 30, 40, 50};     /* 生命 */
static const char *const chore_name[4] = {"", "the sweeping", "the water", "the firewood"};

/* Items. */
#define FOOD 1   /* 烤鸡腿, what the player buys to eat */
#define CARP 74  /* 鲤鱼 */
#define ROD 73   /* 钓杆, worn to fish */
#define CREEL 76 /* 鱼篓, without which a fish slips away */
/* What the shops sell (each seller's goods are in their ROM record) and the price (the item table
   in the game's first bank, $8EC5, bytes 6 and 7 of each item's 8). */
static const struct good {
    uint8_t item, seller;
    uint16_t price;
} goods[] = {
    {1, 0x23, 30}, {2, 0x23, 20},                                    /* 店小二: 烤鸡腿 包子 */
    {3, 0x70, 150},                                                  /* 张福来: 酥油茶 */
    {4, 0x01, 55}, {7, 0x01, 35},                                    /* 阿庆嫂: 翡翠豆腐 白玉豆腐 */
    {5, 0x22, 100},                                                  /* 张屠夫: 猪肉 */
    {6, 0x1B, 50},                                                   /* 小商贩: 糖葫芦 */
    {8, 0x1A, 2000}, {9, 0x1A, 3000},                                /* 平一指: 金创药 生肌膏 */
    {11, 0x13, 600}, {13, 0x13, 50}, {17, 0x13, 600}, {21, 0x13, 700}, /* 何铁手: 钢刀 匕首 长剑 钢杖 */
    {22, 0x13, 500}, {44, 0x13, 1000},                               /*         长鞭 皮背心 */
    {18, 0x26, 70}, {19, 0x26, 10},                                  /* 杂货贩: 缝衣针 麻绳 */
    {41, 0x09, 20}, {46, 0x09, 20}, {48, 0x09, 20},                  /* 卖花妞: 绿牡丹 红杜鹃 白玫瑰 */
    {42, 0x1D, 8},                                                   /* 小裁缝: 布衣 */
    {49, 0x35, 40},                                                  /* 茶花女: 茶花 */
    {ROD, 0x14, 300}, {CREEL, 0x14, 100},                            /* 荷西 */
};
/* Trades that need no fight (third bank, $41A9): the NPC asks for what they want when the
   character carries exactly that many, and gives their item for them. */
static const struct trade {
    uint8_t npc, wants, count, gives;
} trades[] = {
    {0x02, 6, 2, 40},     /* 小顽童: 2 糖葫芦 for a 老花镜 */
    {0x1E, 40, 1, 43},    /* 老裁缝: the 老花镜 for a 精制布衣 */
    {0x05, 5, 1, 12},     /* 厨师: a 猪肉 for a 菜刀 */
    {0x5A, 2, 10, 70},    /* 食野太郎: 10 包子 for the 惊天刀谱 */
    {0x14, CARP, 30, 33}, /* 荷西: 30 鲤鱼 for a 青锋剑 */
};
/* What the player trades for, each once: 精制布衣, 菜刀, 惊天刀谱, 青锋剑. */
static const uint8_t prizes[] = {43, 12, 70, 33};
#define SWORD 33

#define HUNGRY 80              /* 食物 or 饮水 under this: time to eat or drink */
#define DRINK 20               /* 饮水 a drink at the well gives */
#define RESERVE 60             /* money kept for food when buying anything else */
#define FAME 5000              /* 经验 from which 老婆婆 has no chores to give */
#define CAST 40                /* 生命 a cast of the line takes */
#define TRIES 6                /* goes at a job that changed nothing, before it is left alone */
#define REST MS(5 * 60 * 1000) /* for this long */

static const int8_t dx[4] = {-1, 1, 0, 0}, dy[4] = {0, 0, -1, 1}; /* GMUD_LEFT ... GMUD_DOWN */

/* What the player is about. Jobs with an NPC or thing walk there and press the dial; eating and
   wearing go through the character's own menu where it stands. */
enum {
    DO_NOTHING, DO_CLAIM, DO_REPORT, DO_TAKE, DO_VISIT, DO_HAND_IN, DO_BUY, DO_SELL, DO_TRADE,
    DO_TAKE_CHORE, DO_CHORE, DO_DRINK, DO_EAT, DO_WEAR, DO_FISH, DO_JOBS
};
static const int doing_for[DO_JOBS] = {
    GMUD_DOING_NOTHING, GMUD_DOING_CLAIM, GMUD_DOING_REPORT, GMUD_DOING_TAKE_TASK, GMUD_DOING_VISIT,
    GMUD_DOING_HAND_IN, GMUD_DOING_BUY, GMUD_DOING_SELL, GMUD_DOING_TRADE, GMUD_DOING_CHORE, GMUD_DOING_CHORE,
    GMUD_DOING_DRINK, GMUD_DOING_EAT, GMUD_DOING_WEAR, GMUD_DOING_FISH,
};
typedef struct job {
    int what;
    int npc;   /* the NPC or thing to go to, or -1 */
    int item;  /* the item bought, sold, traded for, handed in, eaten or worn, or 0 */
    int count; /* buying or fishing: how many to have; selling: how many to keep */
} job;
#define BLOCKED 8

struct gmud_auto {
    gp160 *m;
    gmud_world *world;
    uint32_t rng;
    uint64_t now;

    /* the input being given */
    int pen, key; /* the pen is down; the key held, or -1 */
    int pen_x, pen_y;
    uint64_t release_at;

    /* what the game shows */
    int screen;
    unsigned caller;   /* where it waits, telling screens apart */
    uint64_t seen_at;  /* when the screen was last made out */
    uint64_t since;    /* when it changed, or the player last gave an input */
    uint64_t pause;    /* the time the player takes over it */
    gmud_place at;     /* the tile under the character's feet */
    int x, y;          /* the sprite in the room, in pixels */
    int cam_x, cam_y, sprite_x, sprite_y;
    uint64_t moved_at;

    /* what the character has */
    gmud_tasks tasks;
    uint32_t stat[GMUD_STATS];
    gmud_item item[GMUD_MAX_ITEMS];
    int items;
    int chore;
    uint8_t prized[sizeof prizes]; /* each trade's prize, once it has been had */

    /* what it's after */
    job job;
    int found, lost;
    gmud_place npc_at;
    int bumped; /* times it walked into the NPC without coming in reach */
    int asked;  /* dial presses in reach that nothing came of */
    int tries;  /* goes at the job (a press in reach, a row taken) since anything changed */
    int still;  /* taps that moved nothing */
    int tap_room, tap_x, tap_y;
    struct {
        job job;
        uint64_t until;
    } blocked[BLOCKED];

    /* for the log, and screens it doesn't know */
    uint32_t paid;
    unsigned other_seen;
    unsigned other_pressed;
    gmud_auto_log_fn log;
    void *log_user;
};

static uint32_t between(gmud_auto *a, uint32_t lo, uint32_t hi) {
    uint32_t x = a->rng;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    a->rng = x;
    return lo + x % (hi - lo + 1);
}

static void say(gmud_auto *a, const char *format, ...) {
    if (!a->log) return;
    char line[200];
    va_list args;
    va_start(args, format);
    vsnprintf(line, sizeof line, format, args);
    va_end(args);
    a->log(a->log_user, line);
}

static const char *npc_name(gmud_auto *a, int npc, char name[13]) {
    if (gmud_npc_name(a->m, (unsigned)npc, name)) snprintf(name, 13, "NPC %02X", npc);
    return name;
}

static const char *item_name(gmud_auto *a, int item, char name[13]) {
    if (gmud_item_name(a->m, (unsigned)item, name)) snprintf(name, 13, "item %d", item);
    return name;
}

/* ---- What the character has ---- */

/* How many of an item are carried, not counting any worn. */
static int carried(const gmud_auto *a, int item) {
    int n = 0;
    for (int i = 0; i < a->items; i++)
        if (a->item[i].number == item && !a->item[i].worn) n += a->item[i].count;
    return n;
}

static int wearing(const gmud_auto *a, int item) {
    for (int i = 0; i < a->items; i++)
        if (a->item[i].number == item && a->item[i].worn) return 1;
    return 0;
}

static const struct good *good_of(int item) {
    for (size_t i = 0; i < sizeof goods / sizeof goods[0]; i++)
        if (goods[i].item == item) return &goods[i];
    return NULL;
}

static const struct trade *trade_for(int item) {
    for (size_t i = 0; i < sizeof trades / sizeof trades[0]; i++)
        if (trades[i].gives == item) return &trades[i];
    return NULL;
}

/* Whether one more can be bought, keeping enough money for food; not for the food itself, nor for
   the 钓杆 and the 鱼篓, which earn money once the chores are over. */
static int affordable(const gmud_auto *a, int item) {
    const struct good *g = good_of(item);
    uint32_t keep = item == FOOD || item == ROD || item == CREEL ? 0 : RESERVE;
    return g && a->stat[GMUD_MONEY] >= g->price + keep;
}

/* Whether the trades or 中年妇人's task want an item, so it isn't eaten. */
static int kept_for_errands(const gmud_auto *a, int item) {
    const gmud_task *bring = &a->tasks.task[GMUD_TASK_BRING];
    if (bring->state == GMUD_TASK_GIVEN && bring->target == item) return 1;
    for (size_t i = 0; i < sizeof trades / sizeof trades[0]; i++)
        if (trades[i].wants == item) return 1;
    return 0;
}

/* The fish to keep: for 荷西's sword until it is had, and for 中年妇人 if she asked for one. */
static int carp_kept(const gmud_auto *a) {
    const gmud_task *bring = &a->tasks.task[GMUD_TASK_BRING];
    int n = a->prized[sizeof prizes - 1] ? 0 : trade_for(SWORD)->count;
    return n + (bring->state == GMUD_TASK_GIVEN && bring->target == CARP);
}

/* How many of an item are carried beyond the one 中年妇人 is waiting for. */
static int spare(const gmud_auto *a, int item) {
    const gmud_task *bring = &a->tasks.task[GMUD_TASK_BRING];
    return carried(a, item) - (bring->state == GMUD_TASK_GIVEN && bring->target == item);
}

/* Food to eat: the player's own, or anything not wanted for an errand; with no money for more,
   what the trades want too (a fish is a good meal). Never the one 中年妇人 is waiting for. */
static int edible(const gmud_auto *a) {
    int other = 0, any = 0;
    if (spare(a, FOOD) > 0) return FOOD;
    for (int i = 0; i < a->items; i++) {
        int n = a->item[i].number;
        if (gmud_item_kind((unsigned)n) != GMUD_FOOD_ITEM || a->item[i].worn || spare(a, n) <= 0) continue;
        if (!kept_for_errands(a, n) && !other) other = n;
        if (!any) any = n;
    }
    return other ? other : affordable(a, FOOD) ? 0 : any;
}

/* What to eat now, while eating: a food that fits without going to waste. */
static int to_eat(const gmud_auto *a) {
    gmud_item_stats s;
    int food = edible(a);
    if (!food || gmud_item_info((unsigned)food, &s)) return 0;
    return a->stat[GMUD_FOOD] + (uint32_t)s.food <= a->stat[GMUD_FOOD_MAX] || a->stat[GMUD_FOOD] < HUNGRY ? food : 0;
}

/* The item the character's own menu is open for, or 0 to close it. */
static int using_item(const gmud_auto *a) {
    if (a->job.what == DO_EAT) return to_eat(a);
    if (a->job.what == DO_WEAR && !wearing(a, a->job.item) && carried(a, a->job.item)) return a->job.item;
    return 0;
}

/* ---- Looking ---- */

/* The time a person takes over a screen before the next input. */
static uint64_t pause_for(gmud_auto *a, int screen) {
    switch (screen) {
    case SCREEN_MESSAGE: return MS(between(a, 1300, 2300)); /* reading it */
    case SCREEN_QUESTION: return MS(between(a, 900, 1600));
    case SCREEN_MAP: return MS(between(a, 150, 450));
    default: return MS(between(a, 300, 650));
    }
}

/* The screen, if the game is waiting for input right now; else -1. */
static int read_screen(gmud_auto *a, unsigned *caller) {
    gp160_cpu_state cpu;
    gp160_get_cpu_state(a->m, &cpu);
    if (cpu.pc < KEY_WAIT_FROM || cpu.pc >= KEY_WAIT_TO || cpu.s > 0xF7) return -1;
    const uint8_t *s = gp160_ram(a->m, NULL) + 0x101 + cpu.s;
    if (memcmp(s, waiting, sizeof waiting)) return -1;
    unsigned at = s[4] | s[5] << 8, by = s[6] | s[7] << 8;
    *caller = at == AT_MENU ? by : at;
    if (at == AT_MAP) return SCREEN_MAP;
    if (at == AT_MESSAGE || at == AT_MORE || at == AT_KEY) return SCREEN_MESSAGE;
    if (at == AT_QUESTION) return SCREEN_QUESTION;
    if (at == AT_ITEM_TEXT) return SCREEN_ITEM_LIST;
    if (at != AT_MENU) return SCREEN_OTHER;
    switch (by) {
    case MENU_NPC: return SCREEN_NPC_MENU;
    case MENU_OWN: return SCREEN_OWN_MENU;
    case MENU_BUY: return SCREEN_BUY;
    case MENU_SELL: return SCREEN_SELL;
    case MENU_ITEM_KINDS: return SCREEN_ITEM_KINDS;
    case MENU_FOOD: case MENU_GEAR: case MENU_OTHER: return SCREEN_ITEM_LIST;
    case MENU_ITEM: return SCREEN_ITEM_ACTIONS;
    default: return SCREEN_MENU;
    }
}

/* Something came of the job: a press or a choice did what it was for. */
static void progress(gmud_auto *a) {
    a->tries = a->asked = 0;
}

/* Tell the log what changed in the tasks, the character, what it carries and the chore. */
static void watch_tasks(gmud_auto *a) {
    gmud_tasks t;
    char who[13], what[13];
    if (gmud_get_tasks(a->m, &t)) return;
    for (int k = 0; k < GMUD_TASKS; k++) {
        const gmud_task *was = &a->tasks.task[k], *is = &t.task[k];
        if (is->state == was->state && is->target == was->target) continue;
        progress(a);
        npc_name(a, giver[k], who);
        if (is->state == GMUD_TASK_GIVEN) {
            const char *counts = is->counts ? "" : ", won't count";
            if (k == GMUD_TASK_BRING)
                say(a, "%s gives a task: bring %s (worth %u%s)", who, item_name(a, is->target, what), is->worth, counts);
            else
                say(a, "%s gives a task: %s %s (worth %u%s)", who, k ? "defeat" : "visit", npc_name(a, is->target, what), is->worth, counts);
        } else if (is->state == GMUD_TASK_DONE) {
            say(a, "%s's task is done", who);
        } else if (is->state == GMUD_TASK_REPORTED) {
            say(a, "told %s it's done", who);
        }
        if (was->state == GMUD_TASK_REPORTED && is->state != GMUD_TASK_REPORTED) a->paid++;
    }
    a->tasks = t;
}

static void watch_stats(gmud_auto *a) {
    uint32_t stat[GMUD_STATS];
    for (int i = 0; i < GMUD_STATS; i++)
        if (gmud_get_stat(a->m, i, &stat[i])) return;
    if (stat[GMUD_EXP] != a->stat[GMUD_EXP] || stat[GMUD_POTENTIAL] != a->stat[GMUD_POTENTIAL])
        say(a, "exp %u (%+d), potential %u (%+d)", stat[GMUD_EXP], (int)(stat[GMUD_EXP] - a->stat[GMUD_EXP]),
            stat[GMUD_POTENTIAL], (int)(stat[GMUD_POTENTIAL] - a->stat[GMUD_POTENTIAL]));
    if (stat[GMUD_MONEY] != a->stat[GMUD_MONEY]) {
        say(a, "money %u (%+d)", stat[GMUD_MONEY], (int)(stat[GMUD_MONEY] - a->stat[GMUD_MONEY]));
        progress(a);
    }
    /* A drink or a meal; a chore or a cast, which take 生命 at a go (it comes back a little at a time). */
    if (stat[GMUD_WATER] > a->stat[GMUD_WATER] || stat[GMUD_FOOD] > a->stat[GMUD_FOOD] ||
        stat[GMUD_HP] + 25 < a->stat[GMUD_HP])
        progress(a);
    memcpy(a->stat, stat, sizeof stat);
}

static void watch_items(gmud_auto *a) {
    gmud_item item[GMUD_MAX_ITEMS];
    char what[13];
    int n = gmud_get_items(a->m, item);
    if (n < 0 || (n == a->items && !memcmp(item, a->item, (size_t)n * sizeof item[0]))) return;
    for (int number = 1; number < GMUD_ITEM_NUMBERS; number++) {
        int had = 0, has = 0, wore = 0, wears = 0;
        for (int i = 0; i < a->items; i++)
            if (a->item[i].number == number) { had += a->item[i].count; wore |= a->item[i].worn; }
        for (int i = 0; i < n; i++)
            if (item[i].number == number) { has += item[i].count; wears |= item[i].worn; }
        if (had == has && wore == wears) continue;
        progress(a);
        item_name(a, number, what);
        if (has != had) say(a, "%s %+d (%d)", what, has - had, has);
        else say(a, wears ? "puts on the %s" : "takes off the %s", what);
    }
    memcpy(a->item, item, sizeof item);
    a->items = n;
    for (size_t i = 0; i < sizeof prizes; i++)
        if (!a->prized[i] && (carried(a, prizes[i]) || wearing(a, prizes[i]))) a->prized[i] = 1;
}

static void watch_chore(gmud_auto *a) {
    char who[13];
    int chore = gp160_ram(a->m, NULL)[CHORE];
    if (chore > 3) chore = 0;
    if (chore == a->chore) return;
    progress(a);
    if (chore) say(a, "%s asks for %s", npc_name(a, OLD_WOMAN, who), chore_name[chore]);
    a->chore = chore;
}

static void observe(gmud_auto *a) {
    unsigned caller = 0;
    int screen = read_screen(a, &caller);
    if (screen >= 0) {
        a->seen_at = a->now;
        if (screen != a->screen || caller != a->caller) {
            a->screen = screen;
            a->caller = caller;
            a->since = a->now;
            a->pause = pause_for(a, screen);
            a->other_pressed = 0;
            if (screen == SCREEN_NPC_MENU) a->asked = 0;
            if ((screen == SCREEN_OTHER || screen == SCREEN_MENU) && caller != a->other_seen) {
                say(a, "the game waits on a screen I don't know (from $%04X)", caller);
                a->other_seen = caller;
            }
        }
    } else if (a->screen != SCREEN_BUSY && a->now - a->seen_at > MS(200)) {
        a->screen = SCREEN_BUSY;
        a->since = a->now;
    }

    const uint8_t *ram = gp160_ram(a->m, NULL);
    a->cam_x = ram[CAMERA] * 32 + ram[CAMERA + 4];
    a->cam_y = ram[CAMERA + 2] * 32 + ram[CAMERA + 6];
    a->sprite_x = ram[SPRITE_X];
    a->sprite_y = ram[SPRITE_Y];
    int x = a->cam_x + a->sprite_x, y = a->cam_y + a->sprite_y;
    gmud_place at = {ram[ROOM], (uint8_t)((x + 20) / 32), (uint8_t)((y + 36) / 32)};
    if (x != a->x || y != a->y || at.room != a->at.room) a->moved_at = a->now;
    a->x = x;
    a->y = y;
    a->at = at;
    watch_tasks(a);
    watch_stats(a);
    watch_items(a);
    watch_chore(a);
}

/* ---- Giving input ---- */

static void held(gmud_auto *a, unsigned lo, unsigned hi) {
    a->release_at = a->now + MS(between(a, lo, hi));
    a->since = a->now;
    a->pause = pause_for(a, a->screen);
}

static void tap(gmud_auto *a, int x, int y) {
    a->pen = 1;
    a->pen_x = x;
    a->pen_y = y;
    gp160_touch(a->m, 1, x, y);
    held(a, 80, 140);
}

static void press(gmud_auto *a, int key) {
    a->key = key;
    gp160_key(a->m, key, 1);
    held(a, 70, 120);
}

static void let_go(gmud_auto *a) {
    if (a->pen) gp160_touch(a->m, 0, a->pen_x, a->pen_y);
    if (a->key >= 0) gp160_key(a->m, a->key, 0);
    a->pen = 0;
    a->key = -1;
}

/* Turn the dial toward a row of the menu, or press it there. Returns 1 when it was pressed. */
static int choose(gmud_auto *a, int row) {
    int now = gp160_ram(a->m, NULL)[MENU_ROW];
    press(a, now > row ? GP160_KEY_UP : now < row ? GP160_KEY_DOWN : GP160_KEY_CONFIRM);
    return now == row;
}

/* Tap so the character heads for a tile, its feet in the middle of it. */
static void tap_tile(gmud_auto *a, gmud_place tile) {
    int sx = a->sprite_x, sy = a->sprite_y;
    int x = tile.x * 32 - 8 - a->cam_x + 16, y = tile.y * 32 - 24 - a->cam_y + 32;
    /* On or near the sprite the tap would open its menu: move it off, the way the character is to go. */
    if (x >= sx - 6 && x < sx + SPRITE_W + 6 && y >= sy - 6 && y < sy + SPRITE_H + 8) {
        int across = x - (sx + SPRITE_W / 2), down = y - (sy + SPRITE_H * 2 / 3);
        if (abs(across) >= abs(down)) x = across > 0 ? sx + SPRITE_W + 8 : sx - 8;
        else y = down > 0 ? sy + SPRITE_H + 10 : sy - 8;
    }
    x = x < 0 ? 0 : x > GP160_LCD_WIDTH - 1 ? GP160_LCD_WIDTH - 1 : x;
    y = y < MAP_TOP ? MAP_TOP : y > GP160_LCD_HEIGHT - 1 ? GP160_LCD_HEIGHT - 1 : y;
    tap(a, x, y);
}

/* ---- Jobs ---- */

static int same_job(const job *p, const job *q) {
    return p->what == q->what && p->npc == q->npc && p->item == q->item;
}

/* Take a job unless it went nowhere a short while ago. Returns 1 when taken. */
static int pick(gmud_auto *a, job *out, int what, int npc, int item, int count) {
    job j = {what, npc, item, count};
    for (int i = 0; i < BLOCKED; i++)
        if (a->blocked[i].until > a->now && same_job(&a->blocked[i].job, &j)) return 0;
    *out = j;
    return 1;
}

/* Leave the job alone for a while: it was tried again and again and nothing came of it. */
static void give_up(gmud_auto *a) {
    int k = 0;
    for (int i = 1; i < BLOCKED; i++)
        if (a->blocked[i].until < a->blocked[k].until) k = i;
    a->blocked[k].job = a->job;
    a->blocked[k].until = a->now + REST;
    say(a, "nothing comes of it; leaving that for a while");
    a->job = (job){DO_NOTHING, -1, 0, 0};
    a->tries = 0;
}

/* The next step toward carrying n of an item: buying it, trading for it, or catching it. Returns 0
   when there is none: it is carried, it can't be had without a fight, or it can't be had yet (not
   enough money, or no fishing now). */
static int get(gmud_auto *a, int item, int n, int may_fish, job *out, int depth) {
    int have = carried(a, item);
    const struct good *g = good_of(item);
    const struct trade *t = trade_for(item);
    if (have >= n || depth > 3) return 0;
    if (g) return affordable(a, item) && pick(a, out, DO_BUY, g->seller, item, n);
    if (t) {
        int w = carried(a, t->wants);
        if (w == t->count) return pick(a, out, DO_TRADE, t->npc, item, 0);
        if (w > t->count) return pick(a, out, DO_SELL, PAWNBROKER, t->wants, t->count); /* they take exactly so many */
        return get(a, t->wants, t->count, may_fish, out, depth + 1);
    }
    if (item != CARP) return 0;
    if (!carried(a, CREEL)) return get(a, CREEL, 1, may_fish, out, depth + 1);
    if (!wearing(a, ROD)) return carried(a, ROD) ? pick(a, out, DO_WEAR, -1, ROD, 0) : get(a, ROD, 1, may_fish, out, depth + 1);
    return may_fish && a->stat[GMUD_HP] >= CAST && pick(a, out, DO_FISH, POND, CARP, n);
}

/* What to do next, from the map. */
static job plan(gmud_auto *a) {
    const gmud_tasks *t = &a->tasks;
    const gmud_task *visit = &t->task[GMUD_TASK_VISIT], *bring = &t->task[GMUD_TASK_BRING];
    const uint32_t *s = a->stat;
    uint32_t money = s[GMUD_MONEY];
    /* A new chore or a spell of fishing (once the chores are over) when 生命 is full, not on the way
       to a visit; and fishing goes on while 生命 lasts. */
    int rested = s[GMUD_HP] >= s[GMUD_HP_MAX] && a->job.what != DO_VISIT;
    int may_fish = s[GMUD_EXP] >= FAME && (a->job.what == DO_FISH || rested);
    job j = {DO_NOTHING, -1, 0, 0};

    if (t->claimable && pick(a, &j, DO_CLAIM, PAYMASTER, 0, 0)) return j;
    if (visit->state == GMUD_TASK_DONE && pick(a, &j, DO_REPORT, VILLAGE_HEAD, 0, 0)) return j;
    /* 生命 only comes back while there is food and water, so neither may run out. */
    if ((a->job.what == DO_DRINK ? s[GMUD_WATER] + DRINK <= s[GMUD_WATER_MAX] : s[GMUD_WATER] < HUNGRY) &&
        pick(a, &j, DO_DRINK, WELL, 0, 0))
        return j;
    if (s[GMUD_FOOD] < HUNGRY) {
        int food = edible(a);
        if (food && pick(a, &j, DO_EAT, -1, food, 0)) return j;
        if (!food && get(a, FOOD, carried(a, FOOD) + (money >= 2 * good_of(FOOD)->price ? 2 : 1), 0, &j, 0)) return j;
    }
    if (bring->state == GMUD_TASK_GIVEN && carried(a, bring->target) && pick(a, &j, DO_HAND_IN, WOMAN, bring->target, 0)) return j;
    if (visit->state == GMUD_TASK_NONE && pick(a, &j, DO_TAKE, VILLAGE_HEAD, 0, 0)) return j;
    if (bring->state == GMUD_TASK_NONE && pick(a, &j, DO_TAKE, WOMAN, 0, 0)) return j;
    /* 平一指's task is a fight, never done; but 顾炎武 pays for it with every reward all the same. */
    if (t->task[GMUD_TASK_DEFEAT].state == GMUD_TASK_NONE && pick(a, &j, DO_TAKE, giver[GMUD_TASK_DEFEAT], 0, 0)) return j;
    if (bring->state == GMUD_TASK_GIVEN && get(a, bring->target, 1, 1, &j, 0)) return j;
    if (a->chore && s[GMUD_HP] >= chore_cost[a->chore] && pick(a, &j, DO_CHORE, chore_at[a->chore], 0, 0)) return j;
    /* The trades, each once, as money allows (a trade begun is seen through before the next chore). */
    for (size_t i = 0; i < sizeof prizes; i++)
        if (!a->prized[i] && get(a, prizes[i], 1, may_fish, &j, 0)) return j;
    /* 老婆婆's chores, as long as she has any. */
    if (s[GMUD_EXP] < FAME && !a->chore && rested && pick(a, &j, DO_TAKE_CHORE, OLD_WOMAN, 0, 0)) return j;
    /* Money short with the chores over: a few fish to sell, or what there is when food can't wait. */
    if (s[GMUD_EXP] >= FAME && money < RESERVE) {
        int kept = carp_kept(a), extra = carried(a, CARP) - kept;
        if (extra > 0 && (extra >= 3 || money < good_of(FOOD)->price) && pick(a, &j, DO_SELL, PAWNBROKER, CARP, kept))
            return j;
        if (get(a, CARP, kept + 3, may_fish, &j, 0)) return j;
    }
    if (visit->state == GMUD_TASK_GIVEN && pick(a, &j, DO_VISIT, visit->target, 0, 0)) return j;
    return j;
}

static void set_job(gmud_auto *a, job j) {
    char who[13], what[13], room[17] = "";
    if (same_job(&j, &a->job)) {
        a->job.count = j.count;
        return;
    }
    a->job = j;
    a->bumped = a->asked = a->still = a->lost = a->tries = 0;
    gmud_world_clear_avoided(a->world);
    if (j.what == DO_NOTHING) return;
    if (j.npc < 0) {
        a->found = 1;
    } else {
        a->found = !gmud_world_find_npc(a->world, j.npc, &a->npc_at);
        if (a->found) gmud_world_room(a->world, a->npc_at.room, NULL, NULL, room);
    }
    if (j.npc >= 0 && j.npc < 0xC8) npc_name(a, j.npc, who);
    if (j.item) item_name(a, j.item, what);
    if (j.npc >= 0 && !a->found) {
        say(a, "%s isn't on the map", j.npc < 0xC8 ? who : "what it wants");
        return;
    }
    switch (j.what) {
    case DO_CLAIM: say(a, "going to %s in %s for the reward", who, room); break;
    case DO_REPORT: say(a, "going to %s in %s to report", who, room); break;
    case DO_TAKE: say(a, "going to %s in %s for a task", who, room); break;
    case DO_VISIT: say(a, "going to %s in %s", who, room); break;
    case DO_HAND_IN: say(a, "going to %s in %s with the %s", who, room, what); break;
    case DO_BUY: say(a, "going to %s in %s to buy %s (to have %d)", who, room, what, j.count); break;
    case DO_SELL: say(a, "going to %s in %s to sell %s (keeping %d)", who, room, what, j.count); break;
    case DO_TRADE: say(a, "going to %s in %s to trade for the %s", who, room, what); break;
    case DO_TAKE_CHORE: say(a, "going to %s in %s for a chore", who, room); break;
    case DO_CHORE: say(a, "going to do %s in %s", chore_name[a->chore], room); break;
    case DO_DRINK: say(a, "going to drink at the well in %s", room); break;
    case DO_EAT: say(a, "eating %s", what); break;
    case DO_WEAR: say(a, "putting on the %s", what); break;
    case DO_FISH: say(a, "going fishing in %s", room); break;
    default: break;
    }
}

/* ---- Playing ---- */

/* Tap the end of the first straight stretch of the shortest walk to one of the goals. Returns how
   many steps the walk takes (0: already there, and no tap), or -1 if there is no way. */
static int walk(gmud_auto *a, const gmud_place *goals, int n) {
    gmud_step steps[64];
    int length = gmud_world_route(a->world, a->at, goals, n, steps, 64);
    if (length <= 0) return length;
    a->lost = 0;
    int dir = steps[0].dir, run = 0;
    while (run < length && run < 64 && steps[run].dir == dir)
        if (steps[run++].door) break; /* through a door: the stretch ends on the door's tile */
    gmud_place end = {a->at.room, (uint8_t)(a->at.x + run * dx[dir]), (uint8_t)(a->at.y + run * dy[dir])};
    /* A tap that moved nothing: after a few, keep off that tile and go round. */
    if (a->x == a->tap_x && a->y == a->tap_y && a->at.room == a->tap_room) {
        if (++a->still >= 5) {
            say(a, "can't get onto (%d,%d) in room %d; going round", end.x, end.y, end.room);
            gmud_world_avoid(a->world, end);
            a->still = 0;
        }
    } else {
        a->still = 0;
    }
    a->tap_room = a->at.room;
    a->tap_x = a->x;
    a->tap_y = a->y;
    tap_tile(a, end);
    return length;
}

/* Whether the NPC or thing the character last walked into is the one the job is for. */
static int met_it(gmud_auto *a) {
    const uint8_t *ram = gp160_ram(a->m, NULL);
    gmud_place it = a->npc_at;
    return a->found && a->job.npc >= 0 && ram[MET] == it.room && ram[MET + 1] == it.x && ram[MET + 2] == it.y;
}

/* Whether pressing the dial would talk to the NPC: the game (second bank $5064) talks to the NPC
   the character last walked into, if they are in this room and the sprite's top left is within 24
   pixels of their tile's, across and down. The sprite is 48 high with its feet at the bottom, so
   that holds from below the NPC or beside them, never from above. */
static int in_reach(gmud_auto *a) {
    gmud_place it = a->npc_at;
    if (a->at.room != it.room || !met_it(a)) return 0;
    return abs(a->x - it.x * 32) <= TALK_REACH && abs(a->y - it.y * 32) <= TALK_REACH;
}

static void talk(gmud_auto *a) {
    gmud_place me = a->at, it = a->npc_at;
    int side = -1; /* the way to the NPC, standing below or beside them */
    for (int d = 0; d < 4; d++)
        if (d != GMUD_DOWN && me.room == it.room && me.x + dx[d] == it.x && me.y + dy[d] == it.y) side = d;
    if (side >= 0 && (a->asked >= 3 || a->bumped >= 3)) {
        char name[13];
        say(a, "can't reach %s from (%d,%d); trying another side",
            a->job.npc < 0xC8 ? npc_name(a, a->job.npc, name) : "it", me.x, me.y);
        gmud_world_avoid(a->world, me);
        a->asked = a->bumped = 0;
        side = -1;
    }
    if (side >= 0) {
        /* Walk into them (the dial up, or a tap on them), then press the dial. */
        if (in_reach(a)) {
            a->tries++;
            a->asked++;
            press(a, GP160_KEY_CONFIRM);
        } else {
            a->bumped++;
            if (side == GMUD_UP) press(a, GP160_KEY_UP);
            else tap_tile(a, it);
        }
        return;
    }
    a->asked = a->bumped = 0;
    /* Go below them if there is a way, or else beside them. */
    gmud_place below = {it.room, it.x, (uint8_t)(it.y + 1)}, beside[2];
    int n = 0;
    for (int d = GMUD_LEFT; d <= GMUD_RIGHT; d++) {
        gmud_place p = {it.room, (uint8_t)(it.x - dx[d]), it.y};
        if (gmud_world_tile(a->world, p.room, p.x, p.y, NULL) == GMUD_TILE_FLOOR) beside[n++] = p;
    }
    if ((gmud_world_tile(a->world, below.room, below.x, below.y, NULL) != GMUD_TILE_FLOOR || walk(a, &below, 1) < 0) &&
        walk(a, beside, n) < 0) {
        char name[13];
        say(a, "no way to %s from room %d (%d,%d)", a->job.npc < 0xC8 ? npc_name(a, a->job.npc, name) : "it", me.room, me.x, me.y);
        a->lost = 1;
        give_up(a);
    }
}

/* On the map, with the character standing: the next step of whatever comes first. */
static void play_map(gmud_auto *a) {
    if (a->tries > TRIES) give_up(a);
    set_job(a, plan(a));
    if (a->job.what == DO_NOTHING) return;
    if (a->job.npc < 0) tap(a, a->sprite_x + SPRITE_W / 2, a->sprite_y + 30); /* its own menu */
    else if (a->found) talk(a);
}

/* Whether the job, in the NPC's menu, still wants their 交易: to buy more, or to sell more. */
static int trading(const gmud_auto *a) {
    if (a->job.what == DO_BUY) return carried(a, a->job.item) < a->job.count && affordable(a, a->job.item);
    return a->job.what == DO_SELL && carried(a, a->job.item) > a->job.count;
}

/* The row of an item in the list on the screen: a seller's goods, 葛朗台's list (not worn ones), or
   the character's things of one kind, in the order they are carried. -1 if it isn't there. */
static int goods_row(gmud_auto *a, int item) {
    const uint8_t *ram = gp160_ram(a->m, NULL);
    for (int i = 0; i < ram[GOODS] && i < 20; i++)
        if (ram[GOODS + 1 + i] == item) return i;
    return -1;
}

static int selling_row(gmud_auto *a, int item) {
    const uint8_t *ram = gp160_ram(a->m, NULL);
    for (int i = 0; i < ram[SELLING] && i < GMUD_MAX_ITEMS; i++)
        if (ram[SELLING + 1 + 2 * i] == item) return i;
    return -1;
}

static int tab_of(int item) {
    int kind = gmud_item_kind((unsigned)item);
    return kind > GMUD_BOOK ? GMUD_BOOK : kind; /* books and the rest share 其它 */
}

static int list_row(gmud_auto *a, int item) {
    int row = 0, tab = tab_of(item);
    if (gp160_ram(a->m, NULL)[LIST_KIND] != tab) return -1;
    for (int i = 0; i < a->items; i++) {
        if (tab_of(a->item[i].number) != tab) continue;
        if (a->item[i].number == item && !a->item[i].worn) return row;
        row++;
    }
    return -1;
}

static void decide(gmud_auto *a) {
    if (a->now - a->since < a->pause) return;
    const job *j = &a->job;
    int tired = a->tries > TRIES; /* back out to the map, where the job is left alone */
    int item = 0, row = -1, yes;
    switch (a->screen) {
    case SCREEN_MAP:
        if (a->now - a->moved_at >= MS(250)) play_map(a); /* not while it walks */
        break;
    case SCREEN_MESSAGE:
        press(a, GP160_KEY_CONFIRM);
        break;
    case SCREEN_QUESTION:
        /* Yes only to the question the job is for: 中年妇人 taking her item, or a trade. */
        yes = !tired && met_it(a) && ((j->what == DO_HAND_IN && carried(a, j->item)) || j->what == DO_TRADE);
        say(a, "answers %s", yes ? "yes" : "no");
        press(a, yes ? GP160_KEY_CONFIRM : GP160_KEY_CANCEL);
        break;
    case SCREEN_NPC_MENU:
        /* 交易 to buy or sell; 交谈 for the rest. */
        if (tired || !met_it(a) || j->what == DO_CHORE || j->what == DO_DRINK || j->what == DO_FISH)
            press(a, GP160_KEY_CANCEL);
        else if ((j->what == DO_BUY || j->what == DO_SELL) && !trading(a)) press(a, GP160_KEY_CANCEL);
        else if (choose(a, j->what == DO_BUY || j->what == DO_SELL ? ROW_TRADE : ROW_TALK)) a->tries++;
        break;
    case SCREEN_BUY:
    case SCREEN_SELL:
        if (j->what == (a->screen == SCREEN_BUY ? DO_BUY : DO_SELL) && trading(a))
            row = a->screen == SCREEN_BUY ? goods_row(a, j->item) : selling_row(a, j->item);
        if (tired || row < 0) press(a, GP160_KEY_CANCEL);
        else if (choose(a, row)) a->tries++;
        break;
    case SCREEN_OWN_MENU:
        /* Across the top: 物品 is tapped to pick it, then the dial opens it. */
        if (tired || !using_item(a)) press(a, GP160_KEY_CANCEL);
        else if (gp160_ram(a->m, NULL)[MENU_ROW] != ROW_ITEMS) tap(a, ITEMS_LABEL_X, ITEMS_LABEL_Y);
        else press(a, GP160_KEY_CONFIRM);
        break;
    case SCREEN_ITEM_KINDS:
        if (tired || !(item = using_item(a))) press(a, GP160_KEY_CANCEL);
        else choose(a, tab_of(item));
        break;
    case SCREEN_ITEM_LIST:
        if (!tired && (item = using_item(a))) row = list_row(a, item);
        if (row < 0) press(a, GP160_KEY_CANCEL);
        else choose(a, row);
        break;
    case SCREEN_ITEM_ACTIONS:
        if (tired || !using_item(a)) press(a, GP160_KEY_CANCEL);
        else if (choose(a, ROW_USE)) a->tries++;
        break;
    case SCREEN_MENU:
        press(a, GP160_KEY_CANCEL); /* a menu it didn't want (取消 on the map itself would quit GMUD) */
        break;
    case SCREEN_OTHER:
        /* Something it doesn't know (and so no question, which it would know): 取消 to leave it, and
           if that does nothing, 确认. */
        if (a->now - a->since >= MS(3000)) press(a, a->other_pressed++ % 2 ? GP160_KEY_CONFIRM : GP160_KEY_CANCEL);
        break;
    default:
        break;
    }
}

/* ---- The interface ---- */

gmud_auto *gmud_auto_create(gp160 *m, uint32_t seed) {
    size_t size;
    if (!gmud_running(m)) return NULL;
    const uint8_t *flash = gp160_nor(m, &size);
    gmud_world *w = gmud_world_create(flash, size);
    if (!w) return NULL;
    gmud_auto *a = calloc(1, sizeof *a);
    if (!a) { gmud_world_destroy(w); return NULL; }
    a->m = m;
    a->world = w;
    a->rng = seed ? seed : 0x9E3779B9u;
    a->key = -1;
    a->screen = SCREEN_BUSY;
    a->job = (job){DO_NOTHING, -1, 0, 0};
    a->tap_room = -1;
    gp160_cpu_state cpu;
    gp160_get_cpu_state(m, &cpu);
    a->now = a->since = a->moved_at = cpu.cycles;
    gmud_get_tasks(m, &a->tasks);
    for (int i = 0; i < GMUD_STATS; i++) gmud_get_stat(m, i, &a->stat[i]);
    a->items = gmud_get_items(m, a->item);
    if (a->items < 0) a->items = 0;
    for (size_t i = 0; i < sizeof prizes; i++) a->prized[i] = carried(a, prizes[i]) || wearing(a, prizes[i]);
    watch_chore(a);
    return a;
}

void gmud_auto_destroy(gmud_auto *a) {
    if (!a) return;
    let_go(a);
    gmud_world_destroy(a->world);
    free(a);
}

void gmud_auto_run(gmud_auto *a, uint32_t cycles) {
    while (cycles) {
        uint32_t step = cycles < LOOK_EVERY ? cycles : LOOK_EVERY;
        gp160_run_cycles(a->m, step);
        cycles -= step;
        gp160_cpu_state cpu;
        gp160_get_cpu_state(a->m, &cpu);
        a->now = cpu.cycles;
        if ((a->pen || a->key >= 0) && a->now >= a->release_at) let_go(a);
        observe(a);
        if (!a->pen && a->key < 0) decide(a);
    }
}

void gmud_auto_get_status(const gmud_auto *a, gmud_auto_status *out) {
    memset(out, 0, sizeof *out);
    out->doing = a->job.what != DO_NOTHING && (!a->found || a->lost) ? GMUD_DOING_STUCK : doing_for[a->job.what];
    if (a->job.npc >= 0 && a->job.npc < 0xC8) gmud_npc_name(a->m, (unsigned)a->job.npc, out->who);
    if (a->job.what == DO_CHORE) gmud_npc_name(a->m, OLD_WOMAN, out->who); /* at the broom, the well or the tree */
    if (a->job.item) gmud_item_name(a->m, (unsigned)a->job.item, out->item);
    gmud_world_room(a->world, a->at.room, NULL, NULL, out->where);
    out->tasks = a->paid;
}

void gmud_auto_set_log(gmud_auto *a, gmud_auto_log_fn fn, void *user) {
    a->log = fn;
    a->log_user = user;
}
