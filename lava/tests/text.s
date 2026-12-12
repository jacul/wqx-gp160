; Text in the large font: printf's formats (and one it hasn't), Chinese at a row's end, Locate,
; putchar, sprintf.
        base    $2100
        jmp     main
main:   func    5 0
        str     "Hi %d %s %c %%\n"
        push    -123
        str     "ab"
        push    'Z'
        push    4
        printf
        str     "%x?\n"
        push    1
        printf
        str     "1234567890123456789中文\n"
        push    1
        printf
        str     "%s\n"
        str     "abcdefghijklmnopqrs字"
        push    2
        printf
        push    4
        push    5
        Locate
        push    '@'
        putchar
        push    $2000
        str     "n=%d s=%s"
        push    42
        str     "xy"
        push    4
        sprintf
        push    $2000
        push    1
        printf
        getchar
        take
        end
