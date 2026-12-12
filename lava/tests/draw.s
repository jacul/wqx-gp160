; Drawing into the buffer, then Refresh: blocks, rectangles, lines, points, circles, an ellipse,
; a filled area, a picture; then straight onto the screen a box; GetPoint's answers kept.
        base    $2100
        jmp     main
main:   func    5 0
        init    $2000 $01 $80 $03 $C0 $07 $E0 $0F $F0 $1F $F8 $3F $FC $07 $E0 $07 $E0
        ClearScreen
        push    2
        push    2
        push    40
        push    20
        push    1
        Block
        push    10
        push    6
        push    30
        push    16
        push    2
        Block                           ; inverted inside the first
        push    44
        push    2
        push    80
        push    30
        push    1
        Rectangle
        push    0
        push    0
        push    159
        push    79
        push    $41
        Line
        push    0
        push    79
        push    159
        push    0
        push    $41
        Line
        push    100
        push    20
        push    15
        push    0
        push    $41
        Circle
        push    100
        push    20
        push    6
        push    1
        push    $42
        Circle                          ; filled, inverted
        push    130
        push    55
        push    25
        push    12
        push    0
        push    $41
        Ellipse
        push    20
        push    40
        push    50
        push    75
        push    1
        Rectangle
        push    35
        push    60
        push    0
        FillArea
        push    70
        push    50
        push    16
        push    8
        push    1
        push    $2000
        WriteBlock
        push    3
        push    40
        push    $41
        Point
        Refresh
        push    120
        push    60
        push    150
        push    75
        push    0
        push    1
        Box                             ; on the screen
        ref     $2010 4                 ; GetPoint's answers kept at $2010 and $2014
        push    5
        push    5
        GetPoint
        assign
        take
        ref     $2014 4
        push    60
        push    60
        GetPoint
        assign
        take
        getchar
        take
        end
