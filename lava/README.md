# LAVA

LAVA is a small C-like language that a fan, lee, wrote for GGV's machines around 2003, with an
interpreter for each model; GGV later took it up as GVmaker and built it into its later models.
A program is compiled, on a PC or on the machine itself, into a `.lav` file of code for a small
virtual machine, and the model's interpreter runs that. The GP160 never had an interpreter. This
is what LAVA is, how the NC1020's interpreter works, and what it takes to run that interpreter on
the GP160 (`lava_port.py`, in this folder with the batch test `lava_try.py`).

## In brief

- **The language**: C without floating point, pointers as such, `switch` or prototypes; `char`,
  `int` and `long`; `*address` reads and writes a byte; 75 built-in functions. Programs keep
  their data files in a folder `LavaData`.
- **The instructions**: one byte each, then their operands, for a machine with a stack (below),
  one entry for each in the NC1020 interpreter's own tables of routines.
- **The NC1020's interpreter**: `lava1020.bin`, a large program of 15710 bytes; another build
  differs only in the folder it lists. The tests here need it, which is not in this repository.
- **Programs**: 205 different `.lav` files are known, games and tools, many with their source.

## The `.lav` file

16 bytes of header, `LAV` and the version byte `12`, the rest mostly zeros; code from byte 16.
A program starts by setting where its variables end (`base`) and jumping to `main`:

```
3C 00 20     base $2000
3B 17 00 00  goto $000017
3E 05 00 00  func: 5 bytes of locals, no parameters        void main() {
0D "Hello" 00  push the string                               printf("Hello");
01 01        push 1 (the number of printf's parameters)
82           printf
40           end                                           }
```

### The machine

A stack of 4-byte values. The program counter is an offset into the file (three bytes), so the
code is read from the file, not loaded. Global variables are at their own addresses from $2000;
a function's locals are in a frame that `func` sets up and `ret` gives back, addressed from the
frame's start. A reference to a variable, which assignment and `++` work on, is a stack value
holding the address and the variable's size (1, 2 or 4; bit 7 for a local).

| Code | Operand | Does |
|---|---|---|
| 00 | | nothing (the NC1020's interpreter has it so) |
| 01, 02, 03 | value (1, 2, 4 bytes) | push a value |
| 04, 05, 06 | address | push a global's 1, 2 or 4 bytes |
| 07, 08, 09 | address | the same at the address plus the value on top (arrays) |
| 0A, 0B, 0C | address | make the top a reference to a 1, 2 or 4-byte global at address plus top |
| 0D | string, 0 | copy the string to a ring of strings, push its address |
| 0E-10, 11-13, 14-16 | offset | as 04-06, 07-09, 0A-0C, for a local |
| 17 | value | add to the top (addresses) |
| 18 | offset | add the frame's address and the offset to the top |
| 19 | offset | push the address of a local |
| 1A, 1B, 42 | | push `_TEXT`, `_GRAPH`, `_GBUF`: the text buffer, the screen, the drawing buffer |
| 1C | | negate |
| 1D, 1E, 1F, 20 | | `++x`, `--x`, `x++`, `x--` on a reference |
| 21-2E | | `+ - & \| ~ ^ && \|\| ! * / % << >>` |
| 2F-34 | | `== != <= >= > <` (true is -1) |
| 35 | | assign: the value into the reference under it |
| 36 | | replace an address with the byte there (`*a` read) |
| 37 | | make an address a reference to the byte there (`*a =`) |
| 38 | | take the top off as the result, which 39 and 3A test |
| 39, 3A, 3B | file offset | jump if the result is false, if it is true; jump |
| 3C | address | where the globals end and the frames begin |
| 3D | file offset | call: the return address goes into the next frame |
| 3E | size, count | a function's start: make a frame (the return address, the caller's frame, the parameters at 4 bytes each, the locals), move its parameters into it |
| 3F, 40 | | return (a value returned stays on the stack); end the program |
| 41 | address, length, bytes | put initial values into globals |
| 43 | byte | the key strings that follow are XORed with |
| 44 | | `#loadall`: later interpreters load the whole program into RAM; the NC1020's does nothing |
| 45-51 | value | `+ - * / % << >> == != > < >= <=` with a value |

The functions are one byte each, 80 to CA, their parameters on the stack and the count pushed
last where they take any number:

`80` putchar, `81` getchar, `82` printf, `83` strcpy, `84` strlen, `85` SetScreen, `86` UpdateLCD,
`87` Delay, `88` WriteBlock, `89` Refresh, `8A` TextOut, `8B` Block, `8C` Rectangle, `8D` exit,
`8E` ClearScreen, `8F` abs, `90` rand, `91` srand, `92` Locate, `93` Inkey, `94` Point, `95`
GetPoint, `96` Line, `97` Box, `98` Circle, `99` Ellipse, `9A` Beep, `9B`-`A5` isalnum isalpha
iscntrl isdigit isgraph islower isprint ispunct isspace isupper isxdigit, `A6` strcat, `A7`
strchr, `A8` strcmp, `A9` strstr, `AA` tolower, `AB` toupper, `AC` memset, `AD` memcpy, `AE`
fopen, `AF` fclose, `B0` fread, `B1` fwrite, `B2` fseek, `B3` ftell, `B4` feof, `B5` rewind,
`B6` getc, `B7` putc, `B8` sprintf, `B9` MakeDir, `BA` DeleteFile, `BB` Getms, `BC` CheckKey,
`BD` memmove, `BE` Crc16, `BF` Secret, `C0` ChDir, `C1` FileList, `C2` GetTime, `C3` SetTime,
`C4` GetWord, `C5` XDraw, `C6` ReleaseKey, `C7` GetBlock, `C8` Sin, `C9` Cos, `CA` FillArea.

Later versions (Lava2 with 16 grey levels, LavaX, GVmaker) add functions from CB on; the
NC1020's interpreter has none of them and runs off the end of its table at one.

### How a program is compiled

yan's LavaX compiler (2007) runs on the machines themselves and is written in LavaX; it comes
with 29 test programs and the `.lav` it made of each. LavaX is LAVA with structs, unions,
references (`int &p`, a variable holding an address), `static`, headers and precompiled
libraries; it compiles to the same `.lav` and the same instructions. It works in three stages:

- **Preprocessor**: takes out comments and spaces, replaces `#define` names (no parameters),
  pastes in `#include`d headers, keeps or drops `#ifdef` parts.
- **Compiler**: one pass, writing instructions as it reads, without optimising. A jump to a
  place not reached yet is written blank and filled in when the place comes.
- **Linker**: a library (`.y`) is code compiled before, with a list of its functions. It goes
  in after the opening jump, its jumps and global addresses moved to where it lands.

What becomes what:

- **The file**: the header; the initial values of globals declared before the first function
  (`41` each); `3C` and the end of the globals; `3B` to `main`; the libraries; the functions in
  the order written. Initial values declared after a function go at the end, followed by a
  jump to `main`, and the opening jump goes to them instead.
- **Variables**: globals from $2000 in the order declared (char 1, int 2, long 4, reference 2
  bytes). The compiler allows them up to $7800, but the NC1020 has room to about $3B00. In a
  frame, the parameters come from 5, then the locals.
- **Functions**: `3E` with the frame's size and the parameter count. A function with a type
  ends with `01 00` (return 0), then `3F`, or `40` for `main`. `return x;` is x, then `3F`. A
  call is the arguments, left to right, then `3D` and the address. A built-in function is its
  one byte; `printf` and `sprintf` also push how many arguments they have (`01 n`).
- **Reading and assigning**: reading is 04-06 (global) or 0E-10 (local). An assignment pushes
  a reference as a 4-byte number (`03`: the address, the size × $10000, $800000 for a local),
  then the value, then `35`. An assignment has a value, so a statement ends with `38` to drop it.
- **Arrays**: the index (for each further dimension, times its size plus the next index), times
  the element's size (`<<v 1` or `2`), then 07-09 or 11-13 to read, 0A-0C or 14-16 to assign. An
  array's name alone is its address. A struct member's offset is added while compiling, so a
  member is compiled like any other variable.
- **Numbers**: `01` under 256, `02` up to 16 bits, `03` beyond. A number right of an operator
  joins it (45-51) when nothing after it binds tighter, so a number written last makes shorter
  code.
- **Conditions**: the expression, `38`, then `39` (or `3A`) to jump. `&&` and `||` work out
  both sides; true is -1.
  - `if (c) a else b`: c `38`, `39` to b; a, `3B` past b; b.
  - `while (c) a`: c `38`, `39` past the end; a, `3B` back to c.
  - `for (i; c; s) a`: i; c `38`, `39` past the end; `3B` to a; s, `3B` to c; a, `3B` to s.
  - `do a while (c)`: a; c `38`, `3A` back to a.
  - `break`, `continue` and `goto` are `3B`.
- **Strings**: `0D`, the text and a 0 inline in the code. A local declared with a value is an
  assignment where it is declared.
- **Directives**: `#code{...}` puts bytes into the code as given; `#loaddata` writes a `41`;
  `#loadall` writes a `44` at the start, and in the header the RAM page to load the program at
  (byte 5) and where its code starts (bytes 6-7).

`lavac.py` (below) follows these rules and writes what yan's compiler wrote for all 29 tests.

Everything this compiler writes runs on the NC1020's interpreter. What a program may use depends
on the table of functions chosen when compiling, one for each model, and on how much RAM its
globals need. The compiler is itself a LAVA program. Its build for the NC1020 uses only the
NC1020's functions, its globals end at $3510, and it needs its data files (the tables of
functions, the libraries) and, for its editor, a keyboard.

## The NC1020's interpreter

It is a large program, run from flash at $4000. It lists the files of one folder (`LAVA`, or in
one build `开机画面`) and shows BMP pictures and runs `.lav` programs it finds there.

**Memory.** It switches BIOS window 1 in at $C000: 8 KiB of RAM, used as

| | |
|---|---|
| C000-C0FF | the 256 bytes of the program being run |
| C100-C17F | where each 4 KiB piece of the program lies in flash |
| C180-C1A0 | a routine copied there that switches the flash bank and copies 256 bytes |
| C200-C2FF | the stack, 64 values |
| C400-C6FF | the ring of strings |
| C800-CE3F | `_GBUF`, the drawing buffer (160 by 80) |

Program variables start at $2000 and may go up to about $3B00, which the interpreter clears
before a program starts. Its own variables are at $1500-$16FF, in the NC1020's buffer area, and
its machine's registers in zero page $40-$59 (the code position at $40 and $50-$52, the stack
at $43, the current and next frame at $4A and $48).

**Reading a program.** When a program is chosen it asks the system (C0:16) which flash slot each
of the file's first 64 pieces of 4 KiB is in, and keeps the bank and address of each. From then
on it reads the program 256 bytes at a time straight out of flash, so a program can be larger
than the RAM. A slot n is bank n / 8 at $4000 + (n mod 8) × $1000, on the NC1020 as on the
GP160.

**Running.** A loop takes a byte; below 80 it is an instruction, from 80 a function, each found
in a table of routine addresses ($4866 for instructions, $490E for functions).

**What it takes from the NC1020.** Only 62 system calls: files (group 93), drawing a character
(8A), waiting for a key (C0:08), Chinese input (C4:05) and few more. It draws by itself into
`_GBUF` and copies that to the screen (Refresh). It reads the clock chip's ports for Delay,
Getms and GetTime, and the keyboard matrix in zero page ($BC-$C3) for CheckKey and ReleaseKey.
For TextOut's small font it reads the 12×12 and 6×12 characters out of the NC1020's ROM itself.
A write at $4000 or above (past the NC1020's RAM) runs into an undocumented opcode and a system
call that does not exist, which stops the machine: the programs written for models with 32 KiB
of RAM end that way on the NC1020.

## On the GP160

`lava_port.py` converts the interpreter as `nc1020_port.py` converts a game (the picture
under the title row, renumbered calls, moved RAM, the code that reads the pen), and then:

- **The folder** is `LAVA`, whichever build it is given.
- **Its tables of routines** are entries for the code search, and so is the file list's routine
  for 输入, which it hands its menu engine through a pointer: the routine for assignment hides
  behind the guard's odd byte, and Beep and Crc16 are reached only from the table.
- **Its own variables** move out of what is screen memory on the GP160, to the RAM it maps at
  $C000 ($D000 on). Two buffers the file functions write go to low RAM ($0F00): the file
  functions switch BIOS windows while they work and can't see $C000. The table of the file
  list's five name slots moves with them.
- **The small font** comes from the GP160's own routines for it (88:08, 88:4E), which read
  where the GP160's ROM keeps its fonts.
- **A write past the NC1020's RAM** shows a message and goes back to the list.
- **CheckKey and ReleaseKey** read the key byte and the pen: a key waiting counts once, and the
  last key counts for as long as the pen stays on it. The dial can't be held this way.

The GP160's firmware has the window-1 RAM and leaves it alone, and its flash file system lays a
file out in the same 4 KiB slots, so the interpreter's way of reading programs works unchanged.

`--pack` makes an ordinary package of a `.lav` file (for the folder `LAVA`) or of a data file
(for `LavaData`), so the apps install them as they install games. Each record of a package ends
with the XOR and the sum of its 16 bytes, as GGV's do. The apps also take the plain `.lav` and
`.dat` files and put them in the same folders, so packing is only needed for GGV's own software.

**What runs** (`lava_try.py`, scripted keys, nothing played through by hand yet): of the
205 programs, 129 keep their variables within the NC1020's RAM. With the batch test's keys two of
them switch the GP160 off (十二生肖 and 背诵精灵, where the machine's stack runs short before a
call of fread); the others run, most to their own menus, pictures and games, some to a message
that a data file we lack is missing. 67 are written for models with more RAM and stop
with the message, and 9 use the later functions.

This route stops here: the GP160's own interpreter takes its place, and the converted one stays
as the reference to test that against. What was found for its keys holds for any interpreter on
the GP160: the GP160's C4:05 is its own input method's wait, the same kind of call as the
NC1020's, and gives a character a call (PLAN.md, Keys).

## The GP160's own interpreter

Written here from the instruction set, for the GP160 (`PLAN.md` has the plan and its steps). It
lists the programs in `LAVA`, runs one, and has every instruction and every function of the
NC1020's (80-CA): the text drawn in the GP160's fonts, the drawing, the files, the keys (GetWord
through the GP160's own input keyboard), the strings, memory and character tests, the numbers
(abs, rand, Sin, Cos, Crc16, Secret) and the clock (Delay, Getms, GetTime, SetTime), and Beep.
Of LAVA 3.0's (CB on) it has SetGraphMode, SetBgColor, SetFgColor and Fade, which have nothing
to do on a screen of two colours (SetGraphMode gives 1, the mode there is, for 0 and 1, and 0,
none, for the grey ones), and Exec, FindFile and GetFileNum; of LavaX 3.5's SetPalette (it sets
no colour and says so, 0) and GetCommandLine; and SetList (CE) and System (D3), from LeeSoft's
own LavaX virtual machine (below). Math (D4) and the rest stop the program with
its number, and so does its stack of values overflowing or being taken from empty (the
NC1020's goes on, round its 64 places), with where in the program that was.

It runs faster than the NC1020's interpreter on the GP160 (`tests/bench.s` and `tests/bench2.s`
time both, in 256ths of a second; 2026-10-19): 1000 rounds of a loop 138 to its 150, a global
array's 500 elements counted up 104 to 114, Point 103 to 108, 300 calls of a function a little
slower (62 to 57); division, WriteBlock and TextOut about the same, printf, Block, Box, Refresh,
ClearScreen and Circle faster (Circle 28 to 93, ClearScreen 24 to 41), Line a third slower.
Those fit in 256 bytes of code; a program that jumps between more of its code gains far more,
from the code cache: the GP160's compiler (`lavac.c`) compiles 五虎 in 172 s where it took 392.

How: the loop that runs instructions is in RAM, each routine written into its call. Code is read
from a cache of six 256-byte pages (the first at $DF00, five where the input keyboard saves what
it covers, which GetWord and FillArea take back meanwhile: `cache_hold`), the one used longest ago
given up; with one page, copying pages from flash took 38% of the compiler's time. The commonest
instructions work where the value lies on the stack: variables loaded straight onto it, the
second RAM bank switched in place; constants; `take` and the jump on it after it, which runs at
once and skips its target unread when not jumping; assignment; additions, logic and comparisons.
Memory that needs no bank switching is reached directly; a product stops when the multiplier's
bits run out; XDraw shifts each row written out; a picture is shifted with tables; circles and
ellipses are worked out with sums, not products. `build/gp160-probe` has `profile start BANK` and
`profile stop FILE` to count cycles by instruction address (`lava160.labels` names them).

Under a program in 160 by 80 two pages of buttons give the keys the GP160 lacks (← → 帮助 空格
F1-F4 切换 发音 输入法, and the letters); the dial and the printed strip give theirs. A button
counts from the moment the pen touches it, for as long as it stays: the GP160's system knows a
button only when the pen lifts, so the interpreter finds it itself. A button counts as held only
while the pen is still on it, in a press the interpreter has seen and whose lift has not come; a key of the printed strip counts once, as it comes, and never as
held (NC1020.md, The NC1020's keys on the GP160, has what the system reports of the strip).
`tests/check_keys.py` taps different strip keys and the screen in turn while a program polls
CheckKey(128), and checks that each touch gives its own key, once; that a tap, short or long,
reads down once to a program polling CheckKey(1) without a pause; that the dial reads held for
as long as it is held, each way and pressed; and that the power key turns the GP160 off. The
system's key check means to turn off for the power key but hands it back instead (NC1020.md),
so the interpreter turns the GP160 off itself; switched on, it starts at the main menu, as it
does from its own apps.

The GP160's own functions, from E0:

| Code | Function | Does |
|---|---|---|
| E0 | `WholeScreen(on)` | 1: the whole screen, 160 by 144 (text in 9 rows of the large font, 11 of the small), no buttons, and the pen a key; 0: back to 160 by 80 with the buttons. The screen and the text are cleared. |
| E1, E2 | `PenX()`, `PenY()` | where the pen is while it is down, else where it was last |
| E3 | `InputSession(on)` | Keep the keyboard visible between GetWord calls. Refresh updates only physical rows 0–63 while it is active. |
| E4 | `AsciiRun(source, most)` | Count the leading bytes in $20–$7F, up to the unsigned 16-bit limit. Stop before other bytes. |

`InputSession(1)` reserves the keyboard rows immediately. The next `GetWord` opens the native keyboard.
`GetWord` still returns one character per call. Mode 3 retains the selected input method.
For Chinese characters, the return value contains the first GB2312 byte low and the second byte high.
`InputSession(0)` closes the session and restores the covered screen and text buffer.
Ordinary `GetWord` calls keep their existing screen restoration behavior.

`AsciiRun` scans program RAM without firmware calls or extra interpreter RAM.
The editor uses it to copy ordinary text runs together. Tabs, line endings, and GB2312 use separate handling.

During a session, draw above the keyboard through the drawing buffer, then call `Refresh`.
Keep filesystem handles open; reads, seeks, and appended writes can use them while typing.
End the session before path operations, file choosers, or shapes that use the interpreter's shared scratch area.
WholeScreen, Exec, and program exit also close a session.

On the whole screen a touch above the status bar is key 1, which none of the NC1020's keys is:
getchar and Inkey give it, CheckKey(1) is true while the pen stays down, ReleaseKey(1) lets it
come again.

Where the NC1020's interpreter has a slip, or the GP160 differs, this one does otherwise:

- **Program RAM**: globals and call frames must stay within $2000–$66BF.
  Both the GP160 interpreter and `lavarun.py` check allocations before writing their headers or parameters.
  The exclusive end $66C0 is allowed; an allocation beyond it stops with `程序内存不够` (program memory full).
  Checks also reject wrapped addresses and frames too small for their headers and parameters.
  The GP160 shows the bytecode position and waits for a key, then returns to the program list.
  This prevents deep recursion from corrupting the keyboard save buffer or switching the GP160 off.
  Program start clears normal RAM, RAMB, and the program area in window RAM.
  Exec children receive zeroed RAMB globals. Returning restores all 8192 caller RAMB bytes.
  Parameter copies map each byte when they cross $4000 or $6000.
  Frame headers, parameter order, and return addresses remain valid across those boundaries.
- **Drawing**: XOR at an x that is no multiple of 8 leaves the dots beside the picture alone,
  TextOut from left of the screen draws what falls on it, and dots in column 0 are drawn (on the
  NC1020 its icons have it). Line keeps signed 16-bit endpoint direction and uses a wider
  error value, so large off-screen coordinates clip correctly.
  Circle and Ellipse use the same target rule as Point.
  The NC1020 interpreter draws those shapes through its system, onto the screen.
- **WriteBlock** maps each source byte when a picture row crosses a RAM bank boundary.
  Both screen sizes support full-height pictures, clipping, mirroring, and the drawing modes.
- **GetBlock** keeps the signed 16-bit X coordinate when finding source bytes.
  Negative columns produce zero padding. X = 256 stays outside the screen instead of wrapping to zero.
  Capture supports both targets and destinations across RAM bank boundaries.
- **XDraw** preserves carry between adjacent bytes during a right shift.
  Left and right shifts discard pixels beyond the row edges and insert zero pixels.
  Horizontal and vertical mirrors work across all rows in both screen sizes.
- **Program and file lists** select the displayed row when touched, including after scrolling.
  Arrow and page navigation use unsigned indices and clamp at both list ends.
  Indices above 127 no longer jump to the first entry.
- **Files**: the GP160's system won't set a file's place at its very end (fseek to the end, a
  file opened to add to): the interpreter sets it on the last byte and reads that. The system
  knows no `.` or `..`: ChDir and the paths of the other functions go up a folder with a call
  of the system's of its own (98:1D) and stay for `.` and for no name (so `ChDir("/")` is the
  top). Names accept at most 16 bytes; complete paths accept at most 63 bytes. Longer
  names and paths fail before changing folders or accessing a truncated name. The firmware
  rejects duplicate opens and deletion of an open file; the PC model follows those rules.
  Three distinct files can remain open, with independent positions and EOF state.
  The PC model saves changes during writes and does not rewrite files on close.
  Seeking to zero succeeds for an empty file; the interpreter keeps its existing position.
  The firmware rejects its locate call at that position. A file open once is refused however
  the path names it (`.`, `..`, from the top). Files and folders are made with the flags byte
  GGV's programs pass; without it the system dropped them at its next cold start.
- **fread** that runs into the end of the file gives the bytes there and how many they were, and
  the place moves on by them; the NC1020's gives 0, though the bytes arrive.
- **Adding to a file**: the GP160's system opens a file either to read or to write, not both
  (opened to write, its reads give erased bytes). The NC1020's interpreter, and this one before
  2026-10-18, opened every file to read, so bytes written after reopening a file never reached it
  though fwrite counted them. Now `a` and `ab` open to write and add at the end (tested: a
  reopened file of 3 bytes grows to 6). `r+` and `a+` must read, so their fwrite and putc give
  0 and -1; a file made afresh (`w+`) can still be read and written at once (`tests/append.c`).
- **Input keyboard**: ordinary GetWord clears old touch state when it returns.
  InputSession retains keyboard state until the session closes.
  A whole-screen tap also counts if it finishes while the program draws.
  These rules keep the first editor toolbar tap after typing and suppress duplicate taps.
- **Crc16** is CRC-16 with $1021 from 0, the high bit first (XMODEM's), for any length. The
  NC1020's goes wrong when the length less a multiple of 256 is 2 or more: it jumps back into
  its loop of whole pages and goes on through memory.
- **Secret** XORs with the key given. The NC1020's writes the key's address into its own code,
  which it runs from flash, where the writes do nothing: it XORs with whatever string is at
  $2000, the program's first variables.
- **Sin and Cos** of a negative angle are those of the angle plus 360s; the NC1020's takes the
  angle's low 16 bits as positive.
- **Delay** under 4 ms waits nothing; the NC1020's counts down from 0 and waits over four minutes.
- **SetTime** sets nothing that is no date from 1881 to 2031 or no time, and works out the day
  of the week (the struct's last byte is not read). It sets the clock chip as the system does,
  and the system's copies of the time and date.
- **memcpy** with to inside the bytes copied repeats them, byte after byte, as the NC1020's
  does; otherwise it and memmove go a chunk at a time, through low RAM, so that either side can
  be in the second RAM bank.
- **Exec(path, param, flags)** runs a child and returns its exit code, or -1 if it cannot start.
  `param` is the child's command line, a string (0 for none), which the child reads with
  GetCommandLine; at most 255 bytes of it are kept. A program started from the list has "".
  It saves caller RAM, frames, strings, drawing buffer, and interpreter state in `/LAVA/exec0.sav` through `exec7.sav`.
  It writes each snapshot forwards. Eight nested children are supported.
  Flags bit 7 prevents the child from calling Exec. The command line follows the caller's
  snapshot, and GetCommandLine reads it from there (its folder kept, with three files of the
  child's own open).
  Caller files close before starting a child. Child files close on return.
  The visible screen can retain the child's output. The caller can redraw its restored drawing buffer.
  These snapshot names are reserved for the interpreter.
- **Long computations** clear the GP160's idle counter at instruction 38, as well as its four-second watchdog.
  A program waiting for input can still switch off automatically.
- **FindFile(from, n, names)**: entry 0 is `..`, the folder's files (in the system's order)
  from 1, so FindFile(1, ...) starts at the first file, as in yan's notes and examples; his
  findfile for models without it reads a LavaX folder that way. GetFileNum counts the files.
- **SetList(place, set)**, as in LeeSoft's LavaX (his source, MIT-licensed:
  [leesoft-mirage/LavaXVM](https://github.com/leesoft-mirage/LavaXVM)): place's low 16 bits are
  the entry FileList chooses plus one (`..` being entry 0), its high ones the first shown, and 0
  leaves them; with bit 7 of set, FileList opens there, and next time where it was left, rather
  than at the top. No program we know uses it.
- **System**: written `System.Name(...)`, which yan's compiler and ours turn into the values,
  Name's number, then D3. What the GP160 can do it does: `FindFileEx(from, n, names, length,
  extensions)` and `GetFileNumEx(path, extensions)` take only the entries the extensions name
  (`"LAV;TXT"`, any case; `*` any; an empty one, those with none; `!d` or `!f` first for folders or
  files only; `+h`, `+s` for hidden and system entries, which the GP160 has none of), FindFileEx
  writing length bytes a name, the last left as it is; `GetTickCount()` the time of day in 256ths
  of a second; `FlmDecode(from, to)` LeeSoft's packed pictures; `GetFileAttributes(path,
  buffer)` (LeeSoft's, number 33) a byte of attributes ($10 a folder), the size and the date
  three times, the GP160 keeping no time of day. The rest are for hardware the GP160 has none
  of: the serial port, the TC800's sound (yan's `vnt` library), the pinyin table (PY2GB), a
  message queue. They give 0, or -1 where that means "nothing" (ComGetc) or "done" (SndIfEnd, so
  a program waiting for its sound goes on); those that give nothing in yan's compiler
  (SetBrightness, ComOpen, ComClose) give nothing here either, though LeeSoft's gives a value
  every time.

On the GP160 the converted interpreter takes its rows and columns from the GP160's own text, so
for the text's layout it is no reference.

The CPU stays at full speed while a program runs. The system's waits (its key wait, its 4 ms
delay) slow it to a 32nd while they wait and put back the speed they found; but its pen handler,
when the pen goes down during one, sets an eighth, and from then on each wait puts that back. So
the interpreter sets full speed again after every wait of the system's (`tests/speed.s` times a
loop before and after taps). Delay slows the CPU to an eighth while it waits, as the NC1020's
interpreter does. `tests/check_timing.py` measures delays against the probe's full-speed
cycle clock and checks tick wrap, 256 Hz reads, and speed restoration during pen input.
Delay subtracts elapsed ticks when execution resumes after a short interruption. It returns
without underflow if the deadline has passed. The tests inject 125 ms and 500 ms CPU pauses.
An entire second without sampling cannot be detected by the 8-bit tick counter.
These checks do not calibrate the clock against a physical device.

The system leaves a program's memory alone: filled and checked after GetWord (English, pinyin,
symbols, pictures), a file written, read and deleted, Delay and Beep, nothing had changed from
$2400 to $66BF (2026-10-16, `tests/ramb.s`). The firmware does switch the second bank in for
its line input (C6:05) and for a routine of the input keyboard's group that keeps part of the
screen at the bank's start ($C626), neither of which the interpreter calls or was seen to reach.
The alarm and a 行程 reminder ring while a program runs, when it next asks for a key, with 14000
bytes of its memory unchanged (`tests/check_alarm.py`, 2026-10-19). The battery is read only at a
cold start and by the main menu, so a program runs on with it low. The app's installs and
exports report busy while a program runs, and the infrared link needs 通讯, so neither meets a
program.

- `vm/`: its source, for ca65 (`make lava` builds and packs it into `build/lava/LAVA160.bin`).
  `vm.inc` has its memory: registers in zero page the system was seen to leave alone, the code
  cache, the value stack, the ring of strings and the drawing buffer in the RAM of BIOS window 1.
- `vm_pack.py` makes the package; `vm_try.py` runs programs on it in the probe and, with
  `--reference`, on the converted NC1020 interpreter too, comparing their text and memory.
  `vm_batch.py` runs many programs on both with the same keys and compares their pictures at
  checkpoints (a report, and a picture of the two side by side for each).
- `lavasm.py` assembles test programs written as instructions; `lavdis.py` lists a `.lav`'s.
  `lavarun.py` runs a `.lav` on the PC (about 2 million instructions a second): the machine as
  this interpreter has it, the text printed, the files in a folder, the screen and keys left
  out. It leaves the same memory as the interpreter after `arith.s`, `machine.s`, `library.s` and
  `pages.s` (2026-10-17). `--profile` counts the instructions run in each function.
- `lavac.c` is the compiler for the GP160, written in LAVA.
  `lavac_check.py` compares its final bytes and failures with `lavac.py` on `lavarun.py`.
  `lavac_probe.py` runs the compiler through the GP160 interpreter, then exports and compares its output.
- `tests/`: `hello.s`, `memory.s` (the extra memory), `missing.s`, `text.s`, `small.s`,
  `textout.s`, `update.s`, `keys.s`, `check.s`, `repeat.s`, `word.s`, `draw.s`, `xdraw.s`,
  `files.s`, `filelist.s`, `beyond.s` (what has no reference: Crc16 of any length, negative
  angles, memory across its parts, the clock), `lava3.s` (LAVA 3.0's, `.` and `..`),
  `whole.s`, `ramb.s`, `speed.s`, `bench.s` and `bench2.s` (to look at, the keys tapped with `--keys` from the `.keys` file of
  the same name); `make_machine.py` writes `arith.s`, `machine.s`, `library.s` and `pages.s`,
  which store what every instruction, the functions of the C library and the like, and jumps
  and calls at the end of a 256-byte page of the file give, to compare:

```bash
python3 lava/tests/make_machine.py build/lava/tests
python3 lava/vm_try.py OUTDIR --reference lava1020.bin --ram 2000-3AFF build/lava/tests/arith.s build/lava/tests/machine.s build/lava/tests/library.s build/lava/tests/pages.s
```

All four give what the NC1020's interpreter gives, value for value, but Secret, as above
(2026-10-16).

**The 205 known programs** (`vm_batch.py`, 2026-10-16), with the batch's keys: none stops the
interpreter or switches the GP160 off. One stopped at Exec, which was missing during that check.
Exec is now implemented. 34 need more memory than the NC1020 has and run only here: their
titles, menus, pictures and games show. On the others the two mostly differ where they should:
at random, in timing (this one is the faster at some things and keys meet a program at another
moment), in the NC1020's icons, and in text, which the converted interpreter lays out the
GP160's way. Several stop at a message that a data file we lack is missing. Running
them found three faults, now mended: a jump whose address ran to the end of a 256-byte page of
the file went astray (reading the next page overwrote its first byte), instruction 00 stopped
the program (the NC1020's does nothing), and FileList had no `..`.

### Interpreter regression checks

Each row records one review milestone and its test.
Run these scripts with `python3 -I` and a new scratch directory.
Build the interpreter and probe first with `make lava build/gp160-probe`.
The native checks need the firmware files listed by `vm_try.py`.

| Commit | Corrected behavior or added coverage | Regression test |
|---|---|---|
| `7d84614` | WriteBlock source rows cross RAM banks correctly. | [check_drawing.py](tests/check_drawing.py) |
| `86e9f0e` | GetBlock preserves signed X and zero-fills outside columns. | [check_drawing.py](tests/check_drawing.py) |
| `b259165` | Parameter copies and returns work across RAM banks. | [check_bank_frames.py](tests/check_bank_frames.py) |
| `6dbd330` | New programs receive cleared RAMB; Exec restores caller bytes. | [check_reset.py](tests/check_reset.py) |
| `0f0edeb` | XDraw right shifts carry bits between bytes. | [check_drawing.py](tests/check_drawing.py) |
| `0d826a8` | Overlong paths fail before folder changes or file access. | [check_paths.py](tests/check_paths.py) |
| `34d63f7` | Line handles signed endpoints and large error values. | [check_lines.py](tests/check_lines.py) |
| `9c8e81e` | PC file restrictions match the native interpreter. | [check_files.py](tests/check_files.py) |
| `6d8fd2d` | Touches select the displayed program or file row. | [check_program_list.py](tests/check_program_list.py) |
| `8002a7c` | Navigation handles indices above 127 and clamps correctly. | [check_program_list.py](tests/check_program_list.py) |
| `08ae519` | Cycle measurements check delays, tick wrap, and CPU speed restoration. | [check_timing.py](tests/check_timing.py) |
| `762225f` | Delay consumes elapsed ticks after short CPU interruptions. | [check_timing.py](tests/check_timing.py) |
| 2026-10-19 | Files and folders a program makes outlast a cold start (the create call's flags byte). | [check_coldstart.py](tests/check_coldstart.py) |
| 2026-10-19 | The power key turns the GP160 off while a program asks for keys. | [check_keys.py](tests/check_keys.py) |
| 2026-10-19 | A touch on the strip after one on the screen is not the screen held again. | [check_keys.py](tests/check_keys.py) |
| 2026-10-19 | A tap read down once when polled without a pause; the dial held for as long as it is. | [check_keys.py](tests/check_keys.py) |
| 2026-10-19 | The alarm and a 行程 reminder ring while a program runs; its memory is left alone. | [check_alarm.py](tests/check_alarm.py) |
| 2026-10-19 | A file open once is refused by any path; FindFile's entry 0 is `..`. | [check_files.py](tests/check_files.py) |
| 2026-10-19 | Exec passes a command line, GetCommandLine reads it; SetPalette. | [check_native.py](tests/check_native.py) |
| 2026-10-19 | `#skip`, `#begin`/`#end` and `#loaddata` as yan's help describes them. | [check_directives.py](tests/check_directives.py) |
| 2026-10-22 | SetList and System as LeeSoft's LavaX has them, on both machines and both compilers. | [check_system.py](tests/check_system.py) |

Drawing tests compare bytes with Python pixel models in both screen sizes.
Large list tests inject repeated valid entries because the supplied flash image cannot hold enough separate files.
Timing tests inject CPU pauses; they do not measure a physical device or reproduce an actual alarm handler.
A whole second without a tick read remains ambiguous. Physical clock calibration remains open.

## The compiler

`lavac.py` compiles a LavaX source (GB2312 text) into a `.lav`, on the PC, writing the bytes yan's
compiler writes: it takes his compiler's language and follows its rules (above), the odd ones
too. The preprocessor turns the source into one compact line, a macro's value ending at its first
space and `#ifdef` one level deep; the compiler reads that line once, writing as it goes.

```bash
python3 lava/lavac.py SOURCE.txt OUT.lav
```

- **Functions**: the GP160's interpreter's own by default: the NC1020's (80-CA), the LAVA 3.0
  ones it has (SetGraphMode, SetBgColor, SetFgColor, Fade, Exec, FindFile, GetFileNum, and LavaX
  3.5's SetPalette and GetCommandLine) and the GP160's
  (WholeScreen, PenX, PenY). `--table common` gives the NC1020's only, `--table lavax35` the table
  yan's compiler has for LavaX 3.5's models (with Exec, SetPalette and GetCommandLine, without
  UpdateLCD, FileList, GetWord and FillArea).
- **Directives**: `#define` (no parameters), `#undef`, `#ifdef`, `#ifndef`, `#else`, `#endif`;
  `#include` of a header (`.h`) from the source's folder, pasted in as it is, since yan's headers
  are sources already through his preprocessor (any other file is left out, as his does);
  `#loadall`, `#code{...}`; `#loaddata` of values or of a file's bytes (`load("file", from,
  size)`, from the source's folder); `#begin` and `#end` (the variables between them from an
  address), `#skip` (bytes left out), `#delete` (a name forgotten). `tests/check_directives.py`
  checks `#skip`, `#begin`/`#end` and `#loaddata` against yan's help and its examples; nothing
  we know has a program of his compiler's to compare them with.
- **Not here**: libraries (`.y`, with their `#start`), and what yan's compiler doesn't take
  either: `#if`, a struct and a variable of one name. (A function can be declared before its
  body, ended by `;`, as in C.)

`lavac_batch.py` compiles many sources and compares each with the `.lav` of the same name beside
it (a folder stands for its `.txt` and `.c` files with a `main(`):

```bash
python3 lava/lavac_batch.py FOLDER... [--out DIR]
```

**yan's 29 tests** (from his compiler's package) come out as his `.lav`, byte for byte
(2026-10-17); 24 of his end with one more byte, $FF, which the build that made them added.

**Other sources** (2026-10-17): every complete program compiles. Of those with a `.lav`
beside them one is the same; nine differ only where the compiler that made them, not yan's, works
out an element with a constant index (`a[2]`) while compiling, which yan's computes as the
program runs. Run on the GP160's interpreter with the batch test's keys (`vm_batch.py`), the 36
programs compiled that are not tests or libraries all work (games among them: 贪吃蛇, Q版Dancer,
星易, 山尘围棋, 扑克大战, 空当接龙, 珠宝奇侠, 海淀浮生记, 五虎, 五子棋): the games to their titles, menus and play, the small examples
to their input, and those that need a file we lack (the RPG engine's pictures, the
readers' books) to their message that it is missing.
The sources that don't compile are notes and documents, or broken (an extra `}`, a function
called but commented out, a line spoiled in copying), or written for compilers that take more:
a struct and a variable of one name (坦克2004), `#if` and `.txt` includes (yan's compiler's own
source, built with something else), libraries, other directives.

### Compiling on the GP160

`lavac.c` implements the same preprocessing and compiling passes as `lavac.py`.
It uses buffered input, a shared macro/symbol pool, and a 1536-byte code buffer.
It writes code and later corrections into an append-only journal, `/LAVA/lavac.code`.
Late initial values occupy a separate journal address range.
The final pass writes each output block once. It never changes bytes already written to a file.
After a compile that succeeds, its working files (`lavac.i`, `lavac.code`, `lavac.map`) are
deleted to give their room back: together about 1.3 times the source (神州's 95 KB source needs
120 KB of them, 30 blocks). After one that fails they stay, for the editor to find the error's line.

The symbol pool holds 6000 bytes and the symbol index holds 400 names.
The compiler supports 100 unresolved jumps, 79 nested statement heads, and eight nested loops.
It shares the interpreter's $2000–$66BF memory space with its function frames.
The checked compiler has 28978 bytes; its globals end at $55D2.
Its output equals the PC compiler's output when compiling itself on both interpreters.

Install `lavac.lav` in `LAVA`, alongside the GP160 interpreter: the apps take it as it is.
Put GB2312 source files and headers in `LavaData`. Convert repository UTF-8 sources with `lavac.gb_text` first.
The probe checker performs that conversion automatically.

With no `lavac.job`, the compiler opens a file chooser in `/LavaData`.
Choose a folder to enter it, or `..` to go up.
Choose a source, then press Enter to compile it. Press PgDown to open it in `lavaedit.lav`.
The screen shows the current stage and progress in KiB of compact source.
Errors show the source path, original line number, current input offset, and nearby text.
`/LAVA/lavac.map` maps compact-source offsets to original source lines.
Errors inside pasted headers refer to the parent `#include` line. Macro errors refer to their use line.
The compiler writes the path and line number to `/LAVA/edit.err` for the editor.

Compiler recursion shares the remaining program RAM with other frames.
Each expression frame uses 141 bytes, reduced from 269 by omitting the symbol's unused 128-byte name.
Removing the name does not increase globals or flash code.
The compiler reserves 256 bytes before descending into recursive parsing. This leaves room for source diagnostics.
A memory error shows the source path, original line, and compact-source offset on the whole screen.
It also writes `/LAVA/edit.err`, so the editor returns to that line after a key.
Memory errors omit nearby tokens to keep the reason and location visible together.
The check uses a local variable's address. It adds no globals or native interpreter function.
The regression sources compile 27 nested levels into exactly the PC compiler's bytes.
At 28, 33, and 40 levels, both LAVA machines report source line 5 and produce no program.
The available depth depends on the surrounding expression and active frames.
`lavac.py` runs on the PC and does not have this GP160 RAM limit.

A successful compilation writes the program into `/LAVA`, named after the source with `.lav` for
its extension (`magic.txt` → `magic.lav`; the name before it cut to 12 bytes, a character never
split). It is `run.lav` instead if that name would be `lavac.lav` or `lavaedit.lav`, which may be
running and are read from their files as they run, or the source itself.
Press Enter to run it, or Esc to choose another source.
Exec returns the child's exit code to the compiler. A key returns to the source chooser.
An error waits for a key, then returns to the interpreter's program list.

For automated jobs, create `/LAVA/lavac.job` with two lines per job:

```text
/src/example.txt
/out/example.lav
```

Create the output folder first. An output ending in `.i` requests preprocessing only.
The compiler closes the job file while compiling, keeping within the three-file limit.
Delete the job file to enable the interactive chooser again.

Checks, using new scratch directories:

```bash
python3 -I lava/lavac_check.py lava/lavac.c
python3 -I lava/lavac_probe.py lava/lavac.c /tmp/gp160-self-check --seconds 2400
python3 -I lava/tests/check_native.py /tmp/gp160-native-check
python3 -I lava/tests/check_frames.py /tmp/gp160-frame-check
python3 -I lava/tests/check_keys.py /tmp/gp160-keys-check
python3 -I lava/tests/check_files.py /tmp/gp160-files-check
python3 -I lava/tests/check_coldstart.py /tmp/gp160-coldstart-check
python3 -I lava/tests/check_alarm.py /tmp/gp160-alarm-check
python3 -I lava/tests/check_directives.py /tmp/gp160-directives-check
```

`lavac_check.py --preprocess` compares compact sources instead of final programs.
Use `python3 -I` when checking sources from other people. The checker compiles sources without executing their output.
All 29 of yan's tests match byte for byte.
Of the other sources, 103 match and both compilers refuse 215: zero differences.
The real-interpreter self-check also matches every byte. The compiler has 29074 bytes of flash code.
The native regression check covers RAM edges, relative seeks, RAMB file writes, Exec, and the compiler front end.
`check_frames.py` checks RAM limits, frame sizes, address wrap, recursion, and compiler depth.
It runs on both machines and verifies that guarded call paths leave enough RAM for source diagnostics.

The editor integration build takes about 17.6 million LAVA instructions to compile itself.
The checked probe run finished within 1920 emulated seconds, about 32 minutes.
Symbol lookup, preprocessing, token reading, and emission dominate the PC profile.
Direct expression-state transitions and indexing the journal reduce work.
No compiler acceleration helpers were added. The editor uses InputSession (E3) and AsciiRun (E4).

### Editing on the GP160

`lavaedit.c` is a whole-screen source editor, written here in LAVA.
It uses the GP160 input keyboard and keeps the compiler in a separate program.
Install `lavaedit.lav` and `lavac.lav` in `LAVA`, alongside the interpreter.
Build both with `lavac.py`, or compile their GB2312 sources with `lavac.lav` on the GP160.
The real-interpreter probe verifies the resulting editor bytes against `lavac.py`.

Build installable packages with:

```bash
make lava-tools
```

Install `build/lava/LAVA160.bin`, `build/lava/lavac.bin`, and `build/lava/lavaedit.bin` through the app.
The last two packages install their `.lav` files in `LAVA`.

Start `lavaedit.lav` and choose a source from `/LavaData`.
Choose folders to enter them, or `..` to go up.
A file chosen asks what to do: Enter edits it, PgDown deletes it (Enter again to confirm), Esc
goes back. The list opens again where it was, so files can be cleared one after another (to
make room on the GP160: a 95 KB source takes 24 of its 88 blocks).
Cancel the chooser, then press Enter to create a new file.
Enter a name of at most 16 bytes; an empty name selects `new.c`.
Paths must fit 63 bytes. `/LAVA/edit.*` names belong to the editor.
The compiler chooser also offers PgDown to edit its selected source.

The top row shows the source line, filename, and `*` for unsaved changes.
A leading `M` shows that mark mode is active.
Nine rows show source text; long lines wrap without splitting a Chinese character.
Tap the text to place the cursor. Drag across visible text to select it.
Tap the top row to enter a source line number.

| Control | Action |
|---|---|
| Enter or Input | Type through the GP160 keyboard. Esc returns to the whole editor. |
| Dial up/down | Move one displayed row. |
| PgUp/PgDown | Move one page. |
| `<` / `>` | Move one character. |
| Backspace / Newline | Delete the preceding character, or insert an indented line. |
| Save | Save the source, with its previous contents in `/LAVA/edit.bak`. |
| Undo | Undo the last edit. Tap again to redo it, including across a save. |
| Compile | Save, compile, then offer to run the program. |
| More | Open selection, clipboard, search, replace, navigation, and Save As commands. |
| Exit or Esc | Leave. Esc first cancels mark mode. For unsaved changes: Enter saves, PgDown discards, Esc continues editing. |

More has twelve commands, arranged in two columns. Tap a command, or choose with the dial and Enter.
Esc closes the menu.

| Command | Action |
|---|---|
| Mark / Cancel | Anchor a selection at the cursor, or cancel mark mode. Move with taps, arrows, or page keys. |
| Select All | Select the complete source and show its beginning. |
| Copy / Cut | Copy the selection, or copy and remove it. Both finish mark mode. |
| Paste | Insert the clipboard at the cursor, replacing any selection. |
| Find / Next | Find literal, case-sensitive text. Next continues after the selected match and wraps once. |
| Replace | Enter search and replacement text. Enter reviews matches; PgDown replaces all matches. |
| Home / End | Move to the beginning or end of the source line, including wrapped lines. |
| Go to Line | Move to a source line number. |
| Save As | Enter an absolute path. Existing targets require Enter to overwrite; Esc cancels. |

Typing, Backspace, Delete, and Newline replace a selection as one edit.
During replacement review, Enter replaces the match, PgDown skips it, and Esc ends review.
Review continues forward. Replace-all starts at the beginning and skips text it has just inserted.
Search and replacement strings each hold at most 63 GB2312 bytes. An empty replacement deletes matches.
One Undo reverses the complete replace-all operation. Ordinary edits keep the existing one-change undo/redo limit.

The native keyboard stays visible while typing. Four source rows remain above it.
The editor retains row layout and redraws only changed text and the cursor.
Individual characters update the source without restoring the toolbar between them.
Esc ends the input session and restores the full editor view.
Find, go-to-line, and filename entry use the same persistent keyboard behavior.
GB2312 characters and CRLF pairs move and delete as complete units.
New lines keep the first line-ending style and copy indentation, up to the input buffer limit.
The editor preserves an existing 24-byte GP160 text header. Sources use GB2312, with ASCII as its subset.

Compile starts `/LAVA/lavac.lav` through Exec and writes the program named after the source, as above.
The compiler shows its error message and waits for a key.
The editor then returns to the reported source line.
A successful compilation offers Enter to run; the child returns to the editor when it ends.

The piece table keeps at most 192 file ranges, with one undo snapshot.
Contiguous insertions share a range. If the table fills, save, exit, and reopen the source.
A 1024-byte document cache spans piece boundaries, including buffered insertions.
A separate 1024-byte insertion buffer avoids a flash write for each key.
It flushes when full or before saving. Discarded buffered input needs no flash write.
Edits update the document cache in RAM, dropping its tail when necessary.
Backward movement has room before the requested byte in each cache refill.
Files over 64 KiB work without loading all their bytes into program RAM.
The checked editor has 19312 bytes of program code, stored in flash.
Its globals use 11614 bytes, ending at $4D5E. This leaves 6498 bytes for frames below $66C0.
Compared with the editor before More, these commands and typing metadata add 1820 bytes of globals.
They add no interpreter variables or native functions.

The clipboard uses 1728 bytes for 192 borrowed ranges, plus 10 bytes of counts.
Its RAM use does not grow with selection size. Copy and paste need no text copies into the insertion log.
Clipboard ranges survive edits, undo, saving, and Save As within the current editing session.
Opening another source clears them. A paste that exceeds the 192-range document limit leaves the source unchanged.
Replace-all reuses the existing 1024-byte copy buffer and streams through `/LAVA/edit.replace`.
It then appends the result to the insertion log and retains the old ranges for undo.
Editing does not require loading the complete source into RAM.

Save writes the merged text to `/LAVA/edit.new`, then copies the old source to `/LAVA/edit.bak`.
Only then does it replace the source with a forward copy.
A failed replacement leaves the backup and merged file available for recovery.
The immutable base and insertion log retain undo across saves.
When reopening the insertion log, the editor rebuilds it forwards through `/LAVA/edit.hold`.
An insertion file opened afresh with `w+` can be read and added to at once; a reopened file
can only be read (`r+` and `a+` can't write, below).
Successful saves delete `edit.new` and `edit.hold`; successful replace-all operations delete `edit.replace`.
Failed replacement still retains the existing recovery files where applicable.
Every output file starts afresh or receives bytes at its current end.

Consecutive characters take 70–74 ms per insertion and redraw through the real GP160 interpreter.
The first character initializes its insertion range and takes about 270 ms in the benchmark.
The shortcut extends the last insertion range and redraws only its source row.
It requires a valid frame, no selection, room before wrapping, and an unchanged ASCII suffix.
Chinese characters can use it when those conditions hold. Other cases use the general edit and layout path.
The 28-byte row buffer replaces the earlier 80-byte buffer, saving more RAM than the new typing metadata uses.
An unchanged hello-world benchmark fell from about 2.2 seconds to 0.3 seconds per character.
These timings exclude keyboard recognition and include ordinary edits within a visible row.
A PC-model test edits a 97 KiB source without flash reads or writes after the initial frame.
After the initial character, eight native keyboard taps at 200 ms intervals lose no characters in the probe.
Buffer flushes, scrolling, and saving can take longer.

Run the editor checks in a new scratch directory:

```bash
python3 -I lava/tests/check_editor.py /tmp/gp160-editor-check
python3 -I lava/tests/check_editor_speed.py /tmp/gp160-editor-speed-check
python3 -I lava/tests/check_editor_features.py /tmp/gp160-editor-features-check
python3 -I lava/tests/check_editor_typing.py /tmp/gp160-editor-typing-check
python3 -I lava/tests/check_input.py /tmp/gp160-input-check
```

The model checks cover large files, disjoint edits, undo/redo, GB2312, CRLF, text headers, and table limits.
The probe checks native keyboard entry, saves, backups, compile/run, error navigation, source selection, and new-file exit handling.
It samples keyboard pixels throughout insertion and redraw to catch flicker.
The input checks cover whole and small screens, ordinary GetWord, pinyin candidates, and complete GB2312 characters.

The feature checks cover large borrowed clipboards, selection edits, search boundaries, replacement, and Save As cancellation.
They also inject temporary-file read and write failures before committing a replace-all operation.
The native probe exercises the More menu, dragging, clipboard commands, and whole-operation replace-all undo/redo.
Its `pen DOWN X Y` command sends contact changes without advancing time.
`dumpramb FILE` reads the separate RAM bank without changing the running program's memory mapping.

The typing check compares 1200 edits with the general path, including wrapping, selection, undo, and insertion-buffer flushes.
Native pixel checks compare shortcut frames with full redraws, including Chinese input, tabs, and wrapping.
The performance check requires consecutive benchmark keys below 100 ms and verifies unchanged RAM bounds.
