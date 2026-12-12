; D0 Exec(path, param, flags): run a child and return its exit status. Caller RAM goes to an
; append-only snapshot in /LAVA; no program RAM is reserved for the child. param is the child's
; command line (a string, at most 255 bytes kept; 0 for none), which D6 GetCommandLine gives it:
; it follows the snapshot, so restoring the caller stops before it. Eight nested children are
; allowed. flags bit 7 prevents a child from calling Exec.
        .setcpu "6502"
        .include "gp160.inc"
        .include "vm.inc"
.global read_at, write_at, pop_byte
.global fn_exec, exec_depth, exec_return, exec_init, walk, fn_getcommandline
.global machine, reset_machine, LIST_BUFFER, load_named_program
.global ime_close, here

CTX = $CE40                    ; the 128 bytes after GetWord's saved screen and text
FILE_LOCATE = $03              ; the place in FB_POS
FILE_SIZE   = $0C              ; an open file's length into FB_POS
FB_POS      = FILE_BLOCK + $11 ; 3
LINE        = 256              ; the command line's bytes after a snapshot, the last always 0
exec_param  = CTX + 42         ; 2: the command line's address, 0 for none
        .bss
exec_depth: .res 1
exec_lock:  .res 1
exec_flags: .res 1
exec_id:    .res 2
exec_addr:  .res 2
exec_left:  .res 2
exec_chunk: .res 1
exec_op:    .res 1              ; FILE_READ or FILE_WRITE
exec_status:.res 4

        .code
exec_init:
        lda     #0
        sta     exec_depth
        sta     exec_lock
        rts
fn_exec:
        jsr     ime_close
        jsr     pop_byte
        sta     exec_flags
        jsr     pop_acc                 ; the command line
        lda     acc
        sta     exec_param
        lda     acc + 1
        sta     exec_param + 1
        lda     exec_lock
        bmi     @reject
        lda     exec_depth
        cmp     #8
        bcs     @reject
        ldx     #5
:       lda     FOLDER, x
        sta     CTX + 14, x
        dex
        bpl     :-
        jsr     walk
        bcs     @bad_path
        ldx     #5
:       lda     FOLDER, x
        sta     CTX + 20, x
        dex
        bpl     :-
        ldx     #15
:       lda     FB_NAME, x
        sta     CTX + 26, x
        dex
        bpl     :-
        jmp     exec_save
@bad_path:
        jsr     caller_folder
        jmp     push_error
@reject:
        jsr     pop_acc                 ; discard the path
push_error:
        lda     #$FF
        sta     acc
        sta     acc + 1
        sta     acc + 2
        sta     acc + 3
        jmp     push_acc

exec_save:
        ; Preserve only our zero-page registers, not the firmware's changing state.
        ldx     #3
:       lda     pcl, x
        sta     CTX, x
        dex
        bpl     :-
        lda     frame
        sta     CTX + 4
        lda     frame + 1
        sta     CTX + 5
        ldx     #5
:       lda     result, x
        sta     CTX + 6, x
        dex
        bpl     :-
        tsx
        inx
        inx                             ; discard machine's call of fn_exec on resuming
        stx     CTX + 12
        sys     CLOSE_ALL, FILES
        jsr     files_reset
        jsr     snapshot_name
        sys     $0B, FILES              ; delete the previous snapshot at this nesting level
        lda     #$F9
        sta     FB_TYPE
        lda     #$DF
        sta     FB_TYPE + 1
        lda     #FB_NEW
        sta     FB_FLAGS
        sys     FILE_CREATE, FILES
        bcc     :+
        jsr     caller_folder
        jmp     push_error
:       jsr     keep_id
        lda     #FILE_WRITE
        sta     exec_op
        lda     #<CTX
        ldx     #>CTX
        ldy     #64
        jsr     short_region
        jsr     snapshot_regions
        jsr     line_out
        jsr     select_snapshot
        sys     FILE_CLOSE, FILES
        ; The caller snapshot is complete. Its slot table is now safe to replace.
        inc     exec_depth
        ldx     #5
:       lda     CTX + 20, x
        sta     FOLDER, x
        dex
        bpl     :-
        ldx     #15
:       lda     CTX + 26, x
        sta     FB_NAME, x
        dex
        bpl     :-
        jsr     load_named_program
        bcc     @run
        lda     #$FF
        sta     exec_status
        sta     exec_status + 1
        sta     exec_status + 2
        sta     exec_status + 3
        jmp     exec_restore
@run:   lda     exec_flags
        sta     exec_lock
        jsr     reset_machine
        jmp     machine

; A child ended with acc as its status. Normal end supplies zero (machine.s).
exec_return:
        ldx     #3
:       lda     acc, x
        sta     exec_status, x
        dex
        bpl     :-
exec_restore:
        sys     CLOSE_ALL, FILES
        dec     exec_depth
        jsr     snapshot_name
        lda     #0
        sta     FB_MODE
        sys     FILE_OPEN, FILES
        bcc     :+
        jmp     finish                  ; an unreadable snapshot cannot resume a caller
:       jsr     keep_id
        lda     #FILE_READ
        sta     exec_op
        lda     #<CTX
        ldx     #>CTX
        ldy     #64
        jsr     short_region
        jsr     snapshot_regions
        jsr     select_snapshot
        sys     FILE_CLOSE, FILES
        jsr     caller_folder
        ldx     #3
:       lda     exec_status, x
        sta     CTX + 60, x
        dex
        bpl     :-
        ; Snapshot variables were read into the IME scratch area. Restore them after the final file call.
        ldx     #0
:       lda     IME_SAVE, x
        sta     VARS, x
        inx
        bne     :-
        ldx     #31
:       lda     IME_SAVE + 256, x
        sta     VARS + 256, x
        dex
        bpl     :-
        ldx     #3
:       lda     CTX, x
        sta     pcl, x
        dex
        bpl     :-
        lda     CTX + 4
        sta     frame
        lda     CTX + 5
        sta     frame + 1
        ldx     #5
:       lda     CTX + 6, x
        sta     result, x
        dex
        bpl     :-
        ldx     #3
:       lda     CTX + 60, x
        sta     acc, x
        dex
        bpl     :-
        ldx     CTX + 12
        txs
        jsr     push_acc
        jsr     cache_reset             ; the cache's RAM was the child's, and scratch: afresh
        jsr     SPEED_FULL
        jmp     machine

; The command line at exec_param after the snapshot: LINE bytes, 0 from its end on (all 0 for
; none), the last 0 whatever it is.
line_out:
        lda     exec_param
        sta     ptr2
        ora     exec_param + 1
        sta     exec_left               ; 0: the line has ended, or there is none
        lda     exec_param + 1
        sta     ptr2 + 1
        lda     #LINE / 64
        sta     exec_left + 1           ; chunks of 64 to go
@chunk: ldx     #0
@byte:  lda     exec_left
        beq     @put
        jsr     read_at
        cmp     #0
        bne     :+
        sta     exec_left
:       cpx     #63                     ; the very last byte 0
        bne     @put
        ldy     exec_left + 1
        dey
        bne     @put
        lda     #0
@put:   sta     BOUNCE, x
        inx
        cpx     #64
        bne     @byte
        lda     #64
        sta     exec_chunk
        jsr     select_snapshot
        sys     FILE_WRITE, FILES
        bcc     :+
        jmp     snapshot_failed
:       dec     exec_left + 1
        bne     @chunk
        rts

; D6 GetCommandLine(line): the command line Exec gave this program into line, "" if it was
; started from the list: read from the end of the caller's snapshot, the folder kept.
fn_getcommandline:
        jsr     pop_acc
        lda     acc
        sta     ptr3
        lda     acc + 1
        sta     ptr3 + 1
        lda     #1
        sta     exec_left               ; 0 once the line's end is written
        lda     exec_depth
        bne     :+
        jmp     @end
:       ldx     #5
:       lda     FOLDER, x
        sta     here, x
        dex
        bpl     :-
        dec     exec_depth              ; the caller's snapshot
        jsr     snapshot_name
        inc     exec_depth
        lda     #0
        sta     FB_MODE
        sys     FILE_OPEN, FILES
        bcs     @back
        sys     FILE_SIZE, FILES
        bcs     @close
        sec                             ; LINE bytes from the end
        lda     FB_POS + 1
        sbc     #>LINE
        sta     FB_POS + 1
        lda     FB_POS + 2
        sbc     #0
        sta     FB_POS + 2
        bcc     @close
        sys     FILE_LOCATE, FILES
        bcs     @close
        lda     #LINE / 64
        sta     exec_left + 1
@chunk: lda     #<BOUNCE
        sta     FB_BUFFER
        lda     #>BOUNCE
        sta     FB_BUFFER + 1
        lda     #64
        sta     FB_LENGTH
        lda     #0
        sta     FB_LENGTH + 1
        sys     FILE_READ, FILES
        bcs     @close
        ldx     #0
@byte:  lda     exec_left
        beq     :+
        lda     BOUNCE, x
        sta     exec_left
        jsr     write_at
:       inx
        cpx     #64
        bne     @byte
        dec     exec_left + 1
        bne     @chunk
@close: sys     FILE_CLOSE, FILES
@back:  ldx     #5
:       lda     here, x
        sta     FOLDER, x
        dex
        bpl     :-
@end:   lda     exec_left               ; not ended (none, or unreadable): ""
        beq     :+
        lda     #0
        jsr     write_at
:       jmp     SPEED_FULL

caller_folder:
        ldx     #5
:       lda     CTX + 14, x
        sta     FOLDER, x
        dex
        bpl     :-
        rts
snapshot_name:
        jsr     open_folder
        ldx     #15
:       lda     snapshot, x
        sta     FB_NAME, x
        dex
        bpl     :-
        lda     exec_depth
        clc
        adc     #'0'
        sta     FB_NAME + 4
        rts
snapshot: .byte "exec0.sav       "
keep_id:
        lda     FB_ID
        sta     exec_id
        lda     FB_ID + 1
        sta     exec_id + 1
        rts
select_snapshot:
        lda     exec_id
        sta     FB_ID
        lda     exec_id + 1
        sta     FB_ID + 1
        lda     #<BOUNCE
        sta     FB_BUFFER
        lda     #>BOUNCE
        sta     FB_BUFFER + 1
        lda     exec_chunk
        sta     FB_LENGTH
        lda     #0
        sta     FB_LENGTH + 1
        rts

; normal RAM, RAMB, window-1 RAM except variables, then variables last.
snapshot_regions:
        lda     #$00
        ldx     #$20
        ldy     #$20
        jsr     pages_region
        lda     #$00
        ldx     #$40
        ldy     #$20
        jsr     pages_region
        lda     #$00
        ldx     #$60
        ldy     #$1C
        jsr     pages_region
        lda     #$20
        ldx     #$7D
        sta     exec_addr
        stx     exec_addr + 1
        lda     #$E0
        sta     exec_left
        lda     #2
        sta     exec_left + 1
        jsr     transfer
        lda     #0
        ldx     #$7C
        ldy     exec_op
        cpy     #FILE_WRITE
        beq     :+
        lda     #<(IME_SAVE + W1_LAVA)
        ldx     #>(IME_SAVE + W1_LAVA)
:       sta     exec_addr
        stx     exec_addr + 1
        lda     #$20
        sta     exec_left
        lda     #1
        sta     exec_left + 1
        jmp     transfer
pages_region:
        sta     exec_addr
        stx     exec_addr + 1
        sty     exec_left + 1
        lda     #0
        sta     exec_left
        jmp     transfer
short_region:
        sta     exec_addr
        stx     exec_addr + 1
        sty     exec_left
        lda     #0
        sta     exec_left + 1
transfer:
@chunk: lda     exec_left
        ora     exec_left + 1
        bne     :+
        rts
:       lda     #64
        ldx     exec_left + 1
        bne     :+
        cmp     exec_left
        bcc     :+
        lda     exec_left
:       sta     exec_chunk
        jsr     select_snapshot
        lda     exec_op
        cmp     #FILE_READ
        bne     @write
        sys     FILE_READ, FILES
        bcs     @fail
        lda     exec_addr
        sta     ptr3
        lda     exec_addr + 1
        sta     ptr3 + 1
        ldx     #0
:       lda     BOUNCE, x
        jsr     write_at
        inx
        cpx     exec_chunk
        bne     :-
        jmp     @next
@write: lda     exec_addr
        sta     ptr2
        lda     exec_addr + 1
        sta     ptr2 + 1
        ldx     #0
:       jsr     read_at
        sta     BOUNCE, x
        inx
        cpx     exec_chunk
        bne     :-
        sys     FILE_WRITE, FILES
        bcs     @fail
@next:  clc
        lda     exec_addr
        adc     exec_chunk
        sta     exec_addr
        bcc     :+
        inc     exec_addr + 1
:       sec
        lda     exec_left
        sbc     exec_chunk
        sta     exec_left
        lda     exec_left + 1
        sbc     #0
        sta     exec_left + 1
        lda     #0
        sta     WATCHDOG
        sta     IDLE_COUNT
        jmp     @chunk
@done:  rts
@fail:
snapshot_failed:
        lda     #0                      ; leave safely if a snapshot write/read failed
        sta     exec_depth
        jmp     finish
