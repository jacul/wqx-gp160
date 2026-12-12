/*
 * The character in GMUD's save: finding the save in the flash, reading its stats and writing them
 * back. tools/gmud_save.py is the same thing for files; its header has the save's layout, how
 * the game scrambles and checks it, and what it works out again on loading.
 */
#include "gmud.h"

#include <string.h>

#define SAVE_SIZE GMUD_SAVE_SIZE
#define KEY 3
#define CHECKED 5      /* the check bytes cover the save from here ... */
#define CHECK 268      /* ... up to them: 6 bytes */
#define SCRAMBLED_END 274

/* Offsets in the save. */
#define TIME 5         /* play time in ticks, 4 bytes; the age is 14 + years of them */
#define TICKS_PER_YEAR 43200u
#define NAME 19
#define SECT 29
#define SEX 30
#define AGE 31
#define NOW 33         /* how far after an attribute its value with skills is kept */
#define HP_MOST 50
#define SKILL_COUNT 78
#define SKILLS 79      /* 4 bytes each: number, level, progress */
#define MAX_SKILLS GMUD_MAX_SKILLS
#define RED_LOTUS 22   /* 红莲教义 */
/* The skill in use for 拳脚 兵刃 轻功 内功 招架, and for 法术: its number + $80. */
static const uint8_t in_use[6] = {73, 74, 75, 76, 77, 229};

static const uint8_t magic[5] = {3, 'G', 'l', 'p', 'D'};
/* Where each stat lies and how many bytes it takes (the age comes from the play time). */
static const struct { uint16_t offset; uint8_t size; } stats[GMUD_STATS] = {
    [GMUD_STRENGTH] = {9, 1}, [GMUD_AGILITY] = {10, 1}, [GMUD_INSIGHT] = {11, 1},
    [GMUD_CONSTITUTION] = {12, 1}, [GMUD_LOOKS] = {13, 1},
    [GMUD_HP] = {48, 2}, [GMUD_HP_MAX] = {56, 2}, [GMUD_FORCE] = {52, 2}, [GMUD_FORCE_MAX] = {54, 2},
    [GMUD_MANA] = {223, 2}, [GMUD_MANA_MAX] = {225, 2},
    [GMUD_FOOD] = {59, 2}, [GMUD_FOOD_MAX] = {61, 2}, [GMUD_WATER] = {63, 2}, [GMUD_WATER_MAX] = {65, 2},
    [GMUD_EXP] = {36, 4}, [GMUD_POTENTIAL] = {67, 2}, [GMUD_MONEY] = {69, 4},
    [GMUD_AGE] = {AGE, 1}, [GMUD_FORTUNE] = {47, 1},
};
/* The skill that raises each attribute: 基本拳脚, 基本轻功, 读书识字, 基本内功, 驻颜术. */
static const uint8_t raised_by[GMUD_ATTRIBUTES] = {1, 7, 9, 0, 10};

static uint32_t get(const uint8_t *save, unsigned offset, unsigned size) {
    uint32_t v = 0;
    while (size--) v = v << 8 | save[offset + size];
    return v;
}

static void put(uint8_t *save, unsigned offset, unsigned size, uint32_t v) {
    for (unsigned i = 0; i < size; i++) save[offset + i] = (uint8_t)(v >> (8 * i));
}

static int odd(unsigned bits) {
    int n = 0;
    for (; bits; bits &= bits - 1) n ^= 1;
    return n;
}

static void check_bytes(const uint8_t *save, uint8_t out[6]) {
    static const uint8_t columns[6] = {0x55, 0xAA, 0x33, 0xCC, 0x0F, 0xF0};
    unsigned rows = 0, rows_inverted = 0, column = 0, total = 0, all = 0;
    for (unsigned i = 0; i < CHECK - CHECKED; i++) {
        uint8_t b = save[CHECKED + i];
        all ^= b;
        total += b;
        for (int bit = 0; bit < 6; bit++) column ^= (unsigned)odd(b & columns[bit]) << bit;
        if (odd(b)) {
            rows ^= i & 0xFF;
            rows_inverted ^= ~i & 0xFF;
        }
    }
    out[0] = (uint8_t)rows;
    out[1] = (uint8_t)rows_inverted;
    out[2] = (uint8_t)(~column << 2 | 3);
    out[3] = (uint8_t)total;
    out[4] = (uint8_t)(total >> 8);
    out[5] = (uint8_t)all;
}

/* Scrambling and unscrambling are the same. */
static void scramble(uint8_t *save) {
    for (unsigned i = CHECKED; i < SCRAMBLED_END; i++) save[i] ^= KEY;
}

/* The flash is 256 blocks of 4 KiB, which the CPU reads through a window that swaps the halves of
   each 32 KiB. */
#define BLOCK 0x1000u
#define BLOCKS 256u
#define BLOCK_IN_USE 0x5E
static size_t block_at(unsigned n) { return (n >> 3) * 0x8000u + ((n & 7) ^ 4) * BLOCK; }

/* Where the save lies in the flash, or NULL. One block is the table of the rest: "WQXFlashSX",
   then from byte 16 four bytes a block, the second saying whether it is in use. A file written
   again goes to a new block and the old one keeps its bytes until it is erased, so the table
   decides which copy is the save. */
static uint8_t *find_save(const uint8_t *flash, size_t size) {
    const uint8_t *found = NULL;
    if (size < BLOCKS * BLOCK) return NULL;
    for (unsigned t = 0; t < BLOCKS; t++) {
        const uint8_t *table = flash + block_at(t);
        if (memcmp(table, "WQXFlashSX", 10)) continue;
        for (unsigned n = 0; n < BLOCKS; n++) {
            const uint8_t *block = flash + block_at(n);
            if (table[16 + 4 * n + 1] != BLOCK_IN_USE || memcmp(block, magic, sizeof magic)) continue;
            if (found && found != block) return NULL; /* two: there is no telling which */
            found = block;
        }
    }
    return (uint8_t *)found;
}

/* A save as the game stored it, unscrambled, if the game would take it. */
static int unscramble(const uint8_t *stored, uint8_t save[SAVE_SIZE]) {
    uint8_t check[6];
    memcpy(save, stored, SAVE_SIZE);
    scramble(save);
    check_bytes(save, check);
    return memcmp(save, magic, sizeof magic) || memcmp(check, save + CHECK, sizeof check) ? -1 : 0;
}

/* The save in the flash, unscrambled. */
static int load(const uint8_t *flash, size_t size, uint8_t save[SAVE_SIZE]) {
    const uint8_t *at = find_save(flash, size);
    return at ? unscramble(at, save) : -1;
}

static unsigned skill_count(const uint8_t *save) {
    return save[SKILL_COUNT] < MAX_SKILLS ? save[SKILL_COUNT] : MAX_SKILLS;
}

static unsigned skill_level(const uint8_t *save, unsigned number) {
    for (unsigned k = 0; k < skill_count(save); k++)
        if (save[SKILLS + 4 * k] == number) return save[SKILLS + 4 * k + 1];
    return 0;
}

/* The level wanted for a skill: 0 when it isn't among those given. */
static unsigned wanted_level(const gmud_character *want, unsigned number) {
    for (int i = 0; i < want->skills && i < MAX_SKILLS; i++)
        if (want->skill[i].number == number) return want->skill[i].level;
    return 0;
}

/* Make the character's skills the ones wanted (see gmud_write). */
static void set_skills(uint8_t *save, const gmud_character *want) {
    uint8_t list[MAX_SKILLS][4];
    unsigned had = skill_count(save), n = 0;
    for (unsigned k = 0; k < had; k++) {
        const uint8_t *skill = save + SKILLS + 4 * k;
        unsigned level = wanted_level(want, skill[0]);
        if (!level) { /* gone, so it can't be the one in use */
            for (unsigned i = 0; i < sizeof in_use; i++)
                if (save[in_use[i]] == (skill[0] | 0x80)) save[in_use[i]] = 0;
            continue;
        }
        memcpy(list[n], skill, 4);
        if (level != skill[1]) { list[n][1] = (uint8_t)level; list[n][2] = list[n][3] = 0; }
        n++;
    }
    for (int i = 0; i < want->skills && i < MAX_SKILLS && n < MAX_SKILLS; i++) {
        gmud_skill s = want->skill[i];
        int listed = 0;
        for (unsigned k = 0; k < n; k++) listed |= list[k][0] == s.number;
        if (listed || !s.level || s.number >= GMUD_SKILL_NUMBERS) continue;
        list[n][0] = s.number; list[n][1] = s.level; list[n][2] = list[n][3] = 0;
        n++;
    }
    memset(save + SKILLS, 0, 4 * (had > n ? had : n)); /* a slot left empty is cleared */
    memcpy(save + SKILLS, list, 4 * n);
    save[SKILL_COUNT] = (uint8_t)n;
}

/* Work out what the game works out again on loading: the age, the attributes with their skills,
   and the most 生命 can be, which is returned. */
static uint32_t settle(uint8_t *save) {
    unsigned age = (14 + get(save, TIME, 4) / TICKS_PER_YEAR) & 0xFF;
    save[AGE] = (uint8_t)age;
    for (int i = 0; i < GMUD_ATTRIBUTES; i++) {
        unsigned now = save[stats[i].offset] + skill_level(save, raised_by[i]) / 10;
        save[stats[i].offset + NOW] = (uint8_t)(now < 255 ? now : 255);
    }
    unsigned years = (age < 14 ? 14 : age > 25 ? 25 : age) - 14;
    uint32_t most = 100 + years * 20 + get(save, stats[GMUD_FORCE_MAX].offset, 2) / 4;
    if (age >= 20 && skill_level(save, RED_LOTUS) >= 80)
        most += skill_level(save, RED_LOTUS) * save[stats[GMUD_CONSTITUTION].offset] / 10;
    most &= 0xFFFF;
    put(save, HP_MOST, 2, most);
    return most;
}

int gmud_get_save(const uint8_t *flash, size_t size, uint8_t stored[GMUD_SAVE_SIZE]) {
    uint8_t save[SAVE_SIZE];
    if (load(flash, size, save)) return -1;
    memcpy(stored, find_save(flash, size), SAVE_SIZE);
    return 0;
}

int gmud_read(const uint8_t *flash, size_t size, gmud_character *out) {
    const uint8_t *at = find_save(flash, size);
    memset(out, 0, sizeof *out);
    return at ? gmud_read_save(at, out) : -1;
}

int gmud_read_save(const uint8_t stored[GMUD_SAVE_SIZE], gmud_character *out) {
    uint8_t save[SAVE_SIZE];
    memset(out, 0, sizeof *out);
    if (unscramble(stored, save)) return -1;
    memcpy(out->name, save + NAME, 8);
    out->sect = save[SECT];
    out->female = save[SEX] != 0;
    for (int i = 0; i < GMUD_STATS; i++) out->stat[i] = get(save, stats[i].offset, stats[i].size);
    for (int i = 0; i < GMUD_ATTRIBUTES; i++) out->raised[i] = (uint8_t)(skill_level(save, raised_by[i]) / 10);
    out->hp_most = get(save, HP_MOST, 2);
    out->skills = (int)skill_count(save);
    for (int k = 0; k < out->skills; k++) {
        out->skill[k].number = save[SKILLS + 4 * k];
        out->skill[k].level = save[SKILLS + 4 * k + 1];
    }
    return 0;
}

int gmud_write(uint8_t *flash, size_t size, const gmud_character *want) {
    uint8_t save[SAVE_SIZE];
    if (load(flash, size, save)) return -1;
    set_skills(save, want); /* first, as an attribute and its skill's share have to fit together */
    for (int i = 0; i < GMUD_STATS; i++) {
        uint32_t v = want->stat[i], most = stats[i].size == 4 ? 0xFFFFFFFFu : (1u << (8 * stats[i].size)) - 1;
        /* With its skill's share, which the game adds blindly, an attribute must fit in a byte. */
        if (i < GMUD_ATTRIBUTES) most -= skill_level(save, raised_by[i]) / 10;
        if (v == get(save, stats[i].offset, stats[i].size) && v <= most) continue;
        if (v > most) v = most;
        if (i == GMUD_AGE) put(save, TIME, 4, ((v < 14 ? 14 : v) - 14) * TICKS_PER_YEAR);
        else put(save, stats[i].offset, stats[i].size, v);
    }
    uint32_t most = settle(save);
    unsigned hp_max = stats[GMUD_HP_MAX].offset, hp = stats[GMUD_HP].offset;
    if (get(save, hp_max, 2) > most) put(save, hp_max, 2, most);
    if (get(save, hp, 2) > get(save, hp_max, 2)) put(save, hp, 2, get(save, hp_max, 2));

    check_bytes(save, save + CHECK);
    scramble(save);
    memcpy(find_save(flash, size), save, SAVE_SIZE);
    return 0;
}

/* A save the GP160 already has is written over where it lies, which needs no room and can't
   stop halfway. (The firmware won't make a file of this type over one of the same name, and
   deleting the old one first would lose it if the new one then didn't fit.) Without one, as after
   the game has deleted its save, the file is made anew: the game looks its save up by these
   names, and the type is the one it makes the file with. */
int gmud_put_save(gp160 *m, const uint8_t stored[GMUD_SAVE_SIZE]) {
    uint8_t save[SAVE_SIZE], *flash, *at;
    size_t size;
    if (unscramble(stored, save)) return GP160_XFER_FAILED;
    flash = gp160_nor(m, &size);
    if ((at = find_save(flash, size)) != NULL) {
        memcpy(at, stored, SAVE_SIZE);
        return GP160_XFER_OK;
    }
    return gp160_put_file(m, "GMUD", "GMUDSAVEFILE", 0xFFF9, stored, SAVE_SIZE);
}

/* Things carried, in the running game's memory. */
#define MARK_IN_RAM 0x22EA  /* where the running game keeps the save's first bytes */
#define ITEMS 0x23BB        /* GMUD_MAX_ITEMS places of number, count */
#define WORN 0x80

/* Each item's kind, by number, from the game's table (first bank, $8EC5: 8 bytes an item, the
   first being the kind). */
static const char item_kinds[GMUD_ITEM_NUMBERS + 1] =
    "0" "0000000" "111" "2222222222222222222222222222" "33333333333333333333333333333" "4444"
    "5303523" "555555555" "1355";

int gmud_item_kind(unsigned number) {
    return number && number < GMUD_ITEM_NUMBERS ? item_kinds[number] - '0' : -1;
}

/* Bytes 1-4 of each item's 8 in the game's table: a type (a weapon's kind, the place armour is
   worn, which medicine), then three values whose meaning goes by the kind. Using a weapon ($8A03)
   adds the first to $230C, armour ($8A45) adds it to $230D, and both add the other two, signed, to
   $230A and $230B; food ($895A) adds them to 食物 and 饮水; medicine ($898D) adds the first to 生命,
   or of type 1 to the 内力 limit. That $230A and $230B are 命中 and 闪避 is read from which items
   raise them (light clothes raise $230B, heavy armour lowers it); the fight code isn't traced. */
static const uint8_t item_values[GMUD_ITEM_NUMBERS][4] = {
    {0, 0, 0, 0}, {0, 160, 0, 0}, {0, 120, 0, 0}, {0, 180, 200, 0}, {0, 160, 0, 0}, {0, 240, 0, 0}, {0, 60, 0, 0}, {0, 80, 0, 0},
    {0, 50, 0, 0}, {0, 80, 0, 0}, {1, 1, 0, 0}, {1, 25, 0, 255}, {1, 17, 0, 0}, {6, 5, 0, 0}, {6, 15, 0, 0}, {1, 55, 5, 253},
    {1, 25, 0, 0}, {6, 25, 0, 255}, {6, 10, 0, 0}, {9, 1, 0, 0}, {6, 15, 0, 0}, {7, 28, 0, 254}, {9, 20, 0, 0}, {1, 35, 3, 0},
    {1, 55, 0, 254}, {9, 70, 0, 254}, {9, 35, 0, 0}, {1, 40, 0, 255}, {9, 55, 0, 255}, {6, 15, 0, 0}, {1, 35, 0, 0}, {1, 55, 0, 254},
    {7, 35, 0, 0}, {6, 65, 0, 0}, {7, 20, 0, 0}, {6, 30, 0, 0}, {6, 45, 0, 0}, {6, 60, 0, 0}, {6, 30, 0, 0}, {2, 45, 0, 3},
    {0, 0, 0, 0}, {0, 0, 0, 0}, {2, 5, 0, 0}, {2, 15, 0, 0}, {3, 15, 0, 255}, {2, 10, 0, 0}, {0, 0, 0, 0}, {10, 5, 0, 0},
    {0, 0, 0, 0}, {0, 0, 0, 0}, {2, 8, 0, 0}, {10, 10, 0, 3}, {2, 0, 0, 10}, {2, 0, 0, 6}, {2, 10, 0, 5}, {2, 1, 0, 0},
    {0, 3, 3, 0}, {4, 5, 0, 2}, {2, 5, 5, 0}, {2, 5, 0, 0}, {2, 15, 0, 0}, {2, 4, 0, 0}, {3, 60, 0, 251}, {3, 10, 0, 5},
    {2, 10, 0, 8}, {2, 4, 0, 0}, {3, 45, 0, 253}, {3, 40, 0, 0}, {0, 166, 145, 0}, {0, 174, 145, 0}, {0, 182, 145, 0}, {0, 190, 145, 0},
    {0, 0, 0, 0}, {9, 0, 0, 0}, {0, 250, 0, 0}, {5, 2, 0, 2}, {0, 0, 0, 0}, {0, 0, 0, 0}, {0, 0, 0, 0}, {0, 0, 0, 0},
    {0, 0, 0, 0}, {0, 0, 0, 0}, {0, 0, 0, 0}, {0, 0, 0, 0}, {0, 0, 0, 0}, {0, 0, 0, 0}, {0, 0, 0, 0}, {0, 0, 0, 0},
    {1, 1, 0, 0}, {3, 70, 0, 0}, {0, 0, 0, 0}, {0, 0, 0, 0},
};

int gmud_item_info(unsigned number, gmud_item_stats *out) {
    memset(out, 0, sizeof *out);
    if ((out->kind = gmud_item_kind(number)) < 0) return -1;
    const uint8_t *v = item_values[number];
    switch (out->kind) {
    case GMUD_FOOD_ITEM: out->food = v[1]; out->water = v[2]; break;
    case GMUD_MEDICINE: if (v[0] == 1) out->force_max = v[1]; else out->hp = v[1]; break;
    case GMUD_WEAPON: out->weapon = v[0]; out->attack = v[1]; out->hit = (int8_t)v[2]; out->dodge = (int8_t)v[3]; break;
    case GMUD_ARMOUR: out->defense = v[1]; out->hit = (int8_t)v[2]; out->dodge = (int8_t)v[3]; break;
    default: break;
    }
    return 0;
}

static int stacks(unsigned number) {
    int kind = gmud_item_kind(number);
    return kind == GMUD_FOOD_ITEM || kind == GMUD_MEDICINE;
}

static int own_item(unsigned number) {
    return number == GMUD_OWN_WEAPON || number == GMUD_OWN_ARMOUR;
}

int gmud_running(gp160 *m) {
    size_t size;
    const uint8_t *ram = gp160_ram(m, &size);
    return size > MARK_IN_RAM + sizeof magic && !memcmp(ram + MARK_IN_RAM, magic, sizeof magic);
}

int gmud_get_items(gp160 *m, gmud_item out[GMUD_MAX_ITEMS]) {
    const uint8_t *place = gp160_ram(m, NULL) + ITEMS;
    int n = 0;
    if (!gmud_running(m)) return -1;
    for (int i = 0; i < GMUD_MAX_ITEMS; i++, place += 2)
        if (place[1]) out[n++] = (gmud_item){(uint8_t)(place[0] & ~WORN), place[1], (uint8_t)(place[0] >= WORN)};
    return n;
}

/* One place's worth of what is left of an item: all of it for food and medicine (up to 255). */
static unsigned take(unsigned number, unsigned left) {
    return stacks(number) ? (left < 255 ? left : 255) : 1;
}

int gmud_set_items(gp160 *m, const gmud_item *want, int n) {
    uint8_t *items = gp160_ram(m, NULL) + ITEMS, out[GMUD_MAX_ITEMS][2];
    unsigned left[GMUD_ITEM_NUMBERS] = {0}; /* how many of each are still to be placed */
    int used = 0;
    if (!gmud_running(m)) return -1;
    for (int i = 0; i < n; i++)
        if (gmud_item_kind(want[i].number) >= 0) left[want[i].number] += want[i].count;

    /* The places already held, in their order: worn ones stay, the rest as far as still wanted. */
    for (int i = 0; i < GMUD_MAX_ITEMS; i++) {
        unsigned number = items[2 * i] & ~WORN, count = items[2 * i + 1];
        if (!count || number >= GMUD_ITEM_NUMBERS) continue;
        if (items[2 * i] >= WORN || own_item(number)) { /* as it is, or not at all */
            if (items[2 * i] < WORN && !left[number]) continue;
            out[used][0] = items[2 * i];
            out[used][1] = (uint8_t)count;
            used++;
            if (items[2 * i] < WORN) left[number] = 0;
            continue;
        }
        if (!left[number]) continue;
        unsigned c = take(number, left[number]);
        out[used][0] = (uint8_t)number;
        out[used][1] = (uint8_t)c;
        used++;
        left[number] = stacks(number) ? 0 : left[number] - c;
    }
    /* Then what is new, in the order given. */
    for (int i = 0; i < n && used < GMUD_MAX_ITEMS; i++) {
        unsigned number = want[i].number;
        if (gmud_item_kind(number) < 0 || own_item(number)) continue;
        while (left[number] && used < GMUD_MAX_ITEMS) {
            unsigned c = take(number, left[number]);
            out[used][0] = (uint8_t)number;
            out[used][1] = (uint8_t)c;
            used++;
            left[number] = stacks(number) ? 0 : left[number] - c;
        }
    }
    memset(items, 0, 2 * GMUD_MAX_ITEMS);
    memcpy(items, out, 2 * (size_t)used);
    return used;
}

/* The character's own weapon and armour: names in the save (offsets 232 and 241, so $22BF and
   $22C8 in the running game) and the weapon's forge record after them ($22D1: kind, its type,
   level, 攻击, a prefix and its value, a suffix and its value). gmud_gold.py's wielding (its
   third bank) adds 攻击, then by prefix 1 a 毒 on each blow (2 does nothing, in gold too), 3 闪避
   or 4 命中, and by suffix 1-5 one of the five attributes. */
#define OWN_NAMES 0x22BF
#define OWN_RECORD 0x22D1

/* tools/gmud_gold.py's mark: these bytes and its version at the end of the game's third bank,
   which lies at this place in one of the flash's blocks. */
#define GOLD_MARK_AT 0xFF0
static const char gold_mark[12] = {'g', 'm', 'u', 'd', '_', 'g', 'o', 'l', 'd', '.', 'p', 'y'};

int gmud_gold_version(const uint8_t *flash, size_t size) {
    if (size < BLOCKS * BLOCK) return 0;
    for (unsigned t = 0; t < BLOCKS; t++) {
        const uint8_t *table = flash + block_at(t);
        if (memcmp(table, "WQXFlashSX", 10)) continue;
        for (unsigned n = 0; n < BLOCKS; n++) {
            const uint8_t *mark = flash + block_at(n) + GOLD_MARK_AT;
            if (table[16 + 4 * n + 1] == BLOCK_IN_USE && !memcmp(mark, gold_mark, sizeof gold_mark))
                return mark[sizeof gold_mark];
        }
    }
    return 0;
}

int gmud_get_own_item(gp160 *m, unsigned number, gmud_own_item *out) {
    const uint8_t *ram = gp160_ram(m, NULL), *record = ram + OWN_RECORD;
    size_t size;
    memset(out, 0, sizeof *out);
    out->attribute = -1;
    if (!own_item(number) || !gmud_running(m)) return -1;
    memcpy(out->name, ram + OWN_NAMES + (number == GMUD_OWN_WEAPON ? 0 : 9), 8);
    for (int i = 0; i < 8; i++)
        if ((uint8_t)out->name[i] == 0xFF) out->name[i] = 0;
    if (number != GMUD_OWN_WEAPON) return 0;
    out->weapon = record[1];
    out->level = record[2];
    const uint8_t *flash = gp160_nor(m, &size);
    if (!gmud_gold_version(flash, size)) return 0;
    out->bonuses = 1;
    out->attack = record[3];
    if (record[4] == 1) out->poison = record[5];
    if (record[4] == 3) out->dodge = record[5];
    if (record[4] == 4) out->hit = record[5];
    if (record[6] >= 1 && record[6] <= GMUD_ATTRIBUTES) {
        out->attribute = record[6] - 1;
        out->raise = record[7];
    }
    return 0;
}

/* Play time, at the save's offset TIME in the running game ($22EF), and the tasks after it: four
   kinds of 12 bytes from $215B (村长, 中年妇人, 平一指, 捕快), the game's third bank $4A6C on. 捕快's
   holds the level, the villain's name (2 characters), the place (2), the villain's NPC number or
   $FF once killed (0 for no bounty), the play time it was given at (4) and the reward (2). */
#define PLAY_TIME (MARK_IN_RAM + TIME)
#define BOUNTY 0x217F

int gmud_get_play_time(gp160 *m, uint32_t *ticks) {
    if (!gmud_running(m)) return -1;
    *ticks = get(gp160_ram(m, NULL), PLAY_TIME, 4);
    return 0;
}

int gmud_pass_time(gp160 *m, uint32_t ticks) {
    uint8_t *ram = gp160_ram(m, NULL);
    if (!gmud_running(m)) return -1;
    put(ram, PLAY_TIME, 4, get(ram, PLAY_TIME, 4) + ticks);
    return 0;
}

int gmud_get_stat(gp160 *m, int stat, uint32_t *value) {
    const uint8_t *ram = gp160_ram(m, NULL);
    if (stat < 0 || stat >= GMUD_STATS || !gmud_running(m)) return -1;
    unsigned offset = stats[stat].offset + (stat < GMUD_ATTRIBUTES ? NOW : 0);
    *value = get(ram, MARK_IN_RAM + offset, stats[stat].size);
    return 0;
}

int gmud_get_bounty(gp160 *m, gmud_bounty *out) {
    const uint8_t *ram = gp160_ram(m, NULL), *b = ram + BOUNTY;
    memset(out, 0, sizeof *out);
    if (!gmud_running(m)) return -1;
    if (!b[5]) return 0;
    memcpy(out->name, b + 1, 4);
    out->level = b[0];
    out->given = get(b, 6, 4);
    out->reward = get(b, 10, 2);
    /* As 捕快 sees it ($4EAD): ran out once the play time reaches the given time and 1,200. */
    if (b[5] == 0xFF) out->state = GMUD_BOUNTY_KILLED;
    else if (get(ram, PLAY_TIME, 4) >= out->given + GMUD_BOUNTY_TICKS) out->state = GMUD_BOUNTY_RAN_OUT;
    else out->state = GMUD_BOUNTY_RUNNING;
    return 0;
}

/* The other three kinds hold the target's tier, 4 bytes of its table entry, the target's number
   ($FF once done, $FE once reported, 0 for none), the stamp (4) and the worth (2). 福缘 and 悟性
   (now) are the save's offsets 47 and 44. */
#define TASKS 0x215B
#define FORTUNE_NOW (MARK_IN_RAM + 47)
#define INSIGHT_NOW (MARK_IN_RAM + 44)

int gmud_get_tasks(gp160 *m, gmud_tasks *out) {
    const uint8_t *ram = gp160_ram(m, NULL);
    unsigned sum = 0;
    memset(out, 0, sizeof *out);
    if (!gmud_running(m)) return -1;
    uint32_t now = get(ram, PLAY_TIME, 4);
    for (int k = 0; k < GMUD_TASKS; k++) {
        const uint8_t *t = ram + TASKS + 12 * k;
        gmud_task *task = &out->task[k];
        switch (t[5]) {
        case 0: task->state = GMUD_TASK_NONE; break;
        case 0xFF: task->state = GMUD_TASK_DONE; break;
        case 0xFE: task->state = GMUD_TASK_REPORTED; out->claimable = 1; break;
        default: task->state = GMUD_TASK_GIVEN; task->target = t[5]; break;
        }
        task->worth = get(t, 10, 2);
        /* As 顾炎武 sees it ($54AC): the stamp and 1,200, four bytes that wrap, not passed yet. */
        task->counts_until = get(t, 6, 4) + GMUD_TASK_WINDOW;
        task->counts = now <= task->counts_until;
        if (task->counts) sum += task->worth;
    }
    out->claim = 3 * (sum & 0xFFFF) & 0xFFFF; /* two bytes, as the game keeps it */
    out->fortune = ram[FORTUNE_NOW];
    out->insight = ram[INSIGHT_NOW];
    return 0;
}

/* NPC names lie in the mask ROM's banks $9F (numbers below $7F) and $A0 (from $7F, counted from
   there), each through a list of addresses whose own address is at $4000; the list runs to $C1. */
static unsigned rom_word(const uint8_t *bank, unsigned address) {
    return bank[address & 0x7FFF] | bank[(address + 1) & 0x7FFF] << 8;
}

int gmud_npc_name(gp160 *m, unsigned number, char name[13]) {
    const uint8_t *bank = gp160_rom_bank(m, number < 0x7F ? 0x9F : 0xA0);
    unsigned index = number < 0x7F ? number : number - 0x7F, at, n = 0;
    name[0] = 0;
    if (!bank || !number || number > 0xC1) return -1;
    at = rom_word(bank, rom_word(bank, 0x4000) + 2 * index);
    if (at < 0x4000 || at >= 0xC000) return -1;
    for (; n < 12; n++) {
        uint8_t c = bank[(at + n) & 0x7FFF];
        if (!c || c == 0xFF) break;
        name[n] = (char)c;
    }
    name[n] = 0;
    return n ? 0 : -1;
}

/* Item names lie in the game's first bank ($8C3F), one after another, each ended by 0 or $FF, from
   "none" for number 0; the whole list sits in one 4 KiB block of the flash, so it can be looked
   for as it is. */
static const uint8_t item_names_start[] = {'n', 'o', 'n', 'e', 0xFF, 0xBF, 0xBE, 0xBC, 0xA6, 0xCD, 0xC8, 0xFF}; /* none, 烤鸡腿 */

int gmud_item_name(gp160 *m, unsigned number, char name[13]) {
    size_t size, n = 0;
    const uint8_t *flash = gp160_nor(m, &size), *at = NULL;
    name[0] = 0;
    if (gmud_item_kind(number) < 0 || own_item(number)) return -1;
    for (size_t i = 0; i + sizeof item_names_start <= size; i++)
        if (flash[i] == 'n' && !memcmp(flash + i, item_names_start, sizeof item_names_start)) {
            at = flash + i;
            break;
        }
    if (!at) return -1;
    const uint8_t *end = flash + (((size_t)(at - flash) / BLOCK) + 1) * BLOCK;
    for (unsigned k = 0; k < number; k++) {
        while (at < end && *at && *at != 0xFF) at++;
        if (++at >= end) return -1;
    }
    for (; n < 12 && at + n < end && at[n] && at[n] != 0xFF; n++) name[n] = (char)at[n];
    name[n] = 0;
    return n ? 0 : -1;
}
