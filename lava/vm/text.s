; Text: the text buffer (_TEXT) with a cursor, kept as the NC1020's interpreter keeps it, and
; drawn here in the GP160's fonts: large (8 by 16, Chinese 16 by 16, in 20 columns) or small (6
; by 12, Chinese 12 by 12, in 26 columns), in rows 16 or 13 dots apart: 5 or 6 rows in 160 by 80,
; 9 or 11 on the whole screen.
        .setcpu "6502"
        .include "gp160.inc"
        .include "vm.inc"

.global text_font, text_put, text_newline, row_offset, fetch_ascii16, fetch_ascii12, fetch_chinese
.global font, cols, cursor_pos, line_mask, row_height
.global put_picture, pic_x, pic_y, pic_w, pic_h, pic_src, pic_mode, screen_top, row_lo, row_hi

TEXT_AREA   = 320               ; the GP160's text buffer, $02C0-$03FF
GLYPH       = $0280             ; where the font calls leave a character's dots
NO_CHARACTER = $A1F5            ; shown for a Chinese code that is none

        .bss
cursor_x:    .res 1
cursor_y:    .res 1
cursor_pos:  .res 2
text_rows:   .res 1
screen_mode: .res 1             ; 0: 160 by 80 under the title rows; 1: the whole screen
font:        .res 1             ; 0 large, 1 small
cols:        .res 1
row_height:  .res 1
line_mask:   .res 1             ; UpdateLCD's: a set bit (bit 7 the first row) leaves the row
drawing_row: .res 1
column:      .res 1
dots_x:      .res 1
row_text:    .res 2
row_dots:    .res 2              ; where the row being drawn starts on the screen
moving:      .res 2

        .code
; The font, 0 large or 1 small: the text's shape for the screen, the text cleared.
text_font:
        sta     font
        tax
        lda     font_cols, x
        sta     cols
        lda     font_height, x
        sta     row_height
        lda     screen_mode
        beq     :+
        inx
        inx
:       lda     font_rows, x
        sta     text_rows
        lda     #0
        sta     line_mask
; The text buffer cleared, the cursor at the top left.
text_clear:
        lda     #0
        tax
:       sta     TEXT, x
        inx
        bne     :-
        ldx     #TEXT_AREA - 256
:       sta     TEXT + 255, x
        dex
        bne     :-
text_home:
        lda     #0
        sta     cursor_x
        sta     cursor_y
        sta     cursor_pos
        sta     cursor_pos + 1
        rts

; Where row Y of the text starts in the buffer: A (low), X (high).
row_offset:
        lda     #0
        tax
        cpy     #0
        beq     @done
:       clc
        adc     cols
        bcc     :+
        inx
:       dey
        bne     :--
@done:  rts

; A character at the cursor, as the NC1020's interpreter puts it: 10 a new row, 13 nothing, 9 a
; space; at the end of a row the cursor goes to the next, and the text moves up when a
; character comes after the last row.
text_put:
        pha
        lda     cursor_y
        cmp     text_rows
        bcc     :+
        jsr     scroll
:       pla
        cmp     #10
        beq     text_newline
        cmp     #13
        beq     @done
        cmp     #9
        bne     :+
        lda     #' '
:       pha
        clc
        lda     #<TEXT
        adc     cursor_pos
        sta     ptr
        lda     #>TEXT
        adc     cursor_pos + 1
        sta     ptr + 1
        pla
        ldy     #0
        sta     (ptr), y
        inc     cursor_pos
        bne     :+
        inc     cursor_pos + 1
:       inc     cursor_x
        lda     cursor_x
        cmp     cols
        bcc     @done
        lda     #0
        sta     cursor_x
        inc     cursor_y
@done:  rts

text_newline:
        lda     #0
        sta     cursor_x
        inc     cursor_y
        ldy     cursor_y
        cpy     text_rows
        bcs     scroll
        jsr     row_offset
        sta     cursor_pos
        stx     cursor_pos + 1
        rts

; Every row up one, the last filled with spaces, the cursor at its start. (It runs inside
; printf's formatting: it leaves ptr2 and the scratch alone, and moves through ptr and tmp.)
scroll: ldy     text_rows
        dey
        sty     cursor_y
        jsr     row_offset              ; the bytes to move: all the rows but one
        sta     cursor_pos
        stx     cursor_pos + 1
        sta     moving
        stx     moving + 1
        lda     #<TEXT
        sta     tmp
        clc
        adc     cols
        sta     ptr
        lda     #>TEXT
        sta     tmp + 1
        adc     #0
        sta     ptr + 1
        ldy     #0
@move:  lda     moving
        ora     moving + 1
        beq     @fill
        lda     (ptr), y
        sta     (tmp), y
        iny
        bne     :+
        inc     ptr + 1
        inc     tmp + 1
:       lda     moving
        bne     :+
        dec     moving + 1
:       dec     moving
        jmp     @move
@fill:  lda     #' '
        ldx     cols
:       sta     (tmp), y
        iny
        bne     :+
        inc     tmp + 1
:       dex
        bne     :--
        lda     #0
        sta     cursor_x
        rts

; Draw the text's rows, but those UpdateLCD's mask leaves.
text_show:
        lda     #0
        sta     drawing_row
@row:   ldx     drawing_row
        cpx     #8
        bcs     @draw
        lda     line_mask
:       dex
        bmi     :+
        asl     a
        jmp     :-
:       asl     a
        bcs     @next
@draw:  lda     font
        bne     @small
        jsr     large_row
        jmp     @next
@small: jsr     small_row
@next:  inc     drawing_row
        lda     drawing_row
        cmp     text_rows
        bcc     @row
        lda     #0
        sta     line_mask
        rts

; The text of row drawing_row: its address in row_text.
row_start:
        ldy     drawing_row
        jsr     row_offset
        clc
        adc     #<TEXT
        sta     row_text
        txa
        adc     #>TEXT
        sta     row_text + 1
        rts

; The character at column X of the row, in A; and its next, if it is Chinese and there is room:
; carry set, the code in $92/$93 (one that is none made a box).
character:
        lda     row_text
        sta     ptr2
        lda     row_text + 1
        sta     ptr2 + 1
        txa
        tay
        lda     (ptr2), y
        bmi     @wide
@narrow:
        cmp     #0
        bne     :+
        lda     #' '
:       clc
        rts
@wide:  inx
        cpx     cols
        dex
        bcs     @blank                  ; half a Chinese character at the end of the row
        sta     $92
        iny
        lda     (ptr2), y
        sta     $93
        lda     $92
        cmp     #$A1
        bcc     @none
        lda     $93
        cmp     #$A1
        bcs     @code
@none:  lda     #>NO_CHARACTER
        sta     $92
        lda     #<NO_CHARACTER
        sta     $93
@code:  sec
        rts
@blank: lda     #' '
        clc
        rts

; A row in the large font, straight into the screen's bytes.
large_row:
        jsr     row_start
        lda     drawing_row
        asl     a
        asl     a
        asl     a
        asl     a
        tax
        clc
        lda     row_lo, x
        adc     screen_top
        sta     row_dots
        lda     row_hi, x
        adc     screen_top + 1
        sta     row_dots + 1
        lda     #0
        sta     column
@char:  ldx     column
        jsr     character
        bcs     @wide
        jsr     fetch_ascii16
        ldx     #0
        jsr     put_column
        inc     column
        jmp     @more
@wide:  jsr     fetch_chinese
        sys     $07, TEXT_GROUP         ; 16 by 16: left halves at GLYPH, right ones 16 on
        ldx     #0
        jsr     put_column
        inc     column
        ldx     #16
        jsr     put_column
        inc     column
@more:  lda     column
        cmp     cols
        bcc     @char
        rts

; 16 rows of one byte from GLYPH + X into the screen at column column of the row.
put_column:
        clc
        lda     row_dots
        adc     column
        sta     ptr
        lda     row_dots + 1
        adc     #0
        sta     ptr + 1
        ldy     #0
        lda     #16
        sta     tmp
:       lda     GLYPH, x
        sta     (ptr), y
        inx
        clc
        lda     ptr
        adc     #20
        sta     ptr
        bcc     :+
        inc     ptr + 1
:       dec     tmp
        bne     :--
        rts

; A row in the small font: the row's dots cleared, then each character put.
small_row:
        jsr     row_start
        lda     drawing_row             ; its first line: row * 13
        asl     a
        asl     a
        sta     work
        asl     a
        adc     work
        adc     drawing_row
        sta     pic_y
        tax
        lda     #0
        sta     pic_y + 1
        sta     pic_x + 1
        sta     column
        sta     dots_x
        clc
        lda     row_lo, x
        adc     screen_top
        sta     ptr
        lda     row_hi, x
        adc     screen_top + 1
        sta     ptr + 1
        ldx     #13                     ; 13 lines of 20 bytes
@clear: ldy     #19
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
        bne     @clear
        lda     #12
        sta     pic_h
        lda     #$41                    ; copied onto the screen
        sta     pic_mode
@char:  ldx     column
        jsr     character
        bcs     @wide
        jsr     fetch_ascii12
        lda     #6
        ldx     #<GLYPH
        jsr     put_glyph
        inc     column
        lda     #6
        jmp     @more
@wide:  jsr     fetch_chinese
        sys     $08, TEXT_GROUP         ; 12 by 12: the left 8 dots at GLYPH, the right 4 13 on
        lda     #8
        ldx     #<GLYPH
        jsr     put_glyph
        lda     dots_x
        clc
        adc     #8
        sta     dots_x
        lda     #4
        ldx     #<(GLYPH + 13)
        jsr     put_glyph
        inc     column
        inc     column
        lda     #4
@more:  clc
        adc     dots_x
        sta     dots_x
        lda     column
        cmp     cols
        bcc     @char
        rts

; A dots wide from X (low byte; in GLYPH's page) at dots_x on the row.
put_glyph:
        sta     pic_w
        stx     pic_src
        lda     #>GLYPH
        sta     pic_src + 1
        lda     dots_x
        sta     pic_x
        jmp     put_picture

; A character's dots into GLYPH: an ASCII one 8 by 16 or 6 by 12 (A), a Chinese one ($92/$93)
; numbered for the font calls.
fetch_ascii16:
        jmp     $E018                   ; the fixed page's get_8x16_font
fetch_ascii12:
        sys     $4E, TEXT_GROUP
        rts
fetch_chinese:
        sys     $29, TEXT_GROUP
        rts

        .rodata
font_cols:   .byte 20, 26
font_height: .byte 16, 13
font_rows:   .byte 5, 6, 9, 11          ; large, small; then on the whole screen
