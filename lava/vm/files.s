; Files (step 6 of PLAN.md), as the NC1020's interpreter has them: fopen, fclose, fread, fwrite,
; fseek, ftell, feof, rewind, getc, putc, MakeDir, DeleteFile, ChDir, FileList. Up to three files
; open at once, their handles 128-130; each keeps its file's number, length and place, and the
; number goes back into the system's file block before each call (the system keeps each open
; file's place). A path's folders are entered on the way to its last name, from the top folder
; if it starts with /. The system's file calls reach only RAM below $4000 that is not the second
; bank: memory elsewhere goes through a small buffer at $0F00.
        .setcpu "6502"
        .include "gp160.inc"
        .include "vm.inc"

.global fn_fopen, fn_fclose, fn_fread, fn_fwrite, fn_fseek, fn_ftell, fn_feof, fn_rewind
.global fn_getc, fn_putc, fn_makedir, fn_deletefile, fn_chdir, fn_filelist, files_reset
.global pop_byte, true32, false32, read_at, write_at, choose_file
.global walk, here, push_ax
.global fn_findfile, fn_getfilenum, entry_count, read_entry, LIST_BUFFER
.global fn_setlist, list_set, list_chosen, list_top, find_names, count_names, f_stride, f_write
.global file_attributes

FILE_LOCATE = $03               ; the place in FB_POS
FILE_DELETE = $0B               ; the name at FB_NAME; carry set on failure
FILE_SIZE   = $0C               ; an open file's length into FB_POS; carry set if there is none
FB_POS      = FILE_BLOCK + $11  ; 3
FILES_OPEN  = 3
PATH        = IME_SAVE          ; a path being walked (not while GetWord runs)
FILE_TYPE   = $DFF9             ; the type the files LAVA makes have

        .bss
open:       .res FILES_OPEN     ; the mode a handle was opened with, 0 for none
file_lo:    .res FILES_OPEN     ; the file's number, for the system
file_hi:    .res FILES_OPEN
length:     .res 4 * FILES_OPEN
place:      .res 4 * FILES_OPEN
handle:     .res 1              ; the one being used, 0-2
moving:     .res 2              ; fread's and fwrite's bytes to go
moved:      .res 2              ; and gone
f_mode:     .res 1              ; what lives across the system's calls (they use $80-$9F)
f_op:       .res 1
f_index:    .res 1
f_chunk:    .res 1
f_offset:   .res 4
f_entry:    .res 1              ; FindFile's and GetFileNum's: the system's entry next
f_stride:   .res 1              ; FindFile's: a name's bytes, and those of them written
f_write:    .res 1
here:       .res 6              ; GetFileNum's and GetCommandLine's: the folder the program is in
list_set:   .res 1              ; SetList's: bit 7 for FileList to open where the list was left,
list_chosen: .res 1             ; on this entry,
list_top:   .res 1              ; with this one first

        .code
; A fresh start for a program: no file open.
files_reset:
        lda     #0
        sta     list_set
        ldx     #FILES_OPEN - 1
:       sta     open, x
        dex
        bpl     :-
        rts

; CE SetList(place, set): where FileList's list is, place's low 16 bits the entry chosen + 1 (..
; being entry 0) and its high ones the first shown (a place of 0 leaves it); with bit 7 of set,
; FileList opens there, and where it was left, rather than at the top (LeeSoft's LavaX does so).
fn_setlist:
        jsr     pop_acc
        lda     acc
        sta     list_set
        jsr     pop_acc
        lda     acc
        ora     acc + 1
        ora     acc + 2
        ora     acc + 3
        beq     @done
        lda     acc + 2                 ; the first shown
        ldx     acc + 3
        beq     :+
        lda     #255
:       sta     list_top
        lda     acc                     ; the entry chosen
        sec
        sbc     #1
        tax
        lda     acc + 1
        sbc     #0
        beq     :+
        ldx     #255                    ; past 255, or 0 (none: the top)
        bcs     :+
        ldx     #0
:       stx     list_chosen
@done:  rts

; The handle on top: carry clear if it is an open file's, which is made the system's (handle,
; X = handle * 4); carry set if not.
select: jsr     pop_byte
        cmp     #$80
        bcc     @no
        cmp     #$80 + FILES_OPEN
        bcs     @no
        and     #$7F
        tax
        lda     open, x
        beq     @no
        stx     handle
        lda     file_lo, x
        sta     FB_ID
        lda     file_hi, x
        sta     FB_ID + 1
        txa
        asl     a
        asl     a
        tax
        clc
        rts
@no:    sec
        rts

push_true:
        jsr     true32
        jmp     push_acc
push_false:
        jsr     false32
        jmp     push_acc

; The path at the LAVA address on top walked: from the top folder if it starts with /, into
; each folder before its last name, which is left in FB_NAME. Carry set for a missing folder,
; a component over 16 bytes or a path over 63 bytes. Validate before changing folders.
walk:   jsr     pop_acc
        lda     acc
        sta     ptr2
        lda     acc + 1
        sta     ptr2 + 1
        ldx     #0                      ; the path into PATH, ended by 0 (at most 63 bytes)
        ldy     #0                      ; bytes in this component
@copy:  jsr     read_at
        sta     PATH, x
        beq     @copied
        cmp     #'/'
        beq     @slash
        iny
        cpy     #17
        bcs     @invalid
        bcc     @more
@slash: ldy     #0
@more:
        inx
        cpx     #63
        bcc     @copy
        jsr     read_at                 ; exactly 63 bytes are valid only if followed by 0
        bne     @invalid
        sta     PATH, x
@copied:
        ldx     #0
        lda     PATH
        cmp     #'/'
        bne     @name
        sys     DIR_ROOT, FILES
        ldx     #1
@name:  ldy     #0                      ; a name, padded with spaces
@char:  lda     PATH, x
        beq     @end
        cmp     #'/'
        beq     @end
        cpy     #16
        bcs     :+
        sta     FB_NAME, y
        iny
:       inx
        bne     @char
@end:   pha
        lda     #' '
:       cpy     #16
        bcs     :+
        sta     FB_NAME, y
        iny
        bne     :-
:       pla
        beq     @done                   ; the last name
        inx                             ; a folder: in
        txa
        pha
        jsr     enter
        pla
        tax
        bcc     @name
        rts
@done:  clc
        rts
@invalid:
        sec
        rts

; Into the folder named at FB_NAME: up for .., nowhere for . or no name (the system knows
; neither); carry set if there is none.
enter:  ldx     #0
        lda     FB_NAME
        cmp     #' '
        beq     @rest
        cmp     #'.'
        bne     @in
        inx
        lda     FB_NAME + 1
        cmp     #'.'
        bne     @rest
        inx
@rest:  lda     FB_NAME, x              ; the rest spaces
        cmp     #' '
        bne     @in
        inx
        cpx     #16
        bne     @rest
        lda     FB_NAME + 1
        cmp     #'.'
        bne     @here
        sys     DIR_UP, FILES
        rts
@here:  clc
        rts
@in:    sys     DIR_ENTER, FILES
        rts

; C0 ChDir(path): into the folder; whether it is there.
fn_chdir:
        jsr     walk
        bcs     push_false_
        jsr     enter
        bcs     push_false_
        jmp     push_true
push_false_:
        jmp     push_false

; B9 MakeDir(path): the folder made; whether it could be.
fn_makedir:
        jsr     walk
        bcs     push_false_
        lda     #$F0
        sta     FB_TYPE
        lda     #$FF
        sta     FB_TYPE + 1
        lda     #FB_NEW
        sta     FB_FLAGS
        sys     FILE_CREATE, FILES
        bcs     push_false_
        jmp     push_true

; BA DeleteFile(path): whether it could be deleted.
fn_deletefile:
        jsr     walk
        bcs     push_false_
        sys     FILE_DELETE, FILES
        bcs     push_false_
        jmp     push_true

; AE fopen(name, mode): a handle, or 0. The modes as the NC1020's interpreter numbers them: r 1,
; rb 2, r+ 3, r+b 4, w 5, wb 6, w+ 7, w+b 8, a 9, ab 10, a+ 11, a+b 12. w makes the file afresh
; (the old one deleted), a goes to its end.
fn_fopen:
        jsr     pop_acc                 ; the mode
        lda     acc
        sta     ptr2
        lda     acc + 1
        sta     ptr2 + 1
        jsr     mode
        sta     f_mode
        jsr     walk
        bcs     @fail
        lda     f_mode
        beq     @fail
        ldx     #0                      ; a free handle
:       lda     open, x
        beq     :+
        inx
        cpx     #FILES_OPEN
        bcc     :-
@fail:  jmp     push_false
:       stx     handle
        lda     f_mode
        cmp     #5
        bcc     @open
        cmp     #9
        bcs     @open
        sys     FILE_DELETE, FILES      ; w: afresh
        lda     #<FILE_TYPE
        sta     FB_TYPE
        lda     #>FILE_TYPE
        sta     FB_TYPE + 1
        lda     #FB_NEW
        sta     FB_FLAGS
        sys     FILE_CREATE, FILES      ; (made, it is open)
        jmp     @opened
@open:  ldx     #0                      ; the system opens to read (0) or to write (1),
        cmp     #9                      ; never both: to write only for a and ab, which
        beq     :+                      ; can't read
        cmp     #10
        bne     :++
:       inx
:       stx     FB_MODE
        sys     FILE_OPEN, FILES
@opened:
        bcs     @fail
        ldx     handle
        lda     f_mode
        sta     open, x
        lda     FB_ID
        sta     file_lo, x
        lda     FB_ID + 1
        sta     file_hi, x
        sys     FILE_SIZE, FILES
        bcc     :+
        lda     #0
        sta     FB_POS
        sta     FB_POS + 1
        sta     FB_POS + 2
:       lda     handle
        asl     a
        asl     a
        tax
        lda     FB_POS
        sta     length, x
        lda     FB_POS + 1
        sta     length + 1, x
        lda     FB_POS + 2
        sta     length + 2, x
        lda     #0
        sta     length + 3, x
        sta     place, x
        sta     place + 1, x
        sta     place + 2, x
        sta     place + 3, x
        ldy     handle
        lda     open, y
        cmp     #9
        bcc     @handle
        lda     length, x               ; a: at the end
        sta     place, x
        sta     f_offset
        lda     length + 1, x
        sta     place + 1, x
        sta     f_offset + 1
        lda     length + 2, x
        sta     place + 2, x
        sta     f_offset + 2
        stx     f_index
        jsr     locate
@handle:
        lda     handle
        ora     #$80
        sta     acc
        lda     #0
        sta     acc + 1
        sta     acc + 2
        sta     acc + 3
        jmp     push_acc

; The system's place set to f_offset (3 bytes) of the file of handle f_index/4; carry set if it
; can't be. A file opened to read can't have its place at the end itself: there it is set on the
; last byte, which is read. One opened to write (a, ab) can.
locate: ldx     f_index
        lda     f_offset
        cmp     length, x
        bne     @set
        lda     f_offset + 1
        cmp     length + 1, x
        bne     @set
        lda     f_offset + 2
        cmp     length + 2, x
        bne     @set
        ora     f_offset + 1
        ora     f_offset
        beq     @empty                  ; an empty file is already at 0; firmware cannot locate EOF
        ldy     handle
        lda     open, y
        cmp     #9
        beq     @set                    ; opened to write (a, ab): the end itself
        cmp     #10
        beq     @set
        sec                             ; the last byte, then read it
        lda     f_offset
        sbc     #1
        sta     FB_POS
        lda     f_offset + 1
        sbc     #0
        sta     FB_POS + 1
        lda     f_offset + 2
        sbc     #0
        sta     FB_POS + 2
        sys     FILE_LOCATE, FILES
        bcs     @done
        jsr     one_byte
        sys     FILE_READ, FILES
@done:  rts
@empty: clc
        rts
@set:   lda     f_offset
        sta     FB_POS
        lda     f_offset + 1
        sta     FB_POS + 1
        lda     f_offset + 2
        sta     FB_POS + 2
        sys     FILE_LOCATE, FILES
        rts

; The mode string at ptr2: its number (see fopen), 0 if it is none.
mode:   jsr     read_at
        ldx     #0
        cmp     #'r'
        beq     @base
        ldx     #4
        cmp     #'w'
        beq     @base
        ldx     #8
        cmp     #'a'
        beq     @base
        lda     #0
        rts
@base:  stx     work + 9                ; then b, +, both (in either order), or neither
        lda     #0
        sta     work + 10               ; b
        sta     work + 11               ; +
@more:  jsr     read_at
        beq     @end
        cmp     #'b'
        bne     :+
        inc     work + 10
        bne     @more
:       cmp     #'+'
        bne     @none
        inc     work + 11
        bne     @more
@end:   lda     work + 9
        clc
        adc     #1
        ldx     work + 10
        beq     :+
        clc
        adc     #1
:       ldx     work + 11
        beq     :+
        clc
        adc     #2
:       rts
@none:  lda     #0
        rts

; AF fclose(fp).
fn_fclose:
        jsr     select
        bcs     :+
        ldx     handle
        lda     #0
        sta     open, x
        sys     FILE_CLOSE, FILES
:       rts

; Carry clear if the handle's file may be read (not w, wb, a, ab), and its place is before its
; end; X = handle * 4 kept.
readable:
        ldy     handle
        lda     open, y
        cmp     #5
        beq     @no
        cmp     #6
        beq     @no
        cmp     #9
        beq     @no
        cmp     #10
        beq     @no
        jsr     at_end
        rts
@no:    sec
        rts

; Carry clear if the handle's file may be written: made afresh (w, wb, w+, w+b) or opened to add
; to (a, ab). The system opens a file to read or to write, not both, and r+ and a+ must read:
; bytes written to one of them would not reach the file. Keeps X.
writable:
        ldy     handle
        lda     open, y
        cmp     #5
        bcc     @no
        cmp     #11
        rts
@no:    sec
        rts

; Carry set if the place of handle X/4 is at or past its length.
at_end: lda     place + 3, x
        cmp     length + 3, x
        bne     :+
        lda     place + 2, x
        cmp     length + 2, x
        bne     :+
        lda     place + 1, x
        cmp     length + 1, x
        bne     :+
        lda     place, x
        cmp     length, x
:       rts

; The place of handle X/4 on by moved; the length made it if it was less.
advance:
        clc
        lda     place, x
        adc     moved
        sta     place, x
        lda     place + 1, x
        adc     moved + 1
        sta     place + 1, x
        bcc     :+
        inc     place + 2, x
        bne     :+
        inc     place + 3, x
:       jsr     at_end
        bcc     :+
        lda     place, x
        sta     length, x
        lda     place + 1, x
        sta     length + 1, x
        lda     place + 2, x
        sta     length + 2, x
        lda     place + 3, x
        sta     length + 3, x
:       rts

; B0 fread(pt, size, n, fp) and B1 fwrite(pt, size, n, fp): n bytes (size is left out, as the
; NC1020's interpreter leaves it); how many went, 0 if none could. A read that runs into the end
; gives the bytes there and their count, which the system leaves though it reports a failure (the
; NC1020's interpreter gives 0); a write over bytes already in the file gives 0 (the system says
; nothing of how many), as the NC1020's does.
fn_fread:
        lda     #FILE_READ
        bne     transfer
fn_fwrite:
        lda     #FILE_WRITE
transfer:
        sta     f_op
        jsr     select
        bcs     @skip
        stx     f_index
        lda     f_op
        cmp     #FILE_READ
        bne     @write
        jsr     readable
        bcc     @go
        bcs     @skip
@write: jsr     writable
        bcc     @go
@skip:  jsr     pop_acc                 ; n, size, pt left on the stack
        jsr     pop_acc
        jsr     pop_acc
        jmp     push_false
@go:    jsr     pop_acc
        lda     acc
        sta     moving
        lda     acc + 1
        sta     moving + 1
        jsr     pop_acc                 ; size
        jsr     pop_acc
        lda     acc
        sta     ptr3
        lda     acc + 1
        sta     ptr3 + 1
        lda     #0
        sta     moved
        sta     moved + 1
        lda     ptr3 + 1                ; RAM the system reaches itself: straight there
        cmp     #$40
        bcs     @bounce
        clc                             ; a range starting below $4000 can still cross into RAMB
        lda     ptr3
        adc     moving
        lda     ptr3 + 1
        adc     moving + 1
        bcs     @bounce
        cmp     #$40
        bcs     @bounce
        lda     ptr3
        sta     FB_BUFFER
        lda     ptr3 + 1
        sta     FB_BUFFER + 1
        lda     moving
        sta     FB_LENGTH
        lda     moving + 1
        sta     FB_LENGTH + 1
        jsr     @call
        lda     FB_LENGTH
        sta     moved
        lda     FB_LENGTH + 1
        sta     moved + 1
        jmp     @done
@bounce:
        lda     moving                  ; else BOUNCE_SIZE bytes at a time through BOUNCE
        ora     moving + 1
        beq     @done
        lda     #BOUNCE_SIZE
        ldx     moving + 1
        bne     :+
        cmp     moving
        bcc     :+
        lda     moving
:       sta     f_chunk               ; this time's
        lda     f_op
        cmp     #FILE_WRITE
        bne     :+
        jsr     to_bounce
:       lda     #<BOUNCE
        sta     FB_BUFFER
        lda     #>BOUNCE
        sta     FB_BUFFER + 1
        lda     f_chunk
        sta     FB_LENGTH
        lda     #0
        sta     FB_LENGTH + 1
        jsr     @call
        lda     FB_LENGTH
        sta     f_chunk
        beq     @done
        lda     f_op
        cmp     #FILE_READ
        bne     :+
        jsr     from_bounce
:       clc
        lda     moved
        adc     f_chunk
        sta     moved
        bcc     :+
        inc     moved + 1
:       sec
        lda     moving
        sbc     f_chunk
        sta     moving
        lda     moving + 1
        sbc     #0
        sta     moving + 1
        lda     f_chunk
        cmp     #BOUNCE_SIZE
        beq     @bounce
@done:  ldx     f_index
        jsr     advance
        lda     moved
        sta     acc
        lda     moved + 1
        sta     acc + 1
        lda     #0
        sta     acc + 2
        sta     acc + 3
        jmp     push_acc
@call:  lda     f_op               ; the system's read or write
        cmp     #FILE_READ
        bne     :+
        sys     FILE_READ, FILES
        rts
:       sys     FILE_WRITE, FILES
        rts

; f_chunk bytes between ptr3 and BOUNCE. Both directions advance ptr3 for the next chunk.
to_bounce:
        lda     ptr3
        sta     ptr2
        lda     ptr3 + 1
        sta     ptr2 + 1
        ldx     #0
:       jsr     read_at
        sta     BOUNCE, x
        inx
        cpx     f_chunk
        bne     :-
        lda     ptr2
        sta     ptr3
        lda     ptr2 + 1
        sta     ptr3 + 1
        rts
from_bounce:
        ldx     #0
:       lda     BOUNCE, x
        jsr     write_at
        inx
        cpx     f_chunk
        bne     :-
        rts

; B6 getc(fp): the next byte, or -1 at the end or if it can't be.
fn_getc:
        jsr     select
        bcs     @fail
        jsr     readable
        bcs     @fail
        stx     f_index
        jsr     one_byte
        sys     FILE_READ, FILES
        bcs     @fail
        lda     FB_LENGTH
        beq     @fail
        ldx     f_index
        jsr     advance_one
        lda     BOUNCE
        jmp     push_byte
@fail:  jmp     push_true               ; -1

; B7 putc(c, fp): c, or -1 if it can't be.
fn_putc:
        jsr     select
        php
        stx     f_index
        jsr     pop_byte
        sta     BOUNCE
        plp
        bcs     @fail
        jsr     writable
        bcs     @fail
        jsr     one_byte
        sys     FILE_WRITE, FILES
        bcs     @fail
        ldx     f_index
        jsr     advance_one
        lda     BOUNCE
        jmp     push_byte
@fail:  jmp     push_true

; The system's block set for one byte at BOUNCE; the place one on.
one_byte:
        lda     #<BOUNCE
        sta     FB_BUFFER
        lda     #>BOUNCE
        sta     FB_BUFFER + 1
        lda     #1
        sta     FB_LENGTH
        lda     #0
        sta     FB_LENGTH + 1
        rts
advance_one:
        lda     #1
        sta     moved
        lda     #0
        sta     moved + 1
        jmp     advance

push_byte:
        sta     acc
        lda     #0
        sta     acc + 1
        sta     acc + 2
        sta     acc + 3
        jmp     push_acc

; B2 fseek(fp, offset, base): the place moved to base (0 the start, 1 the place, 2 the end) plus
; offset; the new place, or -1 if it is past the end or can't be.
fn_fseek:
        jsr     pop_byte
        sta     f_op
        jsr     pop_acc
        ldx     #3
:       lda     acc, x
        sta     f_offset, x
        dex
        bpl     :-
        jsr     select
        bcc     :+
        jmp     @fail
:       stx     f_index
        lda     f_op
        beq     @set
        cmp     #1
        bne     @end
        clc                             ; from the place
        .repeat 4, byte
        lda     f_offset + byte
        adc     place, x
        sta     f_offset + byte
        inx
        .endrepeat                      ; CPY would discard the addition's carry
        jmp     @set
@end:   clc                             ; from the end
        .repeat 4, byte
        lda     f_offset + byte
        adc     length, x
        sta     f_offset + byte
        inx
        .endrepeat
@set:   ldx     f_index               ; at most the length
        lda     f_offset + 3
        bmi     @fail
        cmp     length + 3, x
        bne     :+
        lda     f_offset + 2
        cmp     length + 2, x
        bne     :+
        lda     f_offset + 1
        cmp     length + 1, x
        bne     :+
        lda     f_offset
        cmp     length, x
        beq     @go
:       bcs     @fail
@go:    jsr     locate
        bcs     @fail
        ldx     f_index
        ldy     #0
:       lda     f_offset, y
        sta     place, x
        sta     acc, y
        inx
        iny
        cpy     #4
        bne     :-
        jmp     push_acc
@fail:  jmp     push_true

; B3 ftell(fp): the place.
fn_ftell:
        jsr     select
        bcs     @fail
        ldy     #0
:       lda     place, x
        sta     acc, y
        inx
        iny
        cpy     #4
        bne     :-
        jmp     push_acc
@fail:  jmp     push_true

; B4 feof(fp): whether the place is at the end.
fn_feof:
        jsr     select
        bcs     @yes
        jsr     at_end
        bcs     @yes
        jmp     push_false
@yes:   jmp     push_true

; B5 rewind(fp): back to the start.
fn_rewind:
        jsr     select
        bcs     @done
        lda     #0
        sta     FB_POS
        sta     FB_POS + 1
        sta     FB_POS + 2
        sta     place, x
        sta     place + 1, x
        sta     place + 2, x
        sta     place + 3, x
        sys     FILE_LOCATE, FILES
@done:  rts

; D1 FindFile(from, n, names): the names of the folder's entries from entry from into names, 16
; bytes each, the spaces after a name made 0; how many. Entry 0 is .., the files (in the system's
; order) from 1, as in LavaX's folders: yan's findfile for models without it reads a folder so, and
; its examples and his notes for FindFile start at 1. GetFileNum counts the files without the ...
fn_findfile:
        lda     #16
        sta     f_stride
        sta     f_write
        lda     #0
        sta     arg                     ; no filter
        sta     arg + 1
        ; fall through

; FindFile's and System.FindFileEx's: each name f_write bytes (the name, then 0s) of every
; f_stride, the entries the filter at arg (if any) takes only.
find_names:
        jsr     pop_acc
        lda     acc
        sta     ptr3
        lda     acc + 1
        sta     ptr3 + 1
        jsr     pop_acc                 ; n, at most 255
        jsr     small
        sta     f_chunk
        jsr     pop_acc
        jsr     small
        sta     f_index                 ; entries the filter takes to pass over first
        jsr     entry_count
        sta     f_offset                ; the entries
        lda     #0
        sta     f_op                    ; the names given
        sta     f_entry
        lda     f_index
        bne     @from
        lda     f_chunk                 ; entry 0: ..
        beq     @done
        lda     #<parent
        ldx     #>parent
        jsr     put_name
        inc     f_op
        bne     @next
@from:  dec     f_index                 ; from the filter's entry from - 1
@next:  lda     f_op
        cmp     f_chunk
        bcs     @done
        lda     f_entry
        cmp     f_offset
        bcs     @done
        jsr     read_entry
        bcs     @done
        inc     f_entry
        jsr     passes
        bcs     @next
        lda     f_index
        beq     :+
        dec     f_index
        jmp     @next
:       ldx     #16                     ; the name's end
:       lda     LIST_BUFFER + 1, x
        cmp     #' '
        bne     :+
        lda     #0                      ; the spaces after it made 0
        sta     LIST_BUFFER + 1, x
        dex
        bne     :-
:       lda     #<(LIST_BUFFER + 2)
        ldx     #>(LIST_BUFFER + 2)
        jsr     put_name
        inc     f_op
        bne     @next
@done:  lda     f_op
        ldx     #0
        jmp     push_ax

; The 16 bytes at A (low) and X written as a name at ptr3: f_write of them (0s past 16), and
; ptr3 then on to the next.
put_name:
        sta     tmp                     ; (write_at uses ptr)
        stx     tmp + 1
        ldy     #0
@byte:  cpy     f_write
        bcs     @skip
        lda     #0
        cpy     #16
        bcs     :+
        lda     (tmp), y
:       jsr     write_at
        iny
        bne     @byte
@skip:  cpy     f_stride                ; the bytes after the name left as they are
        bcs     @done
        inc     ptr3
        bne     :+
        inc     ptr3 + 1
:       iny
        bne     @skip
@done:  rts

; Carry clear if the entry in LIST_BUFFER is one the filter at arg takes (LeeSoft's LavaX's
; extensions, as "LAV;TXT", * for any, an empty one for none, upper or lower case; first +h or +s,
; for hidden or system entries, which the GP160 has none of, and !d or !f for folders or files
; only); every entry if arg is 0.
passes: lda     arg
        ora     arg + 1
        bne     :+
        clc
        rts
:       lda     arg
        sta     ptr2
        lda     arg + 1
        sta     ptr2 + 1
        lda     #0
        sta     arg + 2                 ; folders or files only: bit 7, folders bit 6
@flag:  jsr     read_at
        cmp     #'+'
        bne     :+
        jsr     read_at
        jmp     @flag
:       cmp     #'!'
        bne     @kind
        jsr     read_at
        ora     #$20
        cmp     #'d'
        bne     :+
        lda     #$C0
        sta     arg + 2
        bne     @flag
:       cmp     #'f'
        bne     @kind                   ; (LeeSoft's goes on from what follows !)
        lda     #$80
        sta     arg + 2
        bne     @flag
@kind:  tay                             ; the extensions' first character
        bit     arg + 2
        bpl     @named
        lda     LIST_BUFFER             ; a folder's type has a low half of 0
        and     #$0F
        beq     :+
        lda     #$40                    ; a file
:       eor     #$40
        eor     arg + 2
        and     #$40
        bne     @no
@named: tya
        cmp     #'*'
        beq     @yes
        ldx     #17                     ; the name's extension: after its last .
@dot:   dex
        beq     @plain
        lda     LIST_BUFFER + 1, x
        cmp     #'.'
        bne     @dot
        inx
        stx     arg + 3                 ; where it starts (in the name, from 1)
        bne     @item
@plain: lda     #17                     ; none: at the name's end
        sta     arg + 3
@item:  ldx     arg + 3                 ; one extension of the filter against the name's
        tya
@char:  cmp     #';'
        beq     @end
        cmp     #0
        beq     @end
        jsr     upper
        sta     tmp
        cpx     #17
        bcs     @skip
        lda     LIST_BUFFER + 1, x
        jsr     upper
        cmp     tmp
        bne     @skip
        inx
        jsr     read_at
        jmp     @char
@end:   cpx     #17                     ; the filter's ended: the name's too?
        bcs     @match
        lda     LIST_BUFFER + 1, x
        cmp     #' '
        beq     @match
        tya
        bne     @next
@skip:  jsr     read_at                 ; to the next extension
        cmp     #';'
        beq     @next
        cmp     #0
        bne     @skip
        beq     @no
@next:  tya                             ; the ; (or 0) ending this one
        cmp     #0
        beq     @no
        jsr     read_at
        tay
        jmp     @item
@match: tya
@yes:   clc
        rts
@no:    sec
        rts

; A in upper case, if a lower-case letter.
upper:  cmp     #'a'
        bcc     :+
        cmp     #'z' + 1
        bcs     :+
        and     #$DF
:       rts

; acc made at most 255, in A.
small:  lda     acc + 3
        bmi     @none
        ora     acc + 2
        ora     acc + 1
        beq     :+
        lda     #255
        rts
:       lda     acc
        rts
@none:  lda     #0
        rts

; D2 GetFileNum(path): the number of entries in the folder (0 if there is none), the folder
; the program is in kept.
fn_getfilenum:
        lda     #0
        sta     arg                     ; no filter
        sta     arg + 1
        ; fall through

; GetFileNum's and System.GetFileNumEx's: the entries the filter at arg (if any) takes.
count_names:
        ldx     #5
:       lda     FOLDER, x
        sta     here, x
        dex
        bpl     :-
        jsr     walk
        bcs     @none
        jsr     enter
        bcs     @none
        jsr     entry_count
        sta     f_offset
        lda     #0
        sta     f_op
        sta     f_entry
@next:  lda     f_entry
        cmp     f_offset
        bcs     @counted
        jsr     read_entry
        bcs     @counted
        inc     f_entry
        jsr     passes
        bcs     @next
        inc     f_op
        jmp     @next
@counted:
        lda     f_op
        jmp     :+
@none:  lda     #0
:       sta     acc
        ldx     #5
:       lda     here, x
        sta     FOLDER, x
        dex
        bpl     :-
        lda     #0
        sta     acc + 1
        sta     acc + 2
        sta     acc + 3
        jmp     push_acc

; System.GetFileAttributes(path, buffer): what the entry at path is into buffer, as LeeSoft's
; LavaX gives it: a byte of attributes ($10 a folder), the size (4 bytes), then when it was
; written, made and last read, each a year (2 bytes), month, day, hour, minute, second and a 0;
; the GP160 keeps a date only, the same for all three. 1, or 0 if there is no such entry.
file_attributes:
        jsr     pop_acc
        lda     acc
        sta     ptr3
        lda     acc + 1
        sta     ptr3 + 1
        ldx     #5
:       lda     FOLDER, x
        sta     here, x
        dex
        bpl     :-
        jsr     walk
        bcs     @none
        jsr     entry_count
        sta     f_offset
        lda     #0
        sta     f_entry
@next:  lda     f_entry
        cmp     f_offset
        bcs     @none
        jsr     read_entry
        bcs     @none
        inc     f_entry
        ldx     #15
:       lda     LIST_BUFFER + 2, x
        cmp     FB_NAME, x
        bne     @next
        dex
        bpl     :-
        ldx     #$10                    ; a folder's type has a low half of 0
        lda     LIST_BUFFER
        and     #$0F
        beq     :+
        ldx     #0
:       txa
        jsr     write_at
        ldx     #0                      ; the size
:       lda     LIST_BUFFER + 24, x
        jsr     write_at
        inx
        cpx     #3
        bne     :-
        lda     #0
        jsr     write_at
        ldy     #3                      ; the date, three times
@date:  clc
        lda     LIST_BUFFER + 18        ; years from 1881
        adc     #<1881
        jsr     write_at
        lda     #>1881
        adc     #0
        jsr     write_at
        ldx     LIST_BUFFER + 19        ; month and day from 0
        inx
        txa
        jsr     write_at
        ldx     LIST_BUFFER + 20
        inx
        txa
        jsr     write_at
        lda     #0
        ldx     #4
:       jsr     write_at
        dex
        bne     :-
        dey
        bne     @date
        lda     #1
        bne     :+
@none:  lda     #0
:       pha
        ldx     #5
:       lda     here, x
        sta     FOLDER, x
        dex
        bpl     :-
        pla
        ldx     #0
        jmp     push_ax

; C1 FileList(name): a file of the folder chosen from a list, its name at name; whether one was.
fn_filelist:
        jsr     pop_acc
        lda     acc
        sta     f_offset
        lda     acc + 1
        sta     f_offset + 1
        jsr     choose_file
        php
        lda     f_offset
        sta     ptr3
        lda     f_offset + 1
        sta     ptr3 + 1
        plp
        bcs     @none
        ldx     #0                      ; the name, without the spaces after it
:       lda     FB_NAME, x
        jsr     write_at
        inx
        cpx     #16
        bne     :-
        ldx     #16
:       dex
        bmi     :+
        lda     FB_NAME, x
        cmp     #' '
        bne     :+
        lda     ptr3                    ; one back over a space
        bne     @back
        dec     ptr3 + 1
@back:  dec     ptr3
        jmp     :-
:       lda     #0
        jsr     write_at
        jmp     push_true
@none:  lda     #0
        jsr     write_at
        jmp     push_false

        .rodata
parent: .byte   "..", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0  ; FindFile's entry 0
