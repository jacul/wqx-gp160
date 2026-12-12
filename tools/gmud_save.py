# Show or change the character in GMUD's save (英雄坛说 on the GP160).
# Usage: python3 gmud_save.py FILE [NAME=VALUE ...]
#        python3 gmud_save.py skills|items
#
# FILE is anything that holds the save: the emulator's save state (gp160.obj.state, which the app
# resumes from), its flash image (gp160.obj.nor), or a copied-out GMUD/GMUDSAVEFILE. Without
# values the character's stats and skills are listed, with the names to set them by; with values
# the save is changed where it lies and nothing else in the file is touched. GMUD reads its save
# only when it starts, and a running game saves over it, so quit GMUD and close the app before
# changing it.
#
# A save state made while GMUD runs also holds what the character carries, which the save doesn't
# (every start of GMUD hands out the same few things again); it is listed too, and set by item:
# 包子=50 or item2=50, how many to carry in all, 0 to take it away. Something worn or wielded stays.
# "items" alone lists every item the game has. A weapon of the character's own, forged in the copy
# of GMUD that gmud_gold.py writes, is listed by its name with what wielding it adds, when that
# copy is the one in the flash.
#
# A skill is named by its number or its name, and set to its level: 太极拳=120 or 31=120. Setting
# one the character doesn't have adds it (there is room for 20), level 0 takes it away, and a
# level over 255, the highest there is, becomes 255. The second form lists every skill the game
# has.
#
# The save is 276 bytes (worked out from the game's code, which sits in its third 32 KiB bank at
# $65B2 save, $66F3 load and $68DC check):
#
#   0        3, the save's version
#   1-4      "GlpD"
#   5-267    the character, as the game holds it in RAM: $22EF-$23AF, then $229D-$22E2
#   268-273  check bytes over 5-267: the XOR of the positions (low 8 bits) of the bytes with an
#            odd number of 1 bits, the XOR of those positions inverted, the bytes' column parity
#            (inverted, shifted left twice, low bits 11), their 16-bit sum, and their XOR
#   274-275  two bytes the system happened to hold when the game saved
#
# Bytes 5-273 are XORed with 3. The game means to scramble them with a key that moves on for each
# byte, but the routine does that by patching its own instructions, which changes nothing in the
# flash the game runs from, so the key stays at its first value. A save whose check bytes are
# wrong is deleted by the game, which then starts a new character.
#
# The character, by offset in the save (what is known so far; the rest is left alone):
#
#   5    4  play time in ticks, about 0.74 a second; age is 14 + ticks / 43200
#   9    5  膂力 敏捷 悟性 根骨 容貌 as the character was made
#   15   1  the figure picked when making the character
#   16   1  the master's number, $FF for none; set with 门派 when a teacher takes the character on
#   19   8  name (GB2312, zero-padded)
#   29   1  门派 (sect), 0-8
#   30   1  0 = 男, 1 = 女
#   31   1  age *
#   36   4  经验
#   42   5  膂力 敏捷 悟性 根骨 容貌 now: the made value plus a tenth of the level of 基本拳脚,
#           基本轻功, 读书识字, 基本内功 and 驻颜术 *
#   47   1  福缘, which the game never shows: 顾炎武's tasks are rolled from it (GMUD.md)
#   48   2  生命
#   50   2  the most 生命 can be: 100, plus 20 for each year of age from 14 up to 25, plus a
#           quarter of the 内力 limit (and 红莲教义's level x 根骨 / 10, from level 80 and age 20) *
#   52   2  内力, then its limit (2)
#   56   2  生命's limit for now, lower than the most it can be while wounded
#   59   2  食物, its limit (2), 饮水, its limit (2)
#   67   2  潜能
#   69   4  金钱
#   73   5  the skill in use for 拳脚 兵刃 轻功 内功 招架: its number + $80, or 0
#   78   1  how many skills, then up to 20 of 4 bytes each: number (0-53), level, and 2 bytes
#           of progress towards the next level, which comes at (level + 1) squared. Loading
#           cuts the list short at a number over 53; what lies past the last skill is leftovers
#   159  6  password (zero-padded); the game also takes "psnail" for any character
#   209  1  bit 7 = married, with the spouse's name (8) at 214
#   223  2  法力, its limit (2); shown only for 茅山派
#   229  1  the 法术 in use, as at 73
#
# * The game works these out again each time it loads the save, so this tool does too rather
#   than take values for them. Things carried are not in the save at all: every load starts with
#   the same few.
import sys

SAVE_SIZE = 276
MAGIC = b'\x03GlpD'
KEY = 3
CHECKED = slice(5, 268)   # what the check bytes cover
CHECK = slice(268, 274)
SCRAMBLED = slice(5, 274)

# Where a file keeps the GP160's flash (1 MiB): a flash image is nothing else, and a save state
# of the emulator (core/gp160.c, state version 1) holds it after 72 bytes of header and CPU.
FLASH_SIZE = 0x100000
STATE_MAGIC = b'GP160ST\0'
STATE_VERSION = 1
STATE_FLASH = 72
STATE_RAM = STATE_FLASH + FLASH_SIZE  # the RAM comes next; a running game keeps the save's start at $22EA

TIME, SECT, SEX, AGE, HP_MOST = 5, 29, 30, 31, 50
TICKS_PER_YEAR = 43200
SKILL_COUNT, SKILLS, MAX_SKILLS = 78, 79, 20
IN_USE = (73, 74, 75, 76, 77, 229)  # the skill in use for each kind that has one: its number + $80
# The game's skills by number, and the kind of each as a digit into KINDS.
SKILL_NAMES = (
    '基本内功', '基本拳脚', '基本剑术', '基本刀法', '基本法术', '基本杖法', '基本鞭法', '基本轻功', '基本招架',
    '读书识字', '驻颜术', '八卦刀', '八卦游身掌', '八阵八卦掌', '混元一气功', '游龙身法', '飞蝶身法', '花团鞭法',
    '柳叶刀法', '一剪梅花手', '三花聚顶', '鹤翔身法', '红莲教义', '乱披风杖法', '太祖长拳', '普天同济', '扶桑忍术',
    '无法拳', '无影遁形', '川枫一刀流', '太极剑', '太极拳', '太极神功', '万流归一', '玄虚刀法', '踏雪无痕',
    '雪山内功', '入门十三式', '雪山剑法', '雪影擒拿手', '五禽戏', '鳄灵刀', '赤尻连拳', '猛虎拳', '鹰爪功',
    '龙象般若功', '灵符身法', '天师掌法', '谷衣心法', '天师正道', '万鸦咒', '玄冰咒', '五雷咒', '灵通心诀',
)
SKILL_KINDS = '301161124551003221103251033021103212311021000320356665'
KINDS = ('拳脚', '兵刃', '轻功', '内功', '招架', '知识', '法术')
SECTS = ('普通百姓', '八卦门', '花间派', '红莲教', '尹贺谷', '太极门', '雪山剑派', '兽王派', '茅山派')
# Name, the game's word for it, offset, bytes.
FIELDS = (
    ('strength', '膂力', 9, 1), ('agility', '敏捷', 10, 1), ('insight', '悟性', 11, 1),
    ('constitution', '根骨', 12, 1), ('looks', '容貌', 13, 1),
    ('hp', '生命', 48, 2), ('hp_max', '生命上限', 56, 2),
    ('force', '内力', 52, 2), ('force_max', '内力上限', 54, 2),
    ('mana', '法力', 223, 2), ('mana_max', '法力上限', 225, 2),
    ('food', '食物', 59, 2), ('food_max', '食物上限', 61, 2),
    ('water', '饮水', 63, 2), ('water_max', '饮水上限', 65, 2),
    ('exp', '经验', 36, 4), ('potential', '潜能', 67, 2), ('money', '金钱', 69, 4),
    ('fortune', '福缘', 47, 1),
)
# The five made values, the skill that raises each, and how far on its value now is kept.
RAISED_BY = {9: 1, 10: 7, 11: 9, 12: 0, 13: 10}
NOW = 33
RED_LOTUS = 22  # 红莲教义

# Things carried, which only the running game holds (in a save state's RAM, from $23BB): 20 places
# of an item's number, its top bit set while worn or wielded, and how many. The names and kinds
# are the game's (first bank, names from $8C3F, then 8 bytes an item from $8EC5, the kind first);
# items $4D and $4E have no name there, as the game names them from the save.
ITEMS_AT, MAX_ITEMS, WORN = 0x23BB, 20, 0x80
# The character's own weapon and armour: their names at $22BF and $22C8 (save offsets 232 and
# 241), and the forged weapon's record at $22D1: kind, its type, level, 攻击, a prefix and its
# value (1 毒 on each blow, 3 闪避, 4 命中; 2 does nothing, in gold too), a suffix (1-5, an
# attribute) and its value. Only the copy of GMUD that gmud_gold.py writes forges one and adds
# those when it is wielded; it ends its third bank with GOLD_MARK and its version, which lands at
# $FF0 of a flash block (core/gmud.c's gmud_gold_version looks for it the same way).
OWN_NAMES, OWN_RECORD = 0x22BF, 0x22D1
GOLD_MARK, GOLD_MARK_AT = b'gmud_gold.py', 0xFF0
ATTRIBUTE_NAMES = ('膂力', '敏捷', '悟性', '根骨', '容貌')
ITEM_NAMES = (
    'none', '烤鸡腿', '包子', '酥油茶', '翡翠豆腐', '猪肉', '糖葫芦', '白玉豆腐', '金创药', '生肌膏', '海外仙丹',
    '钢刀', '菜刀', '匕首', '檀香扇', '护手钩', '杀猪刀', '长剑', '缝衣针', '麻绳', '园工剪', '钢杖', '长鞭',
    '鬼头刀', '紫金刀', '梨花鞭', '拂尘', '柳玉刀', '红拂', '白玉萧', '花蝶扇', '河豚毒', '精钢杖', '青锋剑',
    '铁拐', '铁剑', '楚妃剑', '凝碧剑', '细剑', '黑衣', '老花镜', '绿牡丹', '布衣', '精制布衣', '皮背心',
    '粉红绸衫', '红杜鹃', '绣花小鞋', '白玫瑰', '茶花', '轻花绸衫', '洒花缎鞋', '宝蓝缎衫', '夜行衣', '渌水罗衣',
    '轻纱长裙', '黑眼罩', '披风', '武道服', '道袍', '白罗袍', '绸袍', '金锁子甲', '降魔袍', '霓虹羽衣', '雪山白袍',
    '亮银甲', '豹皮', '拳经', '焦黄纸页', '惊天刀谱', '手抄本', '毛笔', '钓杆', '鲤鱼', '牛皮束带', '鱼篓', '', '',
    '青龙坛地图', '地罡坛地图', '朱雀坛地图', '山岚坛地图', '玄武坛地图', '紫煞坛地图', '天徽坛地图', '白虎坛地图',
    '石料', '王蛇胆', '王蛇皮', '兽王令牌', '茅山令牌',
)
ITEM_KINDS = '0' '0000000' '111' + '2' * 28 + '3' * 29 + '4444' '5303523' + '5' * 9 + '1355'
ITEM_TABS = ('食物', '药物', '武器', '装备', '其它', '其它')  # the game's tab for each kind
OWN_ITEMS = (0x4D, 0x4E)
# Bytes 1-4 of each item's 8 in the game's table: a type, then three values. Food adds them to
# 食物 and 饮水, medicine to 生命 (or of type 1 to the 内力 limit); a weapon wielded adds the first to
# 攻击 and armour worn to 防御, and both add the other two, signed, to 命中 and 闪避 (those two names
# are read from which items raise them; the fight code isn't traced). core/gmud.c has the same.
ITEM_VALUES = bytes.fromhex(
    '0000000000a000000078000000b4c80000a0000000f00000003c000000500000003200000050000001010000011900ff'
    '0111000006050000060f0000013705fd01190000061900ff060a000009010000060f0000071c00fe0914000001230300'
    '013700fe094600fe09230000012800ff093700ff060f000001230000013700fe072300000641000007140000061e0000'
    '062d0000063c0000061e0000022d0003000000000000000002050000020f0000030f00ff020a0000000000000a050000'
    '0000000000000000020800000a0a00030200000a02000006020a00050201000000030300040500020205050002050000'
    '020f000002040000033c00fb030a0005020a000802040000032d00fd0328000000a6910000ae910000b6910000be9100'
    '000000000900000000fa0000050200020000000000000000000000000000000000000000000000000000000000000000'
    '0000000000000000000000000000000001010000034600000000000000000000')
WEAPON_KINDS = {1: '刀', 6: '剑', 7: '杖', 9: '鞭'}


def item_effects(number):
    """What an item does, in the game's words: 刀 攻击 55 命中 +5 闪避 -3, or 食物 +160."""
    if not 0 < number < len(ITEM_NAMES):
        return ''
    kind = int(ITEM_KINDS[number])
    type_, first, second, third = ITEM_VALUES[4 * number:4 * number + 4]
    if kind == 0:
        return ' '.join('%s +%d' % part for part in (('食物', first), ('饮水', second)) if part[1])
    if kind == 1:
        return '%s +%d' % ('内力上限' if type_ == 1 else '生命', first)
    if kind in (2, 3):
        parts = ['%s %d' % ('攻击' if kind == 2 else '防御', first)] if first else []
        parts += ['%s %+d' % (label, (v ^ 0x80) - 0x80) for label, v in (('命中', second), ('闪避', third)) if v]
        if kind == 2 and type_ in WEAPON_KINDS:
            parts.insert(0, WEAPON_KINDS[type_])
        return ' '.join(parts)
    return ''


def get(save, offset, size):
    return int.from_bytes(save[offset:offset + size], 'little')


def put(save, offset, size, value):
    save[offset:offset + size] = value.to_bytes(size, 'little')


def check_bytes(body):
    rows = rows_inverted = columns = total = xor = 0
    for i, b in enumerate(body):
        xor ^= b
        total += b
        for bit, mask in enumerate((0x55, 0xAA, 0x33, 0xCC, 0x0F, 0xF0)):
            columns ^= (bin(b & mask).count('1') & 1) << bit
        if bin(b).count('1') & 1:
            rows ^= i & 0xFF
            rows_inverted ^= ~i & 0xFF
    return bytes((rows, rows_inverted, (~columns << 2 | 3) & 0xFF, total & 0xFF, total >> 8 & 0xFF, xor))


def scramble(save):
    """Scrambling and unscrambling are the same."""
    return save[:SCRAMBLED.start] + bytes(b ^ KEY for b in save[SCRAMBLED]) + save[SCRAMBLED.stop:]


def blocks_in_use(data, flash):
    """Where the flash at that offset in the file has blocks in use. The flash is 256 blocks of 4
    KiB; the window they are read through swaps the halves of each 32 KiB. One block is the table
    of the rest: "WQXFlashSX", then from byte 16 four bytes a block, the second being $5E while the
    block is in use. A file that is written again goes to a new block and the old one keeps its
    bytes until it is erased, so the table decides."""
    def block(n):
        return flash + (n >> 3) * 0x8000 + ((n & 7) ^ 4) * 0x1000
    found = set()
    for table in map(block, range(256)):
        if data[table:table + 10] == b'WQXFlashSX':
            found |= {block(n) for n in range(256) if data[table + 16 + 4 * n + 1] == 0x5E}
    return found


def find_save(data):
    """Where the save starts in a file's bytes."""
    if len(data) == SAVE_SIZE:
        return 0
    if data[:8] == STATE_MAGIC:
        if get(data, 8, 8) != STATE_VERSION or len(data) < STATE_FLASH + FLASH_SIZE:
            sys.exit('that save state is from another version of the emulator; this tool needs bringing up to date')
        flash = STATE_FLASH
    elif len(data) == FLASH_SIZE:
        flash = 0
    else:
        sys.exit('not a save state, a flash image or a GMUDSAVEFILE')

    found = {b for b in blocks_in_use(data, flash) if data[b:b + 5] == MAGIC}
    if len(found) != 1:
        sys.exit('more than one GMUD save in that file' if found else
                 'no GMUD save in that file: save in the game (功能 → 存档) first')
    return found.pop()


def skills(save):
    """The character's skills, 4 bytes each: number, level, progress."""
    return [bytes(save[SKILLS + 4 * k:SKILLS + 4 * k + 4]) for k in range(min(save[SKILL_COUNT], MAX_SKILLS))]


def skill_level(save, number):
    return next((skill[1] for skill in skills(save) if skill[0] == number), 0)


def skill_name(number):
    return SKILL_NAMES[number] if number < len(SKILL_NAMES) else 'skill %d' % number


def set_skill(save, number, level):
    """Give a skill a level, adding it if the character hasn't it; level 0 takes it away."""
    had = skills(save)
    kept = [skill for skill in had if skill[0] != number or level]
    if number not in [skill[0] for skill in had] and level:
        if len(had) == MAX_SKILLS:
            sys.exit('%s: the character has %d skills already; take one away first (set it to 0)'
                     % (skill_name(number), MAX_SKILLS))
        kept.append(bytes((number, 0, 0, 0)))
    # A level that changes starts its progress again.
    kept = [bytes((number, level, 0, 0)) if skill[0] == number and skill[1] != level else skill for skill in kept]
    if not level:
        for at in IN_USE:  # a skill that is gone can't be the one in use
            if save[at] == number | 0x80:
                save[at] = 0
    size = 4 * max(len(had), len(kept))  # a slot left empty is cleared
    save[SKILLS:SKILLS + size] = b''.join(kept).ljust(size, b'\0')
    save[SKILL_COUNT] = len(kept)


def settle(save):
    """Work out what the game works out again on loading. Returns the most 生命 can be."""
    age = (14 + get(save, TIME, 4) // TICKS_PER_YEAR) & 0xFF
    save[AGE] = age
    for made, skill in RAISED_BY.items():
        save[made + NOW] = min(255, save[made] + skill_level(save, skill) // 10)
    most = 100 + (min(max(age, 14), 25) - 14) * 20 + get(save, 54, 2) // 4
    if age >= 20 and skill_level(save, RED_LOTUS) >= 80:
        most += skill_level(save, RED_LOTUS) * save[12] // 10
    most &= 0xFFFF
    put(save, HP_MOST, 2, most)
    return most


def show(save):
    who = bytes(save[19:27]).split(b'\0')[0].decode('gb2312', 'replace')
    sect = SECTS[save[SECT]] if save[SECT] < len(SECTS) else '门派 %d' % save[SECT]
    print('%s  %s  %s' % (who, '女' if save[SEX] else '男', sect))
    for name, label, offset, size in FIELDS:
        now = save[offset + NOW] if offset in RAISED_BY else get(save, offset, size)
        extra = '  (%d before skills)' % save[offset] if offset in RAISED_BY and now != save[offset] else ''
        print('  %-13s %10d  %s%s' % (name, now, label, extra))
    print('  %-13s %10d  %s' % ('age', save[AGE], '年龄'))
    print('skills, %d of %d' % (len(skills(save)), MAX_SKILLS))
    for number, level, *_ in skills(save):
        kind = KINDS[int(SKILL_KINDS[number])] if number < len(SKILL_NAMES) else '?'
        print('  %-13d %10d  %s  %s' % (number, level, skill_name(number), kind))


def show_skills():
    """Every skill the game has, kind by kind."""
    for digit, kind in enumerate(KINDS):
        print(kind)
        for number, name in enumerate(SKILL_NAMES):
            if SKILL_KINDS[number] == str(digit):
                print('  %2d  %s' % (number, name))


def item_name(number, ram=None):
    if number in OWN_ITEMS:
        at = OWN_NAMES + (0 if number == OWN_ITEMS[0] else 9)
        name = ram[at:at + 8].split(b'\0')[0].decode('gb2312', 'replace') if ram else ''
        return name or '(the game names it from the save, item %d)' % number
    return ITEM_NAMES[number] if number < len(ITEM_NAMES) else 'item %d' % number


def gold_version(data, flash):
    """Which version of gmud_gold.py made the GMUD in the flash, or 0 for the game as it came."""
    for b in blocks_in_use(data, flash):
        if data[b + GOLD_MARK_AT:b + GOLD_MARK_AT + len(GOLD_MARK)] == GOLD_MARK:
            return data[b + GOLD_MARK_AT + len(GOLD_MARK)]
    return 0


def own_weapon_effects(ram, bonuses):
    """The forged weapon's kind and level, and with bonuses what wielding it adds: 杖 1级 攻击 11
    命中 +7 根骨 +15."""
    _, type_, level, attack, prefix, value, suffix, raise_ = ram[OWN_RECORD:OWN_RECORD + 8]
    parts = [WEAPON_KINDS[type_]] if type_ in WEAPON_KINDS else []
    parts += ['%d级' % level] if level else []
    if bonuses:
        parts += ['攻击 %d' % attack] if attack else []
        parts += ['%s %s' % ({1: '毒', 3: '闪避', 4: '命中'}[prefix], value if prefix == 1 else '+%d' % value)
                  for _ in [0] if prefix in (1, 3, 4) and value]
        parts += ['%s +%d' % (ATTRIBUTE_NAMES[suffix - 1], raise_)] if 1 <= suffix <= 5 and raise_ else []
    return ' '.join(parts)


def stacks(number):
    return ITEM_KINDS[number] in '01'  # food and medicine


def carried(items):
    """The places in use: number, how many, worn."""
    return [(items[i] & ~WORN, items[i + 1], items[i] >= WORN) for i in range(0, 2 * MAX_ITEMS, 2) if items[i + 1]]


def set_items(items, want):
    """Make what is carried, besides anything worn, the (number, how many in all) given, as
    core/gmud.c's gmud_set_items does: places held keep their order, new ones follow in the order
    given, food and medicine stack up to 255, anything else takes a place each."""
    left = [0] * len(ITEM_NAMES)
    for number, count in want:
        if 0 < number < len(ITEM_NAMES):
            left[number] += count
    out = []

    def place(number):
        count = min(left[number], 255) if stacks(number) else 1
        out.append((number, count))
        left[number] = 0 if stacks(number) else left[number] - count

    for i in range(0, 2 * MAX_ITEMS, 2):
        number, count = items[i] & ~WORN, items[i + 1]
        if not count or number >= len(ITEM_NAMES):
            continue
        if items[i] >= WORN or number in OWN_ITEMS:  # as it is, or not at all
            if items[i] < WORN and not left[number]:
                continue
            out.append((items[i], count))
            if items[i] < WORN:
                left[number] = 0
        elif left[number]:
            place(number)
    for number, _ in want:
        if 0 < number < len(ITEM_NAMES) and number not in OWN_ITEMS:
            while left[number] and len(out) < MAX_ITEMS:
                place(number)
    items[:] = bytes(b for slot in out[:MAX_ITEMS] for b in slot).ljust(2 * MAX_ITEMS, b'\0')


def show_items(items, ram, bonuses):
    print('carried, %d places of %d (in the running game)' % (len(carried(items)), MAX_ITEMS))
    for number, count, worn in carried(items):
        tab = ITEM_TABS[int(ITEM_KINDS[number])] if number < len(ITEM_NAMES) else '?'
        effects = own_weapon_effects(ram, bonuses) if number == OWN_ITEMS[0] else item_effects(number)
        print('  %-13d %10d  %s  %s%s  %s' % (number, count, item_name(number, ram), tab, '  worn' if worn else '', effects))


def show_item_list():
    """Every item the game has, tab by tab."""
    for tab in dict.fromkeys(ITEM_TABS):
        print(tab)
        for number, name in enumerate(ITEM_NAMES):
            if number and name and ITEM_TABS[int(ITEM_KINDS[number])] == tab:
                print('  %2d  %-6s %s' % (number, name, item_effects(number)))


def change_items(items, settings, notes):
    """Apply item settings, (number, how many in all), to the running game's places."""
    want = []
    for number, count, worn in carried(items):
        if not worn:
            want.append([number, count])
    for number, total in settings:
        worn = sum(1 for n, _, w in carried(items) if w and n == number)
        if total < worn:
            notes.append('%s: %d worn or wielded, kept; take it off in the game first' % (item_name(number), worn))
        total = max(total - worn, 0)
        if stacks(number) and total > 255:
            total = 255
            notes.append('%s held to 255: the game counts one more past 255 as none' % item_name(number))
        for entry in want:
            if entry[0] == number:
                entry[1] = total
                break
        else:
            want.append([number, total])
    needed = sum(1 for *_, worn in carried(items) if worn) + sum(1 if stacks(n) else c for n, c in want if c)
    if needed > MAX_ITEMS:
        notes.append('not everything fits: that needs %d places and the game has %d' % (needed, MAX_ITEMS))
    set_items(items, [tuple(entry) for entry in want])


def change(save, settings, items=None):
    """Apply NAME=VALUE settings; returns notes for the user. items is the running game's places,
    or None when the file holds no running game."""
    by_name = {key: f for f in FIELDS for key in f[:2]}
    asked = set()
    notes = []
    item_settings = []
    for setting in settings:
        name, sep, text = setting.partition('=')
        if not sep or not text.isdecimal():
            sys.exit('%s: expected NAME=NUMBER' % setting)
        value = int(text)
        if name in ITEM_NAMES[1:] or name.startswith('item') and name[4:].isdecimal():
            number = ITEM_NAMES.index(name) if name in ITEM_NAMES else int(name[4:])
            if not 0 < number < len(ITEM_NAMES) or number in OWN_ITEMS:
                sys.exit('%s: no such item; "items" alone lists them' % name)
            if items is None:
                sys.exit('%s: things carried exist only while GMUD runs, and the game doesn\'t save them; '
                         'start GMUD in the app, close the app, and use its save state (gp160.obj.state)' % name)
            item_settings.append((number, value))
            continue
        if name in ('age', '年龄'):
            if not 14 <= value <= 255:
                sys.exit('age: 14 to 255')
            put(save, TIME, 4, (value - 14) * TICKS_PER_YEAR)
            continue
        if name in SKILL_NAMES or name.isdecimal():
            number = SKILL_NAMES.index(name) if name in SKILL_NAMES else int(name)
            if number >= len(SKILL_NAMES):
                sys.exit('%s: skills are numbered 0 to %d' % (name, len(SKILL_NAMES) - 1))
            if value > 255:
                value = 255
                notes.append('%s held to 255, the highest level there is' % SKILL_NAMES[number])
            set_skill(save, number, value)
            continue
        if name not in by_name:
            sys.exit('%s: no such stat or skill; run without values to list the character\'s, and with '
                     '"skills" alone for every skill' % name)
        name, _, offset, size = by_name[name]
        if value >= 256 ** size:
            sys.exit('%s: 0 to %d' % (name, 256 ** size - 1))
        put(save, offset, size, value)
        asked.add(name)

    for name, _, offset, _ in FIELDS:
        if offset in RAISED_BY:  # with its skill's share, which the game adds blindly, it must fit in a byte
            share = skill_level(save, RAISED_BY[offset]) // 10
            if save[offset] + share > 255:
                save[offset] = 255 - share
                notes.append('%s held to %d: with the %d that %s adds, it can\'t pass 255'
                             % (name, save[offset], share, skill_name(RAISED_BY[offset])))
    most = settle(save)
    if get(save, 56, 2) > most:
        put(save, 56, 2, most)
        if 'hp_max' in asked:
            notes.append('hp_max held to %d, the most the game allows: it grows by a quarter of force_max and '
                         'by 20 a year of age up to 25' % most)
    if get(save, 48, 2) > get(save, 56, 2):
        put(save, 48, 2, get(save, 56, 2))
        if 'hp' in asked:
            notes.append('hp held to hp_max, %d' % get(save, 56, 2))
    if item_settings:
        change_items(items, item_settings, notes)
    return notes


def main():
    if len(sys.argv) < 2:
        sys.exit('usage: python3 gmud_save.py FILE [NAME=VALUE ...]\n'
                 '       python3 gmud_save.py skills|items\n'
                 'FILE: gp160.obj.state, gp160.obj.nor or a copied-out GMUDSAVEFILE')
    if sys.argv[1:] == ['skills']:
        return show_skills()
    if sys.argv[1:] == ['items']:
        return show_item_list()
    path, settings = sys.argv[1], sys.argv[2:]
    with open(path, 'rb') as f:
        data = f.read()
    at = find_save(data)
    save = bytearray(scramble(data[at:at + SAVE_SIZE]))
    if save[:5] != MAGIC or check_bytes(save[CHECKED]) != save[CHECK]:
        sys.exit('the GMUD save in that file is damaged')
    # A save state made while GMUD runs: the game can only be left by its own quit, which wipes
    # the character from memory, so the character's mark there says it runs.
    running = data[:8] == STATE_MAGIC and data[STATE_RAM + 0x22EA:STATE_RAM + 0x22EF] == MAGIC
    items_at = STATE_RAM + ITEMS_AT
    items = bytearray(data[items_at:items_at + 2 * MAX_ITEMS]) if running else None
    if settings:
        was = bytes(save)
        notes = change(save, settings, items)
        save[CHECK] = check_bytes(save[CHECKED])
        assert len(save) == SAVE_SIZE  # what is written must cover the save and nothing after it
        with open(path, 'r+b') as f:
            if bytes(save) != was:
                f.seek(at)
                f.write(scramble(bytes(save)))
            if running:
                f.seek(items_at)
                f.write(bytes(items))
    show(save)
    if running:
        ram = data[STATE_RAM:STATE_RAM + 0x10000]
        show_items(items, ram, gold_version(data, STATE_FLASH) > 0)
    if settings:
        for note in notes:
            print(note)
        if running and bytes(save) != was:
            print('GMUD was running when that save state was made, so it won\'t read the changed save and '
                  'will save over it: quit GMUD, close the app, and change the save again')


if __name__ == '__main__':
    main()
