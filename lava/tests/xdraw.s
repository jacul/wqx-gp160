; XDraw: text moved 8 dots left, mirrored, then flipped; GetBlock copies the corner it ends in
; and WriteBlock puts the copy at the right; a line from far off the screen.
        base    $2200
        jmp     main
main:   func    5 0
        ClearScreen
        push    20
        push    4
        str     "XDraw ->"
        push    $81
        TextOut
        ref     $2000 2
        push    8
        assign
        take
left:   push    0
        XDraw
        ref     $2000 2
        predec
        take
        ldg2    $2000
        take
        jnz     left
        push    1
        XDraw                           ; one back right
        push    4
        XDraw                           ; mirrored
        push    5
        XDraw                           ; upside down
        push    96
        push    56
        push    64
        push    24
        push    0
        push    $2100
        GetBlock
        push    0
        push    30
        push    64
        push    24
        push    1
        push    $2100
        WriteBlock
        push    -500
        push    -100
        push    300
        push    120
        push    $41
        Line
        Refresh
        getchar
        take
        end
