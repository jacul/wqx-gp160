; TextOut into the drawing buffer in both fonts and several ways, then Refresh; one straight
; onto the screen.
        base    $2100
        jmp     main
main:   func    5 0
        ClearScreen
        push    0
        push    0
        str     "Big 大字"
        push    $81
        TextOut
        push    3
        push    18
        str     "small 小字 x3"
        push    1
        TextOut
        push    0
        push    32
        str     "inverse 反显"
        push    9
        TextOut
        push    -3
        push    46
        str     "clipped left"
        push    1
        TextOut
        push    150
        push    46
        str     "right"
        push    1
        TextOut
        push    10
        push    60
        str     "XOR"
        push    $85
        TextOut
        Refresh
        push    100
        push    0
        str     "scr"
        push    $41
        TextOut
        getchar
        take
        end
