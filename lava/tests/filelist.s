; FileList: a file of the folder (LAVA, where the program is) chosen from a list; its name shown.
        base    $2100
        jmp     main
main:   func    5 0
        str     "before"
        push    1
        printf
        ref     $2020 2
        push    $2000
        FileList
        assign
        take
        str     "%d [%s]"
        ldg2    $2020
        push    $2000
        push    3
        printf
        getchar
        take
        end
