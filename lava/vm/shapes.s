; Drawing with dots (step 5 of PLAN.md): Point, GetPoint, Line, Box, Block, Rectangle, Circle,
; Ellipse, FillArea, XDraw, WriteBlock, GetBlock. Where the drawing goes, as the NC1020's
; interpreter has it: Point, Line, Circle and Ellipse into the drawing buffer when bit 6 of their
; type is set, else onto the screen; Block, Rectangle, FillArea, GetBlock and WriteBlock onto the
; screen when it is set, else into the buffer; Box and GetPoint on the screen. The way, type's
; low bits: 0 clear, 1 set, 2 invert (3 nothing). Coordinates are signed; what falls outside is
; left out. Unlike the NC1020's, dots in column 0 are drawn: there it is its icons' column.
        .setcpu "6502"
        .include "gp160.inc"
        .include "vm.inc"

.global fn_point, fn_getpoint, fn_line, fn_box, fn_block, fn_rectangle, fn_circle, fn_ellipse
.global fn_fillarea, fn_xdraw, fn_writeblock, fn_getblock
.global put_picture, pic_x, pic_y, pic_w, pic_h, pic_src, pic_mode, gbuf_rows, screen_top
.global row_lo, row_hi, pop_byte, mul32, compare32, true32, false32, write_at

SCRATCH = IME_SAVE              ; FillArea's stack, a shape's half widths (not while GetWord runs)

        .bss
x0:     .res 2
y0:     .res 2
x1:     .res 2
y1:     .res 2
way:    .res 1                  ; 0 clear, 1 set, 2 invert, 3 nothing
fill:   .res 1
target: .res 2                  ; the screen or the drawing buffer
dx:     .res 2
dy:     .res 2
sx:     .res 2                  ; the steps' signs, two bytes apart as x0 and y0 are
sy:     .res 2
error:  .res 3                  ; signed error needs 18 bits after doubling
dy_high: .res 1                 ; third byte of the negative vertical distance
half_a: .res 1                  ; an ellipse's half axes (at most 160)
half_b: .res 1
lhs:    .res 4                  ; half_widths' terms, see there
rhs:    .res 4
lhs_step: .res 4
rhs_step: .res 4
eight_a2: .res 4
eight_b2: .res 4
rows_to: .res 1
depth:  .res 2                  ; FillArea's stack

        .code
; The value on top's low 16 bits into X (low) and A (high).
pop_word:
        jsr     pop_acc
        ldx     acc
        lda     acc + 1
        rts

; Where to draw: carry set the screen, clear the drawing buffer.
aim:    bcc     @buffer
        lda     screen_top
        ldx     screen_top + 1
        bne     @set
@buffer:
        lda     #<GBUF_AT
        ldx     #>GBUF_AT
@set:   sta     target
        stx     target + 1
        rts

; The type popped: the way kept, and where, bit 6 meaning the screen (carry set: so it does) or
; the buffer.
type_screen:
        jsr     pop_byte
        and     #3
        sta     way
        lda     acc
        and     #$40
        cmp     #$40
        jmp     aim
type_buffer:
        jsr     pop_byte
        and     #3
        sta     way
        lda     acc
        and     #$40
        cmp     #$40
        bcs     :+
        sec
        jmp     aim
:       clc
        jmp     aim

; The four coordinates popped: x1, y1 then x0, y0 (pushed x0, y0, x1, y1).
pop_corners:
        jsr     pop_word
        stx     y1
        sta     y1 + 1
        jsr     pop_word
        stx     x1
        sta     x1 + 1
pop_point:
        jsr     pop_word
        stx     y0
        sta     y0 + 1
        jsr     pop_word
        stx     x0
        sta     x0 + 1
        rts

; x0 <= x1 and y0 <= y1, swapped if not.
order:  ldx     #0
        jsr     @pair
        ldx     #2
@pair:  lda     x0, x                   ; x0 (or y0) against x1 (or y1), signed
        cmp     x1, x
        lda     x0 + 1, x
        sbc     x1 + 1, x
        bvc     :+
        eor     #$80
:       bmi     @done
        lda     x0, x
        pha
        lda     x1, x
        sta     x0, x
        pla
        sta     x1, x
        lda     x0 + 1, x
        pha
        lda     x1 + 1, x
        sta     x0 + 1, x
        pla
        sta     x1 + 1, x
@done:  rts

; ptr: the row y (A, on the screen or buffer) of target.
row_at: tax
        clc
        lda     row_lo, x
        adc     target
        sta     ptr
        lda     row_hi, x
        adc     target + 1
        sta     ptr + 1
        rts

; Y: the screen byte of dot x (A); A: its bit.
dot_bit:
        pha
        lsr     a
        lsr     a
        lsr     a
        tay
        pla
        and     #7
        tax
        lda     bits, x
        rts

; The dot x0, y0 the way of way, if it is on the screen.
plot:   lda     x0 + 1
        bne     @out
        lda     y0 + 1
        bne     @out
        ldx     y0
        cpx     gbuf_rows
        bcs     @out
        lda     x0
        cmp     #160
        bcs     @out
        lsr     a                       ; target + y * 20 + x / 8
        lsr     a
        lsr     a
        clc
        adc     row_lo, x
        tay
        lda     row_hi, x
        adc     #0
        tax
        tya
        clc
        adc     target
        sta     ptr
        txa
        adc     target + 1
        sta     ptr + 1
        lda     x0
        and     #7
        tax
        lda     bits, x
        ldy     #0
        jmp     apply
@out:   rts

apply:  ldx     way                     ; the bits of A at byte Y of ptr, the way of way
        beq     @clear
        dex
        beq     @set
        dex
        bne     @out
        eor     (ptr), y
        sta     (ptr), y
@out:   rts
@set:   ora     (ptr), y
        sta     (ptr), y
        rts
@clear: eor     #$FF
        and     (ptr), y
        sta     (ptr), y
        rts

; The dots x0 to x1 (x0 <= x1) on row y0, the way of way.
span_none:
        rts
span:   lda     y0 + 1
        bne     span_none
        lda     y0
        cmp     gbuf_rows
        bcs     span_none
        lda     x1 + 1                  ; all left of the screen, or all right of it
        bmi     span_none
        lda     x0 + 1
        bmi     :+
        bne     span_none
        lda     x0
        cmp     #160
        bcs     span_none
        sta     work                    ; the first, on the screen
        bcc     :++
:       lda     #0
        sta     work
:       lda     x1 + 1
        bne     :+
        lda     x1
        cmp     #160
        bcc     :++
:       lda     #159
:       sta     work + 1                ; the last
        lda     y0
        jsr     row_at
        lda     work                    ; the first byte's bits
        and     #7
        tax
        lda     from_bit, x
        sta     work + 2
        lda     work + 1                ; the last byte's
        and     #7
        tax
        lda     to_bit, x
        sta     work + 3
        lda     work + 1
        lsr     a
        lsr     a
        lsr     a
        sta     work + 5                ; the last byte
        lda     work
        lsr     a
        lsr     a
        lsr     a
        tay                             ; the first byte
        cmp     work + 5
        bne     @wide
        lda     work + 2
        and     work + 3
        jmp     apply
@wide:  lda     work + 2
        jsr     apply
        iny                             ; the bytes between, whole, a loop for each way
        cpy     work + 5
        beq     @last
        ldx     way
        beq     @clear
        dex
        beq     @set
        dex
        bne     @last
@invert:
        lda     (ptr), y
        eor     #$FF
        sta     (ptr), y
        iny
        cpy     work + 5
        bne     @invert
        beq     @last
@set:   lda     #$FF
:       sta     (ptr), y
        iny
        cpy     work + 5
        bne     :-
        beq     @last
@clear: lda     #0
:       sta     (ptr), y
        iny
        cpy     work + 5
        bne     :-
@last:  lda     work + 3
        jmp     apply

; 94 Point(x, y, type).
fn_point:
        jsr     type_buffer
        jsr     pop_point
        jmp     plot

; 95 GetPoint(x, y): the dot on the screen: 0 clear, else not.
fn_getpoint:
        jsr     pop_point
        sec
        jsr     aim
        lda     #0
        sta     acc + 1
        sta     acc + 2
        sta     acc + 3
        lda     x0 + 1
        bne     @off
        lda     y0 + 1
        bne     @off
        lda     x0
        cmp     #160
        bcs     @off
        lda     y0
        cmp     gbuf_rows
        bcs     @off
        jsr     row_at
        lda     x0
        jsr     dot_bit
        and     (ptr), y
        jmp     :+
@off:   lda     #0
:       sta     acc
        jmp     push_acc

; 96 Line(x0, y0, x1, y1, type).
fn_line:
        jsr     type_buffer
        jsr     pop_corners
line:   ldx     #0                      ; dx = |x1 - x0|, sx its sign; the same for y
        jsr     @delta
        ldx     #2
        jsr     @delta
        sec                             ; dy = -|y1 - y0|
        lda     #0
        sbc     dy
        sta     dy
        lda     #0
        sbc     dy + 1
        sta     dy + 1
        lda     #0
        sbc     #0
        sta     dy_high
        clc                             ; error = dx + dy
        lda     dx
        adc     dy
        sta     error
        lda     dx + 1
        adc     dy + 1
        sta     error + 1
        lda     dy_high
        adc     #0
        sta     error + 2
@dot:   lda     #0                      ; very long off-screen lines still count as activity
        sta     WATCHDOG
        sta     IDLE_COUNT
        jsr     plot
        lda     x0
        cmp     x1
        bne     :+
        lda     x0 + 1
        cmp     x1 + 1
        bne     :+
        lda     y0
        cmp     y1
        bne     :+
        lda     y0 + 1
        cmp     y1 + 1
        bne     :+
        rts
:       lda     error                   ; work = 2 * error
        asl     a
        sta     work
        lda     error + 1
        rol     a
        sta     work + 1
        lda     error + 2
        rol     a
        sta     work + 2
        sec                             ; 2 error >= dy: a step in x
        lda     work
        sbc     dy
        lda     work + 1
        sbc     dy + 1
        lda     work + 2
        sbc     dy_high
        bvc     :+
        eor     #$80
:       bmi     @y
        clc
        lda     error
        adc     dy
        sta     error
        lda     error + 1
        adc     dy + 1
        sta     error + 1
        lda     error + 2
        adc     dy_high
        sta     error + 2
        ldx     #0
        jsr     @step
@y:     sec                             ; 2 error <= dx: a step in y
        lda     dx
        sbc     work
        lda     dx + 1
        sbc     work + 1
        lda     #0
        sbc     work + 2
        bvc     :+
        eor     #$80
:       bpl     :+
        jmp     @dot
:       clc
        lda     error
        adc     dx
        sta     error
        lda     error + 1
        adc     dx + 1
        sta     error + 1
        lda     error + 2
        adc     #0
        sta     error + 2
        ldx     #2
        jsr     @step
        jmp     @dot
@done:  rts
@delta: lda     #1                      ; X 0 for x, 2 for y
        sta     sx, x
        sec
        lda     x1, x
        sbc     x0, x
        sta     dx, x
        lda     x1 + 1, x
        sbc     x0 + 1, x
        sta     dx + 1, x
        bvc     :+
        eor     #$80                    ; direction from signed operands, not wrapped difference
:       bpl     :+
        lda     #$FF
        sta     sx, x
        sec
        lda     #0
        sbc     dx, x
        sta     dx, x
        lda     #0
        sbc     dx + 1, x
        sta     dx + 1, x
:       rts
@step:  lda     sx, x                   ; x0 (or y0) one on, the way it goes
        bmi     :+
        inc     x0, x
        bne     @stepped
        inc     x0 + 1, x
        rts
:       lda     x0, x
        bne     :+
        dec     x0 + 1, x
:       dec     x0, x
@stepped:
        rts

; 97 Box(x0, y0, x1, y1, fill, type): on the screen.
fn_box: jsr     pop_byte
        and     #3
        sta     way
        jsr     pop_byte
        sta     fill
        sec
        jsr     aim
        jsr     pop_corners
        jmp     rectangle

; 8B Block(x0, y0, x1, y1, type) and 8C Rectangle(...): filled, outlined.
fn_block:
        lda     #1
        bne     :+
fn_rectangle:
        lda     #0
:       sta     fill
        jsr     type_screen
        jsr     pop_corners
rectangle:
        jsr     order
        lda     y0                      ; the rows from y0 to y1, kept in work + 8
        sta     work + 8
        lda     y0 + 1
        sta     work + 9
        lda     fill
        bne     @filled
        jsr     span                    ; the top
        lda     y1
        cmp     y0
        bne     :+
        lda     y1 + 1
        cmp     y0 + 1
        beq     @done
:       lda     y1                      ; the bottom
        sta     y0
        lda     y1 + 1
        sta     y0 + 1
        jsr     span
        jsr     @sides
@done:  rts
@filled:
        jsr     span
        lda     y0
        cmp     y1
        bne     :+
        lda     y0 + 1
        cmp     y1 + 1
        beq     @done
:       inc     y0
        bne     @filled
        inc     y0 + 1
        jmp     @filled
@sides: lda     work + 8                ; the rows between, a dot at each end
        sta     y0
        lda     work + 9
        sta     y0 + 1
@side:  inc     y0
        bne     :+
        inc     y0 + 1
:       lda     y0
        cmp     y1
        bne     :+
        lda     y0 + 1
        cmp     y1 + 1
        beq     @sided
:       jsr     plot
        lda     x0
        cmp     x1
        bne     :+
        lda     x0 + 1
        cmp     x1 + 1
        beq     @side
:       lda     x0                      ; the right end
        pha
        lda     x0 + 1
        pha
        lda     x1
        sta     x0
        lda     x1 + 1
        sta     x0 + 1
        jsr     plot
        pla
        sta     x0 + 1
        pla
        sta     x0
        jmp     @side
@sided: rts

; 98 Circle(x, y, r, fill, type) and 99 Ellipse(x, y, a, b, fill, type): from their half widths
; row by row, so that no dot is drawn twice (which inverting would undo).
fn_circle:
        jsr     shape_type
        jsr     pop_byte
        sta     half_a
        sta     half_b
        jmp     shape
fn_ellipse:
        jsr     shape_type
        jsr     pop_byte
        sta     half_b
        jsr     pop_byte
        sta     half_a
shape:  jsr     pop_point               ; the centre, kept in x1, y1
        lda     x0
        sta     x1
        lda     x0 + 1
        sta     x1 + 1
        lda     y0
        sta     y1
        lda     y0 + 1
        sta     y1 + 1
        lda     half_a                  ; at most 160 across
        cmp     #160
        bcc     :+
        lda     #160
        sta     half_a
:       lda     half_b
        cmp     #160
        bcc     :+
        lda     #160
        sta     half_b
:       jsr     half_widths
        lda     #0                      ; each row d from the centre, out to half_b
        sta     rows_to
@row:   ldx     rows_to
        lda     SCRATCH, x
        sta     work + 10               ; this row's half width
        lda     fill
        bne     @across
        cpx     half_b
        beq     @across                 ; the last row: all of it
        lda     SCRATCH + 1, x          ; the outline: from the next row's width + 1 out,
        cmp     work + 10               ; or the outer dot alone if the next is as wide
        bcc     :+
        lda     work + 10
        sec
        sbc     #1
:       clc
        adc     #1
        sta     work + 12
        bne     @draw
@across:
        lda     #0
        sta     work + 12
@draw:  jsr     @rows
        inc     rows_to
        lda     rows_to
        cmp     half_b
        bcc     @row
        beq     @row
        rts
; On rows y1 + d and y1 - d (d = rows_to, once if 0): the dots from work+12 out to work+10 from
; x1, both sides; one span across if from 0.
@rows:  clc
        lda     y1
        adc     rows_to
        sta     y0
        lda     y1 + 1
        adc     #0
        sta     y0 + 1
        jsr     @one_row
        lda     rows_to
        beq     :+
        sec
        lda     y1
        sbc     rows_to
        sta     y0
        lda     y1 + 1
        sbc     #0
        sta     y0 + 1
        jsr     @one_row
:       rts
@one_row:
        sec                             ; x0 = x1 - w; work+14 = x1 + w
        lda     x1
        sbc     work + 10
        sta     x0
        lda     x1 + 1
        sbc     #0
        sta     x0 + 1
        clc
        lda     x1
        adc     work + 10
        sta     work + 14
        lda     x1 + 1
        adc     #0
        sta     work + 15
        lda     work + 12
        beq     span_saved              ; across
        lda     x1                      ; the left run: x1 - w to x1 - from
        pha
        lda     x1 + 1
        pha
        sec
        lda     x1
        sbc     work + 12
        sta     x1
        lda     x1 + 1
        sbc     #0
        sta     x1 + 1
        jsr     span
        pla
        sta     x1 + 1
        pla
        sta     x1
        clc                             ; the right run: x1 + from to x1 + w
        lda     x1
        adc     work + 12
        sta     x0
        lda     x1 + 1
        adc     #0
        sta     x0 + 1
; A span from x0 to work+14 on row y0, the centre's x (x1) kept.
span_saved:
        lda     x1
        pha
        lda     x1 + 1
        pha
        lda     work + 14
        sta     x1
        lda     work + 15
        sta     x1 + 1
        jsr     span
        pla
        sta     x1 + 1
        pla
        sta     x1
        rts

; Circle's and Ellipse's type and fill: the way; bit 6 the buffer.
shape_type:
        jsr     type_buffer
        jsr     pop_byte
        sta     fill
        rts

; The four bytes at v doubled.
.macro  double4 v
        asl     v
        rol     v + 1
        rol     v + 2
        rol     v + 3
.endmacro

; SCRATCH + d: the half width of row d (0 to half_b) of an ellipse with half axes half_a and
; half_b: the largest x with b^2 (2x - 1)^2 <= 4 a^2 (b^2 - d^2), x rounded to the nearest. The
; two sides are kept as sums (they stay within 32 bits for a and b up to 160): going from x to
; x - 1 the left loses 8 b^2 (x - 1), and from d to d + 1 the right loses 4 a^2 (2d + 1).
half_widths:
        lda     half_a
        jsr     square                  ; a^2: 8 a^2, and 4 a^2, the right's first step
        ldx     #3
:       lda     acc, x
        sta     eight_a2, x
        dex
        bpl     :-
        double4 eight_a2
        double4 eight_a2
        ldx     #3
:       lda     eight_a2, x
        sta     rhs_step, x
        dex
        bpl     :-
        double4 eight_a2
        lda     half_b                  ; b^2, and 8 b^2
        jsr     square
        ldx     #3
:       lda     acc, x
        sta     eight_b2, x
        lda     rhs_step, x             ; the right: 4 a^2 b^2
        sta     arg, x
        dex
        bpl     :-
        jsr     mul32
        ldx     #3
:       lda     acc, x
        sta     rhs, x
        dex
        bpl     :-
        lda     half_a                  ; the left, for x = a: b^2 (2a - 1)^2
        sta     work + 6                ; x
        beq     @x0                     ; (none, for a = 0)
        asl     a
        sta     acc
        lda     #0
        rol     a
        sta     acc + 1
        lda     acc
        bne     :+
        dec     acc + 1
:       dec     acc
        lda     #0
        sta     acc + 2
        sta     acc + 3
        ldx     #3
:       lda     acc, x
        sta     arg, x
        dex
        bpl     :-
        jsr     mul32
        ldx     #3
:       lda     eight_b2, x
        sta     arg, x
        dex
        bpl     :-
        jsr     mul32
        ldx     #3
:       lda     acc, x
        sta     lhs, x
        dex
        bpl     :-
@x0:    double4 eight_b2                ; 8 b^2, and the left's first step: 8 b^2 (a - 1)
        double4 eight_b2
        double4 eight_b2
        ldx     #3
:       lda     eight_b2, x
        sta     acc, x
        lda     #0
        sta     arg, x
        dex
        bpl     :-
        ldx     half_a
        beq     :+
        dex
:       stx     arg
        jsr     mul32
        ldx     #3
:       lda     acc, x
        sta     lhs_step, x
        dex
        bpl     :-
        lda     #0
        sta     rows_to                 ; d
@row:   lda     work + 6                ; x = 0 fits always
        beq     @found
        ldx     #3                      ; the left <= the right?
:       lda     lhs, x
        cmp     rhs, x
        bne     :+
        dex
        bpl     :-
        bmi     @found                  ; (equal)
:       bcc     @found
        ldx     #0                      ; x - 1
        sec
:       lda     lhs, x
        sbc     lhs_step, x
        sta     lhs, x
        inx
        txa
        eor     #4
        bne     :-
        ldx     #0
        sec
:       lda     lhs_step, x
        sbc     eight_b2, x
        sta     lhs_step, x
        inx
        txa
        eor     #4
        bne     :-
        dec     work + 6
        jmp     @row
@found: ldx     rows_to
        lda     work + 6
        sta     SCRATCH, x
        cpx     half_b
        beq     @done
        ldx     #0                      ; d + 1
        sec
:       lda     rhs, x
        sbc     rhs_step, x
        sta     rhs, x
        inx
        txa
        eor     #4
        bne     :-
        ldx     #0
        clc
:       lda     rhs_step, x
        adc     eight_a2, x
        sta     rhs_step, x
        inx
        txa
        eor     #4
        bne     :-
        inc     rows_to
        jmp     @row
@done:  rts

; acc = A * A.
square: sta     acc
        sta     arg
        lda     #0
        sta     acc + 1
        sta     acc + 2
        sta     acc + 3
        sta     arg + 1
        sta     arg + 2
        sta     arg + 3
        jmp     mul32

; CA FillArea(x, y, type): the area of clear dots around x, y set, in the buffer or (bit 6) on the
; screen; row spans at a time, a stack of the rows still to look at in SCRATCH (the code cache gives
; up that RAM meanwhile).
fn_fillarea:
        jsr     cache_hold
        jsr     fill_area
        jmp     cache_release
fill_area:
        jsr     type_screen
        lda     #1
        sta     way
        jsr     pop_point
        lda     x0 + 1
        ora     y0 + 1
        bne     @off
        lda     x0
        cmp     #160
        bcs     @off
        lda     y0
        cmp     gbuf_rows
        bcc     :+
@off:   rts
:       lda     #0
        sta     depth
        sta     depth + 1
        jsr     push_dot
@next:  lda     depth
        ora     depth + 1
        bne     :+
        rts
:
        jsr     pop_dot
        jsr     is_set
        bne     @next
        lda     x0                      ; left to the first set dot
        sta     work + 6
@left:  lda     x0
        beq     :+
        dec     x0
        jsr     is_set
        beq     @left
        inc     x0
:       lda     x0
        sta     work + 7                ; the span's left
        lda     work + 6
        sta     x0
@right: lda     x0                      ; and right
        cmp     #159
        beq     :+
        inc     x0
        jsr     is_set
        beq     @right
        dec     x0
:       lda     x0
        sta     x1
        lda     #0
        sta     x1 + 1
        lda     work + 7
        sta     x0
        lda     x1
        pha
        lda     work + 7
        pha
        jsr     span
        pla
        sta     work + 7
        pla
        sta     work + 8                ; the span: work+7 to work+8 on row y0
        lda     y0                      ; the rows above and below: where clear runs start
        beq     :+
        dec     y0
        jsr     seeds
        inc     y0
:       lda     y0
        clc
        adc     #1
        cmp     gbuf_rows
        bcs     @next
        inc     y0
        jsr     seeds
        dec     y0
        jmp     @next
@done:  rts

; The start of each run of clear dots from work+7 to work+8 on row y0 pushed.
seeds:  lda     work + 7
        sta     x0
        lda     #1                      ; the dot before was set (or off the span)
        sta     work + 9
@dot:   jsr     is_set
        bne     @set
        lda     work + 9
        beq     :+
        jsr     push_dot
:       lda     #0
        sta     work + 9
        beq     @on
@set:   lda     #1
        sta     work + 9
@on:    lda     x0
        cmp     work + 8
        bcs     @done
        inc     x0
        bne     @dot
@done:  rts

; Z clear if dot x0, y0 is set.
is_set: lda     y0
        jsr     row_at
        lda     x0
        jsr     dot_bit
        and     (ptr), y
        rts

push_dot:
        lda     depth + 1               ; a full stack drops the dot
        cmp     #>(2048 / 2)
        bcs     @full
        lda     depth
        asl     a
        sta     ptr2
        lda     depth + 1
        rol     a
        adc     #>SCRATCH
        sta     ptr2 + 1
        ldy     #0
        lda     x0
        sta     (ptr2), y
        iny
        lda     y0
        sta     (ptr2), y
        inc     depth
        bne     @full
        inc     depth + 1
@full:  rts

pop_dot:
        lda     depth
        bne     :+
        dec     depth + 1
:       dec     depth
        lda     depth
        asl     a
        sta     ptr2
        lda     depth + 1
        rol     a
        adc     #>SCRATCH
        sta     ptr2 + 1
        ldy     #0
        lda     (ptr2), y
        sta     x0
        iny
        lda     (ptr2), y
        sta     y0
        lda     #0
        sta     x0 + 1
        sta     y0 + 1
        rts

; C5 XDraw(mode): the whole drawing buffer: 0 one dot left, 1 one dot right, 4 mirrored, 5
; upside down.
fn_xdraw:
        jsr     pop_byte                ; (the mode stays in acc)
        clc
        jsr     aim
        lda     #0
        sta     rows_to
        lda     acc
        cmp     #5
        bne     @row
        jmp     @flip
@row:   lda     rows_to
        cmp     gbuf_rows
        bcc     :+
        rts
:       jsr     row_at
        lda     acc
        bne     :+
        jmp     @left
:       cmp     #1
        bne     :+
        jmp     @right
:       cmp     #4
        bne     :+
        jmp     @mirror
:       rts
@left:  ldy     #19                     ; (each row's 20 bytes written out: scrolling games
        clc                             ; shift the whole buffer a dot at a time)
        .repeat 20
        lda     (ptr), y
        rol     a
        sta     (ptr), y
        dey
        .endrepeat
        jmp     @next
@right: ldy     #0
        clc
        .repeat 20
        lda     (ptr), y
        ror     a
        sta     (ptr), y
        iny
        .endrepeat
        jmp     @next
@mirror:
        ldy     #0                      ; bytes swapped end for end, each one's bits reversed
:       lda     (ptr), y
        jsr     reverse
        pha
        sty     work
        lda     #19
        sec
        sbc     work
        tay
        lda     (ptr), y
        jsr     reverse
        sta     work + 1
        pla
        sta     (ptr), y
        ldy     work
        lda     work + 1
        sta     (ptr), y
        iny
        cpy     #10
        bne     :-
@next:  inc     rows_to
        jmp     @row
@done:  rts
@flip:  lda     gbuf_rows               ; row r and row rows - 1 - r swapped
        lsr     a
        sta     work + 2
@pair:  lda     rows_to
        cmp     work + 2
        bcs     @done
        jsr     row_at
        lda     ptr
        sta     ptr2
        lda     ptr + 1
        sta     ptr2 + 1
        lda     gbuf_rows
        clc
        sbc     rows_to
        jsr     row_at
        ldy     #19
:       lda     (ptr), y
        tax
        lda     (ptr2), y
        sta     (ptr), y
        txa
        sta     (ptr2), y
        dey
        bpl     :-
        inc     rows_to
        jmp     @pair

; A's bits the other way round.
reverse:
        sta     work + 2
        ldx     #8
:       lsr     work + 2
        rol     a
        dex
        bne     :-
        rts

; 88 WriteBlock(x, y, width, height, type, data): a picture (see draw.s).
fn_writeblock:
        jsr     pop_word
        stx     pic_src
        sta     pic_src + 1
        jsr     pop_byte
        sta     pic_mode
        jsr     pop_byte
        sta     pic_h
        jsr     pop_byte
        sta     pic_w
        jsr     pop_word
        stx     pic_y
        sta     pic_y + 1
        jsr     pop_word
        stx     pic_x
        sta     pic_x + 1
        jmp     put_picture

; C7 GetBlock(x, y, width, height, type, data): the bytes of a rectangle of the buffer, or (bit
; 6) of the screen, into memory at data, a row after a row; x and width in whole bytes (their
; low 3 bits left out). Outside the screen, 0.
fn_getblock:
        jsr     pop_word
        stx     ptr3
        sta     ptr3 + 1
        jsr     type_screen
        jsr     pop_byte
        sta     work + 8                ; rows
        jsr     pop_byte
        lsr     a
        lsr     a
        lsr     a
        sta     work + 9                ; bytes a row
        jsr     pop_point
        lda     x0 + 1                  ; signed x / 8, including its high byte
        ldx     #3
:       cmp     #$80
        ror     a
        ror     x0
        dex
        bne     :-
        sta     work + 12
        lda     x0
        sta     work + 10               ; the first byte
@row:   lda     work + 8
        beq     @done
        lda     #0
        sta     work + 11               ; the byte of the row
@byte:  lda     work + 11
        cmp     work + 9
        beq     @next
        lda     #0
        ldy     y0 + 1
        bne     @put
        ldy     y0
        cpy     gbuf_rows
        bcs     @put
        lda     work + 11
        clc
        adc     work + 10
        tax
        lda     work + 12
        adc     #0
        bne     @outside
        txa
        cmp     #20
        bcs     @outside
        pha
        lda     y0
        jsr     row_at
        pla
        tay
        lda     (ptr), y
        jmp     @put
@outside:
        lda     #0
@put:   jsr     write_at
        inc     work + 11
        jmp     @byte
@next:  inc     y0
        bne     :+
        inc     y0 + 1
:       dec     work + 8
        jmp     @row
@done:  rts

        .rodata
bits:   .byte   $80, $40, $20, $10, $08, $04, $02, $01
from_bit:
        .byte   $FF, $7F, $3F, $1F, $0F, $07, $03, $01
to_bit: .byte   $80, $C0, $E0, $F0, $F8, $FC, $FE, $FF
