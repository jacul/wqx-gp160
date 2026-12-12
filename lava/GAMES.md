# LAVA programs with source, on the GP160

Every LAVA program we know that has its source, compiled for the GP160 and run on its interpreter, with
what stands between each and playing well on the GP160. Nothing here is fixed yet: this is the
list to work from (2026-10-18).

How: each source compiled with `lavac.py` (the GP160's own compiler writes the same bytes,
`lavac_check.py`), run with `vm_batch.py` and the batch's scripted taps (Enter, ▲ on the strip,
← and → on the buttons, the dial, Enter), the screen looked at five times. Nothing has been
played through by hand.
The batch was run again on 2026-10-19, after the interpreter's drawing, memory and list fixes,
with the interpreter before them beside it: 15 of the 19 that compile show what they showed;
珠宝奇侠, 空当接龙, 贪吃蛇 and 山尘围棋 differ only where they deal or place at random; none stops.
"Memory" is where the program's globals end: the NC1020 has room to about $3B00, the GP160 to
$66C0.

## What all of them share

- **The screen**: all draw in the NC1020's 160×80 under the title row, with the two pages of
  buttons below. None uses the GP160's whole screen (160×144) or the pen.
- **Keys**: ↑ ↓ Enter Esc PgUp PgDn come from the dial and the printed strip; ← → 帮助 空格 F1–F4
  切换 发音 输入法 from the first page of buttons, the letters from the second. A game that moves
  in four directions has ↑↓ on the dial and ←→ on the buttons.
- **Held keys** (CheckKey): a button counts as held while the pen stays on it; the dial can't be
  held.
- **Digits**: the NC1020 has no digit keys; programs read 1–9 from the letters b n m g h j t y u
  (its number overlay). The GP160's letter buttons are labelled with letters only.
- **Saves updated in place** (`r+`, `rb+`) can't be written: the GP160's system opens a file to
  read or to write, not both (README.md, Adding to a file). Saves written afresh (`w`) work.

## Games and programs

| Program | Size, memory | On the GP160 | Keys it reads | Files | Gaps |
|---|---|---|---|---|---|
| 贪吃蛇 | 17464 B, $5254 | Title, menu, the snake moves | ↑↓←→ Enter Esc 帮助 p w | `snake.dat` (it makes it) | Steers with dial and buttons at once; more RAM than the NC1020's |
| 山尘围棋 | 9210 B, $2B7F | Board, cursor moves | ↑↓←→ held, Enter Esc PgUp PgDn F1–F4 切换 空格, letters | Saves by name (`w`, `r`) | 19×19 board in 80 rows; held arrows; stones placed by keys, not the pen |
| 五虎 | 4824 B, $2800 | Title, board, moves | ↑↓←→ Enter Esc F1, a d p q s w z | none | Shared ones only |
| 博士失踪计 | 15986 B, $30F1 | Picture adventure, its menu works | ↑↓←→ Enter Esc 帮助 切换 输入法, I J K | none | Shared ones only |
| 数学代数工具集 | 5504 B, $223E | Menu, a tool asks for a number | ↑↓←→ Enter Esc 帮助, digits by overlay | none | Digits only through the letter overlay |
| 时空RPG引擎 | 36452 B, $590A | Alone: "游戏资源文件丢失". With 忍者正式版's data: title, name, map | any key held (CheckKey 128), GetWord | `/LavaData/MyGame_SC.dat` (name set in the source); saves `rb+` | Needs a game's data under its name; with 天龙八部's data (`Liuye_SC.dat`) it goes back to the list at once (another engine version?); saving can't be written |
| 星易 | 14994 B, $5867 | Its browser lists the folders | ↑↓←→ Enter Esc PgUp PgDn, e; GetWord, FileList | `/exp12.dat`, `tmp.dat` (it makes them) | Writes a file in the top folder; more RAM than the NC1020's |
| 海淀浮生记 | 5649 B, $2B11 | Name, then day 1 and its menu | Enter, digits by overlay | `hd.dat` (beside it); `hd.sav` (it makes it) | Digits only through the letter overlay |
| 珠宝奇侠 | 4733 / 4732 B, $23B8 | Board, play | ↑↓←→ Enter Esc 帮助 | none | Shared ones only |
| 空当接龙 | 7430 B, $2108 | Deal, play | ↑↓←→ Enter Esc PgUp PgDn F1–F3, c; GetWord | none | Cards chosen by keys, not the pen |
| Q版Dancer | 20235 B, $596B | Menu | ↑↓←→ Enter Esc 帮助, a b c v x y; ReleaseKey | none | Timed keys from two places (dial and buttons); more RAM than the NC1020's |
| 扑克21 | 6710 B, $29BC | Bets, cards dealt | ↑↓ Enter Esc 帮助, digits by overlay | `/LavaData/puke.sav` | Shares its save's name with 扑克大战 |
| 扑克大战 | 10811 B, $309C | Title, bets, cards | ↑↓ PgUp Enter Esc 帮助, letters, digits by overlay | `/LavaData/puke.sav` | Shares its save's name with 扑克21 |
| 人机对战版五子棋 | 7133–8696 B, $29C6–$2A2B | Menu, board, the computer plays | ↑↓←→ Enter Esc, g h y | none | Board in 80 rows; stones placed by keys, not the pen |
| 极限井字棋 | 3817 B, $2016 | Title, menu | Esc, b n; CheckKey | none | Shared ones only |
| 神州 (source "Magic") | 37289 B, $424D as ported | **Plays** as ported (`ports/shenzhou.py`, below): title, new game, name, story, the map scrolling as the hero walks, the menu, saving and loading | ↑↓←→ Enter Esc, 帮助 the menu, 输入法 raises the level (a cheat left in), y n; any key held | `GameSource.dat`, `Magic_Save.dat` (with 神州) | As it was: offsets for an older data file (garbage picture sizes, then the GP160 switches off), about 20 KiB of memory (神州's own build stops at the map with 程序内存不够), saves written in place. Left: the shared ones; battles tried only on the PC machine |
| 文书浏览 Reader2 2.4 | 22815 B, $221E | Its file chooser | ↑↓←→ Enter Esc PgUp PgDn 帮助 切换 F1–F3 空格 ., letters; GetWord, FileList | a book; `Reader2.dat`, `ReaderTmp.b16` (`r+`) | Bookmarks and settings can't be written (`r+`); needs a book |
| 文书浏览, older | 9825 / 9534 B, $21A0 / $221E | "打开文件 /1.dat 失败", "/1.ebk" | ↑↓←→ Enter Esc PgUp PgDn F1 F2 切换 ., l q | a fixed book `/1.dat` or `/1.ebk` | Needs that book in the top folder |
| 烃及其衍生物 | 938 B, $2000 | Asks for a formula and works it out | Enter ↑ ←, digits by overlay | none | Digits only through the letter overlay |
| QQ登录 (a fake QQ login) | 3160 B, $264A | Its login screen | Enter ↑ ← 切换 输入法 Esc, digits by overlay | makes `/文本文件/qqnum.txt`, `qqpast.txt` | Digits only through the letter overlay |
| 开机密码, 密码函数 | 372 / 390 B | Password entry | Enter Esc F2 | none | Shared ones only |

Small examples: input routines that work, digits by overlay; a string-to-number routine that
prints and ends; a routine that draws digits as seven segments through `_GRAPH`; a 2-colour
BMP drawer that needs `/LavaData/Scr.bmp`, which none of them comes with. A few more, yan's
two help examples among them, are a few lines each.

The 20 programs from yan's link libraries (and their 7.24 update) are libraries with a test
`main`, and one tool (`dll生成器`); they compile and run, but neither compiler can link a library
(`.y`) yet.

## Ported

Games changed for the GP160 are built by a script in `ports/`, which reads the source and the
data from a folder you give it (they are their authors', so not kept here), changes the source, compiles
it and packs it to install:

```bash
python3 -I lava/ports/shenzhou.py SRCDIR build/lava/shenzhou
```

- **神州** (2026-10-18): the data offsets moved to 神州's file, the 8 KiB of map tiles read from
  the file as they are drawn (32 kept), saving rewritten to replace the file instead of writing
  into it. Tried on the GP160 from the installed packages: the game to the map, the menu, a save
  and loading it (the shipped save loads too). Random play on the PC machine for 6000 keys used at
  most 5177 of the 9331 bytes left for frames. The GP160's own compiler makes the same bytes.

- **神州 on the whole screen, with the pen** (2026-10-18, under way): a fork of the source in
  its own repository, shenzhou-gp160 (the original first, every change a
  commit on top; its `build.py` uses this repository's compiler and packer). So far the map fills
  the 160×144 screen (the game's 10×5 window and two rows more above and below), and the pen
  walks, opens the menu (a tap on the hero), chooses in menus and answers questions. Menus,
  dialogs, shops and battles still draw in the top 80 rows. Seen on the GP160 on 2026-10-19,
  with the interpreter of that day: a battle (the monster's picture, attacking, the monster's
  turn, winning and what it gives), an item and a spell in battle (神眼咒符 shows the monster's
  numbers), talking, and a shop (buying with PgUp/PgDn between the items and 是/否, selling
  from 材料装备, leaving). The battle was reached by switching random battles on in memory (the
  village has none) and the shop through a save changed to stand in it (map 5): nothing that
  plays it differently. Not reached: other monsters, the events that animate tiles or keep the
  screen (ops 13-15), the ending.

## Sources that don't compile

| Source | Why |
|---|---|
| 坦克2004 (three copies) | A struct and a variable both named `bomb`, which yan's compiler refuses too |
| 山尘围棋 ver2.00 | A line spoiled in copying (`for(k=i*5;k putc(c,fp);`) |
| 青蛙冒险 | Part of an old version: a `}` too many |
| 文书浏览 Reader2 2.44 | Calls SetMark, which is commented out |
| 无底洞 | `#bigram`, another compiler's directive |
| yan's compiler and tools | `#if` and `.txt` includes; built by another compiler |
| yan's grey-level and model libraries, `vnt`, `复杂程序` | Libraries (`#start`, `.y`); `vnt` plays the TC800's sound through System, which the GP160 has none of |

Some other C sources are for a 6502 C compiler, not LAVA.
