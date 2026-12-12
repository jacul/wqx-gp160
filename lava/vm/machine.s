; The machine: the loop that runs a program, the value stack, and instructions 01-51 (README.md
; has the instruction set; where it leaves a question, this does what the NC1020's interpreter
; does).
        .setcpu "6502"
        .include "gp160.inc"
        .include "vm.inc"

.global machine, reset_machine, stop_message, opcode
.global add32, sub32, and32, or32, xor32, neg32, not32, inc32, dec32
.global mul32, div32, mod32, shl32, shr32, compare32, true32, false32, is_zero
.global load_size, store_size, lib_reset, write_at

refsize = tmp + 1               ; the size of the variable a reference names

        .bss
strkey: .res    1               ; what the strings that follow are XORed with (43)
ring:   .res    2               ; where the next string goes

        .code
; A fresh start for the program loaded: its RAM cleared, the registers set, and the code from
; byte 16 on.
reset_machine:
        lda     LCD_SEGMENT             ; RAMB holds globals too; do not inherit the last program
        ora     #$04
        sta     LCD_SEGMENT
        lda     #$20
        ldx     #$40
        jsr     clear_pages
        jsr     unmap
        lda     #$20
        ldx     #$40
        jsr     clear_pages
        lda     #>$C000
        ldx     #>RING
        jsr     clear_pages
        lda     #0
        sta     vsp
        sta     frame
        sta     frame + 1
        sta     next
        sta     strkey
        sta     result
        sta     result + 1
        sta     result + 2
        sta     result + 3
        lda     #$20
        sta     next + 1
        lda     #<RING
        sta     ring
        lda     #>RING
        sta     ring + 1
        lda     #0                      ; 160 by 80, the large font
        sta     screen_mode
        jsr     screen_setup
        lda     #0
        jsr     text_font
        sys     CLEAR_DOTS, TEXT_GROUP
        jsr     files_reset             ; no file open
        jsr     keys_reset              ; no key held, the buttons' first page
        jsr     draw_panel
        jsr     lib_reset               ; rand's seed
        jsr     SPEED_FULL
        jsr     cache_clear             ; no page of the last program
        lda     #$FF
        sta     page
        sta     page + 1
        lda     #16
        sta     work
        lda     #0
        sta     work + 1
        sta     work + 2
        jmp     jump_to

; Zero the pages from A up to (not including) X.
clear_pages:
        sta     ptr + 1
        stx     tmp
        lda     #0
        sta     ptr
        tay
@page:  sta     (ptr), y
        iny
        bne     @page
        inc     ptr + 1
        ldx     ptr + 1
        cpx     tmp
        bne     @page
        rts

; Run instructions until the program ends: in RAM (copied there at the start, with copy_page),
; each instruction's routine written into the call, which runs it with X the code.
        .segment "FETCH"
machine:
        ldy     pcl
opcode: lda     CACHE, y                ; (its high byte cbase's, set by load_page)
        inc     pcl
        bne     :+
        jsr     next_page_keep_a
:       tax
        bmi     @function
        lda     ops_lo, x
        sta     @call + 1
        lda     ops_hi, x
        sta     @call + 2
@call:  jsr     machine
        jmp     machine
@function:
        asl     a                       ; (code - $80) * 2
        tay
        lda     functions, y
        sta     @call + 1
        lda     functions + 1, y
        sta     @call + 2
        jmp     @call
        .code

; The value stack: 63 values at most. Too many, or one taken from it empty, stops the program
; (the NC1020's interpreter goes on, round its 64).
push_acc:
        ldx     vsp
        cpx     #$FC
        beq     stack_wrong
        lda     acc
        sta     STACK, x
        lda     acc + 1
        sta     STACK + 1, x
        lda     acc + 2
        sta     STACK + 2, x
        lda     acc + 3
        sta     STACK + 3, x
        txa
        clc
        adc     #4
        sta     vsp
        rts

pop_acc:
        lda     vsp
        beq     stack_wrong
        sec
        sbc     #4
        sta     vsp
        tax
        lda     STACK, x
        sta     acc
        lda     STACK + 1, x
        sta     acc + 1
        lda     STACK + 2, x
        sta     acc + 2
        lda     STACK + 3, x
        sta     acc + 3
        rts

pop_arg:
        lda     vsp
        beq     stack_wrong
        sec
        sbc     #4
        sta     vsp
        tax
        lda     STACK, x
        sta     arg
        lda     STACK + 1, x
        sta     arg + 1
        lda     STACK + 2, x
        sta     arg + 2
        lda     STACK + 3, x
        sta     arg + 3
        rts

; X: where the top value is.
top_index:
        lda     vsp
        beq     stack_wrong
        sec
        sbc     #4
        tax
        rts
stack_wrong:
        lda     vsp
        ldx     #MSG_STACK
        jmp     stop

; The two on top: arg the top, acc the one under it.
pop2:   jsr     pop_arg
        jmp     pop_acc

; The top into acc, and the instruction's two bytes into arg, sign-extended.
pop_imm:
        jsr     pop_acc
fetch_imm:
        ldy     pcl
        cpy     #$FE
        bcs     @slow                   ; the two bytes may run into the next page
        lda     (cbase), y
        sta     arg
        iny
        lda     (cbase), y
        sta     arg + 1
        iny
        sty     pcl
        bcc     @sign                   ; (carry clear)
@slow:  jsr     fetch
        sta     arg
        jsr     fetch
        sta     arg + 1
@sign:  lda     arg + 1
        and     #$80
        beq     :+
        lda     #$FF
:       sta     arg + 2
        sta     arg + 3
        rts

; acc's upper half from bit 15.
sign16: lda     acc + 1
        and     #$80
        beq     :+
        lda     #$FF
:       sta     acc + 2
        sta     acc + 3
        rts

push_ptr:
        lda     ptr
        sta     acc
        lda     ptr + 1
        sta     acc + 1
        lda     #0
        sta     acc + 2
        sta     acc + 3
        jmp     push_acc

push_true:
        jsr     true32
        jmp     push_acc
push_false:
        jsr     false32
        jmp     push_acc

; ptr plus the frame; ptr plus the value taken off the top (its low 16 bits).
plus_frame:
        clc
        lda     ptr
        adc     frame
        sta     ptr
        lda     ptr + 1
        adc     frame + 1
        sta     ptr + 1
        rts
plus_top:
        lda     vsp
        beq     stack_wrong_
        sec
        sbc     #4
        sta     vsp
        tax
        clc
        lda     ptr
        adc     STACK, x
        sta     ptr
        lda     ptr + 1
        adc     STACK + 1, x
        sta     ptr + 1
        rts
stack_wrong_:
        jmp     stack_wrong

; 01-03: a value, straight onto the stack.
op_push1:
        next_byte
        ldx     vsp
        cpx     #$FC
        beq     stack_full
        sta     STACK, x
        lda     #0
        sta     STACK + 1, x
        jmp     sign_done
op_push2:
        jsr     fetch_addr
        ldx     vsp
        cpx     #$FC
        beq     stack_full
        lda     ptr
        sta     STACK, x
        lda     ptr + 1
        sta     STACK + 1, x
        jmp     sign_x
stack_full:
        jmp     stack_wrong
op_push4:
        ldx     vsp
        cpx     #$FC
        beq     @acc
        ldy     pcl
        cpy     #$FC
        bcs     @acc                    ; the four bytes may run into the next page
        lda     (cbase), y
        sta     STACK, x
        iny
        lda     (cbase), y
        sta     STACK + 1, x
        iny
        lda     (cbase), y
        sta     STACK + 2, x
        iny
        lda     (cbase), y
        sta     STACK + 3, x
        iny
        sty     pcl
        txa
        clc
        adc     #4
        sta     vsp
        rts
@acc:   ldy     pcl
        cpy     #$FC
        bcs     @slow                   ; the four bytes may run into the next page
        lda     (cbase), y
        sta     acc
        iny
        lda     (cbase), y
        sta     acc + 1
        iny
        lda     (cbase), y
        sta     acc + 2
        iny
        lda     (cbase), y
        sta     acc + 3
        iny
        sty     pcl
        jmp     push_acc
@slow:  ldx     #0
:       jsr     fetch
        sta     acc, x
        inx
        cpx     #4
        bne     :-
        jmp     push_acc

; 04-16: variables, global and local, and elements of arrays: a char as it is, an int
; sign-extended, a long.
; (A code address into ptr, as fetch_addr, written out where it counts.)
.macro  address_operand
        ldy     pcl
        cpy     #$FE
        bcs     :+
        lda     (cbase), y
        sta     ptr
        iny
        lda     (cbase), y
        sta     ptr + 1
        iny
        sty     pcl
        bcc     :++                     ; (carry clear)
:       jsr     fetch_addr
:
.endmacro
op_ldg1:
        address_operand
        jmp     load1
op_ldg2:
        address_operand
        jmp     load2
op_ldg4:
        address_operand
        jmp     load4
op_ldgx1:
        address_operand
        jsr     plus_top
        jmp     load1
op_ldgx2:
        jsr     fetch_addr
        jsr     plus_top
        jmp     load2
op_ldgx4:
        jsr     fetch_addr
        jsr     plus_top
        jmp     load4
op_ldl1:
        jsr     fetch_addr
        jsr     plus_frame
        jmp     load1
op_ldl2:
        address_operand
        clc                             ; plus the frame
        lda     ptr
        adc     frame
        sta     ptr
        lda     ptr + 1
        adc     frame + 1
        sta     ptr + 1
        jmp     load2
op_ldl4:
        jsr     fetch_addr
        jsr     plus_frame
        jmp     load4
op_ldlx1:
        jsr     fetch_addr
        jsr     plus_frame
        jsr     plus_top
        jmp     load1
op_ldlx2:
        jsr     fetch_addr
        jsr     plus_frame
        jsr     plus_top
        jmp     load2
op_ldlx4:
        jsr     fetch_addr
        jsr     plus_frame
        jsr     plus_top
        jmp     load4

; The variable at LAVA address ptr pushed: 1 byte, 2 sign-extended, or 4. The commonest thing a
; program does, so straight onto the value stack, the second RAM bank switched in here when the
; address is there; the general way (load_size, push_acc) where its bytes could be in two RAMs or
; the stack is full.
.macro  quick_load n, near, ramb
        ldy     #0
        lda     ptr + 1
        cmp     #$40
        bcc     near
        cmp     #$60
        bcs     :+
        sbc     #$20 - 1                ; carry clear: $4000 -> $2000, the second bank
        sta     ptr + 1
        lda     LCD_SEGMENT
        ora     #$04
        sta     LCD_SEGMENT
        jmp     ramb
:       cmp     #$80
        bcs     near
        adc     #>($C000 - $6000)       ; carry clear: window 1
        sta     ptr + 1
.endmacro
.macro  read_bytes n
        lda     (ptr), y
        sta     STACK, x
        .repeat n - 1, k
        iny
        lda     (ptr), y
        sta     STACK + 1 + k, x
        .endrepeat
.endmacro
.macro  bank_out
        lda     LCD_SEGMENT
        and     #$FB
        sta     LCD_SEGMENT
.endmacro

load1:  ldx     vsp
        cpx     #$FC
        beq     @slow
        quick_load 1, @near, @ramb
@near:  read_bytes 1
        lda     #0
        sta     STACK + 1, x
        beq     sign_done
@ramb:  read_bytes 1
        bank_out
        lda     #0
        sta     STACK + 1, x
        beq     sign_done
@slow:  ldy     #1
        jsr     load_size
        jmp     push_acc
load2_slow:
        ldy     #2
        jsr     load_size
        jsr     sign16
        jmp     push_acc
load2:  lda     ptr
        cmp     #$FF
        beq     load2_slow
        ldx     vsp
        cpx     #$FC
        beq     load2_slow
        quick_load 2, @near, @ramb
@near:  read_bytes 2
        jmp     sign_x
@ramb:  read_bytes 2
        bank_out
        lda     STACK + 1, x
sign_x: cmp     #$80                    ; A the high byte: its sign, 0 or $FF, above it
        lda     #0
        adc     #$FF
        eor     #$FF
sign_done:
        sta     STACK + 2, x
        sta     STACK + 3, x
        txa
        clc
        adc     #4
        sta     vsp
        rts
load4:  lda     ptr
        cmp     #$FD
        bcs     @slow
        ldx     vsp
        cpx     #$FC
        beq     @slow
        quick_load 4, @near, @ramb
@near:  read_bytes 4
        jmp     @done
@ramb:  read_bytes 4
        bank_out
@done:  txa
        clc
        adc     #4
        sta     vsp
        rts
@slow:  ldy     #4
        jsr     load_size
        jmp     push_acc

; References: the address, and the size in the third byte (17 and 18 make plain addresses).
op_refgx1:
        lda     #1
        bne     ref_global
op_refgx2:
        lda     #2
        bne     ref_global
op_refgx4:
        lda     #4
        bne     ref_global
op_addv:
        lda     #0
ref_global:
        pha
        jsr     fetch_addr
        jmp     make_ref
op_reflx1:
        lda     #1
        bne     ref_local
op_reflx2:
        lda     #2
        bne     ref_local
op_reflx4:
        lda     #4
        bne     ref_local
op_addframe:
        lda     #0
ref_local:
        pha
        jsr     fetch_addr
        jsr     plus_frame
make_ref:
        jsr     plus_top
        pla
        sta     acc + 2
        lda     ptr
        sta     acc
        lda     ptr + 1
        sta     acc + 1
        lda     #0
        sta     acc + 3
        jmp     push_acc

; 19: a local's address.
op_laddr:
        jsr     fetch_addr
        jsr     plus_frame
        jmp     push_ptr

; 0D: a string, copied to the ring of strings; its address, marked $10 in the third byte as the
; NC1020's interpreter marks it. With a key (43) the bytes are XORed and end where they give 0.
op_string:
        lda     ring + 1
        cmp     #>(RING_END - $100)
        bcc     :+
        lda     #<RING
        sta     ring
        lda     #>RING
        sta     ring + 1
:       lda     ring
        sta     ptr
        sta     acc
        lda     ring + 1
        sta     ptr + 1
        clc
        adc     #>W1_LAVA
        sta     acc + 1
        lda     #$10
        sta     acc + 2
        lda     #0
        sta     acc + 3
@copy:  jsr     fetch
        eor     strkey
        sta     tmp
        ldx     ptr + 1
        cpx     #>RING_END
        bcs     @full                   ; a string longer than the ring has room for: cut
        ldy     #0
        sta     (ptr), y
        inc     ptr
        bne     @full
        inc     ptr + 1
@full:  lda     tmp
        bne     @copy
        lda     ptr + 1
        cmp     #>RING_END
        bcc     :+
        lda     #0
        sta     RING_END - 1
:       lda     ptr
        sta     ring
        lda     ptr + 1
        sta     ring + 1
        jmp     push_acc

; 1A, 1B, 42: the text buffer, the screen (where the program's picture starts), the drawing
; buffer.
op_text:
        lda     #<LAVA_TEXT
        sta     ptr
        lda     #>LAVA_TEXT
        sta     ptr + 1
        jmp     push_ptr
op_graph:
        lda     screen_top
        sta     ptr
        lda     screen_top + 1
        sta     ptr + 1
        jmp     push_ptr
op_gbuf:
        lda     #<LAVA_GBUF
        sta     ptr
        lda     #>LAVA_GBUF
        sta     ptr + 1
        jmp     push_ptr

; 1C, 25, 29: -x, ~x, !x.
op_neg: jsr     pop_acc
        jsr     neg32
        jmp     push_acc
op_inv: jsr     pop_acc
        jsr     not32
        jmp     push_acc
op_lnot:
        jsr     pop_acc
        jsr     is_zero
        beq     push_true_
        jmp     push_false
push_true_:
        jmp     push_true

; 1D-20: ++x, --x, x++, x--. The variable is read without sign extension, as the NC1020's
; interpreter reads it, so ++ on an int holding -1 gives 65536 though it stores 0.
op_preinc:
        jsr     ref_get
        jsr     inc32
        jsr     push_acc
        jmp     ref_put
op_predec:
        jsr     ref_get
        jsr     dec32
        jsr     push_acc
        jmp     ref_put
op_postinc:
        jsr     ref_get
        jsr     push_acc
        jsr     inc32
        jmp     ref_put
op_postdec:
        jsr     ref_get
        jsr     push_acc
        jsr     dec32
        jmp     ref_put

; The reference on top: its address into ptr2, its size into refsize, and the value there in acc.
ref_get:
        jsr     pop_arg
        jsr     ref_addr
        ldy     refsize
        jmp     load_size
; The reference in arg: bit 7 of its third byte set for a local, the rest the size.
ref_addr:
        lda     arg
        sta     ptr
        sta     ptr2
        lda     arg + 1
        sta     ptr + 1
        sta     ptr2 + 1
        lda     arg + 2
        and     #$7F
        sta     refsize
        bit     arg + 2
        bpl     :+
        jsr     plus_frame
        lda     ptr
        sta     ptr2
        lda     ptr + 1
        sta     ptr2 + 1
:       rts
; acc into the variable at ptr2.
ref_put:
        lda     ptr2
        sta     ptr
        lda     ptr2 + 1
        sta     ptr + 1
        ldy     refsize
        jmp     store_size

; 35: the value into the variable the reference under it names; the value stays, whole. On the
; stack where it is: the value moved down over the reference, then stored as the reference's size
; says (1, 2, else 4 bytes), straight unless its bytes could be in two RAMs.
op_assign:
        lda     vsp
        cmp     #8
        bcs     :+
        jsr     pop_acc                 ; (fewer than two: stopped where the general way stops)
        jsr     pop_arg
        jsr     ref_addr
        jsr     ref_put
        jmp     push_acc
:       sbc     #8                      ; (carry set)
        tax                             ; the reference's place, the value's from now on
        lda     STACK, x
        sta     ptr
        lda     STACK + 1, x
        sta     ptr + 1
        lda     STACK + 2, x
        bpl     :+
        jsr     plus_frame              ; a local's
        lda     STACK + 2, x
:       and     #$7F
        sta     refsize
        .repeat 4, k
        lda     STACK + 4 + k, x
        sta     STACK + k, x
        .endrepeat
        txa
        clc
        adc     #4
        sta     vsp
        lda     refsize                 ; 1, 2 or 4 bytes, none near an 8 KiB edge (else the
        cmp     #1                      ; general way)
        beq     @one
        ldy     ptr
        cpy     #$FD
        bcs     @general
        cmp     #2
        beq     @two
        cmp     #4
        bne     @general
        lda     #3
        bne     @store
@two:   lda     #1
        bne     @store
@one:   lda     #0
@store: sta     work                    ; the last byte's index
        ldy     #0
        lda     ptr + 1
        cmp     #$40
        bcc     @near
        cmp     #$60
        bcs     @w1
        sbc     #$20 - 1                ; carry clear: $4000 -> $2000, the second bank
        sta     ptr + 1
        lda     LCD_SEGMENT
        ora     #$04
        sta     LCD_SEGMENT
:       lda     STACK, x
        sta     (ptr), y
        inx
        iny
        cpy     work
        bcc     :-
        beq     :-
        lda     LCD_SEGMENT
        and     #$FB
        sta     LCD_SEGMENT
        rts
@w1:    cmp     #$80
        bcs     @near
        adc     #>($C000 - $6000)       ; carry clear: window 1
        sta     ptr + 1
@near:  lda     STACK, x
        sta     (ptr), y
        inx
        iny
        cpy     work
        bcc     @near
        beq     @near
        rts
@general:
        .repeat 4, k                    ; the value into acc, and the general store
        lda     STACK + k, x
        sta     acc + k
        .endrepeat
        ldy     refsize
        jmp     store_size

; 36: the byte at an address. 37: an address made a reference to the byte there.
op_peek:
        jsr     pop_acc
        lda     acc
        sta     ptr
        lda     acc + 1
        sta     ptr + 1
        jmp     load1
op_refb:
        jsr     top_index
        lda     #1
        sta     STACK + 2, x
        lda     #0
        sta     STACK + 3, x
        rts

; 21-34 and 45-51: two values, or a value and the instruction's own (sign-extended).
.macro  binary  name, body
name:   jsr     pop2
        jmp     body
.endmacro
.macro  immediate name, body
name:   jsr     pop_imm
        jmp     body
.endmacro

        binary  op_mul, do_mul
        binary  op_div, do_div
        binary  op_mod, do_mod
        binary  op_shl, do_shl
        binary  op_shr, do_shr
        binary  op_land, do_land
        binary  op_lor, do_lor
        immediate op_muli, do_mul
        immediate op_divi, do_div
        immediate op_modi, do_mod
        immediate op_shli, do_shl
        immediate op_shri, do_shr

; The commonest operations are done where the value is, on the stack, the other operand in arg:
; the top taken off, or the instruction's two bytes.
.macro  in_place name, operand, body
name:   jsr     operand
        jmp     body
.endmacro
        in_place op_add, pair_in_place, add_top
        in_place op_sub, pair_in_place, sub_top
        in_place op_eq, pair_in_place, eq_top
        in_place op_ne, pair_in_place, ne_top
        in_place op_le, pair_in_place, le_top
        in_place op_ge, pair_in_place, ge_top
        in_place op_gt, pair_in_place, gt_top
        in_place op_lt, pair_in_place, lt_top
        in_place op_addi, imm_in_place, add_top
        in_place op_subi, imm_in_place, sub_top
        in_place op_eqi, imm_in_place, eq_top
        in_place op_nei, imm_in_place, ne_top
        in_place op_gti, imm_in_place, gt_top
        in_place op_lti, imm_in_place, lt_top
        in_place op_gei, imm_in_place, ge_top
        in_place op_lei, imm_in_place, le_top

; X: the place of the value under the top, the top taken off into arg.
pair_in_place:
        lda     vsp
        cmp     #8
        bcc     few
        sbc     #4                      ; (carry set)
        sta     vsp
        tay
        lda     STACK, y
        sta     arg
        lda     STACK + 1, y
        sta     arg + 1
        lda     STACK + 2, y
        sta     arg + 2
        lda     STACK + 3, y
        sta     arg + 3
        tya
        sbc     #4                      ; (carry still set)
        tax
        rts
few:    jsr     pop_arg                 ; fewer than two: stopped where the general way stops
        jmp     top_index
; X: the place of the value under the top, Y the top's, taken off.
pair_xy:
        lda     vsp
        cmp     #8
        bcc     few
        sbc     #4                      ; (carry set)
        sta     vsp
        tay
        sbc     #4                      ; (carry still set)
        tax
        rts
; X: the top's place, arg the instruction's two bytes, sign-extended.
imm_in_place:
        jsr     fetch_imm
        jmp     top_index

add_top:
        clc
        lda     STACK, x
        adc     arg
        sta     STACK, x
        lda     STACK + 1, x
        adc     arg + 1
        sta     STACK + 1, x
        lda     STACK + 2, x
        adc     arg + 2
        sta     STACK + 2, x
        lda     STACK + 3, x
        adc     arg + 3
        sta     STACK + 3, x
        rts
sub_top:
        sec
        lda     STACK, x
        sbc     arg
        sta     STACK, x
        lda     STACK + 1, x
        sbc     arg + 1
        sta     STACK + 1, x
        lda     STACK + 2, x
        sbc     arg + 2
        sta     STACK + 2, x
        lda     STACK + 3, x
        sbc     arg + 3
        sta     STACK + 3, x
        rts
op_and: jsr     pair_xy
        .repeat 4, k
        lda     STACK + k, x
        and     STACK + k, y
        sta     STACK + k, x
        .endrepeat
        rts
op_or:  jsr     pair_xy
        .repeat 4, k
        lda     STACK + k, x
        ora     STACK + k, y
        sta     STACK + k, x
        .endrepeat
        rts
op_xor: jsr     pair_xy
        .repeat 4, k
        lda     STACK + k, x
        eor     STACK + k, y
        sta     STACK + k, x
        .endrepeat
        rts

; The comparisons: -1 for true, 0 for false, in place.
eq_top: jsr     cmp_top
        beq     true_top
false_top:
        lda     #0
        beq     set_top
true_top:
        lda     #$FF
set_top:
        sta     STACK, x
        sta     STACK + 1, x
        sta     STACK + 2, x
        sta     STACK + 3, x
        rts
ne_top: jsr     cmp_top
        bne     true_top
        beq     false_top
le_top: jsr     cmp_top
        beq     true_top
        bcc     true_top
        bcs     false_top
ge_top: jsr     cmp_top
        bcs     true_top
        bcc     false_top
gt_top: jsr     cmp_top
        beq     false_top
        bcs     true_top
        bcc     false_top
lt_top: jsr     cmp_top
        bcc     true_top
        bcs     false_top

; Signed, as compare32, the value at X against arg: C set if it is the greater or equal, Z set if
; equal. Keeps X.
cmp_top:
        lda     STACK + 3, x
        eor     arg + 3
        bmi     @signs                  ; signs differ: the negative one is less
        lda     STACK + 3, x
        cmp     arg + 3
        bne     @done
        lda     STACK + 2, x
        cmp     arg + 2
        bne     @done
        lda     STACK + 1, x
        cmp     arg + 1
        bne     @done
        lda     STACK, x
        cmp     arg
@done:  rts
@signs: lda     arg + 3                 ; C = arg negative (so the value greater); Z clear
        asl     a
        lda     #1
        rts

.macro  apply   name, routine
name:   jsr     routine
        jmp     push_acc
.endmacro
        apply   do_mul, mul32
        apply   do_div, div32
        apply   do_mod, mod32
        apply   do_shl, shl32
        apply   do_shr, shr32

no:     jmp     push_false
yes:    jmp     push_true
do_land:
        jsr     is_zero
        beq     no
        jsr     arg_zero
        beq     no
        bne     yes
do_lor: jsr     is_zero
        bne     yes
        jsr     arg_zero
        bne     yes
        beq     no
arg_zero:
        lda     arg
        ora     arg + 1
        ora     arg + 2
        ora     arg + 3
        rts

; 38: the top taken off, to be tested by 39 and 3A. It clears the system's watchdog too, as the
; NC1020's interpreter does: nearly every statement ends with it, and a program that runs on
; without asking for keys is not switched off. The GP160 also has an idle counter, separate
; from its four-second watchdog. Active statements keep that counter clear too.
op_take:
        lda     #0
        sta     WATCHDOG
        sta     IDLE_COUNT
        lda     vsp
        bne     :+
        jmp     stack_wrong
:       sec
        sbc     #4
        sta     vsp
        tax
        lda     STACK, x
        sta     result
        lda     STACK + 1, x
        sta     result + 1
        lda     STACK + 2, x
        sta     result + 2
        lda     STACK + 3, x
        sta     result + 3
        ldy     pcl                     ; (nearly always: a jump on it next, run at once)
        lda     (cbase), y
        cmp     #$39
        beq     :+
        cmp     #$3A
        bne     @done
:       inc     pcl
        bne     :+
        jsr     next_page_keep_a
:       cmp     #$39
        bne     :+
        jmp     op_jz
:       jmp     op_jnz
@done:  rts

; 39-3B: jumps to a file offset: if false, if true, always.
fetch3: ldy     pcl
        cpy     #$FD
        bcs     @slow                   ; the three bytes may run into the next page
        lda     (cbase), y
        sta     work
        iny
        lda     (cbase), y
        sta     work + 1
        iny
        lda     (cbase), y
        sta     work + 2
        iny
        sty     pcl
        rts
@slow:  jsr     fetch
        sta     work
        jsr     fetch
        sta     work + 1
        jsr     fetch
        sta     work + 2
        rts
op_jz:  lda     result
        ora     result + 1
        ora     result + 2
        ora     result + 3
        beq     op_jmp
skip3:  lda     pcl                     ; not jumping: the target's three bytes passed over
        clc
        adc     #3
        sta     pcl
        bcs     :+
        rts
:       inc     page                    ; (they ran into the next page)
        bne     :+
        inc     page + 1
:       jmp     load_page
op_jnz: lda     result
        ora     result + 1
        ora     result + 2
        ora     result + 3
        beq     skip3
op_jmp: jsr     fetch3
        jmp     jump_to

; 3C: where the globals end and the frames begin.
op_base:
        jsr     fetch_addr
        jsr     program_end
        lda     ptr
        sta     next
        lda     ptr + 1
        sta     next + 1
        rts

; Validate an exclusive end address in ptr. Carry from allocation detects 16-bit wrap.
program_end:
        lda     ptr + 1
        cmp     #$20
        bcc     memory_full
        cmp     #$66
        bcc     @ok
        bne     memory_full
        lda     ptr
        cmp     #$C1
        bcs     memory_full
@ok:    rts
memory_full:
        lda     next + 1
        ldx     #MSG_MEMORY
        jmp     stop

; Check the start too, including a caller frame restored by ret.
frame_end:
        lda     next + 1
        cmp     #$20
        bcc     memory_full
        jmp     program_end

; 3D: a call. Where to come back to goes into the next frame's first three bytes.
op_call:
        clc
        lda     next
        adc     #4
        sta     ptr
        lda     next + 1
        adc     #0
        sta     ptr + 1
        bcs     memory_full
        jsr     frame_end
        jsr     fetch3
        lda     pcl
        sta     acc
        lda     page
        sta     acc + 1
        lda     page + 1
        sta     acc + 2
        lda     #0
        sta     acc + 3
        lda     next
        sta     ptr
        lda     next + 1
        sta     ptr + 1
        ldy     #4                      ; the fourth byte: func puts the caller's frame there
        jsr     store_size
        jmp     jump_to

; 3E: a function's start, with its frame's size and how many parameters it takes. The frame:
; where to go back to (3 bytes), the caller's frame (2), the parameters (4 bytes each), the
; locals.
op_func:
        jsr     fetch_addr
        lda     ptr
        sta     work + 4
        lda     ptr + 1
        sta     work + 5
        jsr     fetch
        cmp     #64
        bcs     memory_full
        asl     a
        asl     a
        sta     work + 6                ; the parameters' bytes
        sec
        lda     work + 4
        sbc     #5
        sta     work + 7
        lda     work + 5
        sbc     #0
        bcc     memory_full
        bne     @size_ok
        lda     work + 7
        cmp     work + 6
        bcc     memory_full
@size_ok:
        clc
        lda     next
        adc     work + 4
        sta     ptr
        lda     next + 1
        adc     work + 5
        sta     ptr + 1
        bcs     memory_full
        jsr     frame_end               ; no frame writes until the whole allocation fits
        lda     frame
        sta     acc
        lda     frame + 1
        sta     acc + 1
        clc
        lda     next
        sta     frame
        adc     #3
        sta     ptr
        lda     next + 1
        sta     frame + 1
        adc     #0
        sta     ptr + 1
        ldy     #2
        jsr     store_size
        clc
        lda     frame
        adc     work + 4
        sta     next
        lda     frame + 1
        adc     work + 5
        sta     next + 1
        lda     work + 6
        beq     @done
        lda     vsp
        sec
        sbc     work + 6
        bcs     :+
        jmp     stack_wrong             ; fewer values than parameters
:       sta     vsp
        tax
        clc
        lda     frame
        adc     #5
        sta     ptr
        lda     frame + 1
        adc     #0
        sta     ptr + 1
        lda     work + 6                ; parameters can straddle two physical RAM banks
        sec
        sbc     #1
        clc
        adc     ptr
        bcc     @direct
        lda     ptr + 1
        and     #$1F
        cmp     #$1F
        bne     @direct
        lda     ptr
        sta     ptr3
        lda     ptr + 1
        sta     ptr3 + 1
        ldy     #0
@cross: lda     STACK, x
        jsr     write_at                ; remap each LAVA byte; keeps X and Y
        inx
        iny
        cpy     work + 6
        bne     @cross
        rts
@direct:
        jsr     map_ptr
        ldy     #0
:       lda     STACK, x
        sta     (ptr), y
        inx
        iny
        cpy     work + 6
        bne     :-
        jsr     unmap
@done:  rts

; 3F: back to the caller.
op_ret: lda     frame
        sta     next
        sta     ptr
        lda     frame + 1
        sta     next + 1
        sta     ptr + 1
        ldy     #4
        jsr     load_size
        lda     acc
        sta     work
        lda     acc + 1
        sta     work + 1
        lda     acc + 2
        sta     work + 2
        clc
        lda     frame
        adc     #3
        sta     ptr
        lda     frame + 1
        adc     #0
        sta     ptr + 1
        ldy     #2
        jsr     load_size
        lda     acc
        sta     frame
        lda     acc + 1
        sta     frame + 1
        jmp     jump_to

; 40: the end.
op_end: lda     #0
        sta     acc
        sta     acc + 1
        sta     acc + 2
        sta     acc + 3
        jmp     finish

; 41: bytes into memory: the address, how many, the bytes.
op_init:
        jsr     fetch_addr
        lda     ptr
        sta     ptr2
        lda     ptr + 1
        sta     ptr2 + 1
        jsr     fetch_addr
        lda     ptr
        sta     work + 4
        lda     ptr + 1
        sta     work + 5
@byte:  lda     work + 4
        ora     work + 5
        beq     @done
        jsr     fetch
        pha
        lda     ptr2
        sta     ptr
        lda     ptr2 + 1
        sta     ptr + 1
        jsr     map_ptr
        pla
        ldy     #0
        sta     (ptr), y
        jsr     unmap
        inc     ptr2
        bne     :+
        inc     ptr2 + 1
:       lda     work + 4
        bne     :+
        dec     work + 5
:       dec     work + 4
        jmp     @byte
@done:  rts

; 43: the key for the strings that follow. 44: nothing here (#loadall); 00 nothing, as in the
; NC1020's interpreter.
op_key: jsr     fetch
        sta     strkey
op_nothing:
        rts

; An instruction this does not know.
op_bad: txa
        ldx     #MSG_INSTRUCTION
        jmp     stop

        .rodata
.define OPS op_nothing, op_push1, op_push2, op_push4, op_ldg1, op_ldg2, op_ldg4, op_ldgx1, op_ldgx2, op_ldgx4, op_refgx1, op_refgx2, op_refgx4, op_string, op_ldl1, op_ldl2, op_ldl4, op_ldlx1, op_ldlx2, op_ldlx4, op_reflx1, op_reflx2, op_reflx4, op_addv, op_addframe, op_laddr, op_text, op_graph, op_neg, op_preinc, op_predec, op_postinc, op_postdec, op_add, op_sub, op_and, op_or, op_inv, op_xor, op_land, op_lor, op_lnot, op_mul, op_div, op_mod, op_shl, op_shr, op_eq, op_ne, op_le, op_ge, op_gt, op_lt, op_assign, op_peek, op_refb, op_take, op_jz, op_jnz, op_jmp, op_base, op_call, op_func, op_ret, op_end, op_init, op_gbuf, op_key, op_nothing, op_addi, op_subi, op_muli, op_divi, op_modi, op_shli, op_shri, op_eqi, op_nei, op_gti, op_lti, op_gei, op_lei
ops_lo: .lobytes OPS
        .repeat $80 - $52
        .byte   <op_bad
        .endrepeat
ops_hi: .hibytes OPS
        .repeat $80 - $52
        .byte   >op_bad
        .endrepeat
