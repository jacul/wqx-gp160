; Scalar reads and writes across each edge of the program RAM map.
        base $3000
        jmp main
main:   func 5 0
        ref $3FFD 4
        push $12345678
        assign
        take
        ref $2400 4
        ldg4 $3FFD
        assign
        take
        ref $3FFE 4
        push $12345678
        assign
        take
        ref $2404 4
        ldg4 $3FFE
        assign
        take
        ref $3FFF 4
        push $12345678
        assign
        take
        ref $2408 4
        ldg4 $3FFF
        assign
        take
        ref $5FFD 4
        push $12345678
        assign
        take
        ref $240C 4
        ldg4 $5FFD
        assign
        take
        ref $5FFE 4
        push $12345678
        assign
        take
        ref $2410 4
        ldg4 $5FFE
        assign
        take
        ref $5FFF 4
        push $12345678
        assign
        take
        ref $2414 4
        ldg4 $5FFF
        assign
        take
        ref $3FFF 2
        push -2
        assign
        take
        ref $2420 4
        ldg2 $3FFF
        assign
        take
        ref $5FFF 2
        push -2
        assign
        take
        ref $2424 4
        ldg2 $5FFF
        assign
        take
        str "bank edges done"
        push 1
        printf
        getchar
        take
        end
