; putchar(getchar()), ReleaseKey(128): a key held repeats (the NC1020 manual's example); Esc ends.
        base    $2004
        jmp     main
main:   func    5 0
loop:   ref     $2000 2
        getchar
        assign
        putchar
        push    128
        ReleaseKey
        ref     $2002 2                 ; a while
        push    0
        assign
        take
spin:   ref     $2002 2
        postinc
        lti     200
        take
        jnz     spin
        ldg2    $2000
        nei     27
        take
        jnz     loop
        end
