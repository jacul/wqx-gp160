; The GP160's whole screen and its pen (whole.keys taps at 100, 120): first a box round the
; whole screen and a line across it, drawn in the drawing buffer; then, after the tap, nine rows
; of text, the last the key (1, the pen) and where the pen was: 100 120.
        base    $2100
        jmp     main
main:   func    5 0
        push    1
        WholeScreen
        ClearScreen
        push    0
        push    0
        push    159
        push    143
        push    1
        Rectangle
        push    0
        push    0
        push    159
        push    143
        push    $41                     ; (bit 6: into the buffer)
        Line
        Refresh
        str     "1\n2\n3\n4\n5\n6\n7\n8\nkey %d at %d %d"
        getchar
        PenX
        PenY
        push    4
        printf
        getchar
        take
        end
