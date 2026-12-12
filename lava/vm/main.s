; The GP160's own LAVA interpreter (lava/PLAN.md): the start, the list of programs in the folder
; LAVA, and running one.
        .setcpu "6502"
        .include "gp160.inc"
        .include "vm.inc"

.global exec_depth, exec_return, exec_init
.global machine, reset_machine, entry_count, read_entry, is_program, LIST_BUFFER, choose_file
.global __FETCH_LOAD__, __FETCH_RUN__, __FETCH_SIZE__, row_lo, row_hi, font
.global list_set, list_chosen, list_top

ITEMS = IME_SAVE + 256          ; the list's entries, as numbers in the folder (scratch: FileList
                                ; lists while a program runs)
SHOWN = 8                       ; programs on the screen at once, under the title
UP = $FF                        ; in ITEMS: .., not an entry of the folder

        .segment "HEADER"
        .byte   $AE, $EE, $EA           ; a large program: it runs in flash, the header at $4000
        .byte   $00, $20, $00, $20      ; the system copies the 8 KiB at $6000 to RAM at $2000
        jmp     start
        .byte   $70, $03, $10, $03, $FF, $FF

        .bss
saved_sp:   .res 1              ; the stack as a program starts, to end it from anywhere
count:      .res 1              ; programs in the list
chosen:     .res 1
top:        .res 1              ; the first one shown
list_title: .res 1              ; the list's title, a message
saved:      .res 4              ; FileList's: the program's screen, font, and the list's place
entries:    .res 1              ; the folder's entries, the one being looked at, which ones are
entry:      .res 1              ; wanted (kept here: the system's calls use $80-$9F)
filter:     .res 1
row_shown:  .res 1

        .code
start:  lda     BIOS                    ; window 1's RAM at $C000
        and     #$F0
        ora     #$01
        sta     BIOS
        ldx     #<__FETCH_SIZE__
:       lda     __FETCH_LOAD__ - 1, x
        sta     __FETCH_RUN__ - 1, x
        dex
        bne     :-
        jsr     exec_init
        lda     #0
        sta     chosen
        sta     top
@list:  lda     #1                      ; the whole screen, the large font
        sta     screen_mode
        jsr     screen_setup
        lda     #0
        jsr     text_font
        jsr     draw_panel              ; no buttons
        jsr     open_folder
        bcc     :+
        jmp     quit
:
        lda     #1                      ; the programs
        jsr     find_entries
        lda     count
        beq     @empty
        lda     #MSG_TITLE
        sta     list_title
        jsr     choose
        bcs     quit
        jsr     run_program
        jmp     @list
@empty: jsr     text_clear
        ldx     #MSG_EMPTY
        jsr     message
        wait_key
quit:   sys     SWITCH, SWITCH_GROUP
        rts

; Choose one of the count entries in ITEMS, under the title list_title: the dial, ▲ ▼, ⇞ ⇟ and
; Enter, or a tap. Carry set for Esc, else clear and chosen the one.
choose: jsr     show_list
@key:   wait_key
        and     #$7F
        beq     @touch
        cmp     #KEY_ESC
        beq     @esc
        cmp     #KEY_ENTER
        beq     @take
        ldx     #0
:       cmp     moves, x
        beq     @move
        inx
        cpx     #4
        bne     :-
        beq     @key
@move:  txa                             ; even entries go backward, odd entries forward
        and     #1
        beq     @backward
        lda     chosen
        clc
        adc     steps, x
        bcs     @last                   ; an unsigned index can overflow 255
        cmp     count
        bcc     @moved
@last:  ldx     count
        dex
        txa
        jmp     @moved
@backward:
        lda     chosen
        clc
        adc     steps, x
        bcs     @moved                  ; adding a negative step: carry means no underflow
@first: lda     #0
@moved: sta     chosen
        jsr     keep_shown
        jsr     show_list
        jmp     @key
@touch: lda     TOUCH_Y                 ; a tap on one takes it
        lsr     a
        lsr     a
        lsr     a
        lsr     a
        beq     @key                    ; the title
        cmp     #SHOWN + 1
        bcs     @key
        sbc     #0                      ; (carry clear: less one)
        clc                             ; SBC set carry; do not add that to the row index
        adc     top
        cmp     count
        bcs     @key
        sta     chosen
@take:  clc
        rts
@esc:   sec
        rts

; For FileList: one of the files of the folder chosen, its name into FB_NAME; carry set if none.
; As in the NC1020's, the list starts with .., which ChDir takes up a folder. The list takes the
; whole screen; the program's screen and font are set again after, cleared.
choose_file:
        lda     screen_mode
        sta     saved
        lda     font
        sta     saved + 1
        lda     chosen
        sta     saved + 2
        lda     top
        sta     saved + 3
        lda     #1
        sta     screen_mode
        jsr     screen_setup
        lda     #0
        jsr     text_font
        jsr     draw_panel
        lda     #0
        tax
        bit     list_set                ; where SetList or the last FileList left it
        bpl     :+
        lda     list_chosen
        ldx     list_top
:       sta     chosen
        stx     top
        lda     #0
        jsr     find_entries            ; (A 0: all)
        sec
        lda     count
        beq     @back
        lda     #MSG_FILES
        sta     list_title
        jsr     choose
        bcs     @back
        ldx     chosen
        lda     ITEMS, x
        jsr     item_name
        ldx     #15
:       lda     LIST_BUFFER + 2, x
        sta     FB_NAME, x
        dex
        bpl     :-
        clc
@back:  php
        lda     chosen                  ; kept for SetList's bit 7
        sta     list_chosen
        lda     top
        sta     list_top
        lda     saved
        sta     screen_mode
        jsr     screen_setup
        lda     saved + 1
        jsr     text_font
        lda     saved + 2
        sta     chosen
        lda     saved + 3
        sta     top
        sys     CLEAR_DOTS, TEXT_GROUP
        jsr     draw_panel
        plp
        rts

moves:  .byte   KEY_UP, KEY_DOWN, KEY_PAGE_UP, KEY_PAGE_DOWN
steps:  .byte   <-1, 1, <-SHOWN, SHOWN

; The entries of the folder into ITEMS: if A is 1 the programs only, else .. (UP) and all.
find_entries:
        sta     filter
        lda     #0
        sta     count
        lda     filter
        bne     :+
        lda     #UP
        sta     ITEMS
        inc     count
:       jsr     entry_count
        sta     entries
        lda     #0
        sta     entry
@next:  lda     entry
        cmp     entries
        bcs     @done
        jsr     read_entry
        bcs     @done
        lda     filter
        beq     :+
        jsr     is_program
        bcs     :++
:       ldx     count
        lda     entry
        sta     ITEMS, x
        inc     count
        beq     @full
:       inc     entry
        bne     @next
@full:  dec     count
@done:  lda     chosen
        cmp     count
        bcc     keep_shown
        lda     #0
        sta     chosen
keep_shown:
        lda     chosen
        cmp     top
        bcc     @up
        sec
        sbc     #SHOWN - 1
        bcc     @done
        cmp     top
        bcc     @done
@up:    sta     top
@done:  rts

; The title and the programs from top, the one chosen inverse.
show_list:
        sys     CLEAR_DOTS, TEXT_GROUP          ; the title's rows too
        jsr     text_clear
        ldx     list_title
        jsr     message
        lda     #0
        sta     row_shown
@row:   lda     top
        clc
        adc     row_shown
        cmp     count
        bcs     @shown
        tax
        lda     ITEMS, x
        jsr     item_name
        ldx     row_shown
        lda     name_at, x
        tax
        ldy     #0
:       lda     LIST_BUFFER + 2, y
        sta     TEXT, x
        inx
        iny
        cpy     #16
        bne     :-
        inc     row_shown
        lda     row_shown
        cmp     #SHOWN
        bne     @row
@shown: jsr     text_show
        lda     chosen                  ; its row's dots inverted
        sec
        sbc     top
        clc
        adc     #1
        asl     a
        asl     a
        asl     a
        asl     a
        tax
        clc
        lda     row_lo, x
        adc     screen_top
        sta     ptr
        lda     row_hi, x
        adc     screen_top + 1
        sta     ptr + 1
        ldx     #16
@line:  ldy     #19
:       lda     (ptr), y
        eor     #$FF
        sta     (ptr), y
        dey
        bpl     :-
        clc
        lda     ptr
        adc     #20
        sta     ptr
        bcc     :+
        inc     ptr + 1
:       dex
        bne     @line
        rts

name_at:
        .byte   22, 42, 62, 82, 102, 122, 142, 162

; Item A's name at LIST_BUFFER + 2, padded with spaces: the folder's entry, or .. for UP.
item_name:
        cmp     #UP
        beq     :+
        jmp     read_entry
:       ldx     #15
        lda     #' '
:       sta     LIST_BUFFER + 2, x
        dex
        bpl     :-
        lda     #'.'
        sta     LIST_BUFFER + 2
        sta     LIST_BUFFER + 3
        rts

; Message X on the text screen's first row, shown.
message:
        lda     messages, x
        sta     ptr
        lda     messages + 1, x
        sta     ptr + 1
        ldy     #0
:       lda     (ptr), y
        beq     :+
        sta     TEXT, y
        iny
        bne     :-
:       jmp     text_show

; Run the program chosen. It ends with finish, which comes back here.
run_program:
        ldx     chosen
        lda     ITEMS, x
        jsr     read_entry
        jsr     load_program
        bcc     :+
        jsr     text_clear
        ldx     #MSG_NOT_PROGRAM
        jsr     message
        wait_key
        rts
:       tsx
        stx     saved_sp
        jsr     reset_machine
        jmp     machine

; The program has ended: back to the list.
finish: jsr     ime_close
        ldx     exec_depth
        beq     :+
        jmp     exec_return
:       sys     CLOSE_ALL, FILES
        lda     LCD_SEGMENT             ; the second RAM bank out, if it was in
        and     #$FB
        sta     LCD_SEGMENT
        ldx     saved_sp
        txs
        rts

; The program can't go on: message X and the number in A, in hexadecimal, and where in the
; program it was (the file offset just after what was being run), then a key, then the list.
stop:   pha
        txa
        pha
        jsr     text_clear
        pla
        tax
        jsr     message
        pla
        ldx     #20
        jsr     hex_byte
        lda     #'@'
        sta     TEXT + 23
        lda     page + 1
        ldx     #24
        jsr     hex_byte
        lda     page
        ldx     #26
        jsr     hex_byte
        lda     pcl
        ldx     #28
        jsr     hex_byte
        jsr     text_show
        wait_key
        jmp     finish

; A in hexadecimal at TEXT + X.
hex_byte:
        pha
        lsr     a
        lsr     a
        lsr     a
        lsr     a
        tay
        lda     hex, y
        sta     TEXT, x
        pla
        and     #$0F
        tay
        lda     hex, y
        sta     TEXT + 1, x
        rts
hex:    .byte   "0123456789ABCDEF"

        .rodata
messages:
        .word   title, empty, not_program, instruction, function, files, stack, memory
title:          .byte   "LAVA ", $B3, $CC, $D0, $F2, 0                          ; LAVA 程序
empty:          .byte   "LAVA ", $C0, $EF, $C3, $BB, $D3, $D0, $B3, $CC, $D0, $F2, 0  ; LAVA 里没有程序
not_program:    .byte   $B2, $BB, $CA, $C7, " LAVA ", $B3, $CC, $D0, $F2, 0     ; 不是 LAVA 程序
instruction:    .byte   $B2, $BB, $C8, $CF, $CA, $B6, $B5, $C4, $D6, $B8, $C1, $EE, 0  ; 不认识的指令
files:          .byte   $D1, $A1, $D4, $F1, $CE, $C4, $BC, $FE, 0  ; 选择文件
function:       .byte   $BB, $B9, $C3, $BB, $D3, $D0, $D5, $E2, $B8, $F6, $BA, $AF, $CA, $FD, 0  ; 还没有这个函数
stack:          .byte   $D4, $CB, $CB, $E3, $D5, $BB, $B3, $F6, $B4, $ED, 0  ; 运算栈出错
memory:         .byte   $B3, $CC, $D0, $F2, $C4, $DA, $B4, $E6, $B2, $BB, $B9, $BB, 0  ; 程序内存不够
