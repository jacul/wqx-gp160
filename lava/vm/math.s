; Arithmetic on 32-bit values: acc and arg in, acc out. As the NC1020's interpreter does it:
; signed compares, division and remainder (truncated towards zero, the remainder the sign of the
; dividend), >> a logical shift, shifts by 256 or more giving 0, true is -1.
        .setcpu "6502"
        .include "gp160.inc"
        .include "vm.inc"

.global add32, sub32, and32, or32, xor32, neg32, not32, inc32, dec32
.global mul32, div32, mod32, shl32, shr32, compare32, true32, false32, is_zero, udivide

        .code
add32:  clc
        ldx     #0
:       lda     acc, x
        adc     arg, x
        sta     acc, x
        inx
        txa
        eor     #4
        bne     :-
        rts

sub32:  sec
        ldx     #0
:       lda     acc, x
        sbc     arg, x
        sta     acc, x
        inx
        txa
        eor     #4
        bne     :-
        rts

and32:  ldx     #3
:       lda     acc, x
        and     arg, x
        sta     acc, x
        dex
        bpl     :-
        rts

or32:   ldx     #3
:       lda     acc, x
        ora     arg, x
        sta     acc, x
        dex
        bpl     :-
        rts

xor32:  ldx     #3
:       lda     acc, x
        eor     arg, x
        sta     acc, x
        dex
        bpl     :-
        rts

not32:  ldx     #3
:       lda     acc, x
        eor     #$FF
        sta     acc, x
        dex
        bpl     :-
        rts

neg32:  jsr     not32
inc32:  inc     acc
        bne     :+
        inc     acc + 1
        bne     :+
        inc     acc + 2
        bne     :+
        inc     acc + 3
:       rts

dec32:  lda     acc
        bne     @3
        lda     acc + 1
        bne     @2
        lda     acc + 2
        bne     @1
        dec     acc + 3
@1:     dec     acc + 2
@2:     dec     acc + 1
@3:     dec     acc
        rts

true32: lda     #$FF
        bne     fill
false32:
        lda     #0
fill:   sta     acc
        sta     acc + 1
        sta     acc + 2
        sta     acc + 3
        rts

; Z set if acc is 0.
is_zero:
        lda     acc
        ora     acc + 1
        ora     acc + 2
        ora     acc + 3
        rts

; Signed: C set if acc >= arg, Z set if equal.
compare32:
        lda     acc + 3
        eor     arg + 3
        bmi     @signs                  ; signs differ: the negative one is less
        lda     acc + 3
        cmp     arg + 3
        bne     @done
        lda     acc + 2
        cmp     arg + 2
        bne     @done
        lda     acc + 1
        cmp     arg + 1
        bne     @done
        lda     acc
        cmp     arg
@done:  rts
@signs: lda     arg + 3                 ; C = arg negative (so acc greater); Z clear
        asl     a
        lda     #1
        rts

; acc * arg, the low 32 bits (the same signed or not).
mul32:  lda     arg + 2                 ; the one with fewer bits multiplies (the product's
        ora     arg + 3                 ; low 32 bits are the same either way): arg if it is
        beq     @go                     ; within 16 bits, else acc if that is
        lda     acc + 2
        ora     acc + 3
        bne     @go
        ldx     #3
:       lda     acc, x
        ldy     arg, x
        sta     arg, x
        sty     acc, x
        dex
        bpl     :-
@go:    ldx     #3
:       lda     acc, x
        sta     work, x                 ; work: the multiplicand
        lda     #0
        sta     acc, x                  ; acc: the product
        dex
        bpl     :-
@bit:   lsr     arg + 3                 ; each bit of arg, lowest first
        ror     arg + 2
        ror     arg + 1
        ror     arg
        bcc     @shift
        clc
        .repeat 4, k
        lda     acc + k
        adc     work + k
        sta     acc + k
        .endrepeat
@shift: lda     arg                     ; no bits left: nothing more to add
        ora     arg + 1
        ora     arg + 2
        ora     arg + 3
        beq     @done
        asl     work
        rol     work + 1
        rol     work + 2
        rol     work + 3
        jmp     @bit
@done:  rts

; Unsigned acc / arg: the quotient in acc, the remainder in work+4. By 0: all ones, and acc.
; Both in 16 bits (the usual case), 16 steps of 16 bits.
udivide:
        lda     acc + 2
        ora     acc + 3
        ora     arg + 2
        ora     arg + 3
        bne     @wide
        lda     arg
        ora     arg + 1
        beq     @wide                   ; (by 0: as the long way gives it)
        lda     #0
        sta     work + 4
        sta     work + 5
        sta     work + 6
        sta     work + 7
        ldy     #16
@bit16: asl     acc
        rol     acc + 1
        rol     work + 4
        rol     work + 5
        sec
        lda     work + 4
        sbc     arg
        sta     work + 8
        lda     work + 5
        sbc     arg + 1
        bcc     @less16
        sta     work + 5
        lda     work + 8
        sta     work + 4
        inc     acc
@less16:
        dey
        bne     @bit16
        rts
@wide:  lda     #0
        sta     work + 4
        sta     work + 5
        sta     work + 6
        sta     work + 7
        ldy     #32
@bit:   asl     acc
        rol     acc + 1
        rol     acc + 2
        rol     acc + 3
        rol     work + 4
        rol     work + 5
        rol     work + 6
        rol     work + 7
        sec
        lda     work + 4
        sbc     arg
        sta     work + 8
        lda     work + 5
        sbc     arg + 1
        sta     work + 9
        lda     work + 6
        sbc     arg + 2
        sta     work + 10
        lda     work + 7
        sbc     arg + 3
        bcc     @less
        sta     work + 7
        lda     work + 10
        sta     work + 6
        lda     work + 9
        sta     work + 5
        lda     work + 8
        sta     work + 4
        inc     acc
@less:  dey
        bne     @bit
        rts

; Both made positive; work+12: the sign of acc, work+13: the signs of both together.
signs:  lda     acc + 3
        sta     work + 12
        eor     arg + 3
        sta     work + 13
        lda     acc + 3
        bpl     :+
        jsr     neg32
:       lda     arg + 3
        bpl     :+
        ldx     #3                      ; arg = -arg
        sec
        ldy     #0
@neg:   lda     #0
        sbc     arg, y
        sta     arg, y
        iny
        dex
        bpl     @neg
:       rts

div32:  jsr     signs
        jsr     udivide
        lda     work + 13
        bpl     :+
        jmp     neg32
:       rts

mod32:  jsr     signs
        jsr     udivide
        ldx     #3
:       lda     work + 4, x
        sta     acc, x
        dex
        bpl     :-
        lda     work + 12
        bpl     :+
        jmp     neg32
:       rts

; acc << arg and acc >> arg (logical).
shl32:  jsr     shift_count
        bcs     zero
        tay
        beq     @done
:       asl     acc
        rol     acc + 1
        rol     acc + 2
        rol     acc + 3
        dey
        bne     :-
@done:  rts

shr32:  jsr     shift_count
        bcs     zero
        tay
        beq     @done
:       lsr     acc + 3
        ror     acc + 2
        ror     acc + 1
        ror     acc
        dey
        bne     :-
@done:  rts

zero:   jmp     false32

; The count in A; carry set if it is 32 or more.
shift_count:
        lda     arg + 1
        ora     arg + 2
        ora     arg + 3
        bne     @big
        lda     arg
        cmp     #32
        rts
@big:   sec
        rts
