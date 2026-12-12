; Drawing: the program's screen and its drawing buffer, 20 bytes a row, 80 rows (160 by 80, on
; the screen under the title's rows) or 144 (the whole screen above the status bar); a picture
; put into either; ClearScreen and Refresh.
        .setcpu "6502"
        .include "gp160.inc"
        .include "vm.inc"

.global put_picture, pic_x, pic_y, pic_w, pic_h, pic_src, pic_mode
.global screen_setup, gbuf_rows, screen_top, row_lo, row_hi
.global fn_clearscreen, fn_refresh
.global ime_session
.global read_at

        .bss
gbuf_rows:  .res 1              ; 80 or 144
screen_top: .res 2              ; where the program's screen starts in the GP160's
pic_x:      .res 2              ; a picture: where (signed), how big, from where (a LAVA
pic_y:      .res 2              ; address: rows of (w + 7) / 8 bytes), and how (as the type of
pic_w:      .res 1              ; WriteBlock and TextOut: bit 6 on the screen, bit 5 mirrored,
pic_h:      .res 1              ; bit 3 inverse, bits 0-2 1 copy, 2 not, 3 or, 4 and, 5 xor)
pic_src:    .res 2
pic_mode:   .res 1
bytes:      .res 1              ; a row's bytes
shift:      .res 1              ; x mod 8
column:     .res 1              ; the screen byte the row starts in (signed)
invert:     .res 1
pad:        .res 1              ; the bits after the picture in its last byte
target:     .res 2
out_bytes:  .res 1              ; the bytes a row covers: one more when it is shifted
first:      .res 1              ; those of them that show, first to last (not counted in)
last:       .res 1
way_put:    .res 2              ; how they are put
row_data:   .res 34
row_mask:   .res 34

        .code
; The program's screen: 160 by 80 under the title's rows, or the whole screen (screen_mode).
screen_setup:
        lda     screen_mode
        bne     @whole
        lda     #80
        sta     gbuf_rows
        lda     #<(SCREEN + 16 * 20)
        ldx     #>(SCREEN + 16 * 20)
        bne     @top
@whole: lda     #SCREEN_ROWS
        sta     gbuf_rows
        lda     #<SCREEN
        ldx     #>SCREEN
@top:   sta     screen_top
        stx     screen_top + 1
        rts

; 8E ClearScreen(): the drawing buffer cleared, page by page (either size is whole pages and
; 64 bytes).
fn_clearscreen:
        lda     #0
        tay
        ldx     gbuf_rows
        cpx     #SCREEN_ROWS
        beq     @whole
@small: .repeat 6, k
        sta     GBUF_AT + k * 256, y
        .endrepeat
        iny
        bne     @small
        ldy     #64
:       dey
        sta     GBUF_AT + 6 * 256, y
        bne     :-
        rts
@whole: .repeat 11, k
        sta     GBUF_AT + k * 256, y
        .endrepeat
        iny
        bne     @whole
        ldy     #64
:       dey
        sta     GBUF_AT + 11 * 256, y
        bne     :-
        rts

; 89 Refresh(): the drawing buffer onto the screen, page by page as ClearScreen clears it.
SMALL_TOP = SCREEN + 16 * 20            ; screen_top for each size
fn_refresh:
        ldy     #0
        lda     ime_session
        beq     @normal
        lda     screen_mode
        bne     @input_whole
@input_small:
        .repeat 3, k
        lda     GBUF_AT + k * 256, y
        sta     SMALL_TOP + k * 256, y
        .endrepeat
        iny
        bne     @input_small
        ldy     #192
:       dey
        lda     GBUF_AT + 3 * 256, y
        sta     SMALL_TOP + 3 * 256, y
        tya
        bne     :-
        rts
@input_whole:
        .repeat 5, k
        lda     GBUF_AT + k * 256, y
        sta     SCREEN + k * 256, y
        .endrepeat
        iny
        bne     @input_whole
        rts
@normal:
        ldx     gbuf_rows
        cpx     #SCREEN_ROWS
        beq     @whole
@small: .repeat 6, k
        lda     GBUF_AT + k * 256, y
        sta     SMALL_TOP + k * 256, y
        .endrepeat
        iny
        bne     @small
        ldy     #64
:       dey
        lda     GBUF_AT + 6 * 256, y
        sta     SMALL_TOP + 6 * 256, y
        tya
        bne     :-
        rts
@whole: .repeat 11, k
        lda     GBUF_AT + k * 256, y
        sta     SCREEN + k * 256, y
        .endrepeat
        iny
        bne     @whole
        ldy     #64
:       dey
        lda     GBUF_AT + 11 * 256, y
        sta     SCREEN + 11 * 256, y
        tya
        bne     :-
        rts

; Put the picture described by pic_x ... pic_mode. Only the dots of the picture change; what is
; outside it, in the bytes it shares with it, stays. The work for the whole picture is done once:
; its mask, shifted to where it starts in its first byte, the bytes of each row that show, the
; way of putting them; each row's bytes are then shifted with tables and put.
put_picture:
        lda     pic_w
        beq     @none
        lda     pic_h
        bne     :+
@none:  rts
:       lda     pic_w
        clc
        adc     #7
        ror     a                       ; (w + 7) / 8, w up to 255
        lsr     a
        lsr     a
        sta     bytes
        sta     out_bytes
        asl     a                       ; the bits after the picture in its last byte
        asl     a
        asl     a
        sec
        sbc     pic_w
        sta     pad
        lda     pic_mode                ; inverse: bit 3, or way 2
        and     #7
        cmp     #2
        beq     @inverse
        lda     pic_mode
        and     #8
        beq     :+
@inverse:
        lda     #$FF
:       sta     invert
        lda     pic_mode                ; where: the screen or the buffer
        and     #$40
        beq     @buffer
        lda     screen_top
        ldx     screen_top + 1
        bne     @target
@buffer:
        lda     #<GBUF_AT
        ldx     #>GBUF_AT
@target:
        sta     target
        stx     target + 1
        lda     pic_x                   ; the column: x / 8, signed; off to the right, nothing
        and     #7
        sta     shift
        lda     pic_x
        sta     work + 7
        lda     pic_x + 1
        ldx     #3
:       cmp     #$80                    ; an arithmetic shift of the 16 bits
        ror     a
        ror     work + 7
        dex
        bne     :-
        tax                             ; the high byte: 0 on screen, $FF a little left of it
        lda     work + 7
        cpx     #0
        beq     @right
        cpx     #$FF
        bne     @far
        cmp     #$C0                    ; more than 64 bytes left: nothing to show
        bcs     @column
@far:   rts
@right: cmp     #20
        bcs     @far
@column:
        sta     column
        ldx     bytes                   ; the mask: the picture's bits, and a byte of none
        lda     #0
        sta     row_mask, x
        sta     row_data, x
        dex
        lda     #$FF
:       sta     row_mask, x
        dex
        bpl     :-
        ldx     pad
        beq     :++
        lda     #$FF
:       asl     a
        dex
        bne     :-
        ldx     bytes
        sta     row_mask - 1, x
:       lda     shift                   ; the tables for the shift; the mask shifted with them
        beq     @shown
        inc     out_bytes
        jsr     shift_tables
        ldy     bytes
        jsr     shift_mask
@shown: lda     #0                      ; the bytes that show: from first (left of the screen
        sec                             ; cut) to last, within the 20 of a row
        sbc     column
        bpl     :+
        lda     #0
:       sta     first
        lda     #20
        sec
        sbc     column                  ; 20 - column, at least 1
        cmp     out_bytes
        bcc     :+
        lda     out_bytes
:       sta     last
        lda     pic_mode                ; the way
        and     #7
        tax
        lda     ways_lo, x
        sta     way_put
        lda     ways_hi, x
        sta     way_put + 1
        lda     pic_src
        sta     ptr2
        lda     pic_src + 1
        sta     ptr2 + 1
        lda     pic_y
        sta     work + 2
        lda     pic_y + 1
        sta     work + 3                ; the row: work+2, +3 (signed)
        lda     pic_h
        sta     work + 4                ; rows to go
@row:   lda     work + 3
        bmi     @next                   ; above the top
        bne     @done                   ; far below
        lda     work + 2
        cmp     gbuf_rows
        bcs     @done
        jsr     picture_row
@next:  clc
        lda     ptr2
        adc     bytes
        sta     ptr2
        bcc     :+
        inc     ptr2 + 1
:       inc     work + 2
        bne     :+
        inc     work + 3
:       dec     work + 4
        bne     @row
@done:  rts

; The tables for shifting right by shift: (work+8) the bits that stay in a byte, (work+10) those
; that go into the next.
shift_tables:
        lda     shift
        clc
        adc     #>shift_right - 1
        sta     work + 9
        adc     #>shift_left - >shift_right
        sta     work + 11
        lda     #0
        sta     work + 8
        sta     work + 10
        rts

; The mask's bytes 0 to Y shifted right by shift, the last first (each takes what its left
; neighbour pushes out before that one is shifted).
shift_mask:
:       sty     work + 5
        lda     row_mask, y
        tay
        lda     (work + 8), y
        sta     work + 6
        ldy     work + 5
        beq     :+
        lda     row_mask - 1, y
        tay
        lda     (work + 10), y
        ora     work + 6
        sta     work + 6
:       ldy     work + 5
        lda     work + 6
        sta     row_mask, y
        dey
        bpl     :--
        rts

; One row of the picture, from ptr2, onto row work+2.
picture_row:
        lda     bytes                   ; a row may cross a LAVA bank boundary
        sec
        sbc     #1
        clc
        adc     ptr2
        bcc     @direct
        lda     ptr2 + 1
        and     #$1F
        cmp     #$1F
        bne     @direct
        lda     ptr2                    ; map each byte only for a crossing row
        pha
        lda     ptr2 + 1
        pha
        ldy     #0
@cross: jsr     read_at
        eor     invert
        sta     row_data, y
        iny
        cpy     bytes
        bne     @cross
        pla
        sta     ptr2 + 1
        pla
        sta     ptr2
        jmp     @loaded
@direct:
        lda     ptr2                    ; its bytes, inverted if so
        sta     ptr
        lda     ptr2 + 1
        sta     ptr + 1
        jsr     map_ptr
        ldy     #0
:       lda     (ptr), y
        eor     invert
        sta     row_data, y
        iny
        cpy     bytes
        bne     :-
        jsr     unmap
@loaded:
        lda     #0
        sta     row_data, y
        lda     pic_mode                ; mirrored: the bits the other way round
        and     #$20
        beq     :+
        jsr     mirror
:       lda     shift                   ; to where the picture starts in its first byte
        beq     @put
        ldy     bytes
@shift: sty     work + 5
        lda     row_data, y
        tay
        lda     (work + 8), y
        sta     work + 6
        ldy     work + 5
        beq     :+
        lda     row_data - 1, y
        tay
        lda     (work + 10), y
        ora     work + 6
        sta     work + 6
:       ldy     work + 5
        lda     work + 6
        sta     row_data, y
        dey
        bpl     @shift
@put:   ldx     work + 2                ; where the row's first byte would be: the row's address
        lda     column                  ; on the screen or in the buffer, plus column (signed)
        sta     work + 5
        and     #$80
        beq     :+
        lda     #$FF
:       sta     work + 6
        clc
        lda     row_lo, x
        adc     target
        tay
        lda     row_hi, x
        adc     target + 1
        tax
        tya
        clc
        adc     work + 5
        sta     ptr
        txa
        adc     work + 6
        sta     ptr + 1
        ldy     first
        cpy     last
        bcs     @none
        jmp     (way_put)
@none:  rts

; The ways of putting the row's bytes first to last: copy (and its inverse), or, and, xor.
put_copy:
        lda     row_data, y
        eor     (ptr), y                ; (new ^ old) & mask ^ old
        and     row_mask, y
        eor     (ptr), y
        sta     (ptr), y
        iny
        cpy     last
        bcc     put_copy
        rts
put_or: lda     row_data, y
        and     row_mask, y
        ora     (ptr), y
        sta     (ptr), y
        iny
        cpy     last
        bcc     put_or
        rts
put_and:
        lda     row_mask, y
        eor     #$FF
        ora     row_data, y
        and     (ptr), y
        sta     (ptr), y
        iny
        cpy     last
        bcc     put_and
        rts
put_xor:
        lda     row_data, y
        and     row_mask, y
        eor     (ptr), y
        sta     (ptr), y
        iny
        cpy     last
        bcc     put_xor
        rts

; The row's bits reversed, the last first, and back at the start of the row.
mirror: ldx     #0
        ldy     bytes
@swap:  dey
        sty     work + 5
        cpx     work + 5
        bcs     @bits
        lda     row_data, x
        pha
        lda     row_data, y
        sta     row_data, x
        pla
        sta     row_data, y
        inx
        bne     @swap
@bits:  ldx     bytes                   ; each byte's bits reversed
        dex
@rev:   lda     row_data, x
        ldy     #8
:       lsr     a
        rol     work + 6
        dey
        bne     :-
        lda     work + 6
        sta     row_data, x
        dex
        bpl     @rev
        lda     pad                     ; back to the start of the row
        beq     @done
        sta     tmp
@left:  ldx     bytes
        clc
:       dex
        bmi     :+
        rol     row_data, x
        jmp     :-
:       dec     tmp
        bne     @left
@done:  rts

        .rodata
; The ways, by bits 0-2 of the mode: copy for 0, 1, 2 (2 inverted), 6, 7.
ways_lo:    .byte   <put_copy, <put_copy, <put_copy, <put_or, <put_and, <put_xor, <put_copy, <put_copy
ways_hi:    .byte   >put_copy, >put_copy, >put_copy, >put_or, >put_and, >put_xor, >put_copy, >put_copy

; A byte shifted right by 1 to 7: what stays in it (b >> s), and what goes into the next
; (b << (8 - s)), a page for each shift.
        .align  256
shift_right:
        .repeat 7, k
        .repeat 256, b
        .byte   b >> (k + 1)
        .endrepeat
        .endrepeat
shift_left:
        .repeat 7, k
        .repeat 256, b
        .byte   <(b << (7 - k))
        .endrepeat
        .endrepeat

; Where each row starts: row * 20, rows 0 to 144.
row_lo: .repeat 145, r
        .byte   <(r * 20)
        .endrepeat
row_hi: .repeat 145, r
        .byte   >(r * 20)
        .endrepeat
