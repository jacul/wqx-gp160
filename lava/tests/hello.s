; Hello: printf with text, numbers, a string and a character, then a key.
        base    $2000
        jmp     main
main:   func    5 0
        str     "Hello, GP160!\n"
        push    1
        printf
        str     "%d %d %s%c\n"
        push    1234
        push    -56
        str     "ok"
        push    '!'
        push    5
        printf
        getchar
        take
        end
