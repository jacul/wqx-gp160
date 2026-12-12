; The rest of the NC1020's functions: strings, memory, characters, numbers, the clock and the
; beep. Each gives what the NC1020's interpreter gives, but where README.md says otherwise.
        .setcpu "6502"
        .include "gp160.inc"
        .include "vm.inc"

.global fn_asciirun
.global fn_strcpy, fn_strlen, fn_strcat, fn_strchr, fn_strcmp, fn_strstr
.global fn_memset, fn_memcpy, fn_memmove, fn_class, fn_isprint, fn_isgraph, fn_tolower, fn_toupper
.global fn_abs, fn_rand, fn_srand, fn_sin, fn_cos, fn_crc16, fn_secret
.global fn_delay, fn_getms, fn_gettime, fn_settime, fn_beep, lib_reset, push_ax, tick_count
.global fn_setgraphmode, fn_colour, fn_setpalette, is_zero
.global read_at, write_at, true32, false32, neg32, inc32, mul32, udivide, mod32, add32

; Zero page for one function: the scratch, and acc and arg once the parameters are off.
to      = acc           ; 2: where bytes go
from    = arg           ; 2: where they come from
ends    = work          ; 3: see ends_at
filler  = work + 3      ; memset's byte
chunk   = work + 11     ; bytes this time (udivide uses work+4 to work+10, mod32 work+12, 13)
count   = work + 14     ; 2: bytes still to go

        .bss
seed:   .res 4          ; rand's
time:   .res 8          ; GetTime's and SetTime's: the year (2), month, day, hour, minute, second
                        ; and day of the week

        .code
; A program starts: rand's seed from the clock.
lib_reset:
        jsr     tick
        ora     #1
        sta     seed
        lda     SCANS
        sta     seed + 1
        lda     #0
        sta     seed + 2
        sta     seed + 3
        rts

; The byte at the LAVA address in zero page at X, in A (Z set if it is 0); the address moves on.
; Keeps X.
next_from:
        lda     0, x
        sta     ptr
        lda     1, x
        sta     ptr + 1
        jsr     map_ptr
        ldy     #0
        lda     (ptr), y
        tay
        jsr     unmap
        inc     0, x
        bne     :+
        inc     1, x
:       tya
        rts

; Push A (the low byte) and X, the rest 0.
push_ax:
        sta     acc
        stx     acc + 1
        lda     #0
        sta     acc + 2
        sta     acc + 3
        jmp     push_acc

push_zero:
        jsr     false32
        jmp     push_acc
push_one:
        jsr     false32
        inc     acc
        jmp     push_acc
push_minus:
        jsr     true32
        jmp     push_acc

; 83 strcpy(to, from): the string and its 0.
fn_strcpy:
        jsr     pop_arg
        jsr     pop_acc
copy_string:
        lda     to
        sta     ptr3
        lda     to + 1
        sta     ptr3 + 1
:       ldx     #from
        jsr     next_from
        jsr     write_at
        cmp     #0
        bne     :-
        rts

; A6 strcat(to, from): the string after to's.
fn_strcat:
        jsr     pop_arg
        jsr     pop_acc
:       ldx     #to
        jsr     next_from
        bne     :-
        lda     to                      ; back onto its 0
        bne     :+
        dec     to + 1
:       dec     to
        jmp     copy_string

; 84 strlen(s).
fn_strlen:
        jsr     pop_acc
        lda     #0
        sta     count
        sta     count + 1
@next:  ldx     #acc
        jsr     next_from
        beq     @end
        inc     count
        bne     @next
        inc     count + 1
        jmp     @next
@end:   lda     count
        ldx     count + 1
        jmp     push_ax

; E4 AsciiRun(s, most): bytes in the prefix in $20..$7F, bounded by an unsigned
; 16-bit count. No extra RAM and no firmware calls; safe inside an input session.
fn_asciirun:
        jsr     pop_arg
        jsr     pop_acc
        lda     #0
        sta     count
        sta     count + 1
@next:  lda     count
        cmp     arg
        lda     count + 1
        sbc     arg + 1
        bcs     @end
        ldx     #acc
        jsr     next_from
        cmp     #$20
        bcc     @end
        cmp     #$80
        bcs     @end
        inc     count
        bne     @next
        inc     count + 1
        jmp     @next
@end:   lda     count
        ldx     count + 1
        jmp     push_ax

; A7 strchr(s, c): where c first is in s, else 0 (0 for c 0 too).
fn_strchr:
        jsr     pop_arg
        jsr     pop_acc
@next:  ldx     #acc
        jsr     next_from
        beq     @none
        cmp     arg
        bne     @next
        lda     acc                     ; the one before
        bne     :+
        dec     acc + 1
:       dec     acc
        lda     acc
        ldx     acc + 1
        jmp     push_ax
@none:  tax
        jmp     push_ax

; A8 strcmp(s1, s2): -1, 0 or 1, the bytes compared unsigned.
fn_strcmp:
        jsr     pop_arg
        jsr     pop_acc
@next:  ldx     #arg
        jsr     next_from
        sta     work
        ldx     #acc
        jsr     next_from
        cmp     work
        bne     @differ
        cmp     #0
        bne     @next
        jmp     push_zero
@differ:
        bcs     :+
        jmp     push_minus
:       jmp     push_one

; A9 strstr(s1, s2): where s2 first is in s1, else 0.
fn_strstr:
        jsr     pop_arg
        jsr     pop_acc                 ; acc: where in s1 it is tried
@try:   lda     acc
        sta     ptr2
        lda     acc + 1
        sta     ptr2 + 1
        lda     arg
        sta     ptr3
        lda     arg + 1
        sta     ptr3 + 1
@byte:  ldx     #ptr3
        jsr     next_from
        beq     @found
        sta     work
        ldx     #ptr2
        jsr     next_from
        cmp     work
        beq     @byte
        cmp     #0
        beq     @none
        inc     acc
        bne     @try
        inc     acc + 1
        jmp     @try
@found: lda     acc
        ldx     acc + 1
        jmp     push_ax
@none:  tax
        jmp     push_ax

; AC memset(to, c, n).
fn_memset:
        jsr     pop_count
        jsr     pop_acc
        lda     acc
        sta     filler
        jsr     pop_acc
@chunk: lda     count
        ora     count + 1
        beq     @done
        jsr     first_chunk
        ldx     #to
        jsr     fit_forward
        lda     to
        sta     ptr
        lda     to + 1
        sta     ptr + 1
        jsr     map_ptr
        lda     filler
        ldy     #0
:       sta     (ptr), y
        iny
        cpy     chunk
        bne     :-
        jsr     unmap
        ldx     #to
        jsr     advance
        jsr     less_chunk
        jmp     @chunk
@done:  rts

; AD memcpy(to, from, n): byte after byte from the first, as the NC1020's does, even when to is
; inside the bytes copied (they repeat).
fn_memcpy:
        jsr     pop_count
        jsr     pop_arg
        jsr     pop_acc
        sec                             ; to - from, if to is after from
        lda     to
        sbc     from
        tax
        lda     to + 1
        sbc     from + 1
        bcc     forward
        bne     :+
        cpx     #0
        beq     forward
:       cmp     count + 1               ; less than n: inside
        bcc     @slow
        bne     forward
        cpx     count
        bcs     forward
@slow:  lda     from
        sta     ptr2
        lda     from + 1
        sta     ptr2 + 1
        lda     to
        sta     ptr3
        lda     to + 1
        sta     ptr3 + 1
:       jsr     read_at
        jsr     write_at
        lda     count
        bne     :+
        dec     count + 1
:       dec     count
        lda     count
        ora     count + 1
        bne     :--
        rts

; BD memmove(to, from, n): the bytes as they were, even where the two overlap.
fn_memmove:
        jsr     pop_count
        jsr     pop_arg
        jsr     pop_acc
        lda     to + 1
        cmp     from + 1
        bne     :+
        lda     to
        cmp     from
:       bcc     forward
        ; to at or after from: the last bytes first
@chunk: lda     count
        ora     count + 1
        beq     @done
        jsr     first_chunk
        lda     #1
        jsr     ends_at
        ldx     #ptr2
        jsr     fit_backward
        ldx     #ptr3
        jsr     fit_backward
        lda     chunk
        jsr     ends_at
        jsr     move_chunk
        jsr     less_chunk
        jmp     @chunk
@done:  rts

; count bytes from from to to, the first first, a chunk at a time.
forward:
@chunk: lda     count
        ora     count + 1
        beq     @done
        jsr     first_chunk
        lda     from
        sta     ptr2
        lda     from + 1
        sta     ptr2 + 1
        lda     to
        sta     ptr3
        lda     to + 1
        sta     ptr3 + 1
        ldx     #ptr2
        jsr     fit_forward
        ldx     #ptr3
        jsr     fit_forward
        jsr     move_chunk
        ldx     #from
        jsr     advance
        ldx     #to
        jsr     advance
        jsr     less_chunk
        jmp     @chunk
@done:  rts

; The top value, a number of bytes, into count.
pop_count:
        jsr     pop_acc
        lda     acc
        sta     count
        lda     acc + 1
        sta     count + 1
        rts

; chunk bytes from ptr2 to ptr3, through BOUNCE: either may be in the second RAM bank, which
; hides the RAM at $2000 while it is in.
move_chunk:
        lda     ptr2
        sta     ptr
        lda     ptr2 + 1
        sta     ptr + 1
        jsr     map_ptr
        ldy     #0
:       lda     (ptr), y
        sta     BOUNCE, y
        iny
        cpy     chunk
        bne     :-
        jsr     unmap
        lda     ptr3
        sta     ptr
        lda     ptr3 + 1
        sta     ptr + 1
        jsr     map_ptr
        ldy     #0
:       lda     BOUNCE, y
        sta     (ptr), y
        iny
        cpy     chunk
        bne     :-
        jmp     unmap

; ptr2 and ptr3: from and to, plus count, less A.
ends_at:
        sta     ends
        sec
        lda     count
        sbc     ends
        sta     ends + 1
        lda     count + 1
        sbc     #0
        sta     ends + 2
        clc
        lda     from
        adc     ends + 1
        sta     ptr2
        lda     from + 1
        adc     ends + 2
        sta     ptr2 + 1
        clc
        lda     to
        adc     ends + 1
        sta     ptr3
        lda     to + 1
        adc     ends + 2
        sta     ptr3 + 1
        rts

; chunk: count, but no more than BOUNCE_SIZE.
first_chunk:
        lda     count + 1
        bne     @most
        lda     count
        cmp     #BOUNCE_SIZE
        bcc     :+
@most:  lda     #BOUNCE_SIZE
:       sta     chunk
        rts

; chunk no more than the bytes from the LAVA address at X to the end of its part of the memory
; map (mem.s: each part is somewhere else in the GP160's memory).
fit_forward:
        lda     1, x
        cmp     #$40
        bcc     @low
        cmp     #$60
        bcc     @ramb
        cmp     #$80
        bcc     @window
        lda     #0                      ; (the end of the map: 256 pages on)
        beq     @end
@low:   lda     #$40
        bne     @end
@ramb:  lda     #$60
        bne     @end
@window:
        lda     #$80
@end:   sec
        sbc     1, x
        cmp     #2
        bcs     @fits                   ; a page or more left
        lda     0, x
        beq     @fits
        eor     #$FF                    ; 256 less the low byte
        adc     #1                      ; (carry clear)
        cmp     chunk
        bcs     @fits
        sta     chunk
@fits:  rts

; chunk no more than the bytes from the start of the part of the memory map the LAVA address at
; X is in, to that address, counted in.
fit_backward:
        lda     1, x
        cmp     #$40
        bcc     @low
        cmp     #$60
        bcc     @ramb
        cmp     #$80
        bcc     @window
        lda     #$80
        bne     @start
@low:   lda     #0
        beq     @start
@ramb:  lda     #$40
        bne     @start
@window:
        lda     #$60
@start: cmp     1, x
        bne     @fits                   ; past the part's first page
        lda     0, x
        cmp     #$FF
        beq     @fits
        adc     #1                      ; (carry clear)
        cmp     chunk
        bcs     @fits
        sta     chunk
@fits:  rts

; The address at X moved on chunk bytes.
advance:
        clc
        lda     0, x
        adc     chunk
        sta     0, x
        bcc     :+
        inc     1, x
:       rts

less_chunk:
        sec
        lda     count
        sbc     chunk
        sta     count
        bcs     :+
        dec     count + 1
:       rts

; 9B-A5 isalnum isalpha iscntrl isdigit (isgraph) islower (isprint) ispunct isspace isupper
; isxdigit: 1 if the character (the value's low byte) is one, else 0; none from 128 on.
fn_class:
        lda     classes - $9B, x
        sta     work
        jsr     pop_acc
        ldx     acc
        bmi     @no
        lda     ctype, x
        and     work
        beq     @no
        jmp     push_one
@no:    jmp     push_zero

; A1 isprint: not a control character. 9F isgraph: nor a space.
fn_isprint:
        lda     #CNTRL
        bne     :+
fn_isgraph:
        lda     #CNTRL | BLANK
:       sta     work
        jsr     pop_acc
        ldx     acc
        bmi     @no
        lda     ctype, x
        and     work
        bne     @no
        jmp     push_one
@no:    jmp     push_zero

; AA tolower(c), AB toupper(c): the low byte changed if it is a letter of the other case.
fn_tolower:
        jsr     pop_acc
        ldx     acc
        bmi     @same
        lda     ctype, x
        and     #UPPER
        beq     @same
        txa
        ora     #$20
        sta     acc
@same:  jmp     push_acc

fn_toupper:
        jsr     pop_acc
        ldx     acc
        bmi     @same
        lda     ctype, x
        and     #LOWER
        beq     @same
        txa
        and     #$DF
        sta     acc
@same:  jmp     push_acc

; 8F abs(x).
fn_abs: jsr     pop_acc
        lda     acc + 3
        bpl     :+
        jsr     neg32
:       jmp     push_acc

; 90 rand(): 0 to 32767. The seed times $015A4E35, plus 1; its bits 16 to 30.
fn_rand:
        ldx     #3
:       lda     seed, x
        sta     acc, x
        lda     multiplier, x
        sta     arg, x
        dex
        bpl     :-
        jsr     mul32
        jsr     inc32
        ldx     #3
:       lda     acc, x
        sta     seed, x
        dex
        bpl     :-
        lda     acc + 2
        sta     acc
        lda     acc + 3
        and     #$7F
        sta     acc + 1
        lda     #0
        sta     acc + 2
        sta     acc + 3
        jmp     push_acc

; 91 srand(seed).
fn_srand:
        jsr     pop_acc
        ldx     #3
:       lda     acc, x
        sta     seed, x
        dex
        bpl     :-
        rts

; C8 Sin(degrees), C9 Cos(degrees): times 1024. Any angle, the negative ones too (README.md).
fn_cos: jsr     angle
        clc                             ; 90 on
        lda     acc
        adc     #90
        sta     acc
        bcc     :+
        inc     acc + 1
:       lda     acc + 1
        beq     sine
        lda     acc
        cmp     #<360
        bcc     sine
        sbc     #<360
        sta     acc
        lda     #0
        sta     acc + 1
        beq     sine
fn_sin: jsr     angle
sine:   lda     #0
        sta     work + 1                ; negative
        lda     acc + 1                 ; 180 to 359: less 180, negative
        bne     :+
        lda     acc
        cmp     #180
        bcc     @half
:       lda     acc
        sec
        sbc     #180
        sta     acc
        dec     work + 1
@half:  lda     acc                     ; 90 to 179: 180 less it
        cmp     #91
        bcc     :+
        lda     #180
        sbc     acc
:       asl     a
        tax
        lda     sines, x
        sta     acc
        lda     sines + 1, x
        sta     acc + 1
        lda     #0
        sta     acc + 2
        sta     acc + 3
        lda     work + 1
        beq     :+
        jsr     neg32
:       jmp     push_acc

; The top value, degrees, made 0 to 359 in acc.
angle:  jsr     pop_acc
        ldx     #3
:       lda     full_turn, x
        sta     arg, x
        dex
        bpl     :-
        jsr     mod32
        lda     acc + 3
        bpl     :+
        jsr     add32                   ; (arg is still 360)
:       rts

; BE Crc16(address, n): CRC-16 with $1021, from 0, the bits highest first (XMODEM's).
fn_crc16:
        jsr     pop_count
        jsr     pop_acc
        lda     #0
        sta     arg                     ; the CRC
        sta     arg + 1
@byte:  lda     count
        ora     count + 1
        beq     @done
        ldx     #to
        jsr     next_from
        eor     arg + 1
        sta     arg + 1
        ldy     #8
@bit:   asl     arg
        rol     arg + 1
        bcc     :+
        lda     arg
        eor     #$21
        sta     arg
        lda     arg + 1
        eor     #$10
        sta     arg + 1
:       dey
        bne     @bit
        lda     count
        bne     :+
        dec     count + 1
:       dec     count
        jmp     @byte
@done:  lda     arg
        ldx     arg + 1
        jmp     push_ax

; BF Secret(address, n, key): the bytes XORed with the key's, the key's from its start again at
; its 0. Done twice, they come back.
fn_secret:
        jsr     pop_acc
        lda     acc
        sta     ends                    ; the key
        lda     acc + 1
        sta     ends + 1
        jsr     pop_count
        jsr     pop_acc
        jsr     key_start
@byte:  lda     count
        ora     count + 1
        beq     @done
        jsr     read_at
        bne     @xor
        jsr     key_start               ; the key's end: its start again
        jsr     read_at
        bne     @xor
        jsr     key_start               ; (no key: nothing changes)
        lda     #0
@xor:   sta     filler
        lda     to
        sta     ptr3
        lda     to + 1
        sta     ptr3 + 1
        ldx     #to
        jsr     next_from
        eor     filler
        jsr     write_at
        lda     count
        bne     :+
        dec     count + 1
:       dec     count
        jmp     @byte
@done:  rts
key_start:
        lda     ends
        sta     ptr2
        lda     ends + 1
        sta     ptr2 + 1
        rts

; The clock chip's register A, in A, kept from the system's interrupts. Keeps X and Y.
clock:  php
        sei
        sta     CLOCK_INDEX
        lda     CLOCK_DATA
        plp
        and     #$FF
        rts

; The clock's tick: 256 a second.
tick:   lda     #CLOCK_TICK
        jmp     clock

; 87 Delay(ms): as many 256ths of a second as there are in ms, to 32767 (README.md: 0 to 3 wait
; none); the CPU slowed meanwhile, as the NC1020's interpreter slows it. Elapsed ticks
; include short interruptions; a whole unsampled 256-tick turn cannot be distinguished.
fn_delay:
        jsr     pop_acc
        lda     acc + 1                 ; ms * 256 / 1000
        and     #$7F
        sta     acc + 2
        lda     acc
        sta     acc + 1
        lda     #0
        sta     acc
        sta     acc + 3
        ldx     #3
:       lda     thousand, x
        sta     arg, x
        dex
        bpl     :-
        jsr     udivide
        lda     acc
        ora     acc + 1
        beq     @done
        jsr     SPEED_LOW
        jsr     tick
        sta     work
@wait:  lda     #0
        sta     WATCHDOG
        jsr     tick
        sta     work + 1                ; the observed tick, even if an interrupt skipped some
        sec
        sbc     work                    ; elapsed ticks, including an 8-bit wrap
        beq     @wait
        ldx     work + 1
        stx     work
        sta     work + 1                ; consume every elapsed tick, not just one change
        ldx     acc + 1
        bne     @subtract
        cmp     acc
        bcs     @full                   ; the deadline passed while execution was suspended
@subtract:
        sec
        lda     acc
        sbc     work + 1
        sta     acc
        lda     acc + 1
        sbc     #0
        sta     acc + 1
        lda     acc
        ora     acc + 1
        bne     @wait
@full:
        jmp     SPEED_FULL
@done:  rts

; BB Getms(): the clock's tick, 0 to 255, 256 a second.
fn_getms:
        jsr     tick
        ldx     #0
        jmp     push_ax

; System.GetTickCount(): the time of day in 256ths of a second (LeeSoft's LavaX gives the PC's
; milliseconds since it started, times 0.256): seconds since midnight and the clock's tick.
tick_count:
        jsr     tick
        sta     work + 4
        jsr     read_clock
        jsr     tick
        cmp     work + 4
        bcc     tick_count              ; the tick went round: a second may have passed
        sta     acc
        lda     time + 4                ; hours * 60 + minutes, then that * 60 + seconds
        ldx     time + 5
        jsr     times60
        lda     work
        ldx     work + 1
        jsr     times60_ax
        lda     work
        clc
        adc     time + 6
        sta     acc + 1
        lda     work + 1
        adc     #0
        sta     acc + 2
        lda     work + 2
        adc     #0
        sta     acc + 3
        jmp     push_acc

; work (3 bytes) = A * 60 + X.
times60:
        stx     work
        ldx     #0
        stx     work + 1
        stx     work + 2
        tay
        beq     @done
@add:   clc
        lda     work
        adc     #60
        sta     work
        bcc     :+
        inc     work + 1
:       dey
        bne     @add
@done:  rts

; work (3 bytes) = (A, X) * 60.
times60_ax:
        sta     work + 5
        stx     work + 6
        lda     #0
        sta     work
        sta     work + 1
        sta     work + 2
        ldy     #60
@add:   clc
        lda     work
        adc     work + 5
        sta     work
        lda     work + 1
        adc     work + 6
        sta     work + 1
        bcc     :+
        inc     work + 2
:       dey
        bne     @add
        rts

; The time from the clock chip into time + 4 to 6, read again if a second passed meanwhile.
read_clock:
        lda     #CLOCK_SECOND
        jsr     clock
        and     #$3F
        sta     time + 6
        lda     #CLOCK_MINUTE
        jsr     clock
        and     #$3F
        sta     time + 5
        lda     #CLOCK_HOUR
        jsr     clock
        and     #$1F
        sta     time + 4
        lda     #CLOCK_SECOND
        jsr     clock
        and     #$3F
        cmp     time + 6
        bne     read_clock
        rts

; C2 GetTime(t): the year, month, day, hour, minute, second and day of the week (0 Sunday) into
; the struct at t: an int and six chars.
fn_gettime:
        jsr     pop_acc
        lda     acc
        sta     ptr3
        lda     acc + 1
        sta     ptr3 + 1
        jsr     read_clock
        clc
        lda     YEAR
        adc     #<1881
        sta     time
        lda     #>1881
        adc     #0
        sta     time + 1
        ldx     MONTH
        inx
        stx     time + 2
        ldx     DAY
        inx
        stx     time + 3
        lda     WEEK_DAY
        sta     time + 7
        ldx     #0
:       lda     time, x
        jsr     write_at
        inx
        cpx     #8
        bne     :-
        rts

; C3 SetTime(t): the clock and the date set from the struct at t (its day of the week worked
; out); not if it is no date from 1881 to 2031 or no time.
fn_settime:
        jsr     pop_acc
        lda     acc
        sta     ptr2
        lda     acc + 1
        sta     ptr2 + 1
        ldx     #0
:       jsr     read_at
        sta     time, x
        inx
        cpx     #7
        bne     :-
        sec                             ; the year from 1881
        lda     time
        sbc     #<1881
        sta     time
        lda     time + 1
        sbc     #>1881
        bne     @no
        lda     time
        cmp     #2031 - 1881 + 1
        bcs     @no
        ldx     time + 2                ; the month
        dex
        cpx     #12
        bcs     @no
        stx     time + 2
        lda     time + 3                ; the day
        beq     @no
        cmp     month_days, x
        bcc     @day
        beq     @day
        cmp     #29                     ; 29 February, in a leap year
        bne     @no
        cpx     #1
        bne     @no
        jsr     leap
        bne     @no
@day:   dec     time + 3
        lda     time + 4
        cmp     #24
        bcs     @no
        lda     time + 5
        cmp     #60
        bcs     @no
        lda     time + 6
        cmp     #60
        bcc     :+
@no:    rts
:       jsr     week_day
        php
        sei
        lda     #CLOCK_CONTROL          ; the alarm off, the clock open, as the system does it
        sta     CLOCK_INDEX
        lda     CLOCK_DATA
        pha
        and     #$FD
        sta     CLOCK_DATA
        lda     #CLOCK_PROTECT
        sta     CLOCK_INDEX
        lda     #0
        sta     CLOCK_DATA
        lda     #CLOCK_HOUR             ; each register's flags kept
        sta     CLOCK_INDEX
        lda     CLOCK_DATA
        and     #$E0
        ora     time + 4
        sta     CLOCK_DATA
        lda     #CLOCK_MINUTE
        sta     CLOCK_INDEX
        lda     CLOCK_DATA
        and     #$C0
        ora     time + 5
        sta     CLOCK_DATA
        lda     #CLOCK_SECOND
        sta     CLOCK_INDEX
        lda     CLOCK_DATA
        and     #$C0
        ora     time + 6
        sta     CLOCK_DATA
        lda     #CLOCK_PROTECT
        sta     CLOCK_INDEX
        lda     #$80
        sta     CLOCK_DATA
        lda     #CLOCK_CONTROL
        sta     CLOCK_INDEX
        pla
        sta     CLOCK_DATA
        lda     time + 4                ; and the system's copies
        sta     HOUR
        lda     time + 5
        sta     MINUTE
        lda     time + 6
        asl     a
        sta     SECOND
        sta     HALF_SECONDS
        lda     time
        sta     YEAR
        lda     time + 2
        sta     MONTH
        lda     time + 3
        sta     DAY
        lda     time + 7
        sta     WEEK_DAY
        plp
        rts

; Z set if the year in time (from 1881) is a leap year: by 4, but 1900.
leap:   lda     time
        cmp     #1900 - 1881
        bne     :+
        lda     #1
        rts
:       clc
        adc     #1                      ; 1881 + 3 = 1884
        and     #3
        rts

; The day of the week of the date in time (the year from 1881, the month and day from 0) into
; time + 7: the days since Saturday 1 January 1881, by 7. A year has 365 days, one more each 4
; years (1884 the first) but 1900.
week_day:
        lda     time                    ; years * 365
        sta     acc
        lda     #0
        sta     acc + 1
        sta     acc + 2
        sta     acc + 3
        sta     arg + 2
        sta     arg + 3
        lda     #<365
        sta     arg
        lda     #>365
        sta     arg + 1
        jsr     mul32
        lda     time                    ; and the leap days before the year
        lsr     a
        lsr     a
        ldx     time
        cpx     #1900 - 1881 + 1
        bcc     :+
        sbc     #1                      ; (carry set) but 1900's
:       jsr     plus_a
        ldx     time + 2                ; the months before
        lda     year_days, x
        jsr     plus_a
        lda     year_days_high, x
        clc
        adc     acc + 1
        sta     acc + 1
        cpx     #2                      ; past February in a leap year
        bcc     :+
        jsr     leap
        bne     :+
        lda     #1
        jsr     plus_a
:       lda     time + 3
        jsr     plus_a
        lda     #6                      ; from a Saturday
        jsr     plus_a
        lda     #7
        sta     arg
        lda     #0
        sta     arg + 1
        jsr     udivide
        lda     work + 4
        sta     time + 7
        rts

; acc plus A (its low two bytes).
plus_a: clc
        adc     acc
        sta     acc
        bcc     :+
        inc     acc + 1
:       rts

; 9A Beep().
fn_beep:
        jmp     BELL

; CB SetGraphMode(mode): the GP160 shows two colours only, mode 1, which it gives for 0 (only
; asking) and 1, and 0 (no such mode) for the grey ones, 4 and 8.
fn_setgraphmode:
        jsr     pop_acc
        jsr     is_zero
        beq     @one
        lda     acc
        cmp     #1
        bne     @no
        ora     acc + 1
        ora     acc + 2
        ora     acc + 3
        cmp     #1
        bne     @no
@one:   jmp     push_one
@no:    jmp     push_zero

; CC SetBgColor(colour), CD SetFgColor(colour), CF Fade(brightness): for grey modes only, so
; nothing here.
fn_colour:
        jmp     pop_acc

; D5 SetPalette(start, n, colours): how many colours it set: none, on two colours.
fn_setpalette:
        jsr     pop_acc
        jsr     pop_acc
        jsr     pop_acc
        jmp     push_zero

        .rodata
UPPER   = $01
LOWER   = $02
DIGIT   = $04
SPACE   = $08
PUNCT   = $10
CNTRL   = $20
HEX     = $40           ; a to f, A to F
BLANK   = $80           ; space and tab

; The classes of the characters 0 to 127.
ctype:
        .repeat 128, c
        .byte   UPPER * (c >= 'A' && c <= 'Z') | LOWER * (c >= 'a' && c <= 'z') | DIGIT * (c >= '0' && c <= '9') | SPACE * ((c >= 9 && c <= 13) || c = ' ') | PUNCT * ((c > ' ' && c < '0') || (c > '9' && c < 'A') || (c > 'Z' && c < 'a') || (c > 'z' && c < 127)) | CNTRL * (c < ' ' || c = 127) | HEX * ((c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F')) | BLANK * (c = ' ' || c = 9)
        .endrepeat

; fn_class's tests, 9B to A5 (9F and A1 have their own).
classes:
        .byte   UPPER | LOWER | DIGIT, UPPER | LOWER, CNTRL, DIGIT, 0, LOWER, 0, PUNCT, SPACE
        .byte   UPPER, DIGIT | HEX

multiplier:     .dword  $015A4E35
full_turn:      .dword  360
thousand:       .dword  1000

; 1024 times the sine of 0 to 90 degrees, rounded.
sines:  .word   0, 18, 36, 54, 71, 89, 107, 125, 143, 160, 178, 195, 213, 230, 248, 265, 282
        .word   299, 316, 333, 350, 367, 384, 400, 416, 433, 449, 465, 481, 496, 512, 527, 543
        .word   558, 573, 587, 602, 616, 630, 644, 658, 672, 685, 698, 711, 724, 737, 749, 761
        .word   773, 784, 796, 807, 818, 828, 839, 849, 859, 868, 878, 887, 896, 904, 912, 920
        .word   928, 935, 943, 949, 956, 962, 968, 974, 979, 984, 989, 994, 998, 1002, 1005
        .word   1008, 1011, 1014, 1016, 1018, 1020, 1022, 1023, 1023, 1024, 1024

; The days of each month, and the days of the year before each (no leap day).
month_days:
        .byte   31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31
year_days:
        .byte   <0, <31, <59, <90, <120, <151, <181, <212, <243, <273, <304, <334
year_days_high:
        .byte   >0, >31, >59, >90, >120, >151, >181, >212, >243, >273, >304, >334
