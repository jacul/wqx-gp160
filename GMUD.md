# GMUD (英雄坛说): how the game works, and what gmud_gold.py adds

A reference for working on GMUD: how the game works, worked out from its code (`gmud160.bin`,
four 32 KiB banks) and the GP160's mask ROM, and how `tools/gmud_gold.py` adds what the port left
out. Using the app's GMUD screens, the tools and the patched copy is in the
[README](README.md#changing-gmuds-character); this file has the rules, the numbers and the
addresses behind them. Most of it is read from the code and data; what was checked by playing in
the emulator says so. Numbers like "内力 ≥ 500" are what the game compares: 内力 is the 内力
limit, and an attribute is its value now (with its skill's tenth) unless it says "as made".

## Where the text lives

- **In the game's own banks** (GB2312): room names and maps (fourth bank), item and skill names
  (first bank, items from $8C3F, skills from $8150), menus and status pages (first bank), NPC
  talk lines and task messages (third bank, from $4227), fight messages (third bank, $6B8F on),
  chore and fishing text (second bank, $B8BB on).
- **In the GP160's mask ROM**, not in the game: NPC names and descriptions, item descriptions
  and the attack lines, in ROM banks $9F and $A0. GMUD reads them through a routine it copies to
  $0EE0, with the ROM bank in $0541. At $4000 of bank $9F is a table of tables; its first entry
  lists the NPCs, a word each, numbered from 1 (1 阿庆嫂, 2 小顽童, ... 31 顾炎武, ...); numbers
  from $7F on are in bank $A0, counted from $7F.
- **Messages** are 0-terminated lines; a message ends with two zeros. They are printed by
  `B43B` (first bank) with the message number in $A6/$A7, or copied into a buffer at $3205 and
  shown with BRK $5D/$2C (group $30). Placeholders: `$N` the attacker, `$n` the one attacked,
  `$l` a body part, `$w` a weapon, `$q` a task's target.
- **Status pages** are templates with fields set in: a kind (1, 2 or 4 bytes of number, 7 for
  text at an address, 8 for text through a pointer), an address and a width. An NPC's own page
  takes its name from $20AD, where the NPC's record is copied (the player's is at $22FD).

## Talking and trades

Twenty-five NPCs have something to say (third bank: their numbers at $4190, records of 5 bytes
at $41A9: a pointer to their lines, an item wanted, how many, an item given). 交谈 shows one of
their lines at random. If they want an item and you carry **exactly** that many of it, they ask
next (yes/no), take them and give their item. Nothing records a trade, so each can be repeated.

| NPC | Wants | Gives |
|---|---|---|
| 小顽童 | 2 糖葫芦 | 老花镜 |
| 厨师 | 1 猪肉 | 菜刀 |
| 荷西 | 30 鲤鱼 | 青锋剑 |
| 老裁缝 | 1 老花镜 | 精制布衣 |
| 盐商 | 1 海外仙丹 | 金锁子甲 |
| 平阿四 | 1 焦黄纸页 | 拳经 |
| 小红 | 1 白玉萧 | 红拂 |
| 食野太郎 | 10 包子 | 惊天刀谱 |
| 侍书 | 1 毛笔 | 手抄本 |

The rest (阿庆嫂, 小书童, 小裁缝, 店小二, 司棋, 浪人乙, and the sellers 卖花妞, 葛朗台, 何铁手,
平一指, 小商贩, 张屠夫, 杂货贩, 茶花女, 张福来 ...) only talk. Talking to someone you were sent to
visit counts the visit and says so, without their trade; the next 交谈 asks.

## Shops

A seller ($FF at offset $0A of their ROM record) has a fifth row in their menu, 交易 (first bank
$5EDC). It shows "要买什么你自己看看吧!", then their goods, copied from the record to $2109 (a
count, then the items), with "现金钱:... 价格:..." for the one on the row. The dial buys one if the
money covers it and there is a place for it ($8AED), and goes back; without the money nothing
happens and the list stays. A price is bytes 6 and 7 of the item's record (first bank $8EC5).

| Seller | Where | Goods |
|---|---|---|
| 店小二 | 客栈 | 烤鸡腿 30, 包子 20 |
| 阿庆嫂 | 豆腐店 | 白玉豆腐 35, 翡翠豆腐 55 |
| 小商贩 | 商业街 | 糖葫芦 50 |
| 张屠夫 | 商业街 | 猪肉 100 |
| 卖花妞 | 商业街 | 白玫瑰, 红杜鹃, 绿牡丹, 20 each |
| 小裁缝 | 裁缝店 | 布衣 8 |
| 杂货贩 | 杂货店 | 麻绳 10, 缝衣针 70 |
| 荷西 | 杂货店 | 钓杆 300, 鱼篓 100 |
| 何铁手 | 兵器行 | 匕首 50, 长鞭 500, 长剑 600, 钢刀 600, 钢杖 700, 皮背心 1000 |
| 平一指 | 药店 | 金创药 2000, 生肌膏 3000 |
| 茶花女 | 玉女峰 | 茶花 40 |
| 张福来 | 大雪山东花园 | 酥油茶 150 |

葛朗台 (当铺) has no goods: his 交易 lists everything carried ($206F: a count, then each place's
item and count) and buys one at a time for 70% of its price, rounded down. Worn things can't be
sold; the list closes when a place runs out.

## Tasks (third bank, $4A6C on)

Four NPCs hand out tasks, one of each kind at a time, and 顾炎武 pays for them:

| Giver | Task | Done by |
|---|---|---|
| 村长 | 请速去拜见 *someone* | visiting them |
| 中年妇人 | 帮忙找 *an item* | bringing it back: "使用$q完成任务吗?" takes it |
| 平一指 | *someone* 阳寿已尽, 你去解决他 | defeating them |
| 捕快 | 近有恶人『*name*』在 *somewhere* 为非作歹 | killing them (see below) |

- **Done**: a visit is done by 交谈 with the person ("我知道了,多谢来访!"); a defeat only by a
  fight to the death (杀), not by 切磋; an item by 交谈 with 中年妇人 while carrying it, not worn:
  she asks "使用$q完成任务吗?", and yes takes it ($4BBF), marks the task done and, in the same
  talk, reported.
- The target is picked at random among those your 经验 has reached. Tables ($570D): visiting and
  defeating share one of 138 NPCs, from 小顽童 at 经验 10 to 娜可露 at 2,000,000; finding items
  has 75, from 烤鸡腿 at 10 to 梨花鞭 at 300,000.
- While a finished task waits for its reward, no new task is given, nor 中年妇人's item taken
  ("看你红光满面,还是先去顾炎武处领赏吧", $4AB9).
- **Reporting**: a task done is told to its giver ("你完成了任务,去顾炎武处领赏吧!"), which marks it
  reported and stamps it with the play time.
- **Reward**, from 顾炎武, for the first three kinds together, if at least one task has been
  reported ("努力吧,干活去吧!" otherwise). A task's amount is worked out when it is given ($4CF4):
  a part meant to weigh the target's 经验 against yours, plus a random part below 福缘 (the save's
  offset 47) and another below 悟性. The first part comes to 0 or 1, because it divides
  200 × (pick + 1) by the table's size plus 256 × the pick (a 16-bit divide fed two separate
  bytes), and what it is then multiplied by stays small. So in practice a task is worth
  random(福缘) + random(悟性), at most 福缘 + 悟性 - 1 (seen: 11 to 35 with 福缘 22, 悟性 20). An
  amount of 200 or more becomes 200 plus the 福缘 part again, so a task is never worth more than
  200 + 福缘 - 1, and that needs 福缘 + 悟性 of about 200. The total is tripled, then 70% of the time
  paid as 经验, otherwise half as 潜能, added with no check (潜能, two bytes, wraps past 65,535).
  福缘 can be left at 255 for good by 扶桑忍术's 忍法影分身 (see Fights). Worked out over every roll
  for 悟性 20: a task is then worth 185 on average instead of 20, and with all three slots
  counting (below) a claim pays 1,163 经验 on average, at most 4,086, and 2,000 or more about one
  claim in five. Tested together: after a 存档 with 福缘 at 255, tasks came out at 196 (平一指),
  35 (村长) and 152 (中年妇人); finishing only 平一指's paid 574 潜能 (half of 383 × 3), and his
  next task, 37, finished alone paid 672 经验 ((35 + 152 + 37) × 3).
- **What counts** (third bank $5484, an oversight in the game, left as it is): 顾炎武 adds up the
  amount of *every* one of the three slots whose stamp is less than 1,200 ticks (about 27 minutes)
  old, reported or not, and then clears only the reported tasks' mark, leaving their amount and
  stamp behind. A task not yet reported has no real stamp: when it is given, the slot takes
  whatever four bytes a scratch place ($310B) holds, often a value far ahead that always counts
  (see below). So:
  - unfinished tasks are paid with the finished one, and stay to be paid again;
  - a task already paid is paid again by any claim within 1,200 ticks of its report.

  Seen in a run, with three tasks worth 30 (村长), 11 (中年妇人) and 25 (平一指), all with stamps far
  ahead: reporting only 平一指's paid (30 + 11 + 25) × 3 / 2 = 99 潜能, where 25 × 3 / 2 = 37 was
  due; reporting 村长's next paid (30 + 11 + 25) × 3 = 198 经验 again, where 90 was due. 捕快's bounty
  plays no part in this beyond the scratch place: its reward is worked out afresh each time and
  paid at the kill.

  It isn't the port's doing: the payout loop and the routine that fills a slot are the same, down
  to the stamp taken from a scratch place, in 黄金英雄坛说 on the NC1020, the original game on the
  NC1020, and the GP150, GP100 and PC2000A / PC1010 versions (read from their code, not run). Only
  gold and this port have 捕快's bounty, and its code is the same in both: the level held to 1-10,
  the reward worked out afresh, and the bounty's own reward paid at the kill.

  What a new task's stamp becomes depends on what last wrote the scratch place ($310B-$310E). The
  top byte decides it: anything but 0 there puts the stamp at least 16,777,216 ticks ahead.
  - **Loading and saving** go through a buffer at $3105 (first bank $4A8A and $4AB1), which puts
    the save's offsets 6-9 there: play time's upper three bytes and 膂力 as made. So straight
    after GMUD starts, and after every 功能 → 存档 that goes through, the top byte is 膂力 and every
    task given counts, whatever the 经验. A 存档 within 300 ticks of the last one ($21AB, set at
    first bank $5193) only says "请稍后再存" and writes nothing; the first after a start always
    goes through;
  - 老婆婆's chores (second bank $B71D) leave their pay there, 20 经验, 10 潜能 and 50 金钱, a
    stamp of 3,276,810 ticks (about 51 days of play), which counts too;
  - giving a bounty leaves 0 there (its message's code clears the lower bytes), which counts only
    in a character's first 1,200 ticks;
  - the rest that write there (third bank $411A, first bank $74D6) leave the top byte alone.

  Tested, all with only 平一指's task finished and reported:
  - a character with 5,104 ticks played, after a chore, tasks worth 30, 21 and 35: 258 经验 where
    90 was due;
  - one with 10,000 经验, after a bounty and then 存档, tasks worth 12, 23 and 12: 141 经验 where
    36 was due;
  - the same without the 存档: 75 经验, as due.

  The scratch place keeps its value after a claim, so later tasks take the same stamp, and each
  task finished from then on pays the other two again, until a chore or a bounty changes it.
- Tasks live in memory, not in the save: quitting GMUD drops them. From $215B, 12 bytes for each
  of 村长, 中年妇人, 平一指 and 捕快: the target's tier (the bounty: its level), 4 bytes of the
  target's table entry (the bounty: the villain's name and place), the target's number ($FF once
  done, $FE once reported; 0 for none), the stamp (4) and the reward (2).
- **Tasks that can't be finished** (an oversight in the game, left as it is): a task given stays
  until it is done, its giver only repeating it, and nothing cancels it but quitting GMUD. The
  pick doesn't avoid the last target or check that the target can still be had, and a killed
  NPC stays dead for the rest of the run (nothing sets an alive bit back). So:
  - a visit or a defeat whose NPC is already dead can't be done, and blocks that kind of task
    until GMUD starts again;
  - so can an item whose only carriers are dead. Of 中年妇人's 75 (table at third bank $5CBC: a
    count, then 4 bytes of 经验 and an item each), 25 are sold, a few come from repeatable trades
    (老花镜, 精制布衣, 菜刀, 惊天刀谱, and 青锋剑 for 鲤鱼, which are fished), and many are worn
    by enough NPCs; but these come from a single NPC each, so once a run: 檀香扇 (公子哥), 绸袍
    (进香客), 粉红绸衫 and 绣花小鞋 (阿庆嫂), 园工剪 (卖花妞), 杀猪刀 (张屠夫), 焦黄纸页 and
    鬼头刀 (阎基; 拳经 is traded for the 焦黄纸页), 白玉萧 (小红), 楚妃剑 (阿绣), 拂尘 (柳如是),
    柳玉刀 (李师师), 河豚毒 (孙悟菜), 披风 and 武道服 (天津虾), 护手钩 (何铁手), 花蝶扇
    (未知火舞), 凝碧剑 (史婆婆), 海外仙丹 (红拂女), 黑衣 (黑衣大盗), 夜行衣 (采花大盗), 紫金刀
    (商剑鸣), 轻纱长裙 (聂隐娘) and 降魔袍 (谷虚道长). The 毛笔 was one too, before gmud_gold.py's
    pick-up in 武馆;
  - killing a seller for such an item (阿庆嫂, 卖花妞, 张屠夫, 何铁手) also closes their shop for
    the run, and their goods are task items too.

  An NPC's things are in their ROM record: 4 items from offset $27 (dropped when killed, worn ones
  with bit 7 set), and for a seller ($FF at offset $0A) a count and the goods after the skills.

### The bounty (捕快)

- The villain is named from 赵钱孙李周吴郑王 and 一二三四五六七八 (孙五, 王八 ...) and waits in a
  random room.
- **A copy of you, scaled**: the bounty has a level from 1 to 10, worth 80% to 125% (80, 85, ...
  125). The villain gets your attributes, and your 经验, 生命 and 内力 limits at that percentage;
  the nine basic skills, and one sect's five skills (八卦门, 花间派, 红莲教, 尹贺谷, 太极门, 雪山剑派,
  兽王派 or 茅山派, picked at random) all at your best skill level times that percentage.
- **Reward**, at once on the kill, not from 顾炎武: R = (80 + a random 0-79) × level as 经验, and
  R / 4 as 潜能 ("你被奖励了: ... 点实战经验 ... 点潜能"). R is worked out when 捕快 gives the bounty
  and kept in its slot, which the kill pays from; the other tasks never touch that slot (顾炎武's
  loop stops before it), so nothing done between the giving and the kill changes it. The one link
  runs the other way: giving a bounty clears the scratch place that new tasks take their stamp
  from (see Tasks), so tasks taken afterwards stop counting unfinished at 顾炎武 until the next
  存档 or start of GMUD.
- **Level**: the first bounty is level 1. Asking 捕快 again:
  - while one runs (1,200 ticks from being given): "在下不是请你去收服『name』吗?"
  - after it ran out unkilled: a new one a level lower (not under 1);
  - after a kill: within 300 ticks of the last being given, "多谢,奸邪暂时已经除尽了,先歇息一下吧!";
    later, a new one a level higher (after 10 it starts again at 2).
- The message "你被奖励了金钱:" sits in the game but nothing uses it.
- **In gold, not in this port: the level after a run-out.** Gold's code for a bounty that ran out
  (its third bank $5950) first takes the old villain off the map with a call (first bank $5225)
  that reloads the room's list of things in it and leaves Y at that list's length, and only then
  reads the level with `LDA $3030,Y`, meant for the bounty's slot. 捕快 stands in a street (map 1,
  room 3) whose list is 66 bytes, so the level comes from $3072, which holds the villain's NPC
  number, $7D: the new bounty is level 124 (125 less one), worth (80 + random 0-79) × 124 =
  9,920 to 19,716 经验 and a quarter of that as 潜能, and its villain is a copy of you at 246%
  (the byte 123 places into a table of ten). After a kill the next is level 2 (the old level is
  read right there), and when that one runs out, asking again gives 124 again. Seen in the
  NC1020's emulator: Y = 66 at the read, level 124 for 15,872, paid at the kill as "15872 点实战经验
  3968 点潜能"; a kill then a level 2 for 184; its run-out then level 124 for 17,856. So in gold a
  bounty left to run out (1,200 ticks, 23 to 25 minutes) and then asked about again
  pays a hundred times the usual, every second bounty. Of the other steps players take, weakening
  yourself first (潜能 to 0, gear and skills off) helps, since the villain is copied from you;
  taking the side tasks and keeping away from others play no part.
  This port takes the villain off differently (clearing a bit of $2060) and reads the level right,
  as asking again after a run-out here shows (level 1 for 138).

## Taking a master (拜师)

With no sect (普通百姓) you may ask anyone below; once in a sect, only its own masters ("你已另有名师,
还想来我这儿偷师学艺吗?" otherwise). On yes you kowtow ("你跪了下来..."), and the save keeps the master
and the sect. Moving to another master of the same sect is allowed. Each master checks in order and
stops at the first failure, saying why.

| Sect | Master | Needs |
|---|---|---|
| 八卦门 | 商宝震 | nothing |
| | 商剑鸣 | 内力 ≥ 500, 混元一气功 ≥ 50, 八卦刀 ≥ 50 |
| | 王维扬 | 内力 ≥ 800, 混元一气功 ≥ 100, 八卦刀 ≥ 100 |
| 花间派 (women only) | 平婆婆 | nothing more |
| | 唐晚词 | 一剪梅花手 ≥ 30 |
| | 桑轻虹 | 一剪梅花手 ≥ 60 |
| | 李青照 | 悟性 ≥ 31, or else 容貌 ≥ 25; 读书识字 ≥ 100; 内力 ≥ 1000 |
| 红莲教 | 方长老 | nothing |
| | 余鸿儒 | 普天同济 ≥ 100, 膂力 ≥ 30 |
| 尹贺谷 | 藤王丸 | nothing |
| | 花十郎 | 无法拳 ≥ 60 |
| | 和仲阳 | 扶桑忍术 ≥ 120, 膂力 ≥ 32 |
| 太极门 | 苍月道长, 古松道长 | nothing |
| | 清虚道长 | 内力 ≥ 1500, 太极神功 ≥ 120, 太极拳 ≥ 100, 悟性 ≥ 28 |
| 雪山剑派 | 雪山教头 | 敏捷 ≥ 22 |
| | 封万剑 | 敏捷 ≥ 23, 雪山内功 ≥ 40 |
| | 白瑞德 | 敏捷 ≥ 22, 根骨 ≥ 32, 雪山内功 ≥ 100, 内力 ≥ 1200 |
| 兽王派 | 花佗 | 悟性 *as made* under 19 ("你这般聪明伶俐,犯不着跟我们一块儿与野兽为伍") |
| | 北海鳄神 | 五禽戏 ≥ 60 |
| | 娜可露 | 五禽戏, 龙象般若功 and 鳄灵刀 each ≥ 100 |
| 茅山派 | 葛洪 | 悟性 *as made* ≥ 28 |
| | 留孙真人 | 天师正道 ≥ 80 |
| | 茅盈 | 悟性 ≥ 40, 法力 limit ≥ 1500 |

Code: first bank $5E95 (the sect rule), third bank $5E37 (the NPC list at $5E62, a check for each
from $5EAA). 八卦门 to 雪山剑派 speak ROM messages $59-$7C; 兽王派 and 茅山派 their own lines at
third bank $635F on.

## Chores for 老婆婆

Only while 经验 is under 5,000 (after that: "你也小有名气了,老身使唤不动你了"). She names one of
扫地, 挑水, 劈柴 ($21A3: 1-3); doing it where the room offers it costs 30, 40 or 50 生命 and pays 20
经验, 10 潜能 and 50 金钱. The room action clears the chore before it looks at 生命 (first bank
$5843), so a chore tried with too little 生命 is lost ("婆婆呀,手都累软了,我们老板都没你狠") and has to
be asked for again.

## Food, water and 生命

Every 15 ticks (about 20 seconds; first bank $A7D9), while both 食物 and 饮水 are above 0, each
drops by 1 and 生命 comes back by 根骨 / 2 + 内力 limit / 16, up to its limit (and the limit by 1, up
to the most it can be). With either at 0, 生命 stops coming back; nothing else is lost.

- **Eating**: the character's own menu, 物品, 食物, the food, 使用. Food can be eaten while 食物 is
  below its limit, and a meal can take it past ($895A). 烤鸡腿 is 160, 包子 120, a 鲤鱼 250.
- **Drinking**: each press of the dial at 平安镇西's well gives 20 饮水 (room action $CD).
- **Putting on**: 使用 on armour or a weapon puts it on, or takes it off if worn. Armour goes in a
  place by its type, one to a place ($8A45); the 钓杆 goes in the hand ($23B9).

## Room actions (first bank, $580A)

A room can offer an action through an object in it: a map entry numbered $C8 or more, whose
number less $C8 picks one of 13 handlers (table at $5817). The game gives these objects no names:
using one goes straight to its action, and the ROM's list of NPC names ends at $C1 (past it come
item descriptions, which are not theirs). Each stands in one place:

| Object | Where | Picture | Action |
|---|---|---|---|
| $C8 | 武馆 (3,1) | $044, the left end of the railing | Nothing: its handler only returns. With gmud_gold.py, a 毛笔 picked up from the floor (below) |
| $C9 | 山间盆地 (1,2) | $04C | Calls third-bank function 1, which only returns here; the text beside it is "联机对战状态", so in gold it is likely the spot for a fight over the infrared link |
| $CA | 老婆婆家 (1,5) | $185, a broomstick | 扫地, while 老婆婆 has given that chore |
| $CB | 平安镇西 (5,7) | $04D, the well | 挑水, while 老婆婆 has given that chore |
| $CC | 平安镇西 (1,7) | $039, a tree | 劈柴, while 老婆婆 has given that chore |
| $CD | 平安镇西 (8,3) | $04D, the well | Drinking: 饮水 +20 up to its limit ("你在井边用杯子舀起井水喝了几口") |
| $CE | 平安镇南郊 (3,4) | none: a spot in the pond | Fishing (below) |
| $CF | 平安镇西郊 (3,8) | $029, a dead tree | If you carry a 麻绳, asks whether you are tired of living and on yes **deletes the save and quits** |
| $D0 | 衙门 (5,7) | $17B, a billboard inside | A notice board: "本镇治安良好", or while a 捕快 bounty runs "本镇正在缉拿人犯『name』" |

$D1-$D4 would do nothing; no room has them. `tools/gmud_data.py rooms` lists the objects by what
they do.

- **Fishing** (second bank $B794):
  - The 钓杆 must be equipped (it is worn like armour, in the hand), or "要是现在有个钓杆该多好啊!".
  - It needs 生命 ≥ 40 ("现在日头这么毒...") and costs 40 生命 a cast.
  - Half the casts get a bite. With a 鱼篓 carried you get one 鲤鱼; without, it slips away.
  - 30 鲤鱼 trade for 荷西's 青锋剑.

## Left out of the port

This version is GGV's port of 黄金英雄坛说, the NC1020's gold edition (see [Editions](#editions)),
redrawn as a 2D world. It keeps gold's NPCs, items and save, but not all of gold's code or world.
What it left out, and whether `tools/gmud_gold.py` brings it back
([Adding gold's NPCs back](#adding-golds-npcs-back)):

| Left out | In the port | Now |
|---|---|---|
| The 石料 errand (石料管事, 工地管事) | They stand at 平安镇渡口 and only talk | Back |
| 白瑞德's sixth sword for a 王蛇胆 | The fight code reads the sword's flag; nothing sets it | Back |
| 华岳's 福缘 for a donation | He stands at 茅山脚下 and only talks | Back |
| 干匠's exam and forge, a weapon of your own | No 铸剑谷; item $4D is named from the save (bit 7 of offset 231) but does nothing | Back, the forge reached through 干匠 |
| The altars (村长's map, eight 坛主 and their 喽猡) | The load code gives back the map of the first altar not cleared (a bit each at offset 208), but nothing sets the bits and no room holds the 坛主 or 喽猡 | Back, placed in existing rooms |
| 轻功's jump between places (gold's F1) | Nothing; the GP160 has no F1 | Back, as 功能 → 轻功 |
| 桃花源 (山大王, 老管家, a house to furnish) | No rooms for it or for 山大王 | Missing |
| Marriage (月下老人, over infrared) | The save fields (bit 7 of offset 209, the spouse's name at 214) and the status page; no room for 月下老人 | Missing |
| 兽王令牌 and 茅山令牌 | Named items with no use | Missing; what gold does with them isn't traced |

- **Gold's special NPCs**: the talk dispatcher (third bank $4A6C, table at $4A7E) kept 6 of gold's
  13 with their own handlers: 村长, 中年妇人, 平一指, 捕快, 顾炎武 and 老婆婆. The other seven are
  石料管事, 工地管事, 白瑞德, 华岳, 干匠, 月下老人 and 老管家; all but the last two are back.
- **Gold's own quirks, kept**: gold has code to save the game with "你已经功德圆满!" once all eight
  坛主 are beaten, but nothing calls it; the patch shows the line without saving.
- **Left in the ROM**: the GP160's mask ROM holds gold's forge, climbing and donation messages
  ($FC-$121, $151-$152); the port shows none of them, and the patch uses its own copies of gold's
  texts.

## Editions

| Edition | Machines | What it is |
|---|---|---|
| Original | NC1020, PC1000, CC800, GP100, GP150 | Six sects, no 茅山派 or 兽王派 |
| 黄金英雄坛说 (gold) | NC1020, NC1020N, CC880, CC980 | The finished one: 84 KiB on the NC1020's ROM engine (BRK group $9E), a side-on street. Has everything above |
| This one | GP160, GP162 | Gold in a 2D world, engine merged into 128 KiB; parts left out as above |
| 白金 (platinum), also 英雄坛说X | NC3000 (built in), PC2000A, PC2000C | Another branch: 逍遥派 and sects of your own, no 茅山派, 兽王派, marriage or altars |

Any edition's program unpacks from its package with `tools/gmud_data.py unpack`.

Gold's new NPCs (its second bank, list at word $4000) are numbered from $7E, exactly as here, so
its code carries over once its memory and system calls are mapped onto this version's.

## The 2D world (fourth bank)

From byte 7, words give offsets (from $4000) to 56 records:

- **Record 0, doors**: 6 bytes each: a word, the room it leads to, x, y.
- **Record 1, NPCs**: 3 bytes each: a picture word and the NPC number.
- **Records 2 on, rooms**: width, height, 00 00, picture words, the name at +18, then width ×
  height tile words at +34. The game numbers rooms from the first of these (room n is record
  n + 2).

A tile's kind is (high byte >> 2) & 7: 0 floor, 1 object, 2 a door (low byte: its door entry), 3 an
NPC (low byte: its NPC entry); other high bits are drawing flags. `tools/gmud_data.py rooms` lists
every room with its NPCs and doors.

### Walking

The step check (second bank $5248) takes the tile word & $1FFF: below $0400 floor and $0800-$0BFF
a door can be walked on, $0400 an object and $0C00 on an NPC can't (nor can the bounty's villain,
$2059-$205B). A door has no conditions: stepping on it always puts you at its entry's room and
tile ($5479, into $2005-$2007). All 54 rooms can be reached on foot from home's (4, 4), where a new
character starts.

Where the character is: $2005 the room; $2034/$2036 the camera in tiles and $2038/$203A in pixels;
$203F/$2041 the sprite on the map's screen. The sprite's top-left in the room is camera + sprite,
and the tile under its feet ((x + 20) / 32, (y + 36) / 32). $2006/$2007 only keep where the room
was entered.

Moving is in pixels, on an 8-pixel grid. A tap at screen (tx, ty) sends the sprite's top-left to
camera + (tx − 16, ty − 32), and it stops at anything in the way; how long the pen stays down
doesn't matter. A tap on or near the sprite (x sx − 6 to sx + 38, y sy − 6 to sy + 56) opens the
查看/物品/技能/功能 menu instead, which then takes the taps. The up and down keys start a walk that
doesn't stop.

`tools/gmud_walk.py` walks the original game this way, with no jumps: the shortest route over
tiles and doors, a tap at the end of each straight run (a door ends one), and a new route from
wherever the character stopped. In the probe, 40 of 40 and 59 of 60 random trips arrived; the miss
was a tile in 客栈 walled in on all sides.

### Talking

Pressing the dial on the map (first bank $4CFA) asks the second bank's $5064 whether anyone is
there, and only then shows their menu (交谈 查看 战斗 切搓, first bank $57D7), or for a thing in the
room (numbers from $C8: the well, the broom, the pond) does its room action at once ($57EB). A
fifth row depends on who it is ($5C4B): 交易 for a seller, 拜师 for a master of a sect, 请教 for
your own master and for 顾炎武. $5064 looks at the
NPC the character last walked into, which the step check keeps at $2054-$2056 (room, x, y; $52BB): they
must be in this room, and the sprite's top-left within 24 pixels of their tile's top-left, across
and down. Standing next to someone isn't enough; you have to walk into them first, and until you
have walked into anyone those bytes hold leftovers. The sprite is 32 × 48 with its feet at the
bottom, so after walking into an NPC:

- from below, the sprite ends 4 pixels from their tile: always near enough;
- from beside them, 12 pixels (from the right) or 24 (from the left), and the feet must be in the
  lower part of the row (the sprite no more than 24 pixels above it);
- from above, 40 pixels at best: you can't talk to anyone from above.

The menu's row is at $053B. `BRK fn, $3n`, as the dial press calls $5064 (BRK $1D, $31), runs the
routine at the word 2 × fn into the game's bank n: from the second bank on, each starts 60 EA and
then those words.

### What is on the screen

GMUD waits for input in one routine (first bank $A646; what came in is in $C7). It calls $A64C,
which loops calling the system's key wait (in RAM at $04C8, from $A674) and moves the character
between waits ($A5CC). So while the game waits, the stack holds 76 A6 48 A6, and above that the
return address into whatever called $A646, which says what is on the screen:

| Return address | Screen |
|---|---|
| $4B3A (the map loop, $4B38) | the map |
| $5AAC ($5AAA) | a message; the dial goes on to the next page or back to the map |
| $5A9E ($5A9C) | a message too long for its box, at the end of a page: only the dial turns it |
| $A167 ($A165) | a question ("...吗?([输入]确认,[跳出]放弃)"): the dial says yes, 取消 no |
| $871C ($871A) | an item list, showing what the item on its row is; any key but $0E (which scrolls the text) goes on to the list |
| $EBA0 | a wait for any key through a system call from another bank, as after a chore's pay |
| $91F4 (the menu routine $91C6, at $91F2) | a menu, told apart by the return address above it (below) |

| Menu | Opened from |
|---|---|
| an NPC's (交谈 查看 战斗 切搓, and the fifth row) | $5BC5 |
| the character's own, across the top (查看 物品 技能 功能) | $4FEE |
| a seller's goods / 葛朗台's list | $5F8F / $5FCF |
| 物品: 食物 药物 武器 装备 其它 接收 | $9B74 |
| the things of one kind: food and medicine / weapons and armour / the rest | $8588 / $85C8 / $8603 |
| what to do with one: 使用 丢弃 发送 | $8882 |

The row is at $053B in all of them, and the dial moves it, except in the character's own menu:
there a tap on a label picks it, and the dial (or a tap on the picked one) opens it. An item list
of one kind shows the things carried of that kind ($206D) in the order they are carried.

The map loop hands each key to a routine through a table at $4B4F (dispatcher $A97E): the dial
press ($0D) to $4CFA, the pen ($00) to $4D2F, which opens the character's own menu when the tap is
on the sprite ($4D03) and otherwise walks. 取消 on the map quits GMUD, and the character in memory
with it.

## Playing itself

`core/gmud_auto.c` plays the original game with nobody at the GP160, for views that show it, such
as a widget. It never writes to the game's memory: it gives the inputs a person would give, held
as long as a finger would (a tap 80-140 ms, a dial turn or press or 取消 70-120 ms), and reads
memory only to know what a person would see.

- **Looking**: every 10 ms of game time it reads the screen (above), the position, the NPC last
  walked into, the tasks, the character's stats, the things carried and 老婆婆's chore. It
  answers only while the game waits, and only once a person's time has passed: 1.3-2.3 s over a
  message (reading it), 0.9-1.6 s over a question, 0.3-0.65 s over a menu, 0.15-0.45 s on the map
  once the character has stopped. The times are drawn from its own seed, so a run can be
  repeated.
- **Walking and talking**: as `tools/gmud_walk.py` walks (`core/gmud_world.c` reads the rooms from
  the game in the flash and finds the routes). To talk it goes below the NPC, or beside them if
  there is no way below, walks into them (the dial up, or a tap on them), and presses the dial once
  $2054-$2056 and the 24 pixels say the game will take it; the well, the broom and the pond the
  same way. If a tap moves nothing five times, or the dial does nothing three times, it keeps off
  that tile and comes round another way.
- **What next**, worked out on the map each time the character stands still, the first that
  applies: collect from 顾炎武; tell 村长 a visit is done; drink at the well when 饮水 is under 80
  (until it is nearly full), and eat when 食物 is under 80 (buying 烤鸡腿 if need be); bring
  中年妇人 her item if carried; take a task from 村长, then from 中年妇人, then once from 平一指
  (a fight it never does: with the stamp it took when given, 顾炎武 adds its worth to every reward,
  as he does hers while it waits; see Tasks); get her item, by buying
  it, trading for it or fishing; do the chore 老婆婆 gave; the trades, each once (精制布衣 by way of
  小顽童's 老花镜, 菜刀, 惊天刀谱, 青锋剑); when 生命 is full and not on the way to a visit, a new
  chore, or once 老婆婆 has none (经验 5,000), fishing until 生命 runs low, for 荷西's 30 鲤鱼 and
  then, when money is short, three at a time to sell to 葛朗台; otherwise the visit. It keeps 60
  money back for food when buying anything else but the fishing gear, eats what the trades want
  only when it can't buy food (a 鲤鱼 is a good meal), and never what 中年妇人 is waiting for.
- **Screens**: the dial on a message; on an NPC's menu, 交易 to buy or sell and 交谈 for the rest;
  in a list, the dial turned to the item and pressed; for eating or putting on the 钓杆, a tap on
  the sprite, a tap on 物品, the kind, the item, 使用, and 取消 back out. On a question, yes only to
  the one the job is for (中年妇人 taking her item, or a trade), no to any other: the dead tree's,
  with a 麻绳 carried, deletes the save. On a menu it didn't mean to open, 取消 (never on the map);
  on a screen it doesn't know, 取消 and then the dial, saying so in the log.
- **Giving up**: a job that goes nowhere in six goes (presses or choices with nothing changing) is
  left alone for five minutes of play.

From a new character, in five hours of game time without help: 91 rewards from 顾炎武 and 40
chores, the 精制布衣, 惊天刀谱 and 菜刀 within 45 minutes, the fishing gear, and 11,735 经验 and
1,928 潜能, against 8,290 and 1,403 without 平一指's task. Every reward paid three times the three
tasks held (156 = 3 × (16 + 8 + 28)), though her task then waited for a 生肌膏 at 3,000 for most of
the run and his was never done. Past 5,000 经验 it goes over to fishing; from a character there, 91
rewards in four hours and the 青锋剑 after about two. An item of hers that only a fight gets
(45 of her 75, from 1 in 25 asks at the start to over half past 85,000 经验) is never brought, and
keeps being paid for, as above. A task given with a stamp already behind would never count (the
log says so); the stamps come from the scratch place described in Tasks, and in the runs, also one
with 75 hours already played, every one counted. On this Mac it plays about 85 times faster than
real time, the game's own drawing as the character walks being most of the work.

## Adding gold's NPCs back

`tools/gmud_gold.py gmud160.bin OUT.bin` writes a copy of the game with five of gold's
NPCs and its altars back, translated from gold's code (its second bank $7882 on, third bank $4A4C):

- **石料管事 and 工地管事** (平安镇渡口): 石料管事 hands out a 石料 while 经验 is 1,000 to 99,999,
  and no sooner than 180 ticks after the last; 工地管事 takes it and pays 经验 / 1500 + 40 as
  经验 and half that as 潜能. Not saved, like the tasks (RAM $2190-$2194).
- **白瑞德** (大雪山寨): to his own disciple with 雪山剑法 at 150 or more who brings a 王蛇胆, he
  teaches 雪花六出's sixth sword: bit 7 of save offset 206 ($22A5), which the fight code (second
  bank $935D) already reads. Otherwise he talks as before.
- **华岳** (茅山脚下): asks for a donation and, from 500,000 金钱, takes it for one more 福缘 (save
  offset 47, up to 250).
- **干匠** (茅山), from 经验 150,000: four spars with 墨邪, each with a weapon he lends (大砍刀, 钢剑,
  钢杖, 长鞭) that must be the one equipped when you win; losing or using another weapon
  takes it back. The fight screen draws the opponent with the map picture of the one faced
  ($2057/$2058, see [Fights](#fights)), which here is 干匠, so the exam puts 墨邪's own ($1D3)
  there for the fight and 干匠's back after. All four passed admit you to the forge, which gold
  reached by walking into 铸剑谷; here 干匠 offers it when talked to again:
  - **Pulling a blade** costs 500 内力 and works three times in five. The type (刀 剑 杖 鞭) is
    chosen from a menu at once, with the up/down keys (gold asked for a digit key and, if the
    game was left first, kept a weapon with no type). The game then saves, and the name is
    asked for at the next load, before the password, as gold does; an empty name skips it.
  - **Upgrading** needs 经验 of at least (level + 1) x 100,000, which it doesn't spend, and spends
    half your 经验 in 金钱 (gold's $6A4F). Each upgrade rolls a new title, prefix and suffix in
    place of the old ones (tiers below) and adds a level, with no top level. It can be renamed
    afterwards. Prefix 1 is a 毒: a blow that lands leaves the opponent 3 rounds of (value + 1) x
    5 damage each ("$N感觉到身体一点点衰弱下去", fight code second bank $B330); prefix 2 is stored
    ($22E2) but nothing reads it, in gold either; 3 adds to 闪避 and 4 to 命中. Suffixes 1-5 are
    膂力, 敏捷, 悟性, 根骨 and 容貌, in the save's order.
  - **Tiers**. The three rolls (gold's $6BCF, $6BE6, $6C3A) share one chain of random numbers:
    the title draws r1 from 0-99, the prefix r2 from 0 to 99 - r1, the suffix r3 from 0 to
    99 - r2, so a high roll for one leaves less for the next.
    - **Title (攻击)**: with top = 经验 / 20,000 - 5 (经验 counted up to 1,100,000, so top is 0 to
      50), a tier k from 1 to top is drawn with weight 20 + (k - 1) x top, favouring the higher
      ones, and the title is (k - 1) x 5 plus 0-4. At the first upgrade's 100,000 经验 it is 0-4.

      | 经验 | Best title | Its inscription word | Average | Best tier's chance |
      |---|---|---|---|---|
      | 200,000 | 24 | 罗刹 | 14 | 27% |
      | 300,000 | 49 | 地火 | 31 | 17% |
      | 500,000 | 99 | 观日 | 65 | 10% |
      | 800,000 | 174 | 华凤 | 116 | 6% |
      | 1,100,000 or more | 249 | 练狱 | 166 | 4% |

      So the last nine title words (浩然 to 轩辕) can't come up.
    - **Prefix**: only when r2 + 福缘 is 80 or more; its value is 3 x (that less 80, up to 40,
      in tens): 0, 3, 6, 9 or 12. Its kind is one of the four at random.
    - **Suffix**: only when r3 is 20 or more and r3 - 20 + 福缘 is 20 or more; its value is 5 x
      (that less 20, up to 80, in twenties): 0, 5, 10, 15 or 20. Its attribute is one of 膂力,
      敏捷, 悟性 and 根骨 at random: never 容貌, so the 容貌 row of words (笑颦 to 天仙) can't come up.
    - **福缘** (save offset 47, from 华岳's donations, up to 250) only feeds the prefix and suffix:
      from 120 every upgrade has a prefix at its best, 12, and a suffix (whenever r3 is 20 or
      more) at its best, 20; from 80 such a suffix is worth at least 15. Reaching for the best
      title wants 经验; reaching for the best prefix and suffix wants 福缘.
  - **Equipping it** (using item $4D, which did nothing in this version) adds its 攻击, prefix
    and suffix, and removing it takes them off.
  - **Inscription**: picked in the bag, it shows gold's line
    "这是一件你自制的兵刃,靠近手柄处写了一行小字:" and three words: the title's, the prefix's and
    the suffix's, for example 破甲绝世地玄 (title 11, 命中 12, 根骨 15). With no prefix gold's text
    stops after the title's word, and so does this. The words (gold's second bank $76D0-$7881):

    | Title | Words, one per 5 points (0-4, 5-9, ...) | 经验 that can reach the last |
    |---|---|---|
    | 0-49 | 锯齿 开光 破甲 狼牙 罗刹 修罗 菩提 金光 雾光 地火 | 300,000 |
    | 50-99 | 烈风 巨索 青冥 白虹 青虹 霓虹 金蛇 紫霞 碧水 观日 | 500,000 |
    | 100-149 | 飞影 太风 太渊 松鹤 凤翔 龙翔 华凤 观日 飞影 太风 | 700,000 |
    | 150-199 | 太渊 松鹤 凤翔 龙翔 华凤 黄龙 玉龙 天龙 莫邪 七星 | 900,000 |
    | 200-249 | 鱼肠 龙泉 三才 五圣 乱神 霸王 天后 帝王 昆仑 练狱 | 1,100,000 |

    A word needs 经验 of (its place + 6) x 20,000 to be possible (锯齿 always is). Gold's list
    repeats 观日 to 华凤, and goes on with 浩然 屠龙 依天 日月 风云 天地 乾坤 无极 轩辕, which no
    title reaches.

    | Prefix | 0 | 3 | 6 | 9 | 12 |
    |---|---|---|---|---|---|
    | 1 毒 | 一品 | 怪力 | 绿波 | 蔓陀 | 鹤顶 |
    | 2 (no effect) | 绿野 | 灵泉 | 天芝 | 玉露 | 蟠桃 |
    | 3 闪避 | 混沌 | 狻猊 | 熊罴 | 麒麟 | 天盾 |
    | 4 命中 | 雷电 | 紫电 | 飓电 | 飞火 | 绝世 |

    | Suffix | 0 | 5 | 10 | 15 | 20 |
    |---|---|---|---|---|---|
    | 膂力 | 泻力 | 合宇 | 人宇 | 地宇 | 天宇 |
    | 敏捷 | 沉水 | 合渊 | 人渊 | 地渊 | 天渊 |
    | 悟性 | 晦明 | 合灵 | 人灵 | 地灵 | 天灵 |
    | 根骨 | 暗光 | 合玄 | 人玄 | 地玄 | 天玄 |
    | 容貌 (never rolled) | 笑颦 | 弱水 | 戏候 | 樱华 | 天仙 |

    So the best weapon possible reads 练狱 then 鹤顶, 蟠桃, 天盾 or 绝世, then 天宇, 天渊, 天灵 or
    天玄.

  Save fields (offsets in the save; the second block in memory starts at offset 198, $229D):
  198 exams passed (bits 0-3) and admitted (bit 7); 231 a weapon of your own (bit 7) and still to
  be named (bit 5); 232-239 its name; 241-248 the name of an armour of your own (item $4E, which
  nothing in this version makes); 250 on its record (kind, type, level, 攻击, prefix and value,
  suffix and value); 266-267 the prefix's fight effects.
- **The editors' mark**: the editors give a forged weapon's bonuses only for this tool's copy,
  since the game as it came names such a weapon but adds nothing for it. The copy ends its third
  bank with "gmud_gold.py" and a version byte (now 1) at $BFF0, which lands at $FF0 of a flash
  block; the core's `gmud_gold_version` and `tools/gmud_save.py` look for it in a block in use,
  and read the names from $22BF and $22C8 and the record from $22D1 of the running game.

### The altars

Gold's code (its second bank $ACFB-$AFE9), with the 坛主 and 喽猡 placed in rooms of the 2D world
where gold has each altar:

| Altar | Map | Room | Who | Reward |
|---|---|---|---|---|
| 青龙 | $4F | 商家堡 | 青龙坛主 | 50,000 经验 |
| 地罡 | $50 | 茅山 | 地罡坛主, 1 喽猡 | 50,000 经验, 60,000 金钱 |
| 朱雀 | $51 | 五指山 | 朱雀坛主, 2 喽猡 | 150 内力 limit |
| 山岚 | $52 | 长白山 (兽王派) | 山岚坛主, 3 喽猡 | 60,000 金钱, 200 内力 limit |
| 玄武 | $53 | 冰火岛 | 玄武坛主, 4 喽猡 | 60,000 经验, 200 内力 limit |
| 紫煞 | $54 | 大雪山东花园 | 紫煞坛主, 4 喽猡 | 3 levels on every skill, 60,000 金钱 |
| 天徽 | $55 | 武当山脚 | 天徽坛主, 4 喽猡 | 3 levels on every skill, 60,000 经验 |
| 白虎 (暗黑) | $56 | 玉女峰 | 总瓢把子, 4 暗黑喽猡 | 3 levels on every skill, 200 内力 limit |

- **村长** gives 青龙坛地图 from 经验 80,000 to someone without one while 青龙 isn't cleared. Gold
  then goes straight on to his task in the same talk; here that waits for the next talk.
- **Seeing them**: gold's altars were rooms only their map led to, so here a 坛主 or 喽猡 is there
  only for someone carrying their altar's map: without it they aren't drawn, their tile is open
  floor and nothing answers. Once their altar is cleared (its map taken), they are gone for good.
- **A 坛主 beaten to the death** clears their altar (bit at save offset 208, $22A7), takes its map
  and pays the reward, shown in a box ("你得到了50000经验值" and so on); one already cleared says
  "你已经过了这一关" and pays nothing. The next altar's map is among the 坛主's things (from the
  ROM, as in gold), and the load code gives it back too. All eight cleared, "你已经功德圆满!"
  follows; the game isn't saved, as gold's own code for that is never called.
- **山岚坛主** knows 猛虎拳 at 120 but has 鹰爪功 in use for 拳脚, so in gold every try of 猛虎拳's
  roar fails ("$p必须配合$k使用"), and in a spar it was the only special he tried. Here he fights
  with 猛虎拳 in use (a hook on 战斗's and 切搓's call to the fight, $5E66 and $5E89), and the
  roar lands. A change from gold.
- **Pictures**: the ROM has none for them on the map, so they borrow other villains' (土匪头领,
  黑衣大盗, 流氓头, 浪人甲, 护院武师; 教众 for the 喽猡).
- **Their strength**: each 喽猡's ROM record has the same stats and skills as their 坛主's (and the
  ROM's records match gold's byte for byte).

The 30 go at the end of the map bank's NPC table (entries 156-185), the rooms after it moving
down 90 bytes into the bank's free space and the offsets updated; each one's floor tile becomes
an NPC tile. A running game keeps the record offsets it read when it started, so after
installing, start GMUD again.

### How it is added

The code goes into the third bank's free space ($8400 on) and the dispatcher's table grows to 11.
Five hooks in the first bank's free space ($AB10) reach it through third-bank function slots 2
to 7, which held only an RTS and which nothing calls (slot 1 also holds an RTS, but room object
$C9, gold's link-fight spot, calls it): one at a load before the password ($4794) for the naming, one
where using item $4D ended ($89F5) for equipping, one where the bag fetches an item's
description from the ROM ($86CE) for the inscription, one after a fight to the death ($6710,
where gold checked for a 坛主) and one where the one met is checked to be alive ($57D7) for the
maps. For the maps too, first-bank function $5F (the alive check the second bank's room drawing
calls at $4EC5) now draws an altar's man without their map as floor (picture 0), and a hook in
the second bank's free space ($BBB0, from $531A) makes their tile open floor when stepping
(tile word 0: a nonzero one there is read as a door). Two more first-bank hooks sit on 战斗's
and 切搓's calls to the fight ($5E66, $5E89) for 山岚坛主's 猛虎拳, 功能's menu address ($501E) is
changed for 轻功's jump (third-bank function 6 for its checks), and the third bank ends with the
mark the editors look for ($BFF0).
The game sums its bytes from file offset $200 when it starts and stops with "程序已被修改" if the
total differs from the one kept at first bank $4109/$410D/$4111/$4115, so the tool updates that.

To test, `tools/gmud_test_state.py STATE ORIGINAL.bin CHANGED.bin OUT.state [DOOR ROOM X Y]` puts
the changed game into a save state that has ORIGINAL installed, optionally sending one door to an
NPC; for example `96 44 2 2` makes 武当山's south exit lead to 平安镇渡口 below 石料管事 (it
updates the self-check total too). Then in `build/gp160-probe`, walk with `key down`/`up` and taps
at the screen's sides, and talk with `key confirm` twice. Room records only move when the NPC
table grows, so a game started with the same build can keep running; otherwise start it again.

A state from nothing, in the probe: `run 6` with no flash loaded; at "闪存中有数据资料" press
`key confirm 0.6` twice (it clears only the emulator's flash); `key cancel`, then
`install build/gmud160-gold.bin`; `tap 15 6` (网络), `key down`, `key confirm` (应用程序),
`key confirm` twice to start 英雄坛说; at 请选择您的人物 `key confirm`; for the name `tap 23 118`
(英) and letters such as a (38,120), b (110,137), c (82,137); then `key confirm` through the
password and attributes to the home. The home's door is entry 17: `17 53 3 7` lands in 茅山 at
(3,12), six steps below 干匠; `17 38 5 7` in 村长家; `17 48 8 18` in 长白山 near 山岚坛主. Wait a
moment after `load` before the first key, or it can be lost.

### A 毛笔 in 武馆

Not gold's. 小书童 says 顾先生 (顾炎武, in the same room) has a pile of brushes and that he picked
one up ("光毛笔就一大堆,我昨天还捡了一支"), and room object $C8 there did nothing, so it gives a
毛笔: "你从地上捡起一支毛笔". Only while none is carried ("地上什么也没有了"), so a pen at a time;
with the bag full, "你身上的东西太多了,什么也拿不起来". The pen is what 侍书 trades for a 手抄本,
and 中年妇人 can ask for either. Otherwise the only pen is 小书童's, to be killed for, and a killed
NPC stays dead until GMUD starts again (nothing sets an alive bit back, and the bits at $23E3 aren't
saved), so one pen a run: one trade or one such task, and the next waited for a restart. With the
pick-up they can be done again and again. The room actions' table entry for $C8 ($5817) points at a
first-bank stub that calls third-bank function 8.

### 轻功's jump

Gold's F1 (its first bank $4E61, from the key table at $4E3D), here an entry in the 功能 menu:

- **Where**: gold only in a town's street (`$48` = 1); here anywhere the 功能 menu opens.
- **Needs**: the 轻功 in use at an effective 30 or more (first-bank function $4C for slot 2: half
  基本轻功's level and all of the sect 轻功's, so 20 each), then 内力 200, which is taken before the
  places show, so cancelling them still costs it (as in gold). Short of 内力, gold's
  "你内力不足,无法施展轻功"; short of 轻功, gold does nothing and the entry says
  "你的轻功还不够火候" (not gold's).
- **Places**: gold's first nine place names ($6391: 平安镇, 商家堡, 玉女峰, 五指山, 冰火岛, 武当山,
  大雪山, 黑森林, 灵心观) as rooms here, 黑森林 (兽王派) being 长白山 and 灵心观 (茅山派) 茅山. Each
  lands where a door into it does: rooms 7 (7,4), 9 (2,3), 18 (15,27), 15 (2,14), 1 (9,16),
  17 (5,17), 19 (7,12), 48 (5,17) and 53 (6,11).
- **How**: the 功能 handler ($5013) loads its menu's address at $501E; the tool points it at a copy
  with 轻功 between 练功 and 存档. A menu table is `00`, the count, `8n 01` (n columns), a handler
  address each, then the labels, each ended by `FF`; a column shows six rows or so, so the nine
  places are three columns of two-character names, which the up and down keys move through by
  column and taps across. The jump leaves all the menus by putting the stack back to the level
  the menu bar kept at $06CA (first bank $4FD6), then does what a door does (second bank $5479):
  the room in $2005, the tile in $2006/$2007 and second-bank function $1B ($54A6). A door also
  sets bit 7 of $2048, which tells the walk under way to stop ($4D89, $4B8C, which clear it); the
  jump doesn't, as with no walk under way it would stop the next walk after one step.

## Fights

- **The opponent's picture** is the map picture of the one faced ($2057/$2058, read from the NPC
  entry by the second bank's step check at $530A; used at first bank $703E), not looked up by
  NPC number.
- **NPC records** (ROM banks $9F/$A0, from the list at word $4000): the name (12 bytes), the
  stats, the skills in use for 拳脚, 兵刃, 轻功, 内功 and 招架 (5 bytes, each skill number + $80),
  then a count and that many pairs of skill number and level. A fight loads them to $20AD on: the
  skills in use at $20DB, the count at $20E0 and the pairs from $20E1 (room for 20).
- **Weapons and armour** (the item table at first bank $8EC5, 8 bytes an item): using a weapon
  ($8A03) adds its first value to 攻击 ($230C), armour ($8A45) to 防御 ($230D), and both add the
  other two, signed, to $230A and $230B. Those two are taken to be 命中 and 闪避 from which items
  change them (heavy armour lowers $230B, light clothes raise it); the fight code that reads them
  isn't traced.
- **A skill's level in a fight**, for an NPC: half its basic skill's level plus the special
  skill's (first bank $61C0).
- **Special moves** check their skills in use, their levels, and 内力 or 生命 before going off, each
  with its own message (ROM $127 "$N的$k修为不够", $128 "$p必须配合$k使用", $54 "$N的内力不够", $14B
  "$N体力不足", $147 "$N刚用完外功,还是先歇歇吧."). For 兽王派 (second bank): 猛虎拳's roar ($A134)
  needs 猛虎拳 in use for 拳脚 at 120, 内力 200 and 生命 100; 鹰爪功's eagle form ($A3EE) needs
  鹰爪功 for 拳脚 and 龙象般若功 for 内功, both at 100, and 内力 100 (costs 50); its eagle ($A4EC)
  the same at 120 and 内力 300 (costs 300).
- **Moves that last** (second bank): a move that changes a stat for some rounds keeps the old
  value in a table ($315B, 6 bytes an entry: the user, then two pairs of old value and which stat,
  then the rounds left), counted down each round ($A82B) and put back when it runs out. When the
  fight ends, $AA2D puts back whatever is still counting, but through the same code a round uses,
  which writes to the player or the opponent by bit 7 of $2069, the side that acted last. So a
  fight that ends on the opponent's turn puts the player's old values into the opponent's
  ($20C0 on), and the player keeps the changed ones (an oversight in the game, left as it is).
- **忍法影分身**, 扶桑忍术's 绝招 ($9764;
  "$N双手合掌身形急转，一声低喝中，身影一分为二，$n一时竟分辩不出真假！"): needs 扶桑忍术 in use for
  内功 at 120, as fights count a player's skill (first bank $7CEC: half of 基本内功 plus 扶桑忍术,
  and nothing at all without 基本内功), and a 内力 limit of 550, and costs 550 内力. For that level
  / 20 rounds it sets 福缘 to 255 and 容貌 (offset 46, the value now) to the level / 5, at least 30.
  With the above, a 切搓 lost on the opponent's turn leaves 福缘 at 255 (seen: 22 became 255, and 22
  went to the opponent's $20C9), and the save keeps it (seen: after a 存档, quitting GMUD and
  starting it again, 福缘 was still 255, and 容貌 now still 45). Tasks given after that are worth
  random(255) + random(悟性), 200 + random(255) when that reaches 200 (seen: 196 where 11 to 35 had
  been usual); see Tasks for what that does at 顾炎武.

## 福缘

The save's offset 47, never shown in the game.

- **Where it comes from**: a new character gets 10 + a random 0-20 (second bank $6B42, kept also
  at offset 14); the creation screen hands out points only to the four attributes.
- **What changes it**: in this port, only 忍法影分身 (see Fights), which sets it to 255, and the
  putting back after it. Nothing else writes it: no item, no NPC, no other move. With
  gmud_gold.py, 华岳 sells one more for 500,000 金钱, up to 250.
- **What it does**:
  - tasks: a task's worth is rolled below it (third bank $4E0F; see Tasks);
  - fights: while it is 255, a blow at the player misses
    ("$N没料到这一击却打空，原来打中的只是个影子！") when a random 0-99 is below 容貌 now (first
    bank $7118). That is 忍法影分身's dodge, and a 福缘 left at 255 keeps it in every fight after;
  - lessons: each adds a random part below 福缘 / 5 to the skill's progress, up to 50 more at 255
    (see Learning and practice);
  - gmud_gold.py's forge: its prefix and suffix rolls (see the forge).

## Learning and practice

- **A level** takes (level + 1)² of progress; reaching it (first bank $78ED) sets progress back to
  0, so what goes over is lost, and works out the attributes now again (膂力 from 基本拳脚 and so
  on, a tenth each).
- **请教, a lesson from a teacher** (second bank $758C): one 潜能 a lesson
  ("你的潜能已经发挥到极限了" at 0), and for 读书识字 also 金钱 by level (5 under 20, then 10, 50,
  150, 300, 500, and 1,000 from 120). It adds (悟性 / 2 + random(悟性)) / 2 + random(福缘 / 5), 悟性
  and 福缘 as they are now. Only up to the teacher's level ("你的功夫已经不输为师了"), and only with
  经验 at least level³ / 10 ("你的武学经验不足"). After each one the game asks "继续学习吗?"; with
  confirm held, about 6 lessons go by a second of play.
- **练功, practice** (second bank $7463, 功能 → 练功): free, and only for the skills in use for
  拳脚, 兵刃 and 轻功 (so never a basic skill, "基本功夫不能练习", nor a 内功 or 招架 one). It needs
  生命 at its limit ("你受伤了"), a weapon for a weapon skill, the skill below its basic skill's
  level ("还是向师傅请教一下吧"), 经验 at least (the basic skill's level)³ / 10 and a 内力 limit of
  (basic + skill / 2) × 10. Each step adds level / 5 + 1; it runs by itself at about 23 steps a
  second.
- **So, to 120**: a skill takes about 17,000 lessons at 福缘 255 and 悟性 20 (34.5 progress a
  lesson; 53,000 at 福缘 22), or about 35,000 practice steps, some 26 minutes.
- **尹贺谷's teachers** (ROM records): 藤王丸 has the basics at 100 (拳脚 120, 刀法 80), 扶桑忍术
  150, 无法拳 120, 无影遁形 100 and 川枫一刀流 60; 花十郎 刀法 and 川枫一刀流 at 120; 和仲阳
  (扶桑忍术 120 and 膂力 32 to take on) has all of them at 140 or more.

## The save in memory

The running game keeps the save in two pieces: offsets 0-197 at $22EA-$23AF, and offsets 198-267
at $229D-$22E2 (so offset 223, 法力, is $22B6). The things carried ($23BB) and the equipped slots
($23B0-$23BA) come after the first piece and are not saved.
