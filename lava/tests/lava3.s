; LAVA 3.0's functions, as far as the GP160 has them, and ChDir with . and ..; shows, in the
; small font:
;   1 1 0 (SetGraphMode 0, 1, 4; the colours and Fade do nothing)
;   the entries at the top, in LAVA (this program), and 0 for a folder that is not there; then
;   the same number in LAVA again (the folder kept)
;   2 .. (FindFile in LAVA: entry 0 is .., then lava3.lav)
;   -1 0 -1 (ChDir .. into the top, .. again at the top, . stays)
;   .., the first name at the top, and how many FindFile gave
        base    $2100
        jmp     main
main:   func    5 0
        push    1
        SetScreen
        str     "%d %d %d\n"
        push    0
        SetGraphMode
        push    1
        SetGraphMode
        push    4
        SetGraphMode
        push    4
        printf
        push    5
        SetBgColor
        push    10
        SetFgColor
        push    8
        Fade
        str     "%d %d %d "
        str     "/"
        GetFileNum
        str     "/LAVA"
        GetFileNum
        str     "/LAVA/none"
        GetFileNum
        push    4
        printf
        str     "%d\n"
        str     ""
        GetFileNum
        push    2
        printf
        str     "%d %s\n"
        push    0
        push    3
        push    $2000
        FindFile
        push    $2000
        push    3
        printf
        str     "%d %d %d\n"
        str     ".."
        ChDir
        str     ".."
        ChDir
        str     "."
        ChDir
        push    4
        printf
        str     "%s %s %d"
        push    $2000
        push    $2010
        push    0
        push    2
        push    $2000
        FindFile
        push    4
        printf
        getchar
        take
        end
