; Where ours gives what the NC1020's interpreter cannot be compared with (library.s has the rest):
; Crc16 of any length, Sin and Cos of negative angles, memory copied across the parts of the
; memory map, the clock, Delay, Beep. Shows, in the small font:
;   15332 48768 -512 887 -512
;   four CRCs the same, 11, about 128 (Delay(500) in 256ths of a second)
;   the date and time now, the day of the week
;   2008-8-8 20:8:8 5
;   2000-2-29 1:2:3 2 (2001 has no 29 February: not set)
        base    $2100
        jmp     main
main:   func    5 0
        push    1
        SetScreen
        init    $2000 "hello world" 0
        str     "%d %d %d %d %d\n"
        push    $2000
        push    11
        Crc16
        push    $2000
        push    2
        Crc16
        push    -30
        Sin
        push    -30
        Cos
        push    -390
        Sin
        push    6
        printf
        ; memory: into the second RAM bank ($4000), from the RAM it hides ($2000-$3FFF), into
        ; window 1 ($6000), back again, overlapping
        push    $3F80
        push    7
        push    300
        memset
        push    $3FC0
        push    9
        push    20
        memset
        push    $4010
        push    $2000
        strcpy
        push    $5FA0
        push    $3F90
        push    200
        memcpy
        str     "%d %d "
        push    $3F90
        push    200
        Crc16
        push    $5FA0
        push    200
        Crc16
        push    3
        printf
        push    $5FB0
        push    $5FA0
        push    200
        memmove
        push    $3F80
        push    $3F90
        push    200
        memmove
        str     "%d %d "
        push    $5FB0
        push    200
        Crc16
        push    $3F80
        push    200
        Crc16
        push    3
        printf
        push    $5FFC
        push    $2000
        strcpy
        str     "%d "
        push    $5FFC
        strlen
        push    2
        printf
        ref     $2030 4
        Getms
        assign
        take
        push    500
        Delay
        str     "%d\n"
        Getms
        ldg4    $2030
        sub
        push    255
        and
        push    2
        printf
        ; the clock
        push    $2010
        GetTime
        call    show_time
        take
        init    $2020 $D8 $07 8 8 20 8 8 0
        push    $2020
        SetTime
        push    $2010
        GetTime
        str     "\n"
        push    1
        printf
        call    show_time
        take
        init    $2020 $D0 $07 2 29 1 2 3 0
        push    $2020
        SetTime
        init    $2020 $D1 $07 2 29 4 5 6 0
        push    $2020
        SetTime
        push    $2010
        GetTime
        str     "\n"
        push    1
        printf
        call    show_time
        take
        Beep
        getchar
        take
        end

show_time:
        func    5 0
        str     "%d-%d-%d %d:%d:%d %d"
        ldg2    $2010
        ldg1    $2012
        ldg1    $2013
        ldg1    $2014
        ldg1    $2015
        ldg1    $2016
        ldg1    $2017
        push    8
        printf
        push    0
        ret
