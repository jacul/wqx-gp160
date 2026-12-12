; The GP160's extra memory: values in the second RAM bank ($4000-$5FFF) and in window 1's RAM
; ($6000 on), frames in the second bank, the drawing buffer. Shows:
;   305419896 -2 7777
;   99 55 42 170
;   0 28352
        base    $4000                   ; the frames in the second bank
        jmp     main
plus1:  func    9 1
        ldl4    5
        addi    1
        ret
main:   func    5 0
        ref     $4100 4
        push    $12345678
        assign
        take
        ref     $5FFC 4
        push    -2
        assign
        take
        ref     $6000 4
        push    7777
        assign
        take
        ref     $6EBC 4
        push    99
        assign
        take
        ref     $3FFC 4
        push    55
        assign
        take
        gbuf
        refb
        push    170
        assign
        take
        str     "%d %d %d\n"
        ldg4    $4100
        ldg4    $5FFC
        ldg4    $6000
        push    4
        printf
        str     "%d %d %d %d\n"
        ldg4    $6EBC
        ldg4    $3FFC
        push    41
        call    plus1
        gbuf
        peek
        push    5
        printf
        str     "%d %d\n"
        ldg4    $2100                   ; the bank at $2000 itself, untouched
        gbuf
        push    3
        printf
        getchar
        take
        end
