.global fn_asciirun
; The built-in functions, 80 on: each takes its parameters off the value stack (printf and
; sprintf their number first, pushed last) and pushes its result, if it has one. Those about
; text are here; the table at the end names every one's routine.
        .setcpu "6502"
        .include "gp160.inc"
        .include "vm.inc"

.global neg32, is_zero, read_at, write_at, ptr3, text_font, text_put, text_newline, row_offset
.global fetch_ascii16, fetch_ascii12, fetch_chinese, font, cols, cursor_pos, line_mask, cursor_x
.global cursor_y, text_rows, fn_clearscreen, fn_refresh
.global put_picture, pic_x, pic_y, pic_w, pic_h, pic_src, pic_mode
.global fn_writeblock, fn_block, fn_rectangle, fn_point, fn_getpoint, fn_line, fn_box, fn_circle, fn_ellipse, fn_xdraw, fn_getblock, fn_fillarea
.global fn_fopen, fn_fclose, fn_fread, fn_fwrite, fn_fseek, fn_ftell, fn_feof, fn_rewind, fn_getc, fn_putc, fn_makedir, fn_deletefile, fn_chdir, fn_filelist
.global functions, pop_byte, fn_getchar, fn_inkey, fn_checkkey, fn_getword, fn_releasekey
.global fn_strcpy, fn_strlen, fn_strcat, fn_strchr, fn_strcmp, fn_strstr
.global fn_memset, fn_memcpy, fn_memmove, fn_class, fn_isprint, fn_isgraph, fn_tolower, fn_toupper
.global fn_abs, fn_rand, fn_srand, fn_sin, fn_cos, fn_crc16, fn_secret
.global fn_delay, fn_getms, fn_gettime, fn_settime, fn_beep, fn_setgraphmode, fn_colour
.global fn_exec, fn_getcommandline, fn_setpalette
.global fn_inputsession, ime_close
.global fn_findfile, fn_getfilenum, fn_penx, fn_peny, is_zero, screen_setup, draw_panel, fn_setlist, fn_system

GLYPH       = $0280

        .bss
out_mode:   .res 1              ; where printf's formatting goes: 0 the text, 1 memory (sprintf)
arg_next:   .res 1              ; the next parameter, in STACK
string_at:  .res 2              ; TextOut's string
dots_x:     .res 2              ; TextOut's x

        .code
; Not there yet: stop, saying which.
fn_missing:
        txa
        ldx     #MSG_FUNCTION
        jmp     stop

; The value on top's low byte, in A.
pop_byte:
        jsr     pop_acc
        lda     acc
        rts

; 80 putchar(c).
fn_putchar:
        jsr     pop_byte
        jsr     text_put
        jmp     text_show

; 8D exit(code).
fn_exit:
        jsr     pop_acc
        jmp     finish

; 85 SetScreen(mode): the font, 0 large or else small; the text cleared (its dots go when it is
; next drawn).
fn_setscreen:
        jsr     pop_acc
        jsr     is_zero
        beq     :+
        lda     #1
:       jmp     text_font

; 86 UpdateLCD(mode): draw the text but the rows whose bits are set, bit 7 the first.
fn_updatelcd:
        jsr     pop_byte
        sta     line_mask
        jmp     text_show

; E0 WholeScreen(on): for 1 the GP160's whole screen, 160 by 144, the pen a key (1) and no
; buttons; for 0 the NC1020's 160 by 80 under the title rows, with them. The screen and the text
; are cleared.
fn_wholescreen:
        jsr     ime_close
        jsr     pop_acc
        jsr     is_zero
        beq     :+
        lda     #1
:       sta     screen_mode
        jsr     screen_setup
        lda     font
        jsr     text_font
        sys     CLEAR_DOTS, TEXT_GROUP
        jmp     draw_panel

; 92 Locate(y, x): the cursor there, kept on the screen.
fn_locate:
        jsr     pop_byte
        cmp     cols
        bcc     :+
        lda     cols
        sbc     #1
:       sta     cursor_x
        jsr     pop_byte
        cmp     text_rows
        bcc     :+
        lda     text_rows
        sbc     #1
:       sta     cursor_y
        tay
        jsr     row_offset
        clc
        adc     cursor_x
        sta     cursor_pos
        txa
        adc     #0
        sta     cursor_pos + 1
        rts

; printf's and sprintf's parameters: the number of them taken off, X (and vsp) the first.
parameters:
        jsr     pop_acc
        lda     acc
        asl     a
        asl     a
        sta     work
        lda     vsp
        sec
        sbc     work
        bcc     @wrong
        sta     vsp
        tax
        rts
@wrong: lda     vsp
        ldx     #MSG_STACK
        jmp     stop

; The parameter at X into ptr2 (an address), X past it.
address_at:
        lda     STACK, x
        sta     ptr2
        lda     STACK + 1, x
        sta     ptr2 + 1
        inx
        inx
        inx
        inx
        rts

; 82 printf(format, ...): %d, %s, %c and %%, as the NC1020's interpreter has them.
fn_printf:
        jsr     parameters
        jsr     address_at
        stx     arg_next
        lda     #0
        sta     out_mode
        jsr     format
        jmp     text_show

; B8 sprintf(string, format, ...): the same into memory, ended by 0.
fn_sprintf:
        jsr     parameters
        jsr     address_at
        lda     ptr2
        sta     ptr3
        lda     ptr2 + 1
        sta     ptr3 + 1
        jsr     address_at
        stx     arg_next
        lda     #1
        sta     out_mode
        jsr     format
        lda     #0
        jmp     out

; The format at ptr2, each character out. Another character after % goes out as it is.
format:
@next:  jsr     read_at
        beq     @done
        cmp     #'%'
        beq     @percent
        ldx     #$14                    ; what the NC1020's interpreter puts before a Chinese
        jsr     wide                    ; character that would be cut at a row's end
        bcs     @next
@out:   jsr     out
        jmp     @next
@percent:
        jsr     read_at
        beq     @done
        cmp     #'d'
        beq     @decimal
        cmp     #'c'
        beq     @char
        cmp     #'s'
        bne     @out
        jsr     parameter               ; a string
        lda     ptr2
        pha
        lda     ptr2 + 1
        pha
        lda     acc
        sta     ptr2
        lda     acc + 1
        sta     ptr2 + 1
:       jsr     read_at
        beq     :+
        ldx     #' '
        jsr     wide
        bcs     :-
        jsr     out
        jmp     :-
:       pla
        sta     ptr2 + 1
        pla
        sta     ptr2
        jmp     @next
@char:  jsr     parameter
        lda     acc
        jmp     @out
@decimal:
        jsr     parameter
        jsr     decimal
        jmp     @next
@done:  rts

; A (read at ptr2): if it begins a Chinese character, on the text, put both bytes, X first when
; they would not fit on the row, and set carry. Otherwise carry clear and A kept.
wide:   cmp     #$80
        bcc     @no
        ldy     out_mode
        bne     @no
        pha
        ldy     cursor_x
        iny
        cpy     cols
        bcc     :+
        txa
        jsr     out
:       pla
        jsr     out
        jsr     read_at
        beq     :+
        jsr     out
:       sec
        rts
@no:    clc
        rts

; The next of the parameters into acc.
parameter:
        ldx     arg_next
        lda     STACK, x
        sta     acc
        lda     STACK + 1, x
        sta     acc + 1
        lda     STACK + 2, x
        sta     acc + 2
        lda     STACK + 3, x
        sta     acc + 3
        inx
        inx
        inx
        inx
        stx     arg_next
        rts

; A character out: onto the text, or into memory at ptr3.
out:    ldy     out_mode
        bne     :+
        jmp     text_put
:       jmp     write_at

; acc in decimal, signed.
decimal:
        lda     acc + 3
        bpl     :+
        lda     #'-'
        jsr     out
        jsr     neg32
:       lda     #0
        sta     work + 2                ; a digit out yet
        ldx     #0                      ; the power of ten, 4 bytes a power
@power: ldy     #'0'
@take:  sec                             ; take the power off while it goes
        lda     acc
        sbc     tens, x
        sta     work + 4
        lda     acc + 1
        sbc     tens + 1, x
        sta     work + 5
        lda     acc + 2
        sbc     tens + 2, x
        sta     work + 6
        lda     acc + 3
        sbc     tens + 3, x
        bcc     @digit
        sta     acc + 3
        lda     work + 6
        sta     acc + 2
        lda     work + 5
        sta     acc + 1
        lda     work + 4
        sta     acc
        iny
        bne     @take
@digit: cpy     #'0'
        bne     @show
        lda     work + 2
        bne     @show
        cpx     #4 * 9                  ; the units: always
        bne     @skip
@show:  sty     work + 2
        tya
        stx     work + 3
        jsr     out
        ldx     work + 3
@skip:  inx
        inx
        inx
        inx
        cpx     #4 * 10
        bne     @power
        rts

; 8A TextOut(x, y, string, type): the string drawn at x, y, as a picture is (see draw.s), in the
; large font if bit 7 of type is set, else the small, until it ends or reaches x 160.
fn_textout:
        jsr     pop_byte
        sta     pic_mode
        jsr     pop_acc
        lda     acc
        sta     string_at
        lda     acc + 1
        sta     string_at + 1
        jsr     pop_acc
        lda     acc
        sta     pic_y
        lda     acc + 1
        sta     pic_y + 1
        jsr     pop_acc
        lda     acc
        sta     dots_x
        lda     acc + 1
        sta     dots_x + 1
@char:  lda     dots_x + 1              ; on to x 160
        bmi     :+
        bne     @end
        lda     dots_x
        cmp     #160
        bcs     @end
:       jsr     next_char
        bne     :+
@end:   rts
:       tax
        bmi     @wide
        bit     pic_mode
        bmi     @large
        jsr     fetch_ascii12
        lda     #6
        ldx     #12
        ldy     #<GLYPH
        jsr     glyph
        lda     #6
        bne     @move
@large: jsr     fetch_ascii16
        lda     #8
        ldx     #16
        ldy     #<GLYPH
        jsr     glyph
        lda     #8
        bne     @move
@wide:  sta     $92
        jsr     next_char
        sta     $93
        jsr     fetch_chinese
        bit     pic_mode
        bmi     @large_wide
        sys     $08, TEXT_GROUP
        lda     #8
        ldx     #12
        ldy     #<GLYPH
        jsr     glyph
        lda     #8
        jsr     move
        lda     #4
        ldx     #12
        ldy     #<(GLYPH + 13)
        jsr     glyph
        lda     #4
        bne     @move
@large_wide:
        sys     $07, TEXT_GROUP
        lda     #8
        ldx     #16
        ldy     #<GLYPH
        jsr     glyph
        lda     #8
        jsr     move
        lda     #8
        ldx     #16
        ldy     #<(GLYPH + 16)
        jsr     glyph
        lda     #8
@move:  jsr     move
        jmp     @char
@done:  rts

; The next byte of TextOut's string; Z set if it is the end.
next_char:
        lda     string_at
        sta     ptr2
        lda     string_at + 1
        sta     ptr2 + 1
        jsr     read_at
        ldx     ptr2
        stx     string_at
        ldx     ptr2 + 1
        stx     string_at + 1
        cmp     #0
        rts

; A character's dots, A wide and X high, from Y in GLYPH's page, at TextOut's x.
glyph:  sta     pic_w
        stx     pic_h
        sty     pic_src
        lda     #>GLYPH
        sta     pic_src + 1
        lda     dots_x
        sta     pic_x
        lda     dots_x + 1
        sta     pic_x + 1
        jmp     put_picture

; TextOut's x, A further on.
move:   clc
        adc     dots_x
        sta     dots_x
        bcc     :+
        inc     dots_x + 1
:       rts

        .rodata
tens:   .dword  1000000000, 100000000, 10000000, 1000000, 100000, 10000, 1000, 100, 10, 1

; The functions' routines, 80 to CA, then LAVA 3.0's, then the GP160's, by number.
functions:
        .word   fn_putchar      ; 80 putchar
        .word   fn_getchar      ; 81 getchar
        .word   fn_printf       ; 82 printf
        .word   fn_strcpy       ; 83 strcpy
        .word   fn_strlen       ; 84 strlen
        .word   fn_setscreen    ; 85 SetScreen
        .word   fn_updatelcd    ; 86 UpdateLCD
        .word   fn_delay        ; 87 Delay
        .word   fn_writeblock   ; 88 WriteBlock
        .word   fn_refresh      ; 89 Refresh
        .word   fn_textout      ; 8A TextOut
        .word   fn_block        ; 8B Block
        .word   fn_rectangle    ; 8C Rectangle
        .word   fn_exit         ; 8D exit
        .word   fn_clearscreen  ; 8E ClearScreen
        .word   fn_abs          ; 8F abs
        .word   fn_rand         ; 90 rand
        .word   fn_srand        ; 91 srand
        .word   fn_locate       ; 92 Locate
        .word   fn_inkey        ; 93 Inkey
        .word   fn_point        ; 94 Point
        .word   fn_getpoint     ; 95 GetPoint
        .word   fn_line         ; 96 Line
        .word   fn_box          ; 97 Box
        .word   fn_circle       ; 98 Circle
        .word   fn_ellipse      ; 99 Ellipse
        .word   fn_beep         ; 9A Beep
        .word   fn_class        ; 9B isalnum
        .word   fn_class        ; 9C isalpha
        .word   fn_class        ; 9D iscntrl
        .word   fn_class        ; 9E isdigit
        .word   fn_isgraph      ; 9F isgraph
        .word   fn_class        ; A0 islower
        .word   fn_isprint      ; A1 isprint
        .word   fn_class        ; A2 ispunct
        .word   fn_class        ; A3 isspace
        .word   fn_class        ; A4 isupper
        .word   fn_class        ; A5 isxdigit
        .word   fn_strcat       ; A6 strcat
        .word   fn_strchr       ; A7 strchr
        .word   fn_strcmp       ; A8 strcmp
        .word   fn_strstr       ; A9 strstr
        .word   fn_tolower      ; AA tolower
        .word   fn_toupper      ; AB toupper
        .word   fn_memset       ; AC memset
        .word   fn_memcpy       ; AD memcpy
        .word   fn_fopen        ; AE fopen
        .word   fn_fclose       ; AF fclose
        .word   fn_fread        ; B0 fread
        .word   fn_fwrite       ; B1 fwrite
        .word   fn_fseek        ; B2 fseek
        .word   fn_ftell        ; B3 ftell
        .word   fn_feof         ; B4 feof
        .word   fn_rewind       ; B5 rewind
        .word   fn_getc         ; B6 getc
        .word   fn_putc         ; B7 putc
        .word   fn_sprintf      ; B8 sprintf
        .word   fn_makedir      ; B9 MakeDir
        .word   fn_deletefile   ; BA DeleteFile
        .word   fn_getms        ; BB Getms
        .word   fn_checkkey     ; BC CheckKey
        .word   fn_memmove      ; BD memmove
        .word   fn_crc16        ; BE Crc16
        .word   fn_secret       ; BF Secret
        .word   fn_chdir        ; C0 ChDir
        .word   fn_filelist     ; C1 FileList
        .word   fn_gettime      ; C2 GetTime
        .word   fn_settime      ; C3 SetTime
        .word   fn_getword      ; C4 GetWord
        .word   fn_xdraw        ; C5 XDraw
        .word   fn_releasekey   ; C6 ReleaseKey
        .word   fn_getblock     ; C7 GetBlock
        .word   fn_sin          ; C8 Sin
        .word   fn_cos          ; C9 Cos
        .word   fn_fillarea     ; CA FillArea
        .word   fn_setgraphmode ; CB SetGraphMode (LAVA 3.0 from here)
        .word   fn_colour       ; CC SetBgColor
        .word   fn_colour       ; CD SetFgColor
        .word   fn_setlist      ; CE SetList
        .word   fn_colour       ; CF Fade
        .word   fn_exec         ; D0 Exec
        .word   fn_findfile     ; D1 FindFile
        .word   fn_getfilenum   ; D2 GetFileNum
        .word   fn_system       ; D3 System
        .word   fn_missing      ; D4 Math
        .word   fn_setpalette   ; D5 SetPalette (LavaX 3.5's)
        .word   fn_getcommandline ; D6 GetCommandLine
        .repeat $E0 - $D7
        .word   fn_missing
        .endrepeat
        .word   fn_wholescreen  ; E0 WholeScreen (the GP160's from here)
        .word   fn_penx         ; E1 PenX
        .word   fn_peny         ; E2 PenY
        .word   fn_inputsession ; E3 InputSession
        .word   fn_asciirun     ; E4 AsciiRun
        .repeat $100 - $E5
        .word   fn_missing
        .endrepeat
