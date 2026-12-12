; What the GP160's system offers a program: calls, addresses, key codes (NC1020.md has where
; each comes from).

; A system call: BRK, function, group. The system hands A, X, Y and the flags to the function
; and back.
.macro  sys     function, group
        .byte   $00, function, group
.endmacro

; Calls.
SWITCH_GROUP    = $02   ; 02:01 leaves the program for the application the system is told to run
SWITCH          = $01
TEXT_GROUP      = $88   ; text and the screen
CLEAR_DOTS      = $23   ; 88:23 clears every dot above the status bar
SHOW_TEXT       = $0C   ; 88:0C draws the text buffer (and clears the rows it draws)
KEYS_GROUP      = $C0
WAIT_KEY        = $04   ; C0:04 waits for a key: its code in A and in KEY (0 for a touch on nothing)
KEY_POLL        = $08   ; C0:08 sees to the system; a key or a touch ($80) left waiting in KEY

; Wait for a key and take it (bit 7 of KEY cleared, so the next wait waits for another): A.
; The CPU at full speed after (see SPEED_FULL).
.macro  wait_key
        sys     WAIT_KEY, KEYS_GROUP
        pha
        jsr     SPEED_FULL
        lda     KEY
        and     #$7F
        sta     KEY
        pla
.endmacro
FILE_PIECE      = $11   ; C0:11: where a file's piece of 4 KiB lies in flash (see load.s)
FILES           = $98   ; the file functions, their parameters in FILE_BLOCK
FILE_CREATE     = $01   ; the name at FB_NAME, the type at FB_TYPE; carry set on failure; made,
                        ; a file is open
FILE_OPEN       = $02   ; FB_MODE 0 to read, 1 to write; carry set if there is no such file
FILE_READ       = $04   ; to FB_BUFFER, FB_LENGTH bytes (how many it read left there)
FILE_WRITE      = $05   ; from FB_BUFFER, FB_LENGTH bytes
FILE_CLOSE      = $07
DIR_ENTER       = $08   ; the name at FB_NAME; carry clear if it exists
DIR_LIST        = $09   ; entry FB_INDEX into FB_BUFFER (32 bytes, the name from byte 2); with
                        ; FB_INDEX $FA, the number of entries into FB_INDEX
CLOSE_ALL       = $0E
DIR_ROOT        = $1C   ; back to the top folder
DIR_UP          = $1D   ; to the folder this one is in; carry set at the top
FOLDER          = $1EDA ; 6: the folder the file functions are in, as the system keeps it

; The fixed page's jump table.
BELL            = $E012 ; one beep
SPEED_LOW       = $E01E ; the CPU at an eighth of its speed (not while a sound plays)
SPEED_FULL      = $E021 ; the CPU at full speed. The system's waits slow it to a 32nd and put
                        ; back the speed they found; but a pen put down meanwhile makes it an
                        ; eighth, which they then keep: so after each wait the interpreter sets it
                        ; full again
DELAY_4MS       = $E02A ; X times 4 ms, the system seeing to keys meanwhile
SWITCH_OFF      = $E009 ; the GP160 off (enter_sleepz); it never returns: switched on, the
                        ; system starts afresh at its main menu, as it does for its own apps
SET_SPEED       = $E078 ; the CPU at speed X (mspeed), as the system sets it before SWITCH_OFF

; IO ports.
BANK            = $00   ; the 32 KiB of flash or ROM at $4000
BIOS            = $0A   ; low bits: the BIOS window at $C000 (1 is RAM)
LCD_SEGMENT     = $0D   ; bit 2: the second RAM bank (RAMB) at $2000
CLOCK_INDEX     = $3E   ; which of the clock chip's registers CLOCK_DATA is
CLOCK_DATA      = $3F

; The clock chip's registers. The seconds and minutes are in bits 0-5, the hour (0-23) in bits
; 0-4; the bits above are flags. The tick counts 256 a second.
CLOCK_SECOND    = $00
CLOCK_MINUTE    = $01
CLOCK_HOUR      = $02
CLOCK_TICK      = $04
CLOCK_CONTROL   = $0A   ; bit 1: the alarm (the system's midnight, which moves the date on)
CLOCK_PROTECT   = $0B   ; bit 7 keeps the time from being written

; Memory.
KEY             = $C7   ; a key's code, bit 7 set until a program takes it
TEXT            = $02C0 ; the text buffer: 20 characters a row, the first row 16 dots down
TEXT_SIZE       = 200   ; eight rows, as the GP160 shows them
CHAR_ATTR       = $040E ; a bit a character of the text buffer, the first in bit 7: inverse
LCD_MODE        = $0436 ; a bit a text row, the first row's in bit 15: set for a tall row
TOUCH_Y         = $080B ; where the pen last touched
WATCHDOG        = $047E ; counts up; the system switches off if nothing clears it
IDLE_COUNT      = $0487 ; counts four-second periods without input, for automatic power-off
HOUR            = $047F ; the time, as the system last read it from the clock chip
MINUTE          = $0480
SECOND          = $0481 ; in half seconds
YEAR            = $0482 ; the date, kept by the system: from 1881, the others from 0
MONTH           = $0483
DAY             = $0484
WEEK_DAY        = $0485 ; 0 Sunday
HALF_SECONDS    = $06AE ; the half seconds of the minute, counted by the system
SCANS           = $C2   ; a counter the system steps at each scan of the keys
SCREEN          = $1060 ; 160 by 160 dots, 20 bytes a row; the status bar is the last 16 rows
SCREEN_ROWS     = 144   ; the rows above the status bar
FILE_BLOCK      = $1D00 ; the file functions' parameters:
FB_ID           = FILE_BLOCK + $0B      ; 2: an open file's number, for FILE_PIECE
FB_BUFFER       = FILE_BLOCK + $0D      ; 2
FB_LENGTH       = FILE_BLOCK + $0F      ; 2
FB_MODE         = FILE_BLOCK + $14
FB_INDEX        = FILE_BLOCK + $18
FB_FLAGS        = FILE_BLOCK + $19      ; for FILE_CREATE: FB_NEW, as GGV's programs pass; left
                                        ; as it was, the block's kind in flash is wrong and the
                                        ; system drops the file when it next starts from cold
FB_NEW          = $61
FB_TYPE         = FILE_BLOCK + $1A      ; 2
FB_NAME         = FILE_BLOCK + $1C      ; 16, padded with spaces

; Key codes.
KEY_ENTER       = $0D
KEY_ESC         = $1B
KEY_UP          = $14
KEY_DOWN        = $15
KEY_PAGE_UP     = $13
KEY_PAGE_DOWN   = $0E
