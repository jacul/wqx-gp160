; A function the interpreter does not have stops the program with a message naming it (CE:
; SetList, LAVA 3.0's, which nothing says the meaning of).
        base    $2000
        jmp     main
main:   func    5 0
        push    0
        SetList
        end
