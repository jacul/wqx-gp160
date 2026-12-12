; Keys (PLAN.md, Keys, pen and input): the GP160's own (the dial, Esc, the printed strip under
; the screen), and under a program in 160 by 80 the keys it lacks on buttons, on two pages, the
; special keys and the letters; on the whole screen the pen, as key 1; getchar, Inkey, CheckKey,
; ReleaseKey; GetWord through the GP160's own input keyboard; PenX and PenY.
        .setcpu "6502"
        .include "gp160.inc"
        .include "vm.inc"

.global draw_panel, button_page, keys_reset, fn_getchar, fn_inkey, fn_checkkey, fn_releasekey, fn_getword
.global fn_penx, fn_peny
.global fn_inputsession, ime_close, ime_session
.global pop_byte, true32, false32

PANEL_COUNT = $080C             ; the GP160's buttons: how many, a style each from $080D (1 plain),
PANEL_STYLE = $080D             ; rectangles (x1, y1, x2, y2) from $0830, labels (length, GB2312)
PANEL_RECTS = $0830             ; at ($D4); C3:14 draws them, and the key wait gives a tap on
PANEL_LABELS = $D4              ; button N as $60 + N
DRAW_PANEL  = $14
TURN        = $F0               ; in a page's codes: TURN + n shows page n
TOUCHES     = $0806             ; what a tap is: 0 the program's, 1 the input keyboard's keys
PEN         = $0990             ; bit 2: the pen is down
TOUCH_X     = $080A             ; where it went down (TOUCH_Y in gp160.inc)
STRIP_TOP   = 160               ; the printed strip under the screen, to y 177
DIAL        = $C3               ; the dial as the key scanner last read it: down, up, pressed; 0 held
IME_MODE    = $0521             ; the input keyboard: 2 pinyin, 4 English (digits above)
PEN_X       = $EC               ; where the pen is, as the system last read it: it follows the
PEN_Y       = $EB               ; pen while it is down
POWER_KEY   = $18               ; the power key as the system leaves it in KEY, taken
PEN_KEY     = 1                 ; the pen on the whole screen, as a key (none of the NC1020's)
IME_WAIT    = $05               ; C4:05: a character from it
IME_GROUP   = $C4
PANEL_TOP   = SCREEN + 96 * 20  ; the rows under a 160 by 80 program
IME_ROWS    = SCREEN + 64 * 20  ; the rows the input keyboard covers, to the status bar
IME_BYTES   = 80 * 20
TEXT_BYTES  = 320

        .bss
button_page: .res 1
last_touch:  .res 1             ; the last button or strip key tapped: held while the pen stays
pressed:     .res 1             ; a press found while the pen was down, its lift still to come
asked:       .res 1
copying:     .res 2
looking:     .res 1             ; nonzero: touched only finds the key, turns no page
ime_session: .res 1             ; 0 ordinary GetWord, 1 requested, 2 keyboard kept on screen

        .code
; The buttons of the page shown, drawn under a program in 160 by 80; on the whole screen none.
draw_panel:
        lda     #0
        sta     PANEL_COUNT
        lda     screen_mode
        bne     @done
        lda     #<PANEL_TOP             ; the rows under the picture cleared
        sta     ptr
        lda     #>PANEL_TOP
        sta     ptr + 1
        ldx     #48
@row:   ldy     #19
        lda     #0
:       sta     (ptr), y
        dey
        bpl     :-
        clc
        lda     ptr
        adc     #20
        sta     ptr
        bcc     :+
        inc     ptr + 1
:       dex
        bne     @row
        ldx     button_page
        lda     page_rects_lo, x
        sta     ptr
        lda     page_rects_hi, x
        sta     ptr + 1
        lda     page_labels_lo, x
        sta     PANEL_LABELS
        lda     page_labels_hi, x
        sta     PANEL_LABELS + 1
        lda     page_counts, x
        tax
        asl     a
        asl     a
        tay
:       dey                             ; the rectangles
        lda     (ptr), y
        sta     PANEL_RECTS, y
        cpy     #0
        bne     :-
        lda     #1                      ; plain buttons
:       sta     PANEL_STYLE - 1, x
        dex
        bne     :-
        ldx     button_page
        lda     page_counts, x
        sta     PANEL_COUNT
        sys     DRAW_PANEL, $C3
@done:  rts

; A from the system's key wait: a button's ($60 + its number) made its key's code, a page turn
; done here and 0; others as they are. Z set for 0.
translate:
        cmp     #$60
        bcc     @done
        sbc     #$60
        ldx     button_page
        cmp     page_counts, x
        bcs     @nothing
        tay
        lda     page_codes_lo, x
        sta     ptr
        lda     page_codes_hi, x
        sta     ptr + 1
        lda     (ptr), y
        cmp     #TURN
        bcc     @done
        ldy     looking                 ; (only looking: no page turned)
        bne     @nothing
        and     #$0F
        sta     button_page
        jsr     draw_panel
@nothing:
        lda     #0
@done:  cmp     #0
        rts

; See to the system and the pen: a tap's key is left waiting in KEY (code | $80) as the GP160's
; own keys leave theirs. The system knows a button only when the pen lifts; while it is still
; down the button is found here, so that it counts as held (CheckKey) from the start. While the
; pen stays down the system says it is down again and again, and once more as it lifts.
poll:   sys     KEY_POLL, KEYS_GROUP
        lda     KEY
        cmp     #POWER_KEY              ; the power key: the system means to switch off here, but
        bne     :+                      ; a slip in it (its BNE after STA key tests the CMP before,
        ldx     #7                      ; always equal) hands the key back, taken, instead. So
        jsr     SET_SPEED               ; switched off here as it would have; the program ends,
        jmp     SWITCH_OFF              ; as the GP160's own apps do (NC1020.md, keys)
:       cmp     #$80
        bne     @done                   ; nothing new, or a key waiting
        lda     PEN
        and     #$04
        beq     @lifted
        lda     pressed                 ; the system says so again while the pen stays down:
        bne     @same                   ; the same press
        lda     #1                      ; the pen is down: a press, found here
        sta     pressed
        jsr     touched
        pha
        lda     TOUCH_Y                 ; on the strip the system says nothing more of the press,
        cmp     #STRIP_TOP              ; nor of its lift: the press is over
        bcc     :+
        lda     #0
        sta     pressed
:       pla
        jmp     @key
@same:  lda     #0
        sta     KEY
        rts
@lifted:
        jsr     lifted                  ; a tap, or the lift after a press found here
@key:   beq     :+
        sta     last_touch
        ora     #$80
:       sta     KEY
@done:  rts

; The key the pen is on (TOUCH_X, TOUCH_Y): a button of the page shown (a page turn done here,
; giving 0), the pen itself on the whole screen, or a key of the printed strip under the screen;
; 0 for none. Z set for 0.
touched:
        lda     TOUCH_Y
        cmp     #STRIP_TOP
        bcs     @strip
        ldx     screen_mode
        beq     @buttons
        cmp     #SCREEN_ROWS            ; (not the status bar)
        bcs     @none
        lda     #PEN_KEY
        rts
@buttons:
        lda     PANEL_COUNT
        beq     @none
        ldx     button_page
        lda     page_rects_lo, x
        sta     ptr
        lda     page_rects_hi, x
        sta     ptr + 1
        ldx     #0                      ; each button: x1, y1, x2, y2
        ldy     #0
@button:
        lda     TOUCH_X
        cmp     (ptr), y
        bcc     @next
        iny
        lda     TOUCH_Y
        cmp     (ptr), y
        bcc     @next1
        iny
        lda     (ptr), y
        cmp     TOUCH_X
        bcc     @next2
        iny
        lda     (ptr), y
        cmp     TOUCH_Y
        bcc     @next3
        txa                             ; on button X
        clc
        adc     #$60
        jmp     translate
@next:  iny
@next1: iny
@next2: iny
@next3: iny
        inx
        cpx     PANEL_COUNT
        bcc     @button
@none:  lda     #0
        rts
@strip: ldx     #0
:       lda     TOUCH_X
        cmp     strip_edges, x
        bcc     :+
        inx
        cpx     #9
        bcc     :-
:       lda     strip_codes, x
        rts

; The pen has lifted: what the system makes of the tap (it knows a button only now), but
; nothing if the press was found already. Z set for nothing.
lifted: sys     WAIT_KEY, KEYS_GROUP
        pha
        jsr     SPEED_FULL
        pla
        and     #$7F
        ldx     pressed
        beq     :+
        ldx     #0
        stx     pressed
        lda     #0
        rts
:       ldx     screen_mode
        beq     :+
        jmp     touched                 ; a whole-screen tap may finish while LAVA is drawing
:       jmp     translate

; Wait for a key and take it: its code in A. A tap on nothing and a page turn wait on. It
; polls, a few milliseconds of the system's waiting between (the system's own key wait would
; know a button only when the pen lifts).
next_key:
        jsr     poll
        lda     KEY
        bpl     @idle
        and     #$7F
        sta     KEY
        rts
@idle:  ldx     #1
        jsr     DELAY_4MS
        jsr     SPEED_FULL
        jmp     next_key

; A fresh start for a program: no key held, none pressed.
keys_reset:
        lda     #0
        sta     ime_session
        sta     last_touch
        sta     pressed
        sta     button_page
        sta     KEY
        rts

; 81 getchar(): the next key.
fn_getchar:
        jsr     next_key
push_a: sta     acc
        lda     #0
        sta     acc + 1
        sta     acc + 2
        sta     acc + 3
        jmp     push_acc

; 93 Inkey(): a key that has come, taken, or 0.
fn_inkey:
        jsr     poll
        lda     KEY
        bpl     @none
        and     #$7F
        sta     KEY
        jmp     push_a
@none:  lda     #0
        beq     push_a

; Carry set if key A is down: the dial's while held, a button while the pen stays on it (down
; elsewhere it is not); a key of the printed strip only as it comes. A kept.
held:   ldx     #2
:       cmp     dial_codes, x
        beq     @dial
        dex
        bpl     :-
@pen:   cmp     last_touch
        bne     @no
        pha
        lda     TOUCH_Y                 ; a strip key never: after a tap there the system keeps
        cmp     #STRIP_TOP              ; the pen's flag set for half a second more
        bcs     @up
        lda     PEN                     ; down: the system's flag, and a press found here whose
        and     #$04                    ; lift is still to come (the flag comes before the place
        beq     @up                     ; of a new touch: a touch elsewhere is not this key)
        lda     pressed
        beq     @up
        inc     looking
        jsr     touched                 ; down, and still on that key (not just anywhere)
        dec     looking
        sta     work
        pla
        cmp     work
        bne     @no
        sec
        rts
@up:    pla
        clc
        rts
@dial:  ldy     DIAL, x
        bne     @pen
        sec
        rts
@no:    clc
        rts

; The key that is down, in A, or 0.
held_any:
        ldx     #2
:       lda     DIAL, x
        beq     @dial
        dex
        bpl     :-
        lda     last_touch
        beq     @none
        jsr     held
        bcs     @done
@none:  lda     #0
@done:  rts
@dial:  lda     dial_codes, x
        rts

; BC CheckKey(key): whether it is down: a key that has come counts once (and is taken), and
; one that is held for as long as it is. CheckKey(128 or more): the code of the key that is
; down, or 0.
fn_checkkey:
        jsr     pop_byte
        sta     asked
        jsr     poll
        lda     asked
        bmi     @any
        lda     KEY
        bpl     @held
        and     #$7F
        cmp     asked
        bne     @held
        sta     KEY
@true:  jsr     true32
        jmp     push_acc
@held:  lda     asked
        jsr     held
        bcs     @true
        jsr     false32
        jmp     push_acc
@any:   lda     KEY
        bpl     :+
        and     #$7F
        sta     KEY
        jmp     push_a
:       jsr     held_any
        jmp     push_a

; C6 ReleaseKey(key): it counts as let go: one that has come is taken, and one still down comes
; again (so a held key repeats, as on the NC1020). 128 or more: whatever key.
fn_releasekey:
        jsr     pop_byte
        bmi     @all
        jsr     held
        bcs     @again
        ora     #$80
        cmp     KEY
        bne     :+
        and     #$7F
        sta     KEY
:       rts
@all:   jsr     held_any
        cmp     #0
        bne     @again
        sta     KEY
        rts
@again: ora     #$80
        sta     KEY
        rts

; E1 PenX(), E2 PenY(): where the pen is while it is down, else where it was last.
fn_penx:
        lda     PEN_X
        jmp     push_a
fn_peny:
        lda     PEN_Y
        jmp     push_a

; C4 GetWord(mode): a character from the GP160's input keyboard, which comes up over the lower
; screen: English for mode 0 and 1 (its digits above the letters), pinyin for 2, as it was for
; 3 on. The firmware supplies Chinese bytes in two calls; GetWord returns the first byte low,
; the second high. Ordinary calls restore the covered screen and text, then redraw the panel.
fn_getword:
        jsr     pop_byte
        cmp     #3
        bcs     :+
        tax
        lda     ime_modes, x
        sta     IME_MODE
:       lda     ime_session
        cmp     #2
        beq     @wait
        jsr     save_ime
        lda     ime_session
        beq     @wait
        lda     #2
        sta     ime_session
@wait:  sys     IME_WAIT, IME_GROUP
        beq     @wait                   ; a tap off its keys
        pha
        bpl     @one
        sys     IME_WAIT, IME_GROUP     ; the second byte
        jmp     @two
@one:   lda     #0
@two:   pha
        jsr     SPEED_FULL
        lda     ime_session
        bne     @result                 ; keep the keyboard and its input method between calls
        jsr     restore_ime
        jsr     ime_release
@result:
        pla
        sta     acc + 1
        pla
        sta     acc
        lda     #0
        sta     acc + 2
        sta     acc + 3
        jmp     push_acc

; E3 InputSession(on): keep the input keyboard between GetWord calls. Refresh then updates
; only the rows above it (physical rows 0-63). End before changing screens or opening files.
fn_inputsession:
        jsr     pop_byte
        beq     ime_close
        lda     ime_session
        bne     @done
        lda     #1
        sta     ime_session
@done:  rts
ime_close:
        lda     ime_session
        beq     @done
        cmp     #2
        bne     :+
        jsr     restore_ime
:       lda     #0
        sta     ime_session
        jmp     ime_release
@done:  rts
ime_release:
        lda     #0
        sta     TOUCHES                 ; taps the program's again
        sta     last_touch              ; keyboard taps did not pass through poll
        sta     KEY
        lda     PEN
        and     #$04
        sta     pressed                 ; suppress a held keyboard tap, accept the next new tap
        jmp     draw_panel

; The rows the input keyboard covers, and the text, to IME_SAVE and back (the code cache gives up
; that RAM meanwhile).
save_ime:
        jsr     cache_hold
        ldx     #0
        beq     ime_copy
restore_ime:
        ldx     #6
        jsr     ime_copy
        jmp     cache_release
ime_copy:
        ldy     #0
@part:  lda     ime_copies, x
        sta     ptr
        lda     ime_copies + 1, x
        sta     ptr + 1
        lda     ime_copies + 2, x
        sta     ptr2
        lda     ime_copies + 3, x
        sta     ptr2 + 1
        lda     ime_copies + 4, x
        sta     copying
        lda     ime_copies + 5, x
        sta     copying + 1
        txa
        pha
        jsr     copy
        pla
        clc
        adc     #12
        tax
        cpx     #24
        bcc     @part
        rts

; copying bytes from ptr to ptr2.
copy:   ldy     #0
@byte:  lda     copying
        ora     copying + 1
        beq     @done
        lda     (ptr), y
        sta     (ptr2), y
        inc     ptr
        bne     :+
        inc     ptr + 1
:       inc     ptr2
        bne     :+
        inc     ptr2 + 1
:       lda     copying
        bne     :+
        dec     copying + 1
:       dec     copying
        jmp     @byte
@done:  rts

        .rodata
dial_codes:
        .byte   KEY_DOWN, KEY_UP, KEY_ENTER
; The printed strip: where each key ends, and its code; the four that start other applications
; (目录 名片 发音 热键) none.
strip_edges:
        .byte   16, 32, 48, 60, 80, 96, 112, 128, 144
strip_codes:
        .byte   0, 0, 0, 0, KEY_ESC, KEY_ENTER, KEY_PAGE_UP, KEY_PAGE_DOWN, KEY_UP, KEY_DOWN
ime_modes:
        .byte   4, 4, 2
; Saving: from, to, how many; then restoring the same the other way (12 bytes on).
ime_copies:
        .word   IME_ROWS, IME_SAVE, IME_BYTES
        .word   IME_SAVE, IME_ROWS, IME_BYTES
        .word   TEXT, IME_SAVE + IME_BYTES, TEXT_BYTES
        .word   IME_SAVE + IME_BYTES, TEXT, TEXT_BYTES

page_counts:    .byte   special_count, letters_count
page_codes_lo:  .byte   <special_codes, <letters_codes
page_codes_hi:  .byte   >special_codes, >letters_codes
page_rects_lo:  .byte   <special_rects, <letters_rects
page_rects_hi:  .byte   >special_rects, >letters_rects
page_labels_lo: .byte   <special_labels, <letters_labels
page_labels_hi: .byte   >special_labels, >letters_labels

; The two pages: each button's code, rectangle and label (TURN + n turns to page n).
special_count = 12
special_codes:
        .byte   $1A, $0F, $12, $F1, $17, $16, $19, $20, $1C, $1D, $1E, $1F
special_rects:
        .byte     2,  96,  38, 110     ; 切换
        .byte    42,  96,  78, 110     ; 发音
        .byte    82,  96, 118, 110     ; 输入法
        .byte   122,  96, 158, 110     ; 字母
        .byte     2, 112,  38, 126     ; ←
        .byte    42, 112,  78, 126     ; →
        .byte    82, 112, 118, 126     ; 帮助
        .byte   122, 112, 158, 126     ; 空格
        .byte     2, 128,  38, 142     ; F1
        .byte    42, 128,  78, 142     ; F2
        .byte    82, 128, 118, 142     ; F3
        .byte   122, 128, 158, 142     ; F4
special_labels:
        .byte   4, $C7, $D0, $BB, $BB   ; 切换
        .byte   4, $B7, $A2, $D2, $F4   ; 发音
        .byte   6, $CA, $E4, $C8, $EB, $B7, $A8   ; 输入法
        .byte   4, $D7, $D6, $C4, $B8   ; 字母
        .byte   2, $A1, $FB   ; ←
        .byte   2, $A1, $FA   ; →
        .byte   4, $B0, $EF, $D6, $FA   ; 帮助
        .byte   4, $BF, $D5, $B8, $F1   ; 空格
        .byte   2, $46, $31   ; F1
        .byte   2, $46, $32   ; F2
        .byte   2, $46, $33   ; F3
        .byte   2, $46, $34   ; F4
letters_count = 29
letters_codes:
        .byte   $71, $77, $65, $72, $74, $79, $75, $69, $6F, $70, $61, $73, $64, $66, $67, $68, $6A, $6B, $6C, $2E, $F0, $7A, $78, $63, $76, $62, $6E, $6D, $20
letters_rects:
        .byte     1,  96,  15, 110     ; Q
        .byte    17,  96,  31, 110     ; W
        .byte    33,  96,  47, 110     ; E
        .byte    49,  96,  63, 110     ; R
        .byte    65,  96,  79, 110     ; T
        .byte    81,  96,  95, 110     ; Y
        .byte    97,  96, 111, 110     ; U
        .byte   113,  96, 127, 110     ; I
        .byte   129,  96, 143, 110     ; O
        .byte   145,  96, 159, 110     ; P
        .byte     1, 112,  15, 126     ; A
        .byte    17, 112,  31, 126     ; S
        .byte    33, 112,  47, 126     ; D
        .byte    49, 112,  63, 126     ; F
        .byte    65, 112,  79, 126     ; G
        .byte    81, 112,  95, 126     ; H
        .byte    97, 112, 111, 126     ; J
        .byte   113, 112, 127, 126     ; K
        .byte   129, 112, 143, 126     ; L
        .byte   145, 112, 159, 126     ; .
        .byte     1, 128,  28, 142     ; 返回
        .byte    30, 128,  43, 142     ; Z
        .byte    45, 128,  58, 142     ; X
        .byte    60, 128,  73, 142     ; C
        .byte    75, 128,  88, 142     ; V
        .byte    90, 128, 103, 142     ; B
        .byte   105, 128, 118, 142     ; N
        .byte   120, 128, 133, 142     ; M
        .byte   135, 128, 159, 142     ; 空格
letters_labels:
        .byte   1, $51   ; Q
        .byte   1, $57   ; W
        .byte   1, $45   ; E
        .byte   1, $52   ; R
        .byte   1, $54   ; T
        .byte   1, $59   ; Y
        .byte   1, $55   ; U
        .byte   1, $49   ; I
        .byte   1, $4F   ; O
        .byte   1, $50   ; P
        .byte   1, $41   ; A
        .byte   1, $53   ; S
        .byte   1, $44   ; D
        .byte   1, $46   ; F
        .byte   1, $47   ; G
        .byte   1, $48   ; H
        .byte   1, $4A   ; J
        .byte   1, $4B   ; K
        .byte   1, $4C   ; L
        .byte   1, $2E   ; .
        .byte   4, $B7, $B5, $BB, $D8   ; 返回
        .byte   1, $5A   ; Z
        .byte   1, $58   ; X
        .byte   1, $43   ; C
        .byte   1, $56   ; V
        .byte   1, $42   ; B
        .byte   1, $4E   ; N
        .byte   1, $4D   ; M
        .byte   4, $BF, $D5, $B8, $F1   ; 空格
