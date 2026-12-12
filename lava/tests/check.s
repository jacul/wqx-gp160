; CheckKey(128) in a loop: the key down shown while it is held; Esc ends.
        base    $2008
        jmp     main
main:   func    5 0
        str     "CheckKey(128):\n"
        push    1
        printf
loop:   ref     $2000 2
        push    128
        CheckKey
        assign
        take
        ldg2    $2000
        take
        jz      wait
        str     "%d,"
        ldg2    $2000
        push    2
        printf
wait:   ref     $2004 2                 ; a while
        push    0
        assign
        take
spin:   ref     $2004 2
        postinc
        lti     300
        take
        jnz     spin
        ldg2    $2000
        nei     27
        take
        jnz     loop
        end
