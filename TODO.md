# TODO

Open work for full GP160 emulation, with what is already known so it can be picked up later.

## PC data sync: 下载资料, 上传资料, 资料同步

The main menu's 下载 tab has three functions for GGV's PC software (HotLink). They exchange
organizer data (contacts, schedule, notes) with a PC over the infrared link. None of them works
in the emulator yet, because our end of the link only knows the link install (into 接收资料)
and taking files from 发送资料.

### 下载资料 (PC to GP160): partly worked out

Today the GP160 searches, connects, gets nothing it understands, and quietly returns to the
menu. What it does when it gets the right partner:

1. **Discovery.** The GP160 runs discovery itself (it is the IrLAP primary). It identifies the
   partner by the nickname in the discovery answer: the first word must be followed by a space.
   `GGV_pcsoft x` or `GGV_pcap x` makes it GGV's PC software (type 0x12), which is what
   下载资料 needs. Our current answer, `GGV GP` (another GP160, type 0x11), and phone names
   make it hang up after two polls. The table is in mask-ROM bank $95 at $5524 (names) and
   $5569 (models), and the matcher is at $53F6. A bare `GGV_pcsoft` matches nothing.
2. **Service lookup.** The GP160 shows 正在通信 and asks our IAS directory, over and over, for
   `Device/DeviceName`, then `IrDA:TinyTP:LsapSel` of `GGV:DataLink`, `OBEX:GGVPCAP`, `OBEX`
   and `OBEX:IrXfer`, and `IrDA:IrLMP:LsapSel` of `IrLPT`. It keeps asking until we offer
   `IrLPT`, then opens a connection to that LSAP (connect data `02`, the TinyTP credit, as in
   发送资料).
3. **Request block.** It sends a 24-byte block in the format GP160s use in 发送资料:
   `01 A0 00 02 00 00 00 00 FF FF FF FF FF FF FF 31 59 00 FF 11 FF FF FF FF`. Byte 0x10 = 0x59
   is the request type; types 0x5x are organizer records.
4. **Our answer.** The GP160 ignores an answer sent in the same turn and resends its block (up to
   five times). An answer sent one turn later is accepted. We tried echoing the block, and
   setting byte 0x11 to EA, E2 or 00 and byte 0x10 to 0x28. The GP160 accepts each one, then
   hangs up.
5. **Not decoded yet.** The 下载资料 program (flash page 3: event dispatch at $4FED, partner
   switch at $794D; type 0x12 sets $2252 = 0x11) then runs a request/reply loop through system
   calls BRK fn $3E/$3A/$48 in group $95 ($7994-$7A0E). It sends a code and waits for reply
   codes 0x0A, then 0x01, then 0x06, retrying each five times. Next step: trace those calls, or
   read the PC side (HotLink's `OutlookSyn.exe` and `wqxlink.exe`, in the collection's
   `GP160/hotlink/data1.cab`; unpack with `unshield`).

The prototype that got this far was a scratch copy of `core/link.c` (not kept). Its changes, to
redo when this resumes:

- When answering discovery, use a PC nickname (`GGV_pcsoft x`, hints `84 20`) when the user
  wants 下载资料. This can't be the default: 发送资料 turns GGV's PC software away.
- In our IAS directory, offer `IrLPT` (IrLMP LsapSel) and accept connects on its LSAP.
- On a 24-byte block from the GP160 there, hold the answer for one turn (as `info_wait` does for
  DataLink).

### 上传资料 (GP160 to PC) and 资料同步 (sync)

- 上传资料 opens a folder browser (个人文档). In the headless runner it ignored a tap on the
  folder, 确认 and the 输入 soft key, and started no link traffic. Not explored further.
- 资料同步 says 无数据可发 when there is no organizer data. Not tried with data.

## Games from other GGV models

Goal: run programs written for GGV's other models, mostly the NC1020, on the GP160. We know
of 181 such programs and well over a
hundred LAVA games. GGV's `.bin` tables (`core/ggv_tables.h`) open packages for every model.

What is known (traced 2026-10-09):

- **The firmware doesn't check the model.** Header bytes 10-11 hold the model number: 160 in
  GP160 programs, 880 in NC1020 ones, and 2000, 1000, 3000 and others for other models. An
  NC1020 program installs and starts, but its first system call turns the GP160 off, because
  the call numbers differ.
- **GGV ported games mechanically.** Comparing the NC1020 and GP160 versions of 叫牌大战,
  疯狂飞行, 打地鼠, 神箭手, 海底探宝 and 金矿探宝, 60-95% of each file is unchanged (金矿探宝
  95%). The rest is system-call numbers, addresses shifted by inserted code, and input handling
  (on-screen buttons, reads of $C7). 智慧方块 and 泡泡龙 also exist for model 2231; not compared yet.
- **Call numbers that changed** (NC1020 → GP160, group:function), from GGV's ports: 8A:14→88:0B,
  8A:1C→88:12, 8A:1F→88:15, 8A:29→88:1F, 8A:2E→88:24 (clear screen), 8A:33→88:29, 8A:35→88:2A,
  C0:07→C0:04 (wait for a key), C2:0D→C6:01. The drawing calls (group C3), C0:01 and CA:3C kept
  their numbers. Comparing the two firmwares (below) confirmed these and added about 460 more;
  the converter has the full table. A fan document describes about 59 NC1020 calls, written as `INT$GGFF`
  (group, then function).
- **NC1020 memory map** (from a fan macro file, and the
  addresses GGV changed in its ports):
  - Graphics screen $09C0-$0FFF (160×80, 20 bytes a row, as on the GP160, whose screen is
    $1060-$1CDF). No ported game writes a screen address into an instruction, but 疯狂飞行
    builds a pointer to $09C0 from two immediates, which GGV changed to $1060. GGV's notes put
    the screen's start address in IO $06 (bits 4-11) and the two low bits of $0C (bits 12-13):
    the firmware's $06=$06, $0C=$4D gives $1060, and $06=$9C with those bits clear would give
    the NC1020's $09C0. The core always shows $1060.
  - Text buffer from $02C0, on both (it was first taken to be $14 higher on the GP160, from a
    few places where GGV had moved a title a row down; see below).
  - System variables GGV moved (NC1020 → GP160): $03FA-$0403 +8
    (font/display type $0402/$0403), $042D-$043C +9 (display mode $042D/$042E, cursor $0433),
    $043F-$0454 +$0B (drawing parameters such as the circle centre $043F), $0464-$0468 +$0F,
    $046E → $047E (the watchdog), $04B9 +2, $04CB-$04CD −7, $05C4 → $0551 (a large app's first
    bank), $072A → $06AE, $1000-$1066 → $0E40-$0EA6 (temporary buffer), $11D0 → $0ED0,
    $120D-$1231 → $1D0D-$1D31 (file-function parameters, same layout).
- **Converter.** `tools/nc1020_port.py` turns a small NC1020 game package (AA A5 5A, model 880)
  into a GP160 one the app installs like any other. It finds the instructions by following the
  code from the entry (patching every byte instead breaks code: an operand byte taken for an
  opcode rewrote a branch), renumbers the calls above, moves the RAM above in absolute operands
  and in pointers built from two immediates (LDx #low, STx zp ... LDx #high, STx zp+1), and sets
  the model. LDX #low / LDY #high pairs are left alone: they are as often coordinates as pointers
  (moving $0F07 striped the screen in 叫牌大战).
- **Keyboard calls.** The first BIOS window's keyboard functions are numbered differently. The
  NC1020's code settles it: its C0:08 waits for a key in the same loop as the GP160's C0:04, and
  its C0:07 waits too unless a flag is set; C0:0A copies the RAM wait routine (GP160 C0:06),
  C0:0D asks "pressed?" (C0:08), C0:0E and C0:0F are C0:09 and C0:0A, and C0:06 does nothing.
  So 07 and 08 both become C0:04. C0:0C (is a key down, read from the keyboard itself) has no
  GP160 counterpart and becomes C0:08. Left as is, NC1020 C0:0D lands on a GP160 serial-port
  read, which runs the infrared code and then returns into the start-up code (the cold-boot
  闪存中有数据资料 question).
- **RAM routine.** The BIOS copies a wait-for-a-key-or-tick routine to RAM: $04C8 on the GP160,
  $04CF on the NC1020 (the whole block sits 7 bytes lower). Games call it directly with the tick
  count from $072A (GP160 $06AE), so jump and call targets below $2000 are moved too.
- **Copied routines.** 枪手阿星, 灭虫手阿星 and 高空飞人 copy a 38-40 byte wait-for-a-key-or-tick
  routine of their own to $13F0 and call it there; on the GP160 that is screen memory, where the
  game's drawing overwrote it (灭虫手阿星 then never reset the watchdog and was turned off after
  4 s) and its bytes showed as a dotted line. The tool finds such copy loops (LDA src,X / STA
  dst,X into $1060-$1CDF), makes them copy onto themselves, sends calls there to the source, and
  treats the routine as code so its addresses move too.
- **Keypad.** Up, down, Enter and Esc have the same codes on both models, and so do the printed
  keys under the screen 跳出, 输入, ⇞, ⇟, ▲ and ▼ (Esc, Enter, page up, page down, up, down), so
  the dial, 取消 and those work as they are; 目录, 名片, 发音 and 热键 switch programs (firmware).
  ⇞ and ⇟ also stand in for ← and →, as in GMUD, unless the game compares the page codes ($13,
  $0E) itself (of nine games only 疯狂飞行 does); then ← and → go on the panel instead. The panel
  holds only what nothing else provides and the game compares against (help, space, F1-F4,
  letters, digits), in as few rows of four as needed at the bottom of y 96-142 (above y 96 sit
  the NC1020's five text lines, which the GP160 draws at y 16-95; taps from y 144 down are
  ignored by the firmware); a game that needs none gets no panel. The panel is the firmware's
  own (GGV's games use it): count at $080C, a style byte per button from $080D (1 = plain),
  rectangles (x1, y1, x2, y2) from $0830, labels (length, GB2312) at ($D4), drawn by C3:14; a tap
  on button N becomes key code $60+N (bbs0 $C573 hit test, pen position at $080A/$080B). Code
  added at the end of the program (in its $FF padding, or appended with the load size raised)
  draws the panel at the start and again after calls that clear or redraw the screen (88:24,
  88:23, 88:0C) and after message boxes (C3:12), and turns codes ($60+N, and ⇞/⇟ when they
  stand in) into NC1020 key codes. Since 2026-10-13 it does that once, when the system hands a
  touch's code over, and leaves the NC1020's code in the key byte; before, it translated where
  the game read a key, which missed games that read the key byte themselves and could have
  translated a letter twice (a-k share codes with buttons 1-11). Programs with no room for the
  added code (two dictionaries, a notepad and two installers) got none then; a large one now
  gets a bank for it. Keys a game looks up in a table of its own (not the system's `Proc_Key`
  table) get no button.
- **Results.** 叫牌大战, 枪手阿星, 大力水手, 高空飞人 and 灭虫手阿星 play, in the top half of the
  screen: ⇞/⇟ (as ←/→) move the figure in 大力水手 and the selection or bid in 叫牌大战, ↓ moves
  the gunner in 枪手阿星, 跳出 or 取消 return to the list. The NC1020 疯狂飞行 starts too. Not checked: whether every game's own
  keys (Z in 枪手阿星, X in 高空飞人) do what they should. The tool lists the calls it left alone
  that aren't known to be the same on both.

- **Survey of GGV-era programs** (2026-10-09). The packages we checked
  hold 180 different programs; 94 are NC1020 programs (model 880): 21 small and 73 large. All 21
  small ones convert, install and start. The nine games among them play: 枪手阿星, 打地鼠, 叫牌大战,
  疯狂飞行, 灭虫手阿星, 海底探宝, 大力水手, 神箭手 and 高空飞人 (help screens and quitting work). The
  rest: 最后的单词 showed 错误 (a message box too near the top, see below); 汉语字典 opens the GP160's pen calibration, because
  NC1020 C2:09 (one of its menu and dialog functions, called with a parameter table in X/Y and
  bytes at $053A/$053B) is calibration on the GP160; the others are NC1020 tools (kernel patches,
  installers, an image viewer and converter, a notepad helper) that quit, power off or open other
  programs. Of the 73 large programs the games include Super Mario (several versions, 37 KiB),
  仙剑英雄传 (84 KiB), 天堂·彩虹 (164 KiB), 火影忍者传 and 金矿探宝 (32 KiB), MagicLines (28 KiB),
  and the LAVA interpreter (15 KiB); the rest are kernels and tools.

- **Large programs** (2026-10-09). The converter takes them too: it follows the code across
  32 KiB banks (a file offset o is seen at $4000 + (o & $7FFF) while bank o >> 15 is mapped), and
  a program's calls into its own banks (BRK fn grp, grp $10-$7F: bank grp & 15, whose routine
  table starts at $4000); each bank that reads keys gets its own copy of the added code, which
  writes nothing to itself (the translation keeps its values on the stack) because it runs from
  flash.
- **Code reached through tables** (2026-10-12). Following jumps and calls from the entry misses
  routines whose addresses a game keeps in tables (each kind of object's routine, in 枪手阿星 and
  most large games), so their calls stayed NC1020 calls: the search found 700 instructions in
  Super Mario and 3,633 in 仙剑英雄传. Now any two bytes outside the known code that give an
  address in the program are tried as a routine, and taken if every path from there decodes to a
  return, a jump or known code without running into the middle of a known instruction, makes only
  calls an NC1020 program could make, and is at least three instructions: 8,646 and 20,445. Two
  bytes that only look like an address can point into the middle of a real instruction and still
  decode, so a candidate that starts inside an instruction of another is dropped if that other
  is unchallenged itself; candidates that challenge each other are both left out.
- **Message boxes** (2026-10-12). C3:12 takes a kind in A and a description at X/Y ($80, two
  bytes, left, top, width in characters, lines, the text's address). The GP160 adds 5 to the top
  for kinds 0 and 3 (25 for kinds 1 and 2; the NC1020 7 and 27) and shows 错误 unless the result
  is at least 16, the row its own programs keep for a title. GGV moved its boxes by hand; the
  converter raises a too-small top to 11, finding the description from the LDX #/LDY # before
  the call or before a JSR to a helper that makes it. That was the 错误 in 最后的单词 (which then
  shows its test screen; its 99:0F is 03:34 on the GP160) and at the end of a game of 枪手阿星.
- **Screen address added to a row** (2026-10-12). 金矿探宝 and 食豆大王 compute a row's offset and
  add the screen's address with ADC #$C0 / STA zp / ... / ADC #$09 / STA zp+1; that pair is now
  moved like the ones built with LDA. Both drew nothing before (they wrote into GP160 system
  RAM at $09C0-$0FFF) and now draw their playfields.
- **The NC1020's menu** (2026-10-12). 推土机 and 泡泡龙 open with C3:14, which on the GP160 is
  the button panel, so they quit at once. On the NC1020 it takes a description at X/Y: a byte
  with the number of items in bits 0-5, bit 6 (run an item's routine as soon as it is chosen)
  and bit 7 (one record for all items); the items' names, 20 bytes each; then a record per item,
  the address of its routine and of its help text. It clears the screen, shows the chosen name
  on text line 3 under a slider, and loops: the arrow keys move (the selection is $05AE, which
  programs set before the call), Enter runs the item's routine and comes back to the menu, the
  help key shows the help text (C2:0D), Esc returns. Games save the stack pointer at the start of
  an item's routine to get back to the menu later. The converter adds a stand-in with the
  keypad code that does the same from GP160 calls, showing the name between ↑ and ↓, and puts
  帮助 on the keypad. Both games' menus choose a level; in 推土机 choosing, help, starting a level
  and 跳出 back to the menu were tried.
- **The tick byte** (2026-10-12). The NC1020's keyboard scan counts in $BB (and steps its row in
  $BA), which games read for random numbers and timing. The GP160 uses $BB for other things and
  has the counter at $C2 and the row at $C8; GGV's ports read $C2 wherever the NC1020 versions
  read $BB, and the converter now does the same, and reads $C8 for $BA. Without it random numbers had nothing changing to draw on, and
  大炮对射 hung waiting for one in range.
- **Clearing the screen** (2026-10-12). The GP160's clear (88:24) leaves its top 16 rows, kept for
  a title; NC1020 games drew there, so the added code cleared those rows too after each clear.
  Since 2026-10-13 the picture is under those rows (below), and this is only for a program with
  no room for the code that puts it there.
- **Where the added code goes** (2026-10-12). After a small program's last byte was wrong for
  games that keep buffers there (推土机 uses memory from $3900, right after its 6,400 bytes). It
  now goes into unused padding at the program's end if that is enough, else at the very top of
  the 8 KiB, with 256 bytes clear below it of anything the program addresses.
- **A game's own RAM at $033A-$0387** (2026-10-12). The NC1020's text buffer is 100 bytes from
  $02C0 and games keep variables after it (大炮对射: $0356-$0367), where the GP160's longer text
  buffer is. GGV moved 大炮对射's to $0E5C on; the converter moves the range the same way
  ($033A → $0E40) instead of with the text buffer.
- **Three things the documents showed** (2026-10-13; [NC1020.md](NC1020.md) is what GGV's and
  fans' documents say the NC1020's functions and variables are, with GGV's names for 214 of the
  calls, checked against the firmware). GGV's own GP160 versions of its games agree with each:
  - The fixed page's jump table is not the same from $E057 on: the GP160 added two entries and
    dropped one. A converted game's call for `cspeed` ($E072) landed on `disp_icon`, so the CPU
    speed a game asks for was never set; `gysdata`, `ProcKey` and `mspeed` were wrong the same
    way. 39 of the 72 NC1020 programs we checked call that part. The converter now moves the calls.
  - The icon buffer ($03F8, ten bytes) is 8 higher on the GP160, and the converter moved only
    part of it, so the loop every game copies from the firmware to clear the icons cleared the
    wrong bytes: the sound signs in the status bar went out. The whole run to $041E moves now
    (`CharAttr`, which marks characters as inverse, is in it), with the arrows' byte ($0400)
    going to $0402 as in GGV's versions.
  - The pointer for reading another bank (`gysdata`) is zero page $C8/$C9 on the NC1020 and
    $BA/$BB on the GP160. 最后的单词 and the dictionaries use it.
- **What GGV's own GP160 versions showed** (2026-10-13). The first collection has both versions
  of eleven games; lining the two up instruction by instruction shows what GGV changed, and so
  what a conversion must. Most of it the converter already did. New from this:
  - The text buffer is at $02C0 on both. The converter had it $14 higher on the GP160, which put
    every line of text a row too low (and 泡泡龙's menu over its keys). GGV left 30 of 34 places
    alone; the other four are titles it moved.
  - The GP160 draws the text's first row 16 dots down, under its title row. GGV's games keep
    pictures and text together by moving the pictures down as well (seven of the eleven, every
    height in the game's code 16 more), or by taking the whole screen and drawing what was text
    as pictures. The converter drew pictures from the top and so had text 16 rows below the
    pictures it goes with: 食豆大王's level number under its box, 大炮对射's labels under their
    gauges. It now puts the picture under the title row as GGV did: screen memory 16 rows
    further on, 16 added to the heights each drawing call is handed (routines in the added code
    stand in for the calls, and take the 16 off the drawing parameters again afterwards, since
    games go on using them), message boxes 16 lower, text left alone. That also ends the trouble
    with boxes near the top. The seven games' pictures land exactly where GGV's are. A program
    with no room for the added code keeps the old layout (坦克大战 did, until the added code
    got a bank of its own: see below).
  - Two numbers a game keeps side by side can look like an address: 推土机 stores 20 columns and
    10 rows as $14 and $0A in two bytes running, which the converter took for $0A14, inside the
    NC1020's screen, and "moved". 叫牌大战, 海底探宝, 泡泡龙 and 坦克大战 had a number spoilt the
    same way. An address built from two constants is now converted only if the program reads or
    writes through it; every real one in the test games is, and none of the false ones.
  - Tables of the screen's row addresses in a program's data (大炮对射, LAVA, Super Mario) have
    to move with the screen. 大炮对射 drew its hills into the GP160's system variables; it draws
    them on the screen now.
  - `_Bdisp_bcd` (8A:31) has a counterpart after all, 88:27.
  - Not done: GGV's versions clear the status bar's signs their own way ($0402 cleared, parts of
    $0400 and $0401 kept, then 88:55). A converted game's NC1020 loop clears more, which leaves
    a small mark at the left of the status bar.
  `tools/nc1020_ports.py` makes the comparison: the converter now writes what GGV wrote for
  345 of 366 calls, 116 of 123 firmware routines and 2131 of 2171 RAM addresses where the
  versions run in step, and the rest are GGV's own changes to a game. `tools/nc1020_try.py`
  converts packages, runs each on the GP160 in the probe with a script of keys and saves the
  screens, and does the same for GGV's own GP160 packages to set beside them.
- **Which games conversion is for** (2026-10-13). GGV published twelve of its NC1020 games for
  the GP160 itself; they are in the first collection's `GP160` folder beside the simulator:
  神箭手 (barrow), 大炮对射 (cannon), 叫牌大战 (fish), 英雄坛说 (gmud160), 金矿探宝 (kinsen),
  海底探宝 (octbk), 疯狂飞行 (plane), 大力水手 (pop), 泡泡龙 (ppl), 打地鼠 (rat), 推土机 (ttj) and
  智慧方块 (wisdom). Converting those gains a player nothing; they are the answer key the
  converter is checked against. What conversion is for is the rest. GGV's own with no GP160
  version: 食豆大王 (azuki), 坦克大战 (tank), 高空飞人 (jump), 灭虫手阿星 (seizer), 枪手阿星
  (shoot), 黄金英雄坛说 (gmud_gold), 星座职场 and 星座爱情 (xz_boss, xz_love), and the readers
  旅游全球话, 有声读物, 托福试题 and 专业字典 (c4, speed, tofel, dict_down), which need their data
  files. Fans': Super Mario, MagicLines, 仙剑英雄传, 火影忍者传, 最后的单词, LAVA and its games,
  and tools. Of these 枪手阿星, 灭虫手阿星 and 高空飞人 play, 食豆大王 and 坦克大战 start and draw,
  最后的单词 shows its test screen, and the others don't run yet.
- **Keys, a full program, and code run from RAM** (2026-10-13; 食豆大王 and 坦克大战).
  - How the pen's keys reach a program. The dial and 取消 are keys: the interrupt puts their
    codes in the key byte. The printed keys under the screen and buttons on it are places for
    the pen. The interrupt only notes a touch (bit 3 of $0990, the place at $0994/$0995);
    `_Bsys_key_proc` (C0:08) turns that into key $80 in the key byte, and `_Bwait_key` (C0:04)
    turns $80 into the code of what was touched ($60 + button, or the printed key's), or 0 for a
    touch on nothing. The firmware's own delay (`delay_time1`) calls `_Bsys_key_proc` as it
    waits, so the $80 is often there before a program asks, and then C0:08 answers with A = 0:
    the test has to be of the key byte, not of A.
  - A game that only reads the key byte (`lda key`, `bpl`), as 食豆大王 does all through, never
    saw the printed keys or the buttons. The converter now puts a call of its own at each such
    read (the read and the instruction after it go into added code), and the key byte then
    holds the NC1020's code. 9 of the 17 test games have such reads.
  - Which keys a game looks for. The old rule took every number the program compares anything
    with, so 坦克大战 got buttons for F2 and D (29 and 100 in its sums) and none for its map key,
    and 食豆大王, which compares with bit 7 still set, got one button. Now a key is followed from
    where the program gets it, through compares, branches, the variables it is stored in, a push
    and pull round a call, and the system's own key tables (`Proc_Key`: 智慧方块, 大炮对射). A key
    the game treats as it treats one the GP160 has is left out (坦克大战: S as 输入, ← and → as
    the page keys). 中英数, which GGV's games turn their sound on and off with and their help
    texts call 切换 or SHIFT, has a button too.
  - `_Bif_pushed` (C0:0C: is a key waiting or held down?) had gone to C0:08, which answers the
    other way round, so 坦克大战 took no keys. It has its own routine now. For "held" it reads bit
    2 of $0990, which the firmware keeps set while the pen is down: holding a printed key or a
    button repeats, the dial does not. GGV's own GP160 金矿探宝 dropped the call and acts once.
  - A program with no room. 坦克大战 fills its 32 KiB but for 116 bytes. The added routines now
    go in a bank after the program's last, with a table of addresses at $4000 as a program's own
    banks have, and the program calls them with BRK, number, group $10 + bank: three bytes, as a
    JSR is, and the dispatcher hands A, X, Y and the flags over and back. What is handed an
    address in the program (a message box, a picture) is still called from the program's bank,
    from a few bytes at its end. The system counts those groups from the program's first bank,
    kept at $0551 ($05C4 on the NC1020); GGV's one-bank games clear that when they start, for no
    reason their own code shows, and the converter takes the clearing out. The menu's stand-in
    reads the program's tables and can't move out, so a full program with a menu gets nothing.
  - Routines run from RAM. 坦克大战 copies five of its routines to $3000-$3212 and calls them
    there. Nothing calls them where they sit in the file, so four were never found as code and
    never converted: its delay stored the count where the NC1020 keeps its timer and called the
    wrong speed routine, so every delay ended at once. Such copies are found now.
  - Past the bottom of the screen. 坦克大战 draws 8 rows at a time with no check, up to 4 rows
    below its 80; on the NC1020 that is free RAM at $1000, here it is the screen under the
    picture. The added code clears those rows while the game asks for keys. Message boxes that
    reach below the 80 rows (cut off on the NC1020) are cleared there once they close.
- **What converting LAVA's interpreter added to the converter** (2026-10-14; lava/README.md has the
  rest). Three rules that hold for any program:
  - An indexed address on the byte before a region that moved (`STA $0FFF,X`, `STA $09BF,Y`)
    is a loop counting down to 1, and goes with the region: 叫牌大战 kept its cards at $1000 that
    way and 高空飞人 cleared the screen so, and both wrote into the GP160's system RAM at $09C0
    or its screen instead.
  - The buffer address a program puts in the file functions' block ($120D/$120E, at $1D0D on the
    GP160) with two immediates is an address and moves.
  - 8A:13 and 8A:20 (a Chinese character's dots; drawing an 8x16 character) are the GP160's 88:07
    and 88:16.
  `convert` takes routines the caller knows of, and `add_code` the panel's keys; it returns the
  first bank's labels.
- **Where the games stand** (2026-10-13; GGV's own NC1020 games are in the first collection's
  `NC1020` folder; tried with scripted keys in the probe, none played through by hand). Of the
  games with no GP160 version, 枪手阿星, 灭虫手阿星, 高空飞人, 食豆大王 and 坦克大战 play: 食豆大王
  eats, is caught, loses and asks to start again; 坦克大战 drives, shoots walls away, meets
  enemy tanks, shows its map and its state, and ends. 最后的单词 shows its test screen. Of GGV's
  twelve, eleven convert and run. Not yet:
  - 英雄坛说, 黄金英雄坛说 and the games made from them (火影忍者传 from the first, 仙剑英雄传 from
    the second: the same calls) stop at ROM group 9E, 53 functions the GP160's firmware has no
    match for at all, and A0:05 and 9F:0F (those two banks' tables have no 60 EA in front). GGV's
    own GP160 英雄坛说 (`gmud160.bin`, a bank longer) must carry that code itself.
  - MagicLines sets the BIOS window ($0A) itself and calls BIOS routines by address; Super Mario
    reads the keyboard through the ports (IO $08/$09/$15), plays FF:20 and draws elsewhere; the
    LAVA interpreter runs since 2026-10-14 ([lava/README.md](lava/README.md)); 天堂·彩虹 is a contest entry filed under
    个人文档 that needs its data file. 有声读物, 旅游全球话 and 托福试题 are readers for data files.
  - 8A:31 shows a number on the four seven-segment digits beside the NC1020's screen. The
    GP160's 88:27 draws it at the left of the status bar, which is where converted games' scores
    now show.
- **Calls in use.** Across 89 NC1020 programs (code found from the entry): 8A 434
  calls, 25 functions; C3 422 (drawing, the same on both); 93 239 in 15 programs; C0 236; 05 172
  in 12 programs; C7 119; 9E 86; 02 84 in 28 (flash bank 2: quitting to the menu and more); C2 73
  (menus, dialogs); CA 27; 03 23 (flash bank 3); a few of 88, 89, 01, 82, A0, CB, 06, C4, 9C, 99,
  08, 8E, 84. 21 programs write the bank registers ($00, $0A, $0D) themselves. The calls into
  flash banks 1 and 5-8, C7 above 18 and CA/CB come from NC3000, NC2600 and NC2000 programs
  labelled 880 (Q-Player3K, CF-Tool, Nand4_0, a text viewer, the NC2000 build of Super Mario that
  calls bank 5). They can't work on an NC1020 either: its kernel has no such functions (C7 ends
  at 17, or 1C in SAILOR's 4.3; windows 10 and 11 hold kernel code and text; banks 5-8 are file
  storage), and its dispatcher ($EB3B in the fixed page) doesn't check the number: it jumps
  to whatever two bytes sit at table + 2 × function.
- **NC1020 firmware** (2026-10-09, ROM 2026-10-12). Both of GGV's simulators give a full set:
  - Sources. `Sim_NC1020.exe` in the first collection is a PackageForTheWeb self-extractor: its
    payload, from the first `MSCF` on, is a plain Microsoft cabinet (`tools/mscab.py` unpacks it)
    holding an InstallShield 5 setup, whose `data1.cab` `unshield` unpacks: `obj_lu.bin` (the
    mask ROM, 24 MiB, three volumes laid out like the GP160's image), `flash.ini` (1 MiB of
    flash with GGV's original system) and the simulator. Fans' files have later kernels: the
    repair tool `Pc端/NC1020修复程序` (`NC1020_BIOS.CORE` and `NC1020N_BIOS.CORE`: flash bank 0;
    `4.3内核.CORE` and `NC1020N_3.1标准内核.CORE`: banks 1-3 and $8000-$BFFF of bank 15; 264-byte
    blocks of 00, $80 + bank, 00, address high byte, 00 01, a check byte, 256 bytes, their XOR)
    and the kernel packages in `Nc1020/Bin/内核` (4.9, 5.3: 128 KiB programs holding banks 1-3).
    The later kernels keep the original's numbers and add 02:26-32, 03:0F-1E, C6:02-06 and
    C7:02-17 (SAILOR's 4.3 also C7:18-1C, serial and infrared).
  - Layout is the GP160's: BIOS windows 0, 2 and 3 and the fixed $E000 page in bank 0, windows
    4-7 in bank 1, routine tables for groups 02 and 03 at $4000 in banks 2 and 3, ROM groups 81
    to 9E. Group numbers work as on the GP160 (a fan list of the NC1020's system calls: 0x = flash
    bank x, 1x-3x = the program's own banks counted from $05C4, 8x-Bx = ROM bank, Cx = BIOS
    window x, FF = background music from ROM bank 84). The dispatcher ($EB3B) can send single
    ROM functions to flash bank 3 through a table at $BF00 there; the 4.x kernels do that for
    91:05 only.
  - Method (`tools/nc1020_calls.py`): each NC1020 routine table entry is matched with the GP160
    routine whose instructions agree best (absolute addresses ignored); well-matched routines
    are then walked side by side into the routines they call. Where both firmwares make a system
    call at the same place, that pairs the two calls; where both use a RAM address, that gives a
    RAM move. Ties (wrappers that look alike) go to the candidate the firmwares' own calls point
    to, then the one whose inner routines match, then the one in step with a decided neighbour.
  - Results: 473 call pairs in the converter: 294 by matching code, 144 by the calls the
    firmwares make at the same places, 14 by one such call, and 21 by hand (GGV's own from its
    ports: 8A:12, 14, 1F, 21, 2F, 33, C0:07, C2:0D; runs filled in between matched neighbours;
    C2:0E, a match just under the bar; C0:06, 0C and 8A:31 read from the code). The original
    kernel and 4.9 give the same pairs wherever both have the function. Drawing (C3:01-13), C5:01-0A and 02:01 are the same;
    BIOS window 0's file functions are 5 lower on the GP160 (C0:10-2A → C0:0B-25); the plain
    wait for a key, C0:08, is C0:04; ROM group 8A is 88, 93 is 98 (same numbers up to 11), 89 is
    88:3B and up, 92 → 99, 98 → 97, 90 → 8F, 8F → 8E, 9D → 87, 9B → A1; 99:0F is 03:34. The RAM
    moves agree with the ones from GGV's ports and add $05AC-$05C7 (−$73), $1200-$120C (+$B00),
    and neighbours of the known runs.
  - No counterpart: ROM group 9E (see 英雄坛说 above); the menu C3:14 (the converter adds its
    own); C2:05 (the firmwares' own calls disagree about it); C0:03 (hardware set-up); 02:22
    (the 英雄坛说 family; GP160 02:30 looks related but differs).

One more thing [NC1020.md](NC1020.md) showed is not dealt with: `_Brepeat_key` (C0:07) returns
at once when `repeat_key_flag` ($0466) has bit 7 set, and is treated as `_Bwait_key`. Five games
set that flag and play all the same.

Next steps:

1. Play 食豆大王 and 坦克大战 through by hand: a script of keys shows that they run, not that a
   level can be won. Whether 坦克大战's speed is right is not known either: its delays are now
   the lengths it asks for, but nothing here says how fast the NC1020 ran it.
2. The 英雄坛说 family: what ROM group 9E does, and how GGV's GP160 version replaced it. No
   document lists group 9E; it is the NC1020's alone.
3. Programs that call BIOS routines by address (MagicLines): the tool already pairs routine
   addresses, so those calls could be renumbered like system calls.
4. Programs that read the keyboard through the ports (Super Mario): translate the port reads.
   NC1020.md has the matrix they expect.
5. The other games with no GP160 version that start (最后的单词), and GGV's two 星座 programs,
   which are lists and dialogs, not games: they read no keys themselves.
6. C2:05, `_Bproc_menu`: a numbered list of items (tools, 有声读物, 旅游全球话). NC1020.md has
   its table.
7. The rest of the upper zero page ($B0-$FF): programs use nearly all of it, the converter
   moves four bytes, and what the GP160's firmware keeps in the others is known only in part
   (NC1020.md has the table).
8. LAVA: the GP160's own interpreter and compiler replace this route (lava/PLAN.md has the steps
   and where they stand); the converted interpreter stays, to test against.
9. A held dial: the firmware has no flag for it as it has for the pen, but its key scanner keeps
   what it last read of each dial key at $C3-$C5 (NC1020.md), which `_Bif_pushed` could read.

The programs belong to GGV and to fans, so they stay out of this repository; the converter and
its tables are ours.

## GMUD (英雄坛说)

`tools/gmud_save.py` changes the stats and skills of the character in GMUD's save, and so does
the iOS app (Settings → GMUD → Character, through `core/gmud.c`), which also keeps backups of the
save and puts them back (Backups); the tool's header has the save's layout. Both also change what
a running game's character carries (Things Carried), which the save doesn't hold. The desktop app
has none of these yet: F5 copies the save out with everything else, and nothing there puts it back.
What follows is what else was found on the way (2026-10-09), for the next steps.

- **Not settable yet, but known** (offsets in the tool's header): a skill's progress to its next
  level, the skill in use for each kind, the name, sex, 门派 and master, the password and the
  spouse. A 太极门 character taken on in play (2026-10-12) has 门派 5 and master $62, and its skills
  in use read $A2 for 兵刃 (玄虚刀法) and $A1 for 轻功 (万流归一), with none yet for the other kinds.
- **Skills.** The game's own check allows 20 ($7DDD), though when it starts it clears only the
  first ten: slots past the count hold whatever the memory held before (seen: FF, and what look
  like bytes left by other programs), and the game walks only as far as the count. 知识 skills have no "in use": the
  kind's place in that list would be the count itself. In the 技能 menu a skill's line shows its
  rank, level and progress (太极拳 at 212: 震古铄今 212/0), and 确认 on it ticks it as in use. The
  attributes take a skill's share without a check (ADC, STA), so 膂力 250 with 基本拳脚 at 100
  would come out as 4; the editors hold the attribute to 255 less the share.
- **Still unknown:** the value made at random beside 容貌 (offsets 14 and 47; perhaps 福缘), offset
  28 (a small count the game sets to 5 and counts down), the 32 bytes at 166 that a new character
  clears, and most of the last 70 bytes (198-267), which hold flags.
- **What skills change.** The attributes and the most 生命 can be follow skills and are worked out
  again on loading (the tool's header has both). Skills also decide how far practice raises the
  内力 and 法力 limits. Each 功能 → 内力 adds a tenth of the effective level plus a fifth of 根骨 to
  内力 until it is twice the limit; then, if the limit is under effective level × 10 + (age up to
  60, less 14) × 根骨 as made + 经验 / 1000, the limit goes up by one and 内力 back to 0 (second
  bank, $7CE5; 法力 the same at $7DD9, with the 法术 in use). The effective level is half the basic
  skill's level plus the level of the skill in use for that kind (first bank, $7CEC). Nothing
  cuts a limit already above that, so one set by hand stays, but practice won't raise it further.
  The 食物 and 饮水 limits come from 膂力 as made, once, when the character is made, and no skill
  moves them. The limits' part is read from the code and not yet tried in the game.
- **Things carried are not saved.** The game keeps them at $23BB, 20 pairs of a number and a count,
  outside what it saves, and every load sets them again: 布衣 ($2A), plus $4D when bit 7 of $22BE
  is set and one of $4F-$56 picked by the low bits of $22A7 (both saved flags). 烤鸡腿 is 1. So
  changing what is carried means changing the running game's memory, which a save state holds
  (the RAM follows the flash in it), not the save; both editors now do that (2026-10-18).
- **Items** (first bank): 92 names from $8C3F, each ended by $FF (0 is "none"; $4D and $4E have
  none, as the game names them from the save, at $22BF and $22C8), then 8 bytes an item from $8EC5:
  kind (0 食物, 1 药物, 2 武器, 3 装备, 4 书, 5 其它; 4 and 5 both show under 其它), a weapon's or
  armour's type, then what it does (for food: how much 食物 and 饮水; for medicine and wearables:
  the bonuses), and a price (2 bytes, last). $8AED adds one: food and medicine raise the count of
  their place, anything else takes a free place. Using a weapon ($8A03) sets the number's top bit
  and $2324, armour ($8A45) the top bit and a slot at $23B0 + its type, each adding its bonuses to
  $230A-$230D; taking it off takes them away, which is why the editors leave worn things alone.
  The 物品 menu lists a tab by walking the 20 places ($8640), so places need not be packed, but
  the editors pack them. The game was left running by every way tried but its own quit (目录 and
  power are game keys inside it), so the character's mark at $22EA says it runs.
- **Memory.** While it runs, the character sits at $22EA-$23AF and $229D-$22E2 in the save's
  order: offset n is $22EA + n up to 197, then $229D + n - 198. A proper quit clears the first
  range; leaving by 目录 or the power key doesn't. The game won't save again until play time
  reaches the four bytes at $21AB, 300 ticks (some 7 minutes) after the start or the last save;
  until then 存档 answers 请稍后再存.
- **Code.** GMUD is four 32 KiB banks, each run at $4000. Banks after the first begin with a table
  of their functions (a word each from $4002), called as BRK function $30 + bank. In the third:
  $10 saves ($65B2), $11 loads ($66F3), $12 deletes the save, $14 makes the check bytes ($68DC).
  In the second: $22 makes a new character ($6ACF: figure, name, password, then the four
  attributes), $23 asks the password ($7005), $03 multiplies. In the first, $4A8A gathers the
  save from the two ranges and $4AB1 puts it back, $4966 and $49C9 work out what a load works out
  again, $7939 adds the skills' share to the attributes, and $7DDD adds a skill.
- **Tables** (first bank): the 54 skill names from $8150, each ended by $FF, then two bytes a
  skill from $8330: its kind (0 拳脚, 1 兵刃, 2 轻功, 3 内功, 4 招架, 5 知识, 6 法术) and, for 兵刃,
  the weapon. The 门派 names are at $63A4. The status pages are text at $54A8 with fields set in:
  a kind (1, 2 or 4 bytes of number, 7 for text), an address and a width, which is the quickest
  way to see what a number on screen is.
- **Driving it from the probe.** A tap on the picture opens the menu (查看 物品 技能 功能); ⇞ and ⇟
  (taps at 104,170 and 120,170) move left and right and turn the pages of 查看, the dial moves up
  and down, 确认 chooses. 功能 → 存档 saves. Where a name or the password is typed, a tap at
  23,120 brings up the letters: column k of the keyboard is at x = 7 + 14.5 k (the first letter
  of the top row is k = 1, of the middle row 2, of the bottom row 3) and the rows are at y = 105,
  120 and 136, with the digits at 89.

## LAVA on the GP160: assumptions to check

What the GP160's own LAVA (lava/) rests on without a reference or a test, listed 2026-10-18 after
the strip-key bug (a key counted as held wherever the pen went next; NC1020.md, The NC1020's keys
on the GP160). Most likely to matter first. What has been checked since is listed after.

### Still open

- **Timing on a real GP160.** All timing checks run on the core; the CPU speed and how often the
  keys are scanned on the GP160 itself were never measured, and nothing was compared with a real
  NC1020, so a game whose difficulty is its speed may run faster or slower than it did. Delay
  also can't tell a whole second without a clock reading from none (its counter is 8 bits).
  Needs measurements on the hardware.
- **The phone.** It still has the interpreter and 神州 from before all of these fixes. Copy
  build/lava/LAVA160.bin over once it is connected (神州's program is unchanged). Files the old
  interpreter made there (sources saved in the editor, 神州's saves) have blocks the system drops
  at a cold start: save them again with the new interpreter, or export them, before one.
- **The rest of 神州.** Not reached: other monsters' pictures, the events that animate tiles or
  keep the screen (ops 13-15), the ending (GAMES.md, Ported).
- **Math (D4) left out on purpose** (decided 2026-10-22): it is the float functions of LeeSoft's
  later LavaX, which also has a float type, float constants, about 22 float instructions and `%f`;
  without those Math is of no use, and yan's compiler (which ours follows) has none of it. No
  program we know uses it; it still stops a program that does. SetList and System are
  done (2026-10-22, check_system).
- **The PC test machine** (lavarun.py) has no keys and no screen, so it passes what the GP160
  fails: twice so far (frames past program memory, the strip keys). Every change to keys or
  drawing needs a run in the probe. A standing caveat rather than a task.
- **GAMES.md.** "Runs" there still means a menu or a game reached under the batch's scripted
  taps; none of the 19 was played through except 神州.

### Checked since (2026-10-18)

Each has a check in lava/tests (all pass, 2026-10-18); most found a bug that is now fixed.

- **Drawing on the whole screen.** WriteBlock, GetBlock, XDraw and Line are compared with a
  pixel model in Python in both screen sizes, including full-height pictures and clipping
  (check_drawing, check_lines). Found and fixed: a picture row crossing into the next RAM bank
  read the wrong bank; GetBlock lost X past 255 and negative X; XDraw's right shift dropped
  the bit carried between bytes; long lines overflowed and went the wrong way.
- **Function parameters at RAM bank boundaries** (check_bank_frames). A parameter copy crossing
  into the next bank went to the wrong place; fixed, 22 cases including 63 parameters.
- **Fresh memory for each program** (check_reset). The second RAM bank kept the last program's
  data; now cleared at start, and an Exec child's caller gets its own bytes back.
- **Files and paths** (check_files, check_paths). Three files, handle reuse, the exact end, a
  second open of an open file and deleting an open file refused, on the GP160 and the PC
  machine alike; 16-byte folder names. Found and fixed: a name or path too long was cut short
  and used anyway, so a DeleteFile could delete a different file.
- **Timing on the core** (check_timing). Delay from 0 to 32767 ms, the clock wrapping, Getms
  ticking at 256 a second, full speed again after a delay with the pen down. Found and fixed: a
  program held up for a moment made Delay(3000) take about 3.12 s.
- **The program list** (check_program_list). A tap on a row chose the one below it; fixed. Moving
  through the list works past entry 127 and at both ends.
- **Strip keys and held keys** (check_keys): the bug this list started from.

### Checked since (2026-10-19)

All checks in lava/tests pass (2026-10-19).

- **Files a program makes, after a cold start** (check_coldstart). Found and fixed: the system's
  create call takes a flags byte the interpreter never set, so the files and folders it made
  were dropped at the next cold start, the folder keeping their names and sizes (NC1020.md,
  Files). Retired blocks: erased at a cold start and whenever an install needs the room, not by
  the power key; a failed install on the phone meant it was really full.
- **The power key** (check_keys). Found and fixed: it did nothing while a program ran. The
  system's key check means to turn off for it but a slip in it hands the key back (NC1020.md,
  keys); the interpreter now turns off as the system means to. On again, the GP160 starts at its
  main menu, as it does from its own apps.
- **The first moment of a screen touch and the dial** (check_keys). A tap reads down once to a
  program polling CheckKey(1) without a pause, at any spacing tried (0-40 ms) and for taps of
  0.05-2 s; Inkey and getchar give one key a tap. The dial reads held for as long as it is
  held, up, down and pressed.
- **The alarm and a 行程 reminder** (check_alarm), set through the GP160's own apps, ring while a
  program runs (when it next asks for a key) with its memory unchanged and its screen not drawn
  over. The battery is read only at a cold start and by the main menu. The app's installs and
  exports report busy while a program runs; the infrared link needs 通讯.
- **Files by any path** (check_files). A file open once is refused through ., .. and from the
  top, on both machines.
- **LAVA 3.0's functions.** FindFile's entry 0 is `..` and the files follow from 1, as yan's
  findfile reads a LavaX folder and his notes and examples start at 1 (it counted from 0 here).
  Exec passes its parameter as the child's command line and GetCommandLine (LavaX 3.5's) reads
  it, "" for a program from the list; SetPalette sets no colour and says so (check_native).
- **The compiler's directives** (check_directives). `#skip`, `#begin`/`#end` and `#loaddata`'s
  three forms do what yan's help says, with its examples, on both compilers.
- **神州 on the GP160**: battles, items and magic in battle, talking, a shop (buy, sell, leave)
  with the new interpreter (GAMES.md, Ported).
- **GAMES.md's batch** run again with the interpreter before and after the fixes: the same on 15
  of 19, the rest differ only at random; none stops.

## Other open items

- **Contrast.** 系统 → 屏幕亮度 has 16 levels and writes IO $1B = $65 + level ($66 to $75; level 8,
  $6D, is the default). The core ignores $1B, so the screen looks the same at every level. The
  apps would need to draw lighter or darker pixels.
- **Speech.** Needs the speech ROM volume from a dump of a real GP160; the GGV image lacks it.
- **System upgrade (系统升级).** Can't be tried: the collection has no GP160 update file
  (`GP160Update.exe` and `hotlinkupdate.exe` only update the PC software).
