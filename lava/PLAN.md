# The GP160's own LAVA: plan

The goal is LAVA as the GP160's own: an interpreter and a compiler that run on the GP160 and make
use of its hardware, so that games can be compiled there from their source, the source edited
where the GP160 differs from the machine a game was written for. Both are written here from what
`README.md` records: the interpreter from the instruction set, the compiler from the language and
the rules for what each construct becomes. Neither lee's interpreter nor yan's compiler is used
or copied; they stay references. The NC1020's interpreter, converted (`lava_port.py`), shows
what a program should do, and yan's compiler's output shows what our compiler should write.

This file is the plan; it becomes the interpreter's description as the work is done.

## What it runs

The same `.lav` files: the header, instructions 01-51 and functions 80-CA as the NC1020 has them,
then LAVA 3.0's CB-D2 where they are of use (SetGraphMode, Fade, Exec, FindFile, GetFileNum and
the rest), then functions for the GP160 of our own. A program written for the NC1020 compiles and
runs unchanged in a 160×80 screen; one that wants the GP160's screen and pen asks for them.

## Screen

- **160×80, the default.** As on the NC1020, under the GP160's title row (rows 16-95, where the
  converted games have their picture). Below it, rows 96-143, the keys the GP160 lacks, on
  buttons (see Keys).
- **The whole screen**, for programs that ask (`WholeScreen(1)`): 160×144, everything above the
  status bar. The text screen then has 9 rows of 20 large characters or 11 of 26 small ones.
- **Drawing** is the interpreter's own, into the drawing buffer (`_GBUF`) or the screen, as on
  the NC1020: points, lines, boxes, circles, ellipses, blocks, pictures. The firmware's drawing
  only reaches the screen, and goes through the system for every call. Characters come from the
  GP160's fonts through its own calls: 16×16 (88:07), 12×12 (88:08), 6×12 (88:4E).

## Keys, pen and input

- **Keys the GP160 has**: the dial (up, down, and pressed for Enter), the Esc key beside it, and
  the printed strip under the screen (跳出 输入 ⇞ ⇟ ▲ ▼). They give the NC1020's codes.
- **The rest, in the 160×80 screen**: buttons under the picture, on two pages: the special keys
  (← → 帮助 空格 F1-F4 切换 …) and the letters, as tried on the converted interpreter
  (2026-10-15, kept aside in a stash), done here in the interpreter's own code.
- **The pen**, for programs using the whole screen: a touch is key 1 (getchar, Inkey; CheckKey(1)
  while it stays down), and PenX and PenY say where it is. The firmware reports a touch as key
  80; the pen's place, which follows it while it is down, is at $EC/$EB.
- **CheckKey and ReleaseKey**: a key counts while the pen stays on its button, as on the
  converted interpreter. The dial cannot be held this way.
- **GetWord** uses the GP160's own input keyboard (C4:05), which works like the NC1020's input
  method. GetWord returns one character, with GB2312's first byte low and its second byte high. Its mode
  is the byte at $0521 (4 English, 2 pinyin); while it is up, taps go to its keys ($0806 = 1,
  set back to 0 after) and the panel's buttons are gone ($080C); it writes its line into the
  text screen's fourth row and that row's inverse bits. The interpreter keeps the screen and
  the text and puts them back.

## Memory

The GP160 has 24 KiB of RAM and an 8 KiB second bank (RAMB) that port $0D bit 2 puts at
$2000-$3FFF. The system keeps $0000-$1FFF (the screen is $1060-$1CDF, the file functions' block
$1D00); a large program has $2000-$3FFF; BIOS window 1 shows the third 8 KiB at $C000, which the
firmware leaves alone.

- **Programs**: globals start at $2000, followed by function frames, through $66BF: about 17.7 KiB.
  LAVA addresses $2000–$3FFF use ordinary RAM. $4000–$5FFF use RAMB, mapped temporarily at $2000.
  $6000–$66BF use BIOS-window RAM at $C000–$C6BF.
- **Program reset** clears normal RAM, RAMB, and the program area in window RAM.
  Exec children start with zeroed globals. Returning restores the caller's RAMB bytes.
  `tests/check_reset.py` verifies every RAMB byte.
- **Frame parameters** map each byte when the destination crosses $4000 or $6000.
  `tests/check_bank_frames.py` covers 22 cases, including headers, return addresses, and 63 parameters.
- **The interpreter's own**: its stack of values, the ring of strings, the drawing buffer (2880
  bytes for the whole screen), the code cache and its variables, in what is left.
- **Below $2000** (`_TEXT` at $02C0, `_GRAPH` the screen, the system's variables) is used as it
  is. A program written for the NC1020 that reads or writes the NC1020's own addresses needs its
  source changed.
- **Checked** (2026-10-16): the firmware leaves RAMB and window 1 alone through GetWord, the file
  calls, Delay and Beep (`tests/ramb.s`). It switches RAMB in itself only for its line input
  (C6:05) and a routine of the input keyboard's group the interpreter does not reach.

## Program code

Read straight from flash, as the NC1020's interpreter does: the system tells where each 4 KiB
piece of the file lies (C0:11), and a routine in RAM switches to that bank and copies 256 bytes
at a time into a cache, of six pages, the one used longest ago given up (README.md, speed). A
program can be any size, and nothing has to be loaded first.

## Files, time, sound

- **Files**: the system's calls (group 98, the block at $1D00). Programs in the folder `LAVA`,
  their data in `LavaData`, as now.
- **Time**: Delay, Getms, GetTime and SetTime read and set the clock chip (ports $3E/$3F).
  Getms returns the modulo-256 tick count at 256 Hz.
  Delay consumes elapsed ticks after short interruptions and returns safely after an expired deadline.
  `tests/check_timing.py` checks cycle counts, wrap, pen input, and simulated CPU pauses.
  A whole unsampled second remains ambiguous. Physical clock calibration remains open.
- **Sound**: Beep is the system's bell (E012). The GP160 also plays tunes (group FF); LAVA
  3.0's sound functions could use them later.

## The interpreter as a GP160 program

- **Built** with ca65 and ld65 (cc65, from Homebrew) from source in `lava/vm/`, into a large
  program: one or two 32 KiB banks run in flash at $4000. The NC1020's interpreter is about
  15.7 KiB.
- **Packed** by a tool here into a `.bin` the apps install, as `lava_port.py --pack` packs
  programs.
- **Starts** with a list of the programs in `LAVA`, picked by tapping; a program that ends goes
  back to the list. Exec lets one program start another, which the compiler uses to run
  what it has compiled.

## Testing

- **The probe** runs it without a window, as `lava_try.py` runs the converted interpreter.
- **The converted NC1020 interpreter as a reference**: the same `.lav` on both, in 160×80, should
  print and draw the same. First the 29 programs that come with yan's compiler, then other
  programs.
- **Small programs of our own** for each instruction and function, written with a small `.lav`
  assembler until our compiler can write them.

## Steps

Steps 1 to 6 were done on 2026-10-15, steps 7 and 8 on 2026-10-16: `README.md` has what there
is and how to test it. On the
way: the system's key scanner keeps the dial at $C3-$C5, in zero page that looked free until a
dial key was pressed, so the registers are where nothing of the system's was seen to write with
every key, tap and menu tried.

1. **A GP160 program from ca65**: the linker's map of banks, the header, packing, installing; it
   puts something on the screen in the probe.
2. **The machine**: the program list, opening a `.lav`, the slot table and code cache, every
   instruction, frames, strings, exit. Runs a hello-world.
3. **Text**: printf, sprintf, putchar, Locate, SetScreen, UpdateLCD, ClearScreen, TextOut.
4. **Keys and input**: getchar, Inkey, CheckKey, ReleaseKey, GetWord, the button pages.
5. **Drawing**: the buffer and the screen, both sizes, every drawing function.
6. **Files**: fopen and the rest, MakeDir, DeleteFile, ChDir, FileList.
7. **The rest**: strings, memory and character tests, abs, rand, Sin, Cos, Crc16, Secret, time,
   Beep; then the LAVA 3.0 functions; then the GP160's (whole screen, pen, more memory). Exec
   (one program starting another) is implemented with the compiler below.
8. **Other LAVA programs** against the converted interpreter, differences fixed.

## The compiler, after step 2

- **On the PC first** (`lava/lavac.py`): the language yan's compiler takes (LavaX: LAVA with
  structs, unions, references and libraries), writing the same code, checked byte for byte
  against the 29 tests. It compiles games in batches and builds the next one. Done on
  2026-10-17 but for libraries (`README.md`, The compiler).
- **Then on the GP160**: the same compiler written in LAVA, compiled by the first, running on the
  interpreter. It should compile itself into the same bytes the PC one writes.
- **Then an editor** on the GP160: the whole screen, typing through the GP160's input keyboard.
- **Its table of functions** is the interpreter's: 80-CA, the LAVA 3.0 ones it has, the GP160's.

## The compiler on the GP160

`lavac.c` runs on the GP160 and follows the same compilation steps as `lavac.py`.
Sources within the GP160 RAM limit produce the same bytes. We wrote its source in the language both compilers accept.
Yan's source needs `#if` and includes his compiler lacks, so another compiler built it.

- **Memory**: a program has about 17.7 KiB ($2000-$66BF), for the compiler's variables, its
  tables and its frames. The names (globals, functions, structs, the locals of the function being
  compiled) and the macros share one large buffer, as yan's do: the macros are needed only while
  preprocessing, the names only after.
- **Passes**: preprocessing writes a compact source file. Compilation writes an append-only journal.
  Each journal record contains an output position, a length, and its bytes.
  A 1536-byte buffer holds code while nearby jumps receive their addresses.
  Later corrections become journal records. Late initial values use a separate address range in the same journal.
  The final pass applies these records while writing each output block once.
  After compilation, the symbol pool holds an index of up to 600 journal records.
  Larger journals use repeated scans. Neither method writes into an existing file position.
- **Speed**: the interpreter runs about twenty thousand instructions a second, so the compiler leans
  on the built-in functions (strcmp, strchr, memcpy, memmove, which run as machine code) for
  looking up names and moving text, and its tables are sorted, to search by halves.
- **Messages**: the error, nearby text, and original source line.
  An append-only line map connects compact-source offsets to source lines.
  Pasted headers report their parent include line; macros report their use line.

Steps:

1. **A LAVA machine on the PC** (`lavarun.py`): runs a `.lav` with a folder as its files and its
   text printed, fast enough to compile the tests in seconds, so the compiler can be developed
   and checked against `lavac.py` without the probe. The GP160's interpreter stays the judge:
   each step ends with a run there.
2. **The preprocessor**: its compact line the same as `lavac.py`'s for yan's tests and other
   sources.
3. **The compiler**: declarations, expressions, statements, functions, structs, directives;
   yan's 29 tests the same, then other sources.
4. **Itself**: the compiler compiles its own source on the GP160 into the bytes `lavac.py` makes
   of it.
5. **A front end**: the source chosen from a list, progress shown, errors shown, and the program
   run when it compiles (Exec, D0, in the interpreter).

Steps 1–5 are complete (2026-10-17).

- `lavac_check.py` compares final program bytes and failures on the PC LAVA machine.
  All 29 of yan's tests match. Of the other sources, 103 match and both compilers refuse 215.
  There are zero differences. `--preprocess` retains the compact-source check.
- `lavac.c` compiles itself into exactly the bytes `lavac.py` writes.
  `lavac_probe.py` verifies this through the GP160's interpreter, with file import and export.
  The checked compiler has 29074 bytes. Its globals end at $55D2, within program RAM.
- Call allocation checks protect program RAM on both the GP160 interpreter and `lavarun.py`.
  Allocations may end at $66C0. Larger allocations stop with `程序内存不够` (program memory full) before writing outside program RAM.
  The message includes the bytecode position. A key returns to the program list.
  Expression frames use 141 bytes instead of 269; they omit an unused 128-byte symbol name.
  The change adds no globals.
  `tests/check_frames.py` verifies boundaries, address wrap, parameter sizes, and recursive calls on both machines.
  The compiler reserves 256 bytes for guarded calls and source diagnostics, without adding globals or interpreter helpers.
  Memory errors show the original source path and line, then write the editor's error file.
  The editor returns to that line after a key. These errors omit nearby text to keep their location visible.
  Regression sources match at 27 nested levels and report source line 5 at 28, 33, and 40 levels.
  The frame check also verifies the diagnostic reserve against every guarded call path.
  Available depth depends on the other active frames. The PC compiler itself has no GP160 RAM limit.
- Without `lavac.job`, the compiler opens a source chooser in `/LavaData`.
  It shows the compilation stage and progress, then offers to run the program, named after the source.
  Errors show the source path, original source line, input offset, and nearby text.
  The chooser offers Enter to compile or PgDown to edit.
- Exec runs a child, then restores its caller from an append-only RAM snapshot.
  Eight nested children are supported. Flags bit 7 prevents another Exec in the child.
  The parameter must be zero. Files close before a child starts.
- The probe tests caught interpreter faults at RAM-bank edges, in relative seeks, and in chunked writes.
  They also caught FileList losing its destination address while drawing its chooser.
  Active statements now clear the GP160's idle counter as well as its watchdog.
  All fixes are in the interpreter. The core and firmware remain unchanged.
- Profiling the editor integration build counted about 17.6 million instructions for self-compilation.
  Symbol lookup, preprocessing, token reading, and code emission dominate.
  Direct expression-state transitions and the journal index reduce interpreter work.
  The probe finished self-compilation within 1920 emulated seconds, about 32 minutes.
  No compiler acceleration helpers were added. InputSession (E3) and AsciiRun (E4) support the editor.

## The editor on the GP160

The first editor is implemented in `lavaedit.c` (2026-10-17).
It uses the full 160×144 screen and the GP160 input keyboard.
The compiler chooser starts it through Exec; it also has its own source chooser and new-file action.

- Nine source rows wrap at 26 small-font columns. Taps place the cursor; the dial and page keys move it.
- Text entry, complete GB2312 characters, CRLF pairs, indentation, find, and go-to-line are implemented.
- InputSession keeps the native keyboard visible throughout typing, including between character calls and screen redraws.
  Four source rows remain above it. Esc closes the keyboard and restores the toolbar.
  Filename, find, and go-to-line prompts use the same behavior.
- A piece table holds 192 ranges into an immutable source copy and an append-only insertion log.
  A 1024-byte cache supports files over 64 KiB without loading them into RAM.
  Undo retains one change and toggles to redo, including across saves.
- Typing uses a 1024-byte RAM insertion buffer and updates the document cache in place.
  Cached rows avoid repeated layout scans; drawing updates changed text and the cursor.
  AsciiRun (E4) scans ordinary text runs in the interpreter without firmware calls or extra interpreter RAM.
  The probe measures 70–74 ms for consecutive characters that remain on one row.
  The initial key takes about 270 ms; wrapping and other edits retain the general path.
  `tests/check_editor_speed.py` checks drawing, buffer boundaries, and typing within a 97 KiB source.
- Consecutive typing extends its last insertion range and redraws one row when wrapping cannot change.
  The keyboard remains active. Selection, tabs, wrap changes, and stale frames use the general path.
  `tests/check_editor_typing.py` compares 1200 edits against that path and verifies native pixels and 200 ms keyboard taps.
- Save merges into a new file, backs up the previous source, then replaces it by copying forwards.
  Reopening rebuilds the insertion log through a temporary file: only a file made afresh can be read and added to at once.
  No operation writes into an existing file position.
- The More menu adds mark/select-all, cut/copy/paste, find-next, replacement, line navigation, and Save As.
  Touch dragging selects visible text. Mark mode extends selections with page keys across longer ranges.
  Typing or deletion replaces the selection. Find selects complete matches without splitting GB2312 or CRLF.
- The clipboard borrows at most 192 existing ranges. It needs 1738 bytes regardless of selection size.
  Replace-all streams through a temporary file using the existing copy buffer and retains whole-operation undo.
  Save As confirms overwriting a target. Successful operations remove their temporary output files.
  Undo stays limited to one change; the editor adds no unbounded history or full-source RAM buffer.
- The checked editor has 19312 bytes of flash code. Globals end at $4D5E, leaving 6498 bytes for frames.
  Commands and typing metadata add 1820 bytes of globals compared with the editor before More.
  A smaller row buffer offsets typing metadata, with no new interpreter helper or interpreter RAM requirement.
  `tests/check_editor_features.py` checks commands, large clipboards, search boundaries, cancellation, and I/O failures.
- Compile saves the source and starts `lavac.lav`. An error returns to its original source line.
  A successful compilation offers to run the program, then returns to the editor.
- `tests/check_editor.py` checks large edits, undo, encoding, line endings, headers, and capacity failures.
  Its probe checks the GP160 keyboard, saves, compilation, child return, error lines, and source selection.
  `lavac_probe.py` also compiles the editor through the real interpreter and compares every output byte.
- Interpreter fixes accept an empty-file seek and retain taps that finish while LAVA draws.
  GetWord also clears old touch state when returning from the input keyboard.
- `tests/check_input.py` verifies persistent English and pinyin input through the real interpreter.
  It checks partial refreshes, small-screen clipping, ordinary GetWord, and complete Chinese characters.

The README gives installation steps, controls, scratch filenames, recovery files, and limits.

## Decided (2026-10-15)

1. **The whole screen** is 160×144, everything above the status bar.
2. **Memory**: one flat space of about 20 KiB from $2000, the interpreter translating addresses.
3. **The 160×80 screen with buttons** stays, so sources written for the NC1020 run unedited.

## Interpreter review coverage

The [README regression index](README.md#interpreter-regression-checks) maps each fix commit to its behavior and test.
It covers drawing, RAM reset, frame parameters, paths, file handles, list selection, navigation, and timing.
[TODO.md](../TODO.md#lava-on-the-gp160-assumptions-to-check) keeps the remaining assumptions and validation limits.

## The games

`GAMES.md` lists every LAVA source known, compiled and run on the GP160, with the gaps between
each and playing it well there: the list the games pass works from.
