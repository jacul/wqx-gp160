; How fast the drawing functions are, in 256ths of a second for 40 calls of each (TextOut 15,
; Circle 10):
; Block, Block screen, Rectangle, Box, Line, Refresh, ClearScreen, WriteBlock, TextOut, Circle.
        base    $2100
        jmp     main
start:  func    5 0
        ref     $2000 4
        Getms
        assign
        take
        push    0
        ret
show:   func    5 0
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
main:   func    9 0
        push    1
        SetScreen
        call    start
        take
        refl    5 4
        push    0
        assign
        take
loop0:  ldl4    5
        lti     40
        take
        jz      done0
        push 10
        push 10
        push 150
        push 70
        push 1
        Block
        refl    5 4
        postinc
        take
        jmp     loop0
done0:  call    show
        take
        call    start
        take
        refl    5 4
        push    0
        assign
        take
loop1:  ldl4    5
        lti     40
        take
        jz      done1
        push 10
        push 10
        push 150
        push 70
        push $41
        Block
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
        lti     40
        take
        jz      done2
        push 10
        push 10
        push 150
        push 70
        push 2
        Rectangle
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
        lti     40
        take
        jz      done3
        push 10
        push 10
        push 150
        push 70
        push 1
        push 2
        Box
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
        lti     40
        take
        jz      done4
        push 0
        push 0
        push 159
        push 79
        push $42
        Line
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
        lti     40
        take
        jz      done5
        Refresh
        refl    5 4
        postinc
        take
        jmp     loop5
done5:  call    show
        take
        call    start
        take
        refl    5 4
        push    0
        assign
        take
loop6:  ldl4    5
        lti     40
        take
        jz      done6
        ClearScreen
        refl    5 4
        postinc
        take
        jmp     loop6
done6:  call    show
        take
        call    start
        take
        refl    5 4
        push    0
        assign
        take
loop7:  ldl4    5
        lti     40
        take
        jz      done7
        push 20
        push 10
        push 64
        push 32
        push $42
        push $2400
        WriteBlock
        refl    5 4
        postinc
        take
        jmp     loop7
done7:  call    show
        take
        call    start
        take
        refl    5 4
        push    0
        assign
        take
loop8:  ldl4    5
        lti     15
        take
        jz      done8
        push 3
        push 3
        str "Hello 中文 1234"
        push 1
        TextOut
        refl    5 4
        postinc
        take
        jmp     loop8
done8:  call    show
        take
        call    start
        take
        refl    5 4
        push    0
        assign
        take
loop9:  ldl4    5
        lti     10
        take
        jz      done9
        push 80
        push 40
        push 30
        push 1
        push $42
        Circle
        refl    5 4
        postinc
        take
        jmp     loop9
done9:  call    show
        take
        getchar
        take
        end
