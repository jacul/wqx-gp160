; The CPU's speed after a tap (speed.keys taps 空格 twice): a loop timed in 256ths of a second
; before the first tap, between, and after; the three about the same.
        base    $2100
        jmp     main
timed:  func    9 0                     ; the loop's time, in 256ths of a second
        ref     $2000 4
        Getms
        assign
        take
        refl    5 4
        push    0
        assign
        take
loop:   refl    5 4
        postinc
        lti     1500
        take
        jnz     loop
        str     "%d "
        Getms
        ldg4    $2000
        sub
        push    255
        and
        push    2
        printf
        push    0
        ret
main:   func    5 0
        call    timed
        take
        getchar
        take
        call    timed
        take
        getchar
        take
        call    timed
        take
        getchar
        take
        end
