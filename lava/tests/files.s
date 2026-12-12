; Files: write, rewind, read back; fseek, getc, ftell, feof; putc at the end; open again to read
; into the extra memory; reading and writing past what is allowed; a folder entered, the file
; deleted. Shows:
;   w11 Hello world
;   w 7 0 12
;   Hello world!
;   R -1 -1 -1 -1 0
        base    $2100
        jmp     main
main:   func    5 0
        str     "/LavaData"
        MakeDir
        take
        ref     $2000 1                 ; fp = fopen("/LavaData/t.dat", "w+")
        str     "/LavaData/t.dat"
        str     "w+"
        fopen
        assign
        take
        ref     $2004 2                 ; n = fwrite("Hello world", 1, 11, fp)
        str     "Hello world"
        push    1
        push    11
        ldg1    $2000
        fwrite
        assign
        take
        ldg1    $2000                   ; rewind(fp)
        rewind
        push    $2010                   ; fread($2010, 1, 11, fp)
        push    1
        push    11
        ldg1    $2000
        fread
        take
        str     "w%d %s\n"
        ldg2    $2004
        push    $2010
        push    3
        printf
        ldg1    $2000                   ; fseek(fp, 6, 0)
        push    6
        push    0
        fseek
        take
        ref     $2006 2                 ; c = getc(fp)
        ldg1    $2000
        getc
        assign
        take
        ref     $2008 4                 ; t = ftell(fp)
        ldg1    $2000
        ftell
        assign
        take
        ref     $200C 2                 ; e = feof(fp)
        ldg1    $2000
        feof
        assign
        take
        ldg1    $2000                   ; fseek(fp, 0, 2); putc('!', fp)
        push    0
        push    2
        fseek
        take
        push    '!'
        ldg1    $2000
        putc
        take
        str     "%c %d %d %d\n"
        ldg2    $2006
        ldg4    $2008
        ldg2    $200C
        ldg1    $2000                   ; fseek(fp, 0, 2): the length now
        push    0
        push    2
        fseek
        push    5
        printf
        ldg1    $2000
        fclose
        ref     $2001 1                 ; fp2 = fopen("/LavaData/t.dat", "r")
        str     "/LavaData/t.dat"
        str     "r"
        fopen
        assign
        take
        ref     $410C 1                 ; the end of the string in the extra memory
        push    0
        assign
        take
        push    $4100                   ; fread($4100, 1, 12, fp2)
        push    1
        push    12
        ldg1    $2001
        fread
        take
        str     "%s\n"
        push    $4100
        push    2
        printf
        str     "R %d %d %d %d %d"
        ldg1    $2001                   ; getc at the end: -1
        getc
        push    'x'                     ; putc to a file opened to read: -1
        ldg1    $2001
        putc
        ldg1    $2001
        fclose
        str     "/LavaData"             ; ChDir: -1 (true)
        ChDir
        str     "t.dat"                 ; DeleteFile: -1
        DeleteFile
        str     "t.dat"                 ; fopen of what is gone: 0
        str     "r"
        fopen
        push    6
        printf
        getchar
        take
        end
