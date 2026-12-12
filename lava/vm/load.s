; Finding and reading programs: the folder LAVA, a program's header, where each 4 KiB piece of
; it lies in flash, and its code 256 bytes at a time into the code cache (PLAN.md, Program code):
; up to six pages, the one used longest ago given up for a page not there. A program's code
; jumps between a few pages all the time (calls, loops), and copying a page from flash was
; most of the time some programs took.
        .setcpu "6502"
        .include "gp160.inc"
        .include "vm.inc"

LIST_BUFFER = $0F00     ; a folder entry, a program's header: in low RAM, which the file
                        ; functions reach (they switch BIOS windows while they work), and no
                        ; program's (FileList lists while one runs)

.global load_named_program, opcode
.global entry_count, read_entry, is_program, LIST_BUFFER

        .bss
slot_count: .res 1
slot:       .res 1              ; load_page's (it runs in the middle of reading an instruction's
                                ; operands, which may be in the scratch)
file_id:    .res 2

        .code
; Into the folder LAVA, made first if there is none. Carry set if it can't be.
open_folder:
        sys     DIR_ROOT, FILES
        jsr     folder_name
        sys     DIR_ENTER, FILES
        bcc     @in
        jsr     folder_name
        lda     #$F0                    ; a folder
        sta     FB_TYPE
        lda     #$FF
        sta     FB_TYPE + 1
        lda     #FB_NEW
        sta     FB_FLAGS
        sys     FILE_CREATE, FILES
        bcs     @no
        jsr     folder_name
        sys     DIR_ENTER, FILES
        rts
@in:    clc
        rts
@no:    sec
        rts

folder_name:
        ldx     #15
:       lda     folder, x
        sta     FB_NAME, x
        dex
        bpl     :-
        rts
folder: .byte   "LAVA            "

; The number of entries in the folder, in A.
entry_count:
        lda     #$FA
        sta     FB_INDEX
        jsr     list_buffer
        sys     DIR_LIST, FILES
        lda     FB_INDEX
        rts

; Entry A of the folder into LIST_BUFFER. Carry set if there is none.
read_entry:
        sta     FB_INDEX
        jsr     list_buffer
        sys     DIR_LIST, FILES
        rts

list_buffer:
        lda     #<LIST_BUFFER
        sta     FB_BUFFER
        lda     #>LIST_BUFFER
        sta     FB_BUFFER + 1
        rts

; Carry clear if the entry in LIST_BUFFER is a LAVA program: its name ends ".lav".
is_program:
        ldx     #16                     ; the name: 16 bytes from byte 2, padded
@end:   lda     LIST_BUFFER + 1, x
        cmp     #' ' + 1
        bcs     @last
        dex
        bne     @end
@no:    sec
        rts
@last:  cpx     #5
        bcc     @no
        lda     LIST_BUFFER + 1, x
        ora     #$20
        cmp     #'v'
        bne     @no
        lda     LIST_BUFFER, x
        ora     #$20
        cmp     #'a'
        bne     @no
        lda     LIST_BUFFER - 1, x
        ora     #$20
        cmp     #'l'
        bne     @no
        lda     LIST_BUFFER - 2, x
        cmp     #'.'
        bne     @no
        clc
        rts

; Open the program whose entry is in LIST_BUFFER: check its header, and find where its pieces
; lie. Carry set if it is not a LAVA program.
load_program:
        ldx     #15
:       lda     LIST_BUFFER + 2, x
        sta     FB_NAME, x
        dex
        bpl     :-
load_named_program:
        lda     #0
        sta     FB_MODE
        sys     FILE_OPEN, FILES
        bcs     @no
        lda     FB_ID
        sta     file_id
        lda     FB_ID + 1
        sta     file_id + 1
        jsr     list_buffer
        lda     #16
        sta     FB_LENGTH
        lda     #0
        sta     FB_LENGTH + 1
        sys     FILE_READ, FILES
        sys     FILE_CLOSE, FILES
        ldx     #3
:       lda     LIST_BUFFER, x
        cmp     signature, x
        bne     @no
        dex
        bpl     :-
        jsr     find_slots
        lda     slot_count
        beq     @no
        clc
        rts
@no:    sec
        rts
signature:
        .byte   "LAV", $12

; For each piece of 4 KiB of the open file, ask the system which flash slot holds it: slot n
; is bank n / 8, at $4000 + (n mod 8) * $1000 (with 256 slots a step of $20 banks more).
find_slots:
        lda     #0
        sta     slot_count
@next:  lda     file_id
        sta     FILE_BLOCK
        lda     file_id + 1
        sta     FILE_BLOCK + 1
        lda     slot_count
        sta     FILE_BLOCK + 2
        lda     #0
        sta     FILE_BLOCK + 3
        sys     FILE_PIECE, KEYS_GROUP
        bcs     @done
        lda     slot_count
        asl     a
        tax
        lda     FILE_BLOCK + 4
        and     #7
        asl     a
        asl     a
        asl     a
        asl     a
        adc     #$40
        sta     SLOTS + 1, x
        lda     FILE_BLOCK + 4
        lsr     a
        lsr     a
        lsr     a
        ldy     FILE_BLOCK + 5
        clc
        adc     slot_banks, y
        sta     SLOTS, x
        inc     slot_count
        lda     slot_count
        cmp     #MAX_SLOTS
        bcc     @next
@done:  rts
slot_banks:
        .byte   $00, $20, $40

; The program's 256 bytes at page into the code cache, cbase at them: the slot holding them, else
; the slot of the slots in use used longest ago, filled. Past the program's end, instructions
; that end it. Keeps nothing.
load_page:
        ldx     #0
@find:  cpx     slots_on
        bcs     @miss
        ldy     order, x                ; the slots, the one used last first
        lda     tag_lo, y
        cmp     page
        bne     @next
        lda     tag_hi, y
        cmp     page + 1
        beq     front
@next:  inx
        bne     @find
@miss:  dex
        ldy     order, x
        lda     page
        sta     tag_lo, y
        lda     page + 1
        sta     tag_hi, y
        jsr     front
fill:   lda     page + 1
        cmp     #>(MAX_SLOTS * 16)
        bcs     @past
        asl     a
        asl     a
        asl     a
        asl     a
        sta     slot
        lda     page
        lsr     a
        lsr     a
        lsr     a
        lsr     a
        ora     slot
        cmp     slot_count
        bcs     @past
        asl     a
        tax
        lda     page
        and     #$0F
        clc
        adc     SLOTS + 1, x
        tay
        lda     SLOTS, x
        tax
        jmp     copy_page
@past:  lda     #$40
        ldy     #0
:       sta     (cbase), y
        iny
        bne     :-
        rts

; Slot Y, at place X in order, made the one used last; cbase at it.
front:  lda     slot_page, y
        sta     cbase + 1
        sta     opcode + 2
        tya
        pha
        cpx     #0
        beq     @first
:       lda     order - 1, x
        sta     order, x
        dex
        bne     :-
@first: pla
        sta     order
        rts

; The RAM of the code cache's other slots is wanted a while (the input keyboard's save, FillArea's
; stack): from now on only the first slot, with the page running in it. Holds count, each to be
; released.
cache_hold:
        inc     holds
        lda     #1
        sta     slots_on
        jsr     forget
        jmp     load_page
cache_release:
        lda     holds
        beq     :+
        dec     holds
        bne     :+
        lda     #CACHE_SLOTS
        sta     slots_on
:       rts

; A fresh start: no page in the cache, all slots in use; then the page running into it.
cache_reset:
        jsr     cache_clear
        jmp     load_page
cache_clear:
        lda     #0
        sta     holds
        sta     cbase
        lda     #CACHE_SLOTS
        sta     slots_on
        jmp     forget

; No page in any slot; the slots in order.
forget: ldx     #CACHE_SLOTS - 1
:       lda     #$FF
        sta     tag_hi, x
        txa
        sta     order, x
        dex
        bpl     :-
        rts

slot_page:
        .byte   >CACHE
        .repeat CACHE_SLOTS - 1, k
        .byte   >CACHE_MORE + k
        .endrepeat

; The cache's end was reached: the next 256 bytes. Keeps A, X and Y.
next_page_keep_a:
        pha
        txa
        pha
        tya
        pha
        inc     page
        bne     :+
        inc     page + 1
:       jsr     load_page
        pla
        tay
        pla
        tax
        pla
        rts

; The next code byte, in A. Y changes.
fetch:  next_byte
        rts

; A code address (two bytes) into ptr.
fetch_addr:
        ldy     pcl
        cpy     #$FE
        bcs     @slow                   ; the two bytes may run into the next page
        lda     (cbase), y
        sta     ptr
        iny
        lda     (cbase), y
        sta     ptr + 1
        iny
        sty     pcl
        rts
@slow:  jsr     fetch
        sta     ptr
        jsr     fetch
        sta     ptr + 1
        rts

; Go on at the file offset in work (three bytes).
jump_to:
        lda     work
        sta     pcl
        lda     work + 1
        ldx     work + 2
        cmp     page
        bne     @load
        cpx     page + 1
        bne     @load
        rts
@load:  sta     page
        stx     page + 1
        jmp     load_page

; Run from RAM in window 1 (the flash at $4000 changes under it): 256 bytes from bank X, high
; byte of the address Y, into the code cache at cbase.
        .segment "FETCH"
copy_page:
        lda     BANK
        pha
        sty     @from + 2
        stx     BANK
        ldy     #0
@from:  lda     $4000, y
        sta     (cbase), y
        iny
        bne     @from
        pla
        sta     BANK
        rts

; The code cache's slots (kept with the code that runs in RAM: the interpreter's variables are
; full): the page each holds ($FF high: none), the slots in the order they were used, the last
; first, how many are in use, and the holds on them.
tag_lo:  .res   CACHE_SLOTS
tag_hi:  .res   CACHE_SLOTS
order:   .res   CACHE_SLOTS
slots_on: .byte 1
holds:   .byte  0
