; How fast the machine runs, in 256ths of a second for each of: 1000 times round a loop adding
; to a local; 500 of a global array's elements counted up; 300 calls of a function of one
; parameter; 400 dots (20 rows of 20) set with Point; 20 numbers printed with printf. Run on
; both interpreters to compare.
        base    $2100
        jmp     main
plus1:  func    9 1
        ldl4    5
        addi    1
        ret
start:  func    5 0                     ; the clock into $2000
        ref     $2000 4
        Getms
        assign
        take
        push    0
        ret
show:   func    5 0                     ; the 256ths since start
        str     "%d "
        Getms
        ldg4    $2000
        sub
        push    255
        and
        push    2
        printf
        push    0
        ret
main:   func    13 0                    ; locals: i at 5, x at 9
        call    start
        take
        refl    5 4
        push    0
        assign
        take
loop1:  ldl4    5
        lti     1000
        take
        jz      done1
        refl    9 4
        ldl4    9
        ldl4    5
        add
        assign
        take
        refl    5 4
        postinc
        take
        jmp     loop1
done1:  call    show
        take
        call    start
        take
        refl    5 4
        push    0
        assign
        take
loop2:  ldl4    5
        lti     500
        take
        jz      done2
        ldl4    5
        push    15
        and
        shli    1
        refgx2  $2010
        ldl4    5
        push    15
        and
        shli    1
        ldgx2   $2010
        addi    1
        assign
        take
        refl    5 4
        postinc
        take
        jmp     loop2
done2:  call    show
        take
        call    start
        take
        refl    5 4
        push    0
        assign
        take
loop3:  ldl4    5
        lti     300
        take
        jz      done3
        refl    9 4
        ldl4    5
        call    plus1
        assign
        take
        refl    5 4
        postinc
        take
        jmp     loop3
done3:  call    show
        take
        call    start
        take
        refl    5 4
        push    0
        assign
        take
loop4:  ldl4    5
        lti     400
        take
        jz      done4
        ldl4    5
        push    20
        mod
        ldl4    5
        push    20
        div
        push    $41
        Point
        refl    5 4
        postinc
        take
        jmp     loop4
done4:  call    show
        take
        call    start
        take
        refl    5 4
        push    0
        assign
        take
loop5:  ldl4    5
        lti     20
        take
        jz      done5
        str     "%d "
        ldl4    5
        push    2
        printf
        refl    5 4
        postinc
        take
        jmp     loop5
done5:  call    show
        take
        getchar
        take
        end
