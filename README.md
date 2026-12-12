# GP160 emulator

An emulator for the 文曲星 (Wenquxing) GP160, written from scratch for education and
preservation. The core is plain C with no dependencies; `ios/` is the iPhone/iPad app and
`desktop/` holds an SDL2 frontend and a headless debugging runner.

The GP160 firmware is copyrighted and is not included in this repository.

## Build

Requires a C11 compiler, zlib, and SDL2 (`brew install sdl2`) for the window.

```bash
make
```

## Run

```bash
./build/gp160 path/to/gp160-firmware-image
```

- Mouse: stylus. The strip under the screen is the row of printed soft keys
  (目录 名片 发音 热键 跳出 输入 ⇞ ⇟ ▲ ▼). 发音 opens the dictionary and 热键 the app chosen
  as the hot key, a game (搬运工) at first.
- Keyboard: the side buttons are Up/Down (turn the jog dial), Enter (press it in, 确认) and
  Esc (取消). F12 is power (turns the GP160 off and on again). F1 目录, F2 名片, F3 发音,
  F4 热键 and PgUp/PgDn tap soft keys. Hold Tab to fast-forward.
- On exit the whole machine is saved next to the image (same name plus `.state`), and the next
  run resumes from it; add `--reset` to start the GP160 afresh. User files are also saved
  as `.nor`.
- Drop a `.bin` game onto the window to install it, and press F5 to copy every file out of the
  GP160; drop such a copy (its folder) onto the window to put the files back. Its own infrared
  link (通讯) works too (see
  [Moving files in and out](#moving-files-in-and-out)).

The first launch formats the flash, then plays the 每日一句 animation. Tap the screen to reach
the main menu. When starting afresh with files already in the flash, the firmware first asks
whether to clear it and waits about 16 seconds for an answer; press power to skip it and keep
your files. Like the real GP160, it turns itself off after a minute without input (see 系统 →
系统设定); press power to turn it back on. Starting afresh sets its clock to your computer's
date and time, and from then on it keeps real time: it runs on while the app is closed or in the
background, and fast-forward doesn't speed it up. Its calendar ends with 2031, after which it
starts again at 1932, as on the real GP160.

## iOS

Open `ios/GP160.xcodeproj` in Xcode and run the GP160 scheme (iOS 17 or later). To run on an
iPhone or iPad, see [Running on an iPhone](#running-on-an-iphone).

On first launch, tap **Import Firmware…**, or copy the image into the app's Documents folder
as `gp160.obj` through Finder file sharing. Whenever the app goes to the background it saves
the whole machine there as `gp160.obj.state` (and the user files as `gp160.obj.nor`), and the
next launch resumes from it. Delete `gp160.obj.state` to start the GP160 afresh.

Power and settings sit along the top; under the screen are the side buttons (the jog dial's up,
确认 and down, plus 取消) and fast-forward. Settings holds the file tools (installing a file,
backing up every file and putting a backup back), and
[GMUD's character](#changing-gmuds-character) and [backups of its save](#backing-up-gmuds-save).

## Running on an iPhone

`ios/device.sh` builds, installs, and launches on a connected iPhone or iPad:

```bash
ios/device.sh
```

Prepare once:

1. Copy `ios/Local.xcconfig.example` to `ios/Local.xcconfig` and set `DEVELOPMENT_TEAM` to your
   team ID. The file is gitignored, since a team ID identifies its owner. Xcode builds read it
   too, so there is nothing to set under Signing & Capabilities.
2. Connect the iPhone by cable and tap **Trust** when it asks about this Mac.
3. Turn on **Settings → Privacy & Security → Developer Mode** and restart when prompted. iOS
   refuses to run a development build without it.
4. Get the iPhone onto the team: sign in under **Xcode → Settings → Accounts** and build once
   from Xcode, or set `ASC_KEY_ID` and `ASC_ISSUER_ID` for an App Store Connect API key and the
   script registers the iPhone itself.

Keep the iPhone unlocked while the script installs. Then import the firmware on the iPhone as
described above.

```bash
ios/device.sh --list               # devices this Mac can see
ios/device.sh --device <name|id>   # when more than one is connected
ios/device.sh --release            # build Release
ios/device.sh --console            # stream the app's output until it exits
ios/device.sh --uninstall          # remove the app, with its firmware, files and save
```

If it won't take the build:

- **`--list` shows nothing, or the iPhone reads `unavailable`**: unlock it, reconnect the
  cable, and answer the Trust prompt. Over Wi-Fi it has to be on the same network.
  `disconnected` is fine: the connection opens on demand.
- **Install fails for want of a provisioning profile**: the team doesn't know this iPhone yet.
  Build once from Xcode, or add the UDID that `--list` prints under **Devices** in the
  developer portal.
- **Install succeeds, launch fails**: devicectl can't launch onto a locked screen. Unlock and
  rerun.
- **The app is installed but iOS refuses to open it**: a development profile lasts a week on
  a free account and a year on a paid one. Rerun to reissue it.

## Moving files in and out

A game goes into the GP160 one of two ways, and the app picks by what the GP160 is doing when
you hand it the file:

- **Link install**: the GP160 is on 通讯 → 接收资料, and the app sends the game over the
  emulated infrared link (below). The GP160 shows a progress bar, then 接收到文件.
- **Direct install**: the GP160 is on any other screen. The app pauses it for a moment and saves
  the game straight into its storage through the GP160's own file functions; its screen shows
  nothing.

Either way the game appears under 网络 → 应用程序.

### The infrared link (通讯)

The real GP160 moved files over its infrared port, from 通讯 on the main menu, and the emulator
plays the other end the way GGV's PC link software did:

- **Link install**: on the GP160 choose 通讯 → 接收资料. After a couple of seconds the app
  notices it waiting: on iOS the file picker opens by itself, and on the desktop the window
  title asks you to drop a `.bin` game on the window. A link install takes only apps; other
  files need a direct install (below).
- **From the GP160**: choose 通讯 → 发送资料, then a file. The app takes it as another GP160
  would and saves it in a folder named `GP160 received`: next to the firmware image on the
  desktop, and in the app's Documents folder on iOS.

Transfers run at fast-forward speed and take a few seconds; a 128 KiB game takes about six.
Like the real thing, the GP160 gives up if nothing answers within about 18 seconds (搜索失败);
choose 接收资料 again to retry.

### Installing games

Games and other downloads for the GP160 came as `.bin` packages, which the PC link software
copied into it. To install one, drop it on the desktop window, or on iOS open Settings, choose
**Install a File…** and pick it. While the GP160 waits in 接收资料 that is a link install;
from any other screen it is a direct install, which replaces a file with the same name.

A plain file installs the same way, under its own name (at most 16 bytes in GB2312, so 8
Chinese characters): a program (an unpacked game, starting `AA A5 5A` or `AE EE EA`) goes to
应用程序, a LAVA program (`.lav`) to the folder LAVA and a LAVA data file (`.dat`) to LavaData.
Anything else is turned down, and so is a file that looks like a package but doesn't unpack.

Small games are copied into the GP160's working memory each time they start. Larger ones (32 KiB
and up) run straight from storage, which needs each 32 KiB of the game in one aligned block, in
order. A newly installed game seldom lands that way, so the first time it runs the GP160 shows
装载中 (loading) and moves it into place, which takes a while; after that it starts at once.

The move needs only about 24 KiB of free storage, whatever the game's size. Free space scattered
in small pieces is fine: the GP160 shifts other files aside to make room, which makes the move
slower. With less than that it shows 无空间运行文件 请删除当前无用文件整理后运行 (no room to run
the file; delete files you don't need) and doesn't start the game. 取消 doesn't close that
message; press 目录 (or turn the GP160 off and on), delete something, and try again.

A bug in the GP160's own firmware can damage a large game the first time it runs, so the emulator
does it too. Games already in place are never moved again, and each new one goes into the free
blocks below them. When a game no longer fits there, the GP160 builds its space at the bottom of
storage instead, moving its own folders out of the way, but keeps using the main folder's old
location until it is restarted afresh. The next thing written to the main folder then lands on
the new game. GMUD writes there as soon as it starts (it creates its save folder), so starting
GMUD for the first time after 金矿探宝 and 泡泡龙 damages it for good: the game list shows
没有可执行文件 until the GP160 is started afresh, and GMUD then says 程序已被修改 请重新下载游戏 and
has to be installed again. Turning the GP160 off and on doesn't help. To stay clear of it, give
large games their first run biggest first (GMUD before the 32 KiB games).

GGV's PC software scrambled these packages for the trip to the machine, which only ever stores
the plain file; the app unscrambles them the same way, with GGV's tables in
`core/ggv_tables.h`. The tables are in GGV's own programs and in fans' tools, and other WQX
emulators publish them too; `tools/make_ggv_tables.py` writes the file from one of those
programs.

GGV published twelve of its games for the GP160 itself, in the same collection as its GP160
simulator: 神箭手, 大炮对射, 叫牌大战, 英雄坛说, 金矿探宝, 海底探宝, 疯狂飞行, 大力水手, 泡泡龙,
打地鼠, 推土机 and 智慧方块. Install those as they are.

Programs that exist only for the NC1020, GGV's earlier model, can sometimes be converted:

```bash
python3 tools/nc1020_port.py NC1020-GAME.bin GP160-GAME.bin
```

writes a package to install as above. Of the games GGV never brought to the GP160, 枪手阿星,
灭虫手阿星, 高空飞人, 食豆大王 and 坦克大战 play this way (tried with scripted keys, not yet played
through by hand). 黄金英雄坛说 and the games fans made from 英雄坛说, Super Mario and MagicLines
still stop or go wrong. (The twelve convert too, eleven of them well enough to run, which is how
the converter is checked: against GGV's own versions.)

The NC1020's screen is half as tall as the GP160's; a converted game's picture sits under the
GP160's title row, as in GGV's own versions. The dial and 取消 work as up, down, Enter and Esc,
and so do the keys under the screen (▲ ▼ 输入 跳出); ⇞ and ⇟ work as ← and → unless the game uses
page up and down for something else. Other keys the game looks for (帮助, 切换, space, F1-F4,
letters) appear as buttons just above the status bar. Where a game goes on acting while a key is
held (坦克大战 drives on), hold the pen on the key; the dial acts once a press. Where a game opens
with the NC1020's menu, the choice shows between ↑ and ↓: ▲ and ▼ change it, 输入 takes it, 帮助
explains it and 跳出 leaves. A score the NC1020 shows on the digits beside its screen shows at the
left of the status bar. A game that fills its 32 KiB (坦克大战) comes out a bank longer, the added
code in a bank of its own.

LAVA, the fans' C-like language for GGV's machines, runs too, through the NC1020's interpreter
(`lava1020.bin`, also called `LAVA原版.BIN` or `通用程序.bin`) converted:

```bash
python3 lava/lava_port.py lava1020.bin LAVA.bin
```

and its programs and their data files become packages that install the same way:

```bash
python3 lava/lava_port.py --pack PROGRAM.lav PROGRAM.bin
```

Install LAVA.bin and the programs, start LAVA from 网络 and choose a program from its list
(".." comes first). Its buttons are ← → 帮助 空格 F1-F4. [lava/README.md](lava/README.md) has how
LAVA works and what runs.

The GP160's own LAVA, an interpreter written here for its screen, pen and memory and a compiler
([lava/PLAN.md](lava/PLAN.md)), is under way. It needs cc65 (`brew install cc65`):

```bash
make lava
```

makes `build/lava/LAVA160.bin`, which installs as LAVA160 beside the other. It runs programs from
the folder LAVA: every instruction and function of the NC1020's, some of LAVA 3.0's, and its own
for the whole screen and the pen. Programs are compiled from their source on the PC, for now:

```bash
python3 lava/lavac.py SOURCE.txt PROGRAM.lav
```
[TODO.md](TODO.md) has what is known, and [NC1020.md](NC1020.md) what the NC1020's system
functions are and where the GP160 has them.

### Copying files out

Press F5 on the desktop, or on iOS open Settings and choose **Back Up All Files**. Every file
in the GP160 is copied into a new folder named `GP160 files` plus the date and time: next to the
firmware image on the desktop, and in the app's Documents folder on iOS (visible in the Files app
and Finder). Each of its folders becomes a subfolder, with names in UTF-8 and the contents exactly
as stored, so text stays GB2312.

The built-in programs keep their data in `.raw` files of records, such as 记事's notes in
`记事/速记.raw`; each record is the byte FC, a 2-byte length, the text, and the length again. A
file a program has open while you copy (the notes file while 记事 is showing) is skipped, and the
app says so; leave that program and copy again. Copying only reads: nothing on the GP160 changes.

Beside the files the folder holds `GP160 backup index.txt`, which lists each file's type and
kind (the code the firmware makes it with, which tells a 绘图 record file from a 名片 one) and
its folder's, for putting the files back as they were.

### Putting files back

Drop a `GP160 files` folder onto the desktop window, or on iOS open Settings, choose **Restore
Files** and pick one. Each file it lists is made again in its folder as it was, in place of any
file of the same name; files on the GP160 that aren't in the copy stay as they are. To leave
some out, delete them from the folder first. A file a program has open is left, as when copying
out, and a copy that doesn't fit stops with the files that did put back.

- Notes and the built-in programs' other records come back whole, and the programs carry on
  adding to them.
- 设定信息, the system's settings, is a file the system won't delete; it is written over in
  place, as the system itself does, and takes effect the next time the GP160 starts afresh
  (turning it off and on isn't enough).
- Files and folders that a program made with a kind the next cold start drops (LAVA's
  interpreter did, before it was fixed) come back as ordinary ones, which it keeps.
- Folders made before this list existed have none, and can't be put back this way; their
  programs, `.lav` and `.dat` files still install one at a time (see Installing games).

Direct installs, backups and restores happen while the GP160 waits for input or is off. A few
games never wait that way; leave them first if the app says the GP160 is busy.

## How games run

A game is 6502 machine code, like the GP160's own firmware, and runs on the same processor and
memory with nothing in between. The firmware starts it like one of its own routines (from
working memory or straight from storage, see [Installing games](#installing-games)), and the
game hands control back when it quits. The firmware's functions have no published names, so
what follows describes what they were seen to do while six games ran in the emulator.

- **Firmware functions.** Games do nearly everything by calling the firmware: a `BRK`
  instruction followed by a function number and a group number, which says where the function
  lives (the firmware's core code, the mask ROM or the flash). A short table of fixed entry
  points covers a few common jobs: setting the processor speed, beeping, and fetching a
  letter's pixel pattern. 神箭手 makes about 300,000 calls a minute, most of them quick "has
  anything happened?" checks.
- **Screen.** The screen is a 160×160 black-and-white picture kept in ordinary memory (3,200
  bytes) and shown all the time, so changing a byte changes the pixels at once. Some games draw
  only through firmware functions (Chinese text, buttons, boxes, small pictures), such as 神箭手
  and 叫牌大战. Faster ones write pixels straight into that memory: 疯狂飞行, 推土机, 金矿探宝
  and GMUD.
- **Input.** The firmware reads the dial, the buttons and the touch panel about 185 times a
  second and leaves the latest event as a code in a fixed place in memory. A game either calls
  a function that sleeps until something happens and returns the code, or keeps checking. Taps
  on a game's on-screen buttons arrive like key presses, one code per button; a tap anywhere
  else only says that the pen touched.
- **Sound.** Games never drive the speaker. The firmware makes every sound: the click on each
  tap or key, and the beeps a game asks for.
- **Speed.** Games ask the firmware for full processor speed when they start, and the waiting
  calls let it slow the clock or stop it until the next event.
- **Large games** see their code through a 32 KiB window. GMUD, the largest, reaches its other
  32 KiB blocks through the same function calls, with group numbers counted from its first
  block, which the firmware notes before starting it. It also switches the window itself, from
  a small routine it copies into working memory.
- **Hardware.** Games barely touch it. Of the six, four never touched a hardware register;
  疯狂飞行 reads one, 金矿探宝 checks which block it was placed in, and GMUD switches the window.
  None touches the sound, the timers or the infrared link.

So games need little from the emulator beyond the firmware itself, and all 12 games tried so far
run.

### Quitting and saving

- Each game has its own way to quit, usually 取消; GMUD first asks 真的退出游戏吗, which the 输入
  soft key confirms. The GP160 then goes back to 网络, at the 应用程序 folder.
- Leaving any other way drops the game where it stands: 目录 goes to the main menu, 名片, 发音
  and 热键 open those programs, and the power button or the automatic power-off after a minute
  without input turns the GP160 off (it comes back at the main menu). Nothing is damaged, but
  progress that wasn't saved is lost.
- Only GMUD saves. It keeps its save in a folder of its own, as `GMUD/GMUDSAVEFILE` (276
  bytes), saves on its own once a new character is set up and from 存档 in its menu (it reminds
  you when you haven't saved for a while), and reads the save back on its next start, asking for
  the character's password (it also takes `psnail` for any character). Quitting doesn't save. The
  save holds the character but not what it carries: a loaded game starts with the 布衣 it began
  with, not with what was picked up or bought since (see
  [Changing what GMUD's character carries](#changing-what-gmuds-character-carries)).
- The other games write nothing to storage, and their best-score screens (最高记录) start over
  every time the game starts.
- Back Up All Files copies GMUD's save out with everything else, and Restore Files puts it back
  with everything else. On iOS it can also be backed up and put back on its own (see
  [Backing up GMUD's save](#backing-up-gmuds-save)).

### Changing GMUD's character

The character in GMUD's save can be changed: 膂力, 敏捷, 悟性, 根骨 and looks; 生命, 内力, 法力,
食物 and 饮水, each with its limit; 经验, 潜能, 金钱, age and 福缘; and its skills, each with its
level. The name and the rest of the save stay as they are for now. 福缘 (0 to 255) is never shown
in the game; it decides what 顾炎武's tasks are worth (see
[Tasks and play time in GMUD](#tasks-and-play-time-in-gmud)).

On iOS, open Settings and choose **Character** under GMUD. It shows the saved character; type new
numbers and tap **Save**. Numbers too large for the save are brought down to what it can hold,
and the screen shows what was kept. Under Skills, type a skill's level, swipe a skill to take it
away, and choose **Add a Skill** to pick a new one by kind (拳脚, 兵刃, 轻功, 内功, 招架, 知识, 法术).

On the desktop, `tools/gmud_save.py` lists the stats and skills, each with the name to set it by:

```bash
python3 tools/gmud_save.py firmware/gp160.obj.state
```

and changes the ones it is given:

```bash
python3 tools/gmud_save.py firmware/gp160.obj.state money=100000 strength=30 force_max=2000 hp_max=600 hp=600
```

A skill goes by its name or its number, and is set to its level; setting one the character doesn't
have adds it, and level 0 takes it away. `python3 tools/gmud_save.py skills` lists all 54:

```bash
python3 tools/gmud_save.py firmware/gp160.obj.state 太极拳=120 基本轻功=80 基本刀法=0
```

The file is the save state the app resumes from: `gp160.obj.state`, next to the firmware image.
The flash image `gp160.obj.nor`, which `--reset` starts from, works the same way, and a
`GMUDSAVEFILE` from Back Up All Files can be listed. Only the save's 276 bytes are rewritten.
Close the app first, as it writes both files when it closes.

Either way:

- Save in the game (功能 → 存档) and quit GMUD first. GMUD reads its save only when it starts,
  and a game still running saves over the change. The tool says so when a save state looks that
  way; the iOS screen takes it that GMUD isn't running.
- GMUD works some values out again every time it loads. 生命 can be at most 100, plus 20 for each
  year of age from 14 up to 25, plus a quarter of the 内力 limit, so 生命's limit is held to that:
  raise the 内力 limit (`force_max`) or the age for more. Age follows play time, a year for
  roughly every 16 hours, so setting the age sets the play time.
- An attribute is set as the character was made. The game adds a tenth of a basic skill's level on
  top (基本拳脚 for 膂力, 基本轻功 for 敏捷, 读书识字 for 悟性, 基本内功 for 根骨), so it can show more
  than was set; both the tool and the screen say how much. The two together can't pass 255, so the
  attribute is brought down to leave the skill's share room.
- A character has room for 20 skills, at levels 1 to 255; a larger number becomes 255, in the
  app as soon as it is typed. A skill whose level is changed starts again on its way to the next
  level, and one taken away is no longer the skill in use for its kind. Which skill is in use
  isn't set here: choose it in the game, under 技能. Any skill can be added to any character,
  whatever its 门派.

### Changing what GMUD's character carries

GMUD doesn't save what a character carries: each time it starts it hands out the same few things
again. So what is carried can only be changed in a game that is running, and the change lasts
until GMUD next starts (closing and reopening the app keeps it, as the app resumes the running
game).

On iOS, start GMUD, then open Settings and choose **Things Carried** under GMUD. It lists what the
character carries under the game's own tabs (食物, 药物, 武器, 装备, 其它). Type how many of a food or
a medicine, swipe an item to take it away, choose **Add an Item** for any of the game's 89, and tap
**Save**; GMUD's 物品 menu shows the change the next time it opens. Under each item's name is what
it does, from the game's own table: a weapon's kind (刀, 剑, 杖 or 鞭) and 攻击, armour's 防御, the
命中 and 闪避 either can add or take away, how much 食物 and 饮水 food gives, and what medicine heals.
The tool lists the same.
A weapon of the character's own, made at 干匠's forge (see
[Gold's NPCs that GMUD left out](#golds-npcs-that-gmud-left-out)), shows under its own name with
its kind and level, and, when that copy of the game is the one installed, what wielding it adds
(攻击, 命中 or 闪避, 毒, and one attribute).

On the desktop, close the app with GMUD running and give `tools/gmud_save.py` its save state.
Items go by name, or by number as `item17`; the number is how many to carry in all, and 0 takes an
item away. `python3 tools/gmud_save.py items` lists them all:

```bash
python3 tools/gmud_save.py firmware/gp160.obj.state 包子=50 青锋剑=1 金创药=0
```

- The game has 20 places. Food and medicine stack in one place, up to 255; anything else takes a
  place each, so two swords take two places.
- Something worn or wielded stays as it is, since the game has added its bonuses to the character;
  take it off in the game first.
- Changing the save and what is carried don't go together: the save is for when GMUD isn't running.

### Tasks and play time in GMUD

GMUD shows neither what a task is worth nor its timer, and tasks run on GMUD's play time: 捕快's
bounty, for one, runs out about 27 minutes after it is given. To see the tasks and skip the waits,
start GMUD, then open Settings on iOS and choose **Play Time & Tasks** under GMUD.

- **Played** is the play time so far. GMUD counts about 44 ticks a minute.
- **Time to Pass** is set a minute at a time with its stepper, or anywhere up to an hour with the
  slider under it. **Pass** then moves the count on by that much, as if you had played on. The
  tasks' timers follow it, and so does the age, a year for every 16 hours. A save made afterwards
  keeps it.
- **顾炎武's Tasks** shows 村长's, 中年妇人's and 平一指's task: whom to visit or defeat or what to
  bring, what it's worth, whether it's done or reported, and whether 顾炎武 would count it, for
  how long, or at every claim. **A Claim Now Pays** is what he would pay once a finished task is
  reported. The footer has the 福缘 and 悟性 that new tasks' worth is rolled from. GMUD.md has how
  the game works it out, and why tasks not yet finished count too.
- **捕快's Bounty** shows the villain, the level, the reward (经验, and a quarter of it as 潜能) and
  how long it has left, or that it ran out or was killed. **Pass Until It Runs Out** passes exactly
  the time left; after a kill, **Pass Until the Next One** passes the time until 捕快 gives another.

Like what is carried, this works only on a running game: tasks aren't in the save.

### Backing up GMUD's save

GMUD has one save, and a new one always takes the place of the last. On iOS, Settings →
**Backups** under GMUD keeps copies of it and puts one back:

- **Back Up Now** copies the save as it is into Files › GP160 › GMUD saves, named after the
  character and the time, such as `sbc 2026-10-11 23.06.49.gmudsave`.
- The list under it shows every backup with the character's name, 门派, 经验 and 金钱. Tap one and
  confirm to make it GMUD's save again. Saves inside the folders that Back Up All Files made are
  listed too, as is any backup copied into the app's folder through Files or Finder. Swipe one
  of the app's own backups to delete it.

Restoring works whether the GP160 still has a save or not: with one, the backup is written over
it; without, as after GMUD has deleted its save, the file is made again through the GP160's own
file functions, which needs the GP160 to be waiting for input or off, as a direct install does.
As with changing the character, quit GMUD first.

A backup is the 276 bytes just as the GP160 stores them, so `tools/gmud_save.py` lists and changes
one like any other save.

### Gold's NPCs that GMUD left out

The GP160's GMUD is GGV's port of 黄金英雄坛说, the NC1020's gold edition, and some of gold's
content lost its code on the way. This puts it back into a copy of the game:

```bash
python3 tools/gmud_gold.py gmud160.bin gmud160-gold.bin
```

The copy is installed like any other package, in place of the original; the character's save is
a file of its own and carries over. If GMUD was running, quit it and start it again. What comes
back:

- **The 石料 errand** (平安镇渡口): carry a 石料 from 石料管事 to 工地管事 for 经验 and 潜能, while
  经验 is 1,000 to 99,999.
- **白瑞德** (大雪山寨) teaches his own disciples 雪花六出's sixth sword for a 王蛇胆.
- **华岳** (茅山脚下) takes a donation of 500,000 金钱 for one more 福缘.
- **干匠's forge** (茅山), from 经验 150,000: pass four spars with his wife 墨邪, each with the
  weapon he lends you equipped; then talk to him again to pull a blade, choose 刀, 剑, 杖 or 鞭,
  name it the next time the game loads, and upgrade it for 金钱 once your 经验 is high enough
  (more 经验 makes better titles; more 福缘, better extra bonuses). Wielding it adds its
  bonuses, and looking at it in the bag shows the line engraved on it.
- **轻功's jump**: with 基本轻功 and your sect's 轻功 (the one in use) at 20 or more each, 功能 →
  轻功 takes 200 内力 and opens a grid of places: 平安镇, 商家堡, 玉女峰, 五指山, 冰火岛, 武当山,
  大雪山, 长白山 and 茅山. The up and down keys move within a column; tap a place to point at it
  and tap it again to go. Gold opened this with F1, which the GP160 doesn't have.
- **A 毛笔 in 武馆**: as 小书童 hints, one can be picked up from the floor at the left end of the
  railing along 武馆's top wall, one at a time. 侍书 trades it for a 手抄本. (Not in gold.)
- **The altars**: from 经验 80,000, 村长 gives 青龙坛地图. Each altar's 坛主 and 喽猡 stand in a
  room of the 2D world (商家堡, 茅山, 五指山, 长白山, 冰火岛, 大雪山东花园, 武当山脚, 玉女峰) and
  only appear while you carry that altar's map. Killing the 坛主 pays a reward and the next map
  is among his things; all eight cleared, "你已经功德圆满!".

Besides the pen, two things differ from gold on purpose: 村长 gives the map without a task in the same talk, and
山岚坛主 fights with the 猛虎拳 he knows. 桃花源 and marriage aren't back: they need rooms the 2D
world doesn't have. How the game and these additions work, with the numbers, is in
[GMUD.md](GMUD.md); `tools/gmud_data.py` reads the game's NPCs, messages and rooms.

## Tests

```bash
make test
```

runs the tests in `tests/`. The clock tests cover keeping real time through fast-forward and
pauses, the calendar's month ends, leap years and its 2031 limit, and alarms when the clock jumps
ahead; they need the firmware image at `firmware/gp160.obj` and are skipped without it. The GMUD
save tests check the app's editor against saves that `tools/gmud_save.py` changed, stats and
skills, and copying a save out and back; they need nothing.

## Headless runner

`build/gp160-headless` boots without a window and can take screenshots, log IO and flash
traffic, and trace control flow. It can also drive the infrared link (`--link-send`,
`--link-receive`, `--link-log` for every frame). Run it without arguments for the option list.

`build/gmud-auto` plays GMUD by itself from a save state with GMUD running (the app's, the probe's
or `tools/gmud_walk.py newgame`'s), the way the player in `core/gmud_auto.c` will in a widget. It
does the side quests that need no fighting: 村长's visits and 中年妇人's errands, collecting from
顾炎武 (who pays for 平一指's task too, which it takes and never does); 老婆婆's chores; the trades
for the 精制布衣, 菜刀, 惊天刀谱 and 青锋剑; and the shopping, fishing, eating and drinking they take. It prints what happens, and once a minute what it is
doing. It can record the screen as a GIF, played back faster if you like:

```bash
build/gmud-auto firmware/gp160.obj firmware/gp160.obj.state 10 --gif gmud.gif --speed 4
```

`build/gp160-probe` is for finding out what the firmware or a game does. It reads commands, one a
line: run for a while, tap, press keys, take screenshots (several side by side in one picture),
save a state and go back to it, look at memory and change it, and log reads, writes, system calls
and file calls with the instruction that made them. `desktop/probe.c` lists the commands.
`tools/dis6502.py` disassembles a memory dump it wrote, or a game copied out of the GP160, and
`tools/flash_files.py` lists the blocks and folders in a flash image or a save state.

## Layout

| Path | Contents |
|------|----------|
| `core/cpu6502.c` | NMOS 6502 (passes Klaus Dormann's functional test) |
| `core/gp160.c` | Memory map, IO registers, NOR flash, clocks, timers and interrupts, LCD, touch, buttons, sound, file transfer |
| `core/gp160_bin.c` | Unpacks GGV's `.bin` packages, with GGV's tables in `core/ggv_tables.h` |
| `core/gmud.c` | Reads and changes the character in GMUD's save, and copies the save out and back |
| `core/gmud_world.c` | GMUD's rooms, doors and NPCs, read from the game in the flash, and the shortest walks |
| `core/gmud_auto.c` | GMUD playing itself, the side quests without fighting, with a person's inputs at a person's pace |
| `core/link.c` | The far end of the infrared link: IrDA (IrLAP, IrLMP, TinyTP), GGV's PC push and the GP160-to-GP160 channel |
| `ios/` | SwiftUI app; compiles the core directly from `core/` |
| `desktop/` | SDL2 frontend, headless runner, the probe for tracing, GMUD playing itself, and saving copied-out files |
| `tests/` | Tests run by `make test` (the clock and restore tests need the firmware image; the GMUD and install tests don't) |
| `NC1020.md` | The NC1020's system functions and variables, from GGV's and fans' documents, with the GP160's numbers |
| `tools/` | Extractors for GGV simulator installers, the NC1020 game converter, the firmware comparison its tables came from, the tool that names the system's routines, the check against GGV's own GP160 versions of its games and a batch run of converted games in the probe, a 6502 disassembler, a lister for the flash's files and the GMUD save editor |

## Status

Boots to the main menu and responds to touch, the side buttons and the power button. Sound
works: key clicks, alarms and melodies through the beeper, with the CPU running at the speeds the
firmware selects. The apps resume where they left off, `.bin` games can be installed, and the
GP160's files can be copied out, directly or over its own infrared link. Not done
yet: speech, the contrast setting, and the PC data-sync functions in the main menu's 下载 tab.
[TODO.md](TODO.md) has what is known about each.

Speech can't be done with the GGV image: the firmware plays recordings from a ROM bank the
image doesn't contain. A dump from a real GP160 should include it.

Known issue: in the "clear flash?" question shown at cold boot, 取消 doesn't work. That
question reads the buttons differently from the rest of the system (see `core/gp160.c`).

## License

PolyForm Noncommercial 1.0.0, see [LICENSE](LICENSE). You may use, copy and change this
project for any noncommercial purpose. Commercial use is not permitted. For other terms, ask
the author. The license covers this project's code only, not any firmware.

This project does not accept pull requests. See [CONTRIBUTING.md](CONTRIBUTING.md).
