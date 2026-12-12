; A program's addresses and the RAM behind them (PLAN.md, Memory): below $4000 and from $8000 the
; addresses themselves, $4000-$5FFF the second RAM bank (RAMB, seen at $2000 while it is
; switched in), $6000-$7FFF the RAM of BIOS window 1 at $C000.
        .setcpu "6502"
        .include "gp160.inc"
        .include "vm.inc"

.global load_size, store_size, read_at, write_at

        .code
; ptr: a LAVA address, made the address to use. Call unmap after the access.
map_ptr:
        lda     ptr + 1
        cmp     #$40
        bcc     @same
        cmp     #$60
        bcc     @ramb
        cmp     #$80
        bcs     @same
        adc     #>($C000 - $6000)      ; carry is clear
        sta     ptr + 1
@same:  rts
@ramb:  sbc     #$20 - 1                ; carry is clear: $4000 -> $2000
        sta     ptr + 1
        lda     LCD_SEGMENT
        ora     #$04
        sta     LCD_SEGMENT
        rts

; The second bank out again, if it was in.
unmap:  lda     LCD_SEGMENT
        and     #$04
        beq     :+
        lda     LCD_SEGMENT
        and     #$FB
        sta     LCD_SEGMENT
:       rts

; acc = the value at LAVA address ptr, size Y: one byte for 1, two for 2, else four; not
; sign-extended (what ++ and -- read; a variable's two bytes are sign-extended after).
load_size:
        sty     tmp
        jsr     edge
        bcc     :+
        jmp     load_crossing
:       lda     ptr + 1
        cmp     #$40
        bcc     @near
        cmp     #$60
        bcs     @w1
        sbc     #$20 - 1                ; carry clear: $4000 -> $2000, the second bank
        sta     ptr + 1
        lda     LCD_SEGMENT
        ora     #$04
        sta     LCD_SEGMENT
        jsr     @near
        lda     LCD_SEGMENT
        and     #$FB
        sta     LCD_SEGMENT
        rts
@w1:    cmp     #$80
        bcs     @near
        adc     #>($C000 - $6000)       ; carry clear: window 1
        sta     ptr + 1
@near:  ldy     #0
        sty     acc + 1
        sty     acc + 2
        sty     acc + 3
        lda     (ptr), y
        sta     acc
        lda     tmp
        cmp     #1
        beq     @done
        iny
        lda     (ptr), y
        sta     acc + 1
        lda     tmp
        cmp     #2
        beq     @done
        iny
        lda     (ptr), y
        sta     acc + 2
        iny
        lda     (ptr), y
        sta     acc + 3
@done:  rts

; Store acc's low bytes at LAVA address ptr: one for size 1, two for size 2, else four.
store_size:
        sty     tmp
        jsr     edge
        bcc     :+
        jmp     store_crossing
:       lda     ptr + 1
        cmp     #$40
        bcc     @near
        cmp     #$60
        bcs     @w1
        sbc     #$20 - 1                ; carry clear: $4000 -> $2000, the second bank
        sta     ptr + 1
        lda     LCD_SEGMENT
        ora     #$04
        sta     LCD_SEGMENT
        jsr     @near
        lda     LCD_SEGMENT
        and     #$FB
        sta     LCD_SEGMENT
        rts
@w1:    cmp     #$80
        bcs     @near
        adc     #>($C000 - $6000)       ; carry clear: window 1
        sta     ptr + 1
@near:  ldy     #0
        lda     acc
        sta     (ptr), y
        lda     tmp
        cmp     #1
        beq     @done
        iny
        lda     acc + 1
        sta     (ptr), y
        lda     tmp
        cmp     #2
        beq     @done
        iny
        lda     acc + 2
        sta     (ptr), y
        iny
        lda     acc + 3
        sta     (ptr), y
@done:  rts

; Carry set if Y bytes at ptr cross an 8 KiB edge (crosses_bank), worked out here for 1, 2 and 4
; bytes away from the end of a 256 (nearly always).
edge:   cpy     #1
        beq     @no
        lda     ptr
        cpy     #2
        bne     :+
        cmp     #$FF
        bne     @no
        beq     crosses_bank
:       cpy     #4
        bne     crosses_bank
        cmp     #$FD
        bcs     crosses_bank
@no:    clc
        rts

; A scalar can straddle $3FFF/$4000 or $5FFF/$6000, where adjacent LAVA bytes live in
; different physical RAM. Keep the usual direct access fast; map each byte only at an edge.
crosses_bank:
        sty     access_size
        tya
        sec
        sbc     #1
        clc
        adc     ptr
        bcc     @no
        lda     ptr + 1
        and     #$1F
        cmp     #$1F
        beq     @yes
@no:    clc
        rts
@yes:   sec
        rts

crossing_start:
        lda     ptr
        sta     access_addr
        lda     ptr + 1
        sta     access_addr + 1
        lda     #0
        sta     access_index
        rts
crossing_map:
        lda     access_addr
        sta     ptr
        lda     access_addr + 1
        sta     ptr + 1
        jsr     map_ptr
        ldx     access_index
        ldy     #0
        rts
crossing_next:
        jsr     unmap
        inc     access_addr
        bne     :+
        inc     access_addr + 1
:       inc     access_index
        lda     access_index
        cmp     access_size
        rts
load_crossing:
        txa
        pha
        jsr     crossing_start
        lda     #0
        sta     acc + 1
        sta     acc + 2
        sta     acc + 3
@byte:  jsr     crossing_map
        lda     (ptr), y
        sta     acc, x
        jsr     crossing_next
        bne     @byte
        pla
        tax
        rts
store_crossing:
        txa
        pha
        jsr     crossing_start
@byte:  jsr     crossing_map
        lda     acc, x
        sta     (ptr), y
        jsr     crossing_next
        bne     @byte
        pla
        tax
        rts

; The byte at LAVA address ptr2, in A; ptr2 moves on. Keeps X and Y.
read_at:
        tya
        pha
        lda     ptr2
        sta     ptr
        lda     ptr2 + 1
        sta     ptr + 1
        jsr     map_ptr
        ldy     #0
        lda     (ptr), y
        sta     tmp
        jsr     unmap
        inc     ptr2
        bne     :+
        inc     ptr2 + 1
:       pla
        tay
        lda     tmp
        rts

read_byte = read_at

; A into memory at LAVA address ptr3; ptr3 moves on. Keeps X and Y.
write_at:
        sta     written
        tya
        pha
        lda     ptr3
        sta     ptr
        lda     ptr3 + 1
        sta     ptr + 1
        jsr     map_ptr
        lda     written
        ldy     #0
        sta     (ptr), y
        jsr     unmap
        inc     ptr3
        bne     :+
        inc     ptr3 + 1
:       pla
        tay
        lda     written
        rts

        .bss
written: .res 1
access_addr: .res 2
access_size: .res 1
access_index: .res 1
