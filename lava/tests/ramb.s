; What the system changes of a program's memory while GetWord's input keyboard is up (ramb.keys
; types a letter), a file is written, read and deleted, and Delay and Beep run: $2400-$3FFF, then beyond the NC1020's: the second RAM bank ($4000-$5FFF) and
; window 1's RAM ($6000-$66BF). Shows the first and last address changed and how many bytes for
; each, 0 0 0 if none.
        base    $2100
        jmp     main
scan:   func    17 3                    ; scan(from, to, value)
        ref     $2004 4                 ; the first changed
        push    0
        assign
        take
        ref     $2008 4                 ; the last
        push    0
        assign
        take
        ref     $200C 4                 ; how many
        push    0
        assign
        take
loop:   ldl4    5
        ldl4    9
        lt
        take
        jz      done
        ldl4    5
        peek
        ldl4    13
        ne
        take
        jz      next
        ldg4    $2004
        take
        jnz     later
        ref     $2004 4
        ldl4    5
        assign
        take
later:  ref     $2008 4
        ldl4    5
        assign
        take
        ref     $200C 4
        preinc
        take
next:   refl    5 4
        preinc
        take
        jmp     loop
done:   str     "%d %d %d\n"
        ldg4    $2004
        ldg4    $2008
        ldg4    $200C
        push    4
        printf
        push    0
        ret
main:   func    5 0
        push    $2400
        push    $3C
        push    $1C00
        memset
        push    $4000
        push    $A5
        push    $2000
        memset
        push    $6000
        push    $5A
        push    $6C0
        memset
        push    0
        GetWord
        take
        ref     $2010 4                 ; a file written, read back, deleted
        str     "ramb.dat"
        str     "w+"
        fopen
        assign
        take
        push    $2400
        push    1
        push    300
        ldg4    $2010
        fwrite
        take
        ldg4    $2010
        rewind
        push    $2400
        push    1
        push    300
        ldg4    $2010
        fread
        take
        ldg4    $2010
        fclose
        str     "ramb.dat"
        DeleteFile
        take
        push    100
        Delay
        Beep
        push    $2400
        push    $4000
        push    $3C
        call    scan
        take
        push    $4000
        push    $6000
        push    $A5
        call    scan
        take
        push    $6000
        push    $66C0
        push    $5A
        call    scan
        take
        getchar
        take
        end
