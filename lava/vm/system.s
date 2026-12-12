; LAVA 3.0's System: one function, D3, whose first value (pushed last) picks one of many, as
; yan's compiler writes System.Name(...) and LeeSoft's LavaX runs it. What each takes and gives
; is in the table below. The GP160 has no serial port for programs, none of the TC800's sound,
; and no pinyin table to look up: those give 0 (or "ended", so a program waiting on a sound goes
; on). The ones it can do: the extended FindFile and GetFileNum, the tick count, a picture's
; decoding (FlmDecode) and a file's attributes.
        .setcpu "6502"
        .include "gp160.inc"
        .include "vm.inc"

.global fn_system
.global pop_acc, push_acc, push_ax, read_at, write_at, true32, false32
.global find_names, count_names, f_stride, f_write, tick_count, file_attributes

; For each System function: how many values it takes, and what it gives.
NONE    = $00           ; nothing
ZERO    = $40           ; 0
ENDED   = $80           ; -1 (true)
OWN     = $C0           ; its own routine's (in owns, by number)

        .code
; D3 System(..., n).
fn_system:
        jsr     pop_acc
        lda     acc + 1
        ora     acc + 2
        ora     acc + 3
        bne     @other
        ldx     acc
        cpx     #SYSTEM_COUNT
        bcs     @other
        lda     takes, x
        cmp     #OWN
        bcs     @own
        pha
        and     #$0F                    ; the values it takes, gone
        tay
        beq     @give
:       jsr     pop_acc
        dey
        bne     :-
@give:  pla
        and     #$C0
        beq     @done
        bmi     :+
        jsr     false32
        jmp     push_acc
:       jsr     true32
        jmp     push_acc
@done:  rts
@other: jsr     false32                 ; one the GP160 doesn't know: 0, as LeeSoft's gives
        jmp     push_acc
@own:   and     #$0F
        asl     a
        tax
        lda     owns + 1, x
        pha
        lda     owns, x
        pha
        rts

owns:   .word   flm_decode - 1, find_file_ex - 1, file_num_ex - 1, tick_count - 1, file_attributes - 1

; 1D FindFileEx(from, n, names, length, extensions): FindFile's, but length bytes a name (the name,
; 0s after it, the last byte left as it is), and of the entries the extensions take only.
find_file_ex:
        jsr     filter
        jsr     pop_acc
        lda     acc + 1
        ora     acc + 2
        ora     acc + 3
        beq     :+
        lda     #255
        sta     acc
:       lda     acc
        sta     f_stride
        beq     :+
        sec
        sbc     #1
:       sta     f_write
        jmp     find_names

; 1E GetFileNumEx(path, extensions): GetFileNum's, of the entries the extensions take only.
file_num_ex:
        jsr     filter
        jmp     count_names

; The filter's address, from the stack, into arg.
filter: jsr     pop_acc
        lda     acc
        sta     arg
        lda     acc + 1
        sta     arg + 1
        rts

; 0F FlmDecode(from, to): a picture packed by LeeSoft's tools unpacked: its first two bytes its
; length (13 bits, the two included) and its kind (the top 3). Kind 0 is the bytes as they are;
; kind 1 runs, each a byte whose top two bits say what and whose low 6 how many (0 for 64): 0s,
; $FFs, that many bytes, or one byte that many times; kind 2 the same runs added to what is at
; to already (to step over, take 1 from, or add bytes to).
FLM_END  = work         ; 2: where the packed bytes end
FLM_KIND = work + 2
FLM_RUN  = work + 3     ; the run's bytes to go
FLM_WHAT = work + 4     ; its top two bits
FLM_BYTE = work + 5
flm_decode:
        jsr     pop_acc                 ; to
        lda     acc
        sta     ptr3
        lda     acc + 1
        sta     ptr3 + 1
        jsr     pop_acc                 ; from
        lda     acc
        sta     ptr2
        lda     acc + 1
        sta     ptr2 + 1
        jsr     read_at                 ; the length and kind
        sta     FLM_END
        jsr     read_at
        tax
        and     #$1F
        sta     FLM_END + 1
        txa
        lsr     a
        lsr     a
        lsr     a
        lsr     a
        lsr     a
        sta     FLM_KIND
        sec                             ; where it ends: from, its length on (from has moved 2)
        lda     ptr2
        sbc     #2
        tax
        lda     ptr2 + 1
        sbc     #0
        tay
        txa
        clc
        adc     FLM_END
        sta     FLM_END
        tya
        adc     FLM_END + 1
        sta     FLM_END + 1
        lda     FLM_KIND
        bne     @runs
@copy:  jsr     ended                   ; kind 0: the bytes up to the end
        bcs     @done
        jsr     read_at
        jsr     write_at
        jmp     @copy
@runs:  cmp     #3
        bcs     @done                   ; no other kind is known
@run:   jsr     ended
        bcs     @done
        jsr     read_at
        tax
        and     #$C0
        sta     FLM_WHAT
        txa
        and     #$3F
        bne     :+
        lda     #64
:       sta     FLM_RUN
        lda     FLM_WHAT
        cmp     #$C0
        bne     @each
        jsr     read_at                 ; one byte, that many times
        sta     FLM_BYTE
@each:  lda     FLM_WHAT
        beq     @zero
        cmp     #$40
        beq     @ff
        cmp     #$80
        beq     @bytes
        lda     FLM_BYTE
        jmp     @put
@zero:  lda     FLM_KIND                ; kind 2: 0 is a step over
        cmp     #2
        beq     @step
        lda     #0
        beq     @put
@ff:    lda     #$FF
        bne     @put
@bytes: jsr     read_at
@put:   ldx     FLM_KIND
        cpx     #2
        bne     :+
        jsr     add_there               ; kind 2: added to what is there
:       jsr     write_at
@more:  dec     FLM_RUN
        bne     @each
        beq     @run
@step:  inc     ptr3
        bne     @more
        inc     ptr3 + 1
        bne     @more
@done:  jsr     false32
        jmp     push_acc

; Carry set if the packed bytes are all read (ptr2 at FLM_END or past it).
ended:  lda     ptr2
        cmp     FLM_END
        lda     ptr2 + 1
        sbc     FLM_END + 1
        rts

; A plus the byte at ptr3 (which stays), in A.
add_there:
        sta     FLM_BYTE + 1
        lda     ptr2
        pha
        lda     ptr2 + 1
        pha
        lda     ptr3
        sta     ptr2
        lda     ptr3 + 1
        sta     ptr2 + 1
        jsr     read_at
        clc
        adc     FLM_BYTE + 1
        sta     FLM_BYTE + 1
        pla
        sta     ptr2 + 1
        pla
        sta     ptr2
        lda     FLM_BYTE + 1
        rts

        .rodata
; What each takes and gives, by number (yan's names; 21 is LeeSoft's).
takes:  .byte   ZERO                    ; 00 GetPID
        .byte   NONE + 1                ; 01 SetBrightness(n)
        .byte   ZERO                    ; 02 GetBrightness
        .byte   NONE                    ; 03 ComOpen
        .byte   NONE                    ; 04 ComClose
        .byte   ZERO                    ; 05 ComWaitReady
        .byte   ZERO + 1                ; 06 ComSetTimer(n)
        .byte   ENDED                   ; 07 ComGetc: -1, no byte
        .byte   ZERO + 1                ; 08 ComPutc(byte)
        .byte   ZERO + 2                ; 09 ComRead(size, buffer)
        .byte   ZERO + 2                ; 0A ComWrite(size, buffer)
        .byte   ZERO + 2                ; 0B ComXor(size, buffer)
        .byte   ZERO + 3                ; 0C RamRead(...)
        .byte   ZERO                    ; 0D DiskReclaim
        .byte   ZERO                    ; 0E DiskCheck
        .byte   OWN + 0                 ; 0F FlmDecode(from, to)
        .byte   ZERO + 2                ; 10 SndPlay(...)
        .byte   ZERO                    ; 11 SndOpen
        .byte   ZERO                    ; 12 SndClose
        .byte   ENDED                   ; 13 SndIfEnd: ended
        .byte   ZERO + 3                ; 14 PY2GB(page, spelling, word): none found
        .byte   ZERO + 3                ; 15 SndPlayFile(...)
        .byte   ZERO + 1                ; 16 SndSetVolume(n)
        .byte   ZERO                    ; 17 SndGetVolume
        .byte   ZERO                    ; 18 SndStop
        .byte   ZERO                    ; 19 SndPause
        .byte   ZERO                    ; 1A SndResume
        .byte   ZERO                    ; 1B SndGetPlay
        .byte   ZERO                    ; 1C Idle
        .byte   OWN + 1                 ; 1D FindFileEx(from, n, names, length, extensions)
        .byte   OWN + 2                 ; 1E GetFileNumEx(path, extensions)
        .byte   OWN + 3                 ; 1F GetTickCount
        .byte   ZERO + 2                ; 20 PeekMessage(message, take): none waiting
        .byte   OWN + 4                 ; 21 GetFileAttributes(path, buffer)
SYSTEM_COUNT = * - takes
