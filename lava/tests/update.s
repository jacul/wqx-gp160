; UpdateLCD($80) draws the text but its first row, where TextOut put XX straight on the screen.
        base    $2100
        jmp     main
main:   func    5 0
        str     "row0\nrow1\nrow2"
        push    1
        printf
        push    0
        push    0
        str     "XXXXXXXXXXXXXXXXXXXX"
        push    $C1
        TextOut
        push    0
        push    16
        str     "YYYYYYYYYYYYYYYYYYYY"
        push    $C1
        TextOut
        push    $80
        UpdateLCD
        getchar
        take
        end
