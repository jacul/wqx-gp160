; GetWord(2) and GetWord(0), each shown, then getchar (the buttons work again after).
        base    $2004
        jmp     main
main:   func    5 0
        str     "GetWord, getchar:\n"
        push    1
        printf
        ref     $2000 2
        push    2
        GetWord
        assign
        take
        str     "%d "
        ldg2    $2000
        push    2
        printf
        ref     $2000 2
        push    0
        GetWord
        assign
        take
        str     "%d "
        ldg2    $2000
        push    2
        printf
        str     "%d"
        getchar
        push    2
        printf
        getchar
        take
        end
