; Text in the small font: 26 columns, 6 rows, scrolling, Chinese; UpdateLCD leaving row 0.
        base    $2100
        jmp     main
main:   func    5 0
        push    1
        SetScreen
        str     "Line 1 small font 6x12 ABC\n"
        push    1
        printf
        str     "Line 2 中文小字体\n"
        push    1
        printf
        str     "3\n4\n5\n6\n7 scrolled\n8 abcdefghijklmnopqrstuvwxyz"
        push    1
        printf
        getchar
        take
        end
