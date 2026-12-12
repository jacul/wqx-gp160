; The interpreter's registers and memory, and the routines its parts share (PLAN.md, Memory).

; Zero page the system was seen to leave alone through keys, taps, menus, text and its input
; keyboard (2026-10-15): it writes $40-$A9 (calls; so $80-$8F is scratch inside one instruction
; only), $B0-$B4, $B6, $BA-$C5 ($C3-$C5: the dial keys, held or not), $C7-$C9, $D4, $D5, $E2,
; $E3, $EA and $ED, and keeps $C0, $C1, $CE, $CF, $D8-$E3 and $EB, $EC as its own.
pcl     = $D0           ; where in the cached page the next code byte is
page    = $D1           ; 2: which 256 bytes of the program the cache holds (file offset / 256)
vsp     = $D3           ; the top of the value stack: an index into STACK, 4 a value
frame   = $D6           ; 2: the running function's frame (a LAVA address)
next    = $E8           ; 2: where the next frame goes (a LAVA address)
ptr     = $CA           ; 2
ptr2    = $CC           ; 2
result  = $E4           ; 4: what 38 takes off the stack, for 39 and 3A
tmp     = $F8           ; 2
acc     = $EE           ; 4: a value; the first operand, and the result
arg     = $F2           ; 4: the second operand
ptr3    = $FA           ; 2: where sprintf and the like write (a LAVA address)
work    = $80           ; 16 bytes of scratch
cbase   = $FC           ; 2: the code page running, where code is read from (low byte 0)

; The RAM of BIOS window 1 at $C000, which the system leaves alone. Programs see it at $6000 on.
W1_LAVA = $6000 - $C000 ; add to an address there for the LAVA one: programs have it to $66BF
IME_SAVE = $C6C0        ; 2 KiB: the screen and text the input keyboard covers, while it is up
GBUF_AT = $CEC0         ; the drawing buffer: 160 by 144, 2880 bytes
RING    = $DA00         ; strings, one after another, from the start again when near the end
RING_END = $DC00
VARS    = $DC00         ; the interpreter's variables (lava160.cfg), 296 bytes
SLOTS   = $DD28         ; for each 4 KiB of the program: its bank and the high byte of its address
MAX_SLOTS = 60          ; (240 KiB)
STACK   = $DE00         ; the value stack: 64 values
CACHE   = $DF00         ; 256 bytes of the program's code: the code cache's first page, the
                        ; others (CACHE_MORE) where the input keyboard saves what it covers
CACHE_MORE = $C900      ; 5 pages more, while nothing else wants that RAM (cache_hold)
CACHE_SLOTS = 6
; Low RAM, which the system's file calls can reach, and which stays in whatever is switched in
; at $2000.
BOUNCE      = $0F00
BOUNCE_SIZE = 64

; LAVA's own addresses, as programs are given them.
LAVA_TEXT = TEXT
LAVA_GBUF = GBUF_AT + W1_LAVA

; The messages a program can be stopped with (main.s).
MSG_TITLE       = 0
MSG_EMPTY       = 2
MSG_NOT_PROGRAM = 4
MSG_INSTRUCTION = 6
MSG_FUNCTION    = 8
MSG_FILES       = 10
MSG_STACK       = 12            ; the value stack full, or taken from when empty
MSG_MEMORY      = 14            ; globals or a call frame exceed program RAM

; Shared routines and variables.
.global fetch, fetch_addr, jump_to, load_page, load_program, open_folder
.global push_acc, pop_acc, pop_arg, top_index, sign16, finish, stop
.global map_ptr, unmap, read_byte
.global text_clear, text_put, text_show, text_home
.global functions, screen_setup, text_font, screen_top, draw_panel, button_page, keys_reset
.global files_reset
.global ime_close
.global strkey, ring, slot_count, saved_sp, screen_mode, cursor_x, cursor_y, text_rows

; Reading the next code byte, inline: Y and A.
.macro  next_byte
        ldy     pcl
        lda     (cbase), y
        inc     pcl
        bne     :+
        jsr     next_page_keep_a
:
.endmacro
.global next_page_keep_a, cache_hold, cache_release, cache_reset, cache_clear
