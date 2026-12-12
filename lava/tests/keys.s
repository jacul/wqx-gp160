; getchar until Esc, each key's code shown: the buttons on both pages, the dial, the strip.
        base    $2004
        jmp     main
main:   func    5 0
        str     "getchar:\n"
        push    1
        printf
loop:   ref     $2000 2
        getchar
        assign
        take
        str     "%d "
        ldg2    $2000
        push    2
        printf
        ldg2    $2000
        nei     27
        take
        jnz     loop
        end
