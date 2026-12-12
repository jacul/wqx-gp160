# A LavaX compiler: source text in, a .lav file out, the same bytes yan's compiler (Y2.19)
# writes. It follows that compiler's rules (README.md, How a program is compiled), its quirks
# among them: a preprocessor that turns the source into one compact line, then one pass over that
# line, instructions written as it goes, jumps filled in when their place comes.
# Usage: python3 lavac.py SOURCE.txt OUT.lav [--table gp160|common|lavax35]
import os
import sys

# ----------------------------------------------------------------------------------------------
# The preprocessor: comments and spaces out (one space kept between two words), macros replaced
# (a macro's value ends at its first space), character constants made numbers, #ifdef/#ifndef
# (one level, with #else), #include of a header pasted in as it is.

SIGNS = b'([{)]},;+-*/<>=&|!%^~.:'
# The macros yan's compiler has from the start (its CplData/compile.dat).
PREDEFINED = {b'EOF': b'-1', b'FALSE': b'0', b'NULL': b'0', b'SEEK_CUR': b'1', b'SEEK_END': b'2',
              b'SEEK_SET': b'0', b'TRUE': b'-1'}


class Error(Exception):
    pass


def isalnum(c):
    return c < 128 and (chr(c).isalnum())


def isalpha(c):
    return c < 128 and chr(c).isalpha()


def isdigit(c):
    return 48 <= c <= 57


def isxdigit(c):
    return isdigit(c) or 97 <= (c | 32) <= 102


def word_at(s, p):
    """The word (letters, digits, _) at p, and where it ends."""
    e = p
    while e < len(s) and (s[e] == 95 or isalnum(s[e])):
        e += 1
    return s[p:e], e


def preprocess(src, macros=None, include=None):
    """The source (bytes, GB2312) as the compiler reads it."""
    s = bytearray(src)
    if s[:1] == b'\0':                      # a file of the machine's own text format
        del s[:24]
    s = s.replace(b'\r\n', b'\r').replace(b'\n', b'\r')
    macros = dict(PREDEFINED) if macros is None else macros
    out = bytearray()
    p, depth = 0, []
    while p < len(s):
        c = s[p]
        if c == 95 or isalnum(c):           # a word: a macro is replaced and read again
            w, e = word_at(s, p)
            w = bytes(w)
            if not isdigit(w[0]) and w in macros:
                s[p:e] = macros[w]
                continue
            out += w
            p = e
            if p < len(s) and s[p] in SIGNS and not (s[p] == 47 and p + 1 < len(s) and s[p + 1] in b'/*'):
                c = s[p]                    # (a sign right after it)
            else:
                out.append(32)
                continue
        if c == 47 and p + 1 < len(s) and s[p + 1] == 47:     # comments
            while p < len(s) and s[p] != 13:
                p += 1
            continue
        if c == 47 and p + 1 < len(s) and s[p + 1] == 42:
            p += 2
            while p < len(s) and not (s[p] == 42 and p + 1 < len(s) and s[p + 1] == 47):
                p += 1
            p += 2
            continue
        if c in SIGNS:
            if c in b'([{':
                depth.append(b')]}'[b'([{'.index(c)])
            elif c in b')]}':
                if not depth or depth.pop() != c:
                    raise Error('brackets do not match')
            if out and out[-1] == 32:
                out.pop()
            out.append(c)
            p += 1
            continue
        if c in b' \t':
            p += 1
            continue
        if c == 13:
            p += 1
            continue
        if c == 34:                         # a string, as it is
            out.append(c)
            p += 1
            while True:
                if s[p] == 92 and s[p + 1] == 34:
                    out += s[p:p + 2]
                    p += 2
                    continue
                out.append(s[p])
                p += 1
                if s[p - 1] == 34:
                    break
            continue
        if c == 39:                         # a character: its number
            p += 1
            v = s[p]
            if v == 92:
                p += 1
                v = {110: 10, 114: 13, 116: 9, 48: 0}.get(s[p], s[p])
            out += str(v).encode()
            p += 1
            if s[p] != 39:
                raise Error('a character constant of more than one character')
            p += 1
            continue
        if c == 35:                         # directives
            name, p = word_at(s, p + 1)
            while s[p] in b' \t':
                p += 1
            if name == b'define':
                m, p = word_at(s, p)
                while s[p] in b' \t':
                    p += 1
                v = bytearray()
                while True:                 # to a space, a tab, a line's end or a comment
                    v.append(s[p])
                    p += 1
                    if s[p] in b' \t\r' or s[p] == 47:
                        if s[p] == 47 and s[p + 1] not in b'/*':
                            continue
                        if s[p] == 32 and s[p + 1] == 39:
                            continue
                        break
                macros[bytes(m)] = bytes(v)
                continue
            if name == b'include':
                p += 1
                e = p
                while s[e] not in b'">':
                    e += 1
                file = bytes(s[p:e]).decode('gb18030')
                p = e + 1
                if file.lower().endswith('.y'):
                    raise Error(f'#include {file}: libraries are not done here')
                if not file.lower().endswith('.h'):
                    continue                # (anything else is left out, as yan's does)
                if include is None:
                    raise Error(f'#include {file}: no headers here')
                out += include(file)
                continue
            if name == b'undef':
                m, p = word_at(s, p)
                macros.pop(bytes(m), None)
                continue
            if name in (b'ifdef', b'ifndef'):
                m, p = word_at(s, p)
                m = bytes(m)
                # yan's compiler finds a macro's place in its sorted table and takes place 0 for
                # none in #ifdef: the first macro (in byte order) counts as not defined there
                at = sorted(macros).index(m) if m in macros else -1
                if (at > 0 and name == b'ifdef') or (at < 0 and name == b'ifndef'):
                    continue
                while not (s[p] == 35 and s[p + 1] == 101):     # to #else or #endif
                    p += 1
                p += 6 if s[p + 3] == 100 else 5
                continue
            if name == b'else':
                while not (s[p] == 35 and s[p + 1] == 101):
                    p += 1
                p += 6
                continue
            if name == b'endif':
                continue
            if name in (b'loadall', b'code', b'begin', b'end', b'skip', b'loaddata', b'delete'):
                out.append(35)
                out += name
                if p < len(s) and s[p] in SIGNS:
                    continue
                out.append(32)
                continue
            raise Error(f'#{name.decode()}')
        raise Error(f'a character the compiler does not take: {c:#x}')
    if depth:
        raise Error('brackets do not match')
    return bytes(out)


# ----------------------------------------------------------------------------------------------
# The compiler's codes for what it reads (a variable's kind is its type code, below 32).

GLOB_VAR, PART_VAR, GLOB_ARR, PART_ARR = 0, 1, 4, 5
UNIT_VAR, UNIT_ARR, UNIT_QFM = 0, 4, 8
UNIT_STU, UNIT_UNI = 6, 8
G_STU_V, P_STU_A, P_UNI_A, G_STU_A = 6, 11, 13, 10
G_STU_Q, P_UNI_Q = 14, 17
V_POINT = 18
VGLOBOLE, VPART, VTEMP, VBACKUP = 0, 1, 2, 3
LVM_LABEL, LVM_FUN, LVM_SUB = 98, 99, 100
NUMBER, LVM_SIZE, LVM_SIGN = 138, 139, 140
_LVM_T = 115
LVM_TEXT, LVM_GRAPH, LVM_GBUF = 26 + _LVM_T, 27 + _LVM_T, 66 + _LVM_T
POINT, STRING, L_M_BRAC, L_S_BRAC, R_M_BRAC, R_S_BRAC, STIR_NUM, LVM_SEMI, R_B_BRAC, L_B_BRAC = range(182, 192)
LVM_BRK, LVM_CONT, LVM_RET, LVM_GOTO, LVM_IF, LVM_ELSE, LVM_FOR, LVM_WHILE, LVM_DO = range(192, 201)
LVM_NULL = 255
DIM_MAX = 5
JP_CONT, JP_BRK, JP_LABEL, JP_SUB, JP_IF, JP_DO, JP_WHILE, JP_FOR = range(8)
KEYWORDS = {b'if': LVM_IF, b'while': LVM_WHILE, b'do': LVM_DO, b'for': LVM_FOR, b'break': LVM_BRK,
            b'continue': LVM_CONT, b'return': LVM_RET, b'goto': LVM_GOTO, b'sizeof': LVM_SIZE,
            b'_TEXT': LVM_TEXT, b'_GRAPH': LVM_GRAPH, b'_GBUF': LVM_GBUF, b'else': LVM_ELSE}

SIG = b'."[(]),;}{'
# The operators, two characters each (@ for none), their level (lower binds tighter) and code.
OPERATORS = [b'!@', b'~@', b'++', b'--', b'*@', b'/@', b'%@', b'+@', b'-@', b'<<', b'>>', b'==', b'!=', b'<=',
             b'>=', b'>@', b'<@', b'&@', b'|@', b'^@', b'&&', b'||', b'=@']
OP_TEXT = b'$'.join(OPERATORS)
OP_CODE = [0x29, 0x25, 0x1d, 0x1e, 0x2a, 0x2b, 0x2c, 0x21, 0x22, 0x2d, 0x2e, 0x2f, 0x30, 0x31, 0x32, 0x33, 0x34,
           0x23, 0x24, 0x26, 0x27, 0x28, 0x35]
OP_LEVEL = [2, 2, 2, 2, 3, 3, 3, 4, 4, 5, 5, 6, 6, 6, 6, 6, 6, 7, 7, 7, 8, 8, 9]

# The functions: name, code, parameters, whether it gives a value.
COMMON = '''putchar 1 0;getchar 0 1;printf 0 0;strcpy 2 0;strlen 1 1;SetScreen 1 0;UpdateLCD 1 0;
Delay 1 0;WriteBlock 6 0;Refresh 0 0;TextOut 4 0;Block 5 0;Rectangle 5 0;exit 1 0;ClearScreen 0 0;
abs 1 1;rand 0 1;srand 1 0;Locate 2 0;Inkey 0 1;Point 3 0;GetPoint 2 1;Line 5 0;Box 6 0;Circle 5 0;
Ellipse 6 0;Beep 0 0;isalnum 1 1;isalpha 1 1;iscntrl 1 1;isdigit 1 1;isgraph 1 1;islower 1 1;
isprint 1 1;ispunct 1 1;isspace 1 1;isupper 1 1;isxdigit 1 1;strcat 2 0;strchr 2 1;strcmp 2 1;
strstr 2 1;tolower 1 1;toupper 1 1;memset 3 0;memcpy 3 0;fopen 2 1;fclose 1 0;fread 4 1;fwrite 4 1;
fseek 3 1;ftell 1 1;feof 1 1;rewind 1 0;getc 1 1;putc 2 1;sprintf 0 0;MakeDir 1 1;DeleteFile 1 1;
Getms 0 1;CheckKey 1 1;memmove 3 0;Crc16 2 1;Secret 3 0;ChDir 1 1;FileList 1 1;GetTime 1 0;
SetTime 1 0;GetWord 1 1;XDraw 1 0;ReleaseKey 1 0;GetBlock 6 0;Sin 1 1;Cos 1 1;FillArea 3 0'''


# LAVA 3.0's that the GP160's interpreter has, and its own; LavaX 3.5's (another model's table).
GP160 = '''SetGraphMode 203 1 1;SetBgColor 204 1 0;SetFgColor 205 1 0;SetList 206 2 0;Fade 207 1 0;Exec 208 3 1;FindFile 209 3 1;
GetFileNum 210 1 1;SetPalette 213 3 1;GetCommandLine 214 1 0;WholeScreen 224 1 0;PenX 225 0 1;PenY 226 0 1;InputSession 227 1 0;AsciiRun 228 2 1'''
LAVAX35 = '''SetGraphMode 203 1 1;SetBgColor 204 1 0;SetFgColor 205 1 0;SetList 206 2 0;Fade 207 1 0;Exec 208 3 1;
FindFile 209 3 1;GetFileNum 210 1 1;SetPalette 213 3 1;GetCommandLine 214 1 0'''


# LAVA 3.0's System.Name(...): the values, then Name's number, then System (211); by number, as
# yan's compiler has them (GetFileAttributes is LeeSoft's LavaX's).
SYSTEM_CODE = 211
SYSTEM = '''GetPID 0 1;SetBrightness 1 0;GetBrightness 0 1;ComOpen 0 0;ComClose 0 0;ComWaitReady 0 1;
ComSetTimer 1 1;ComGetc 0 1;ComPutc 1 1;ComRead 2 1;ComWrite 2 1;ComXor 2 1;RamRead 3 1;DiskReclaim 0 1;
DiskCheck 0 1;FlmDecode 2 1;SndPlay 2 1;SndOpen 0 1;SndClose 0 1;SndIfEnd 0 1;PY2GB 3 1;SndPlayFile 3 1;
SndSetVolume 1 1;SndGetVolume 0 1;SndStop 0 1;SndPause 0 1;SndResume 0 1;SndGetPlay 0 1;Idle 0 1;
FindFileEx 5 1;GetFileNumEx 2 1;GetTickCount 0 1;PeekMessage 2 1;GetFileAttributes 2 1'''


def function_table(name='gp160'):
    """{name: (code, parameters, gives a value)}: the NC1020's (common), the GP160's
    interpreter's (gp160: the NC1020's and more), or LavaX 3.5's (lavax35)."""
    table = {}
    for k, item in enumerate(COMMON.replace('\n', '').split(';')):
        n, params, value = item.split()
        table[n.encode()] = (0x80 + k, int(params), int(value))
    if name == 'lavax35':
        for n in (b'UpdateLCD', b'FileList', b'GetWord', b'FillArea'):
            del table[n]
    for item in {'gp160': GP160, 'lavax35': LAVAX35}.get(name, '').replace('\n', '').split(';'):
        if item:
            n, code, params, value = item.split()
            table[n.encode()] = (int(code), int(params), int(value))
    if name in ('gp160', 'lavax35'):
        for k, item in enumerate(SYSTEM.replace('\n', '').split(';')):
            n, params, value = item.split()
            table[b'System.' + n.encode()] = (SYSTEM_CODE | k << 8, int(params), int(value))
    return table


def is_array(t):
    """An array: of numbers or of structs, or a reference to one."""
    base = t - V_POINT if V_POINT <= t < 32 else t
    return base in (GLOB_ARR, PART_ARR) or G_STU_A <= base <= P_UNI_A


class Var:
    """What the compiler knows of a name: its kind (t), size (b), value (v: an address, a code,
    a struct's number in the high half) and dimensions (d)."""
    __slots__ = ('t', 'b', 'v', 'd', 'n')

    def __init__(self, t=0, b=0, v=0, d=None, n=b''):
        self.t, self.b, self.v, self.d, self.n = t, b, v, list(d or [0] * DIM_MAX), n

    def copy(self):
        return Var(self.t, self.b, self.v, self.d, self.n)


class Compiler:
    def __init__(self, text, table, open_file=None):
        self.open_file = open_file              # a file's bytes, by its name (#loaddata)
        self.s = text + b'\0\0\0\0'            # the preprocessed text, ended by zeros
        self.p = 0
        self.out = bytearray(b'LAV\x12' + bytes(12))
        self.tmp = bytearray()                  # initial values given after the first function
        self.cv = Var()
        self.o = [0, 0]                         # the operator just read: level, code
        self.globals, self.locals = {}, None    # names; locals while a function is compiled
        self.functions = table
        self.add = [0x2000, 5, 0, 0]            # where the next global, local, member goes; kept
        self.i = VGLOBOLE                       # which of them declarations make
        self.hp = 0                             # values on the stack in this statement
        self.fn = self.ln = self.sn = self.ts = 0   # functions, labels, structs counted
        self.sf = 0                             # a static declaration's saved scope
        self.la = self.mai = self.ma = self.sub = 0
        self.ary = 0
        self.jumps = []                         # (kind << 13 | number, place) not yet filled in
        self.jp_j = 0                           # nesting
        self.jp_f = [0] * 80
        self.jp_i = 0                           # loops
        self.jp_t = [0] * 8
        self.jp_var = 0                         # where the globals' end is written (after 3C)
        self.jp_sub = 0                         # where the function's frame size is written

    # The output.
    @property
    def offset(self):
        return len(self.out)

    def put(self, data, n):
        self.out += (data & ((1 << 8 * n) - 1)).to_bytes(n, 'little')

    def move(self, n):
        if n > 0:
            self.out += bytes(n)
        elif n < 0:
            del self.out[n:]

    def w_jmp(self, at, data, n):
        self.out[at:at + n] = (data & ((1 << 8 * n) - 1)).to_bytes(n, 'little')

    def tput(self, data, n):
        self.tmp += (data & ((1 << 8 * n) - 1)).to_bytes(n, 'little')

    # The text.
    def ch(self, k=0):
        return self.s[self.p + k]

    def str_get(self):
        w, self.p = word_at(self.s, self.p)
        self.cv.n = bytes(w)

    def num_get(self):
        sign = 1
        if self.ch() == 43:
            self.p += 1
        elif self.ch() == 45:
            sign = -1
            self.p += 1
        rad = 10
        if self.ch() == 48:
            self.p += 1
            if self.ch() | 32 == 120:
                rad = 16
                self.p += 1
            else:
                rad = 8
        num = 0
        while isxdigit(self.ch()):
            c = self.ch()
            self.p += 1
            if isdigit(c):
                num = num * rad + (c & 15)
            elif rad == 16:
                num = num * rad + (c | 32) - 87
            else:
                raise Error('a number with a letter in it')
        if isalnum(self.ch()):
            raise Error('a number with a letter after it')
        num = num * sign
        return ((num + (1 << 31)) & 0xFFFFFFFF) - (1 << 31)    # a long

    def calc(self):
        """A constant: numbers, ( ), + - * / %, left to right but * / % first."""
        n, o = [], []
        if self.ch() != 40:
            n.append(self.num_get())
        while True:
            if isdigit(self.ch()):
                n.append(self.num_get())
            elif self.ch() == 40:
                self.p += 1
                n.append(self.calc())
                self.p += 1
            else:
                while o and len(n) >= 2:
                    if o[-1] in b'+-' and self.ch() in b'*/%':
                        break
                    b = n.pop()
                    a = n.pop()
                    op = o.pop()
                    n.append(a + b if op == 43 else a - b if op == 45 else a * b if op == 42
                             else int(a / b) if op == 47 else a - b * int(a / b))
                if self.ch() in b'+-*/%':
                    o.append(self.ch())
                    self.p += 1
                else:
                    return n[0]

    # Names.
    def table(self):
        return self.globals if self.locals is None else self.locals

    def sav_var(self):
        """The name in cv kept, unless it is known already (then True)."""
        n = self.cv.n
        if (self.locals is not None and n in self.locals) or n in self.globals:
            self.found = self.locals.get(n) if self.locals is not None and n in self.locals else self.globals[n]
            return True
        cv = self.cv
        if is_array(cv.t):                      # an array keeps its size in bytes after its
            cv.d[cv.d[0]] = cv.d[DIM_MAX - 1]   # dimensions
        v = Var(cv.t, cv.b, cv.v, cv.d, n)
        self.table()[n] = v
        self.found = v
        return False

    def seek_var(self):
        """The name in cv read into cv; True if there is none."""
        n = self.cv.n
        v = None
        if self.locals is not None and n in self.locals:
            v = self.locals[n]
        elif n in self.globals:
            v = self.globals[n]
        elif n in self.functions:
            code, params, value = self.functions[n]
            v = Var(LVM_FUN, value, code, [0, params, 0, 0, 0], n)
        if v is None:
            return True
        self.found = v
        self.cv = v.copy()
        return False

    # Jumps to places not reached yet.
    def sav_jmp(self, kind, at):
        self.jumps.append((kind, at))

    def seek_jmp(self, kind, data):
        for k, (t, at) in enumerate(self.jumps):
            if t == kind:
                self.w_jmp(at, self.offset + data, 3)
                del self.jumps[k]
                return True
        return False

    # Declarations, read where they come (the token reader hands them over).
    @staticmethod
    def chk_byte(n):
        return {b'char': 1, b'int': 2, b'long': 4, b'void': 0, b'struct': UNIT_STU, b'union': UNIT_UNI,
                b'static': -1}.get(n, -2)

    def head_write(self):
        """Declarations from the type word just read in cv.n: variables, structs, a function's head
        with its parameters, and the declarations that open its body."""
        kind = self.i
        while True:
            self.cv.b = self.chk_byte(self.cv.n)
            if self.cv.b < -1:
                break
            if self.cv.b < 0:                   # static: in the globals' space
                self.sf = kind | (self.i << 4)
                kind = self.i = VGLOBOLE
                self.p += 1
                self.str_get()
                continue
            if self.cv.b <= 4:
                self.var_write(0, kind, 0)
                if self.ch() == 40:             # a function
                    self.function_head()
                    kind = self.i
            else:                               # a struct or union
                kind = self.struct_head(kind)
            if self.sf:
                self.i = self.sf >> 4
                kind = self.sf & 15
                self.sf = 0
            self.str_get()
        self.p -= len(self.cv.n)

    def function_head(self):
        cv = self.cv
        if not self.jp_var:                     # the first: where the globals end, the jump to main
            if self.la:
                self.put(68, 1)
            self.jp_var = self.offset + 1
            self.put(60, 3)
            self.put(59, 4)
        self.sub = cv.b
        self.ma = 0
        if cv.n == b'main':
            self.ma = self.mai = 1
            self.w_jmp(self.jp_var + 3, self.offset, 3)
        cv.v = self.offset
        params = cv.d[1]
        if self.sav_var():                      # declared before: its calls filled in
            self.fn -= 1
            old = self.found
            if old.v:
                raise Error(f'{cv.n.decode()} defined twice')
            if old.b != cv.b or old.d[1] != cv.d[1]:
                raise Error(f'{cv.n.decode()} not as declared')
            old.v = cv.v
            self.cv = old.copy()
            while self.seek_jmp(old.d[0] + (JP_SUB << 13), 0):
                pass
        self.locals = {}
        self.ts = self.sn
        self.i = VPART
        self.p += 1
        while self.ch() != 41:
            self.str_get()
            self.cv.b = self.chk_byte(self.cv.n)
            if self.cv.b < 0:
                raise Error(f'{self.cv.n.decode()}: no such type')
            if self.cv.b <= 4:
                self.par_write(VPART, 0)
            else:
                self.p += 1
                self.str_get()
                if self.seek_var():
                    raise Error(f'struct {self.cv.n.decode()}: none')
                self.par_write((self.cv.t & 0xfe) + VPART - UNIT_QFM, self.cv.v)
            if self.ch() != 41:
                self.p += 1
        self.jp_sub = self.offset + 1
        self.put(62, 3)
        self.put(params, 1)
        self.p += 2                             # ){

    def struct_head(self, kind):
        """struct or union: a declaration with a struct named before, or a struct's members."""
        cv = self.cv
        e = Var()
        if self.ch() == 32:
            self.p += 1
            self.str_get()
            if self.ch() in b' &':              # struct NAME var: a struct of a kind named before
                if self.seek_var():
                    raise Error(f'struct {self.cv.n.decode()}: none')
                self.var_write(0, (self.cv.t & 0xfe) + kind - UNIT_QFM, self.cv.v)
                return kind
            e.n = self.cv.n
            e.t = kind + cv.b + UNIT_QFM
            named = 1
        else:
            e.t = kind + cv.b
            named = 0
        kind = self.i
        self.i = VTEMP
        self.add[VTEMP] = 0
        first_self = None                       # the first member that is of the struct itself
        flag = cv.b
        self.sn += 1
        self.p += 1
        while self.ch() != 125:
            self.str_get()
            self.cv.b = self.chk_byte(self.cv.n)
            if self.cv.b < 0:
                raise Error(f'{self.cv.n.decode()}: no such type')
            if self.cv.b <= 4:
                self.var_write(flag, kind, 0)
            else:
                self.p += 1
                self.str_get()
                if self.seek_var():
                    if e.n != self.cv.n:
                        raise Error(f'struct {self.cv.n.decode()}: none')
                    if first_self is None:
                        first_self = len(self.table())
                    self.cv.v = self.sn
                    self.cv.t = e.t
                self.var_write(flag, (self.cv.t & 0xfe) + kind - UNIT_QFM, self.cv.v)
        size = self.add[VTEMP]
        self.i = kind
        if first_self is not None:              # their size, now it is known (and every struct
            for v in list(self.table().values())[first_self:]:  # member after them)
                if G_STU_V <= v.t <= P_UNI_A or V_POINT + G_STU_V <= v.t < 32:
                    v.b = size
        self.cv.b = size
        if named:
            e.b = size
            e.v = self.sn
            self.cv = e.copy()
            if self.sav_var():
                raise Error(f'struct {e.n.decode()} defined twice')
            if self.ch(1) != 59:                # struct NAME {...} var;
                e.t -= UNIT_QFM
                self.cv = e.copy()
                self.var_write(0, e.t, self.sn)
                return kind
            self.p += 2
            return kind
        self.cv.t = e.t
        self.var_write(0, e.t, self.sn)
        return kind

    def var_write(self, flag, mode, sn):
        """Variables of the type in cv (its size in cv.b), and initial values; or a function's
        declaration. flag: in a struct (UNIT_STU) or union."""
        size = self.cv.b
        if self.ch() == 38:
            mode += V_POINT
        while True:
            self.p += 1
            self.str_get()
            cv = self.cv
            cv.b = size
            if self.ch() != 40:
                n, default = 1, 0
                if self.ch() == 91:
                    kind = UNIT_ARR
                    cv.d = [0] * DIM_MAX
                    self.p += 1
                    if self.ch() == 93:
                        default = 1
                    else:
                        n = self.calc()
                    cv.d[0] = 1
                    while True:
                        self.p += 1
                        if self.ch() != 91:
                            break
                        if cv.d[0] > DIM_MAX - 2:
                            raise Error(f'{cv.n.decode()}: too many dimensions')
                        self.p += 1
                        cv.d[cv.d[0]] = self.calc()
                        n *= cv.d[cv.d[0]]
                        cv.d[0] += 1
                else:
                    kind = UNIT_VAR
                local_set = False
                if self.ch() == 61:             # initial values
                    self.p += 1
                    if mode & 1 and not self.sf:    # a local's: an assignment where it is
                        if kind != UNIT_VAR:
                            raise Error(f'{cv.n.decode()}: a local array with initial values')
                        k = 2 if mode >= V_POINT else size
                        self.put(3, 1)
                        self.put(self.add[self.i] | ((k | 0x80) << 16), 4)
                        self.put(3 if k > 2 else k, 1)
                        self.put(self.calc(), k)
                        self.put(0x3835, 2)
                        local_set = True
                    elif self.jp_var:           # after the first function: kept for the end
                        self.tput(65, 1)
                        self.tput(self.add[self.i], 2)
                        at = len(self.tmp)
                        self.tput(size * n, 2)
                        if kind == UNIT_VAR:
                            self.tput(self.calc(), size)
                        else:
                            k = self.var_init(True)
                            self.tmp[at:at + 2] = (k & 0xFFFF).to_bytes(2, 'little')
                            if default:
                                n = k // size
                            elif k > n * size:
                                raise Error(f'{cv.n.decode()}: too many initial values')
                    else:
                        self.put(65, 1)
                        self.put(self.add[self.i], 2)
                        at = self.offset
                        self.put(size * n, 2)
                        if kind == UNIT_VAR:
                            self.put(self.calc(), size)
                        else:
                            k = self.var_init(False)
                            self.w_jmp(at, k, 2)
                            if default:
                                n = k // size
                            elif k > n * size:
                                raise Error(f'{cv.n.decode()}: too many initial values')
                        self.ary += self.offset - at + 3
                elif default and mode < V_POINT:
                    raise Error(f'{cv.n.decode()}: an array without its size')
                n = size * n
                cv.d[DIM_MAX - 1] = n
                if mode >= V_POINT:
                    n = 2
                cv.t = mode + kind
                cv.v = (sn << 16) | self.add[self.i]
                if self.i == VTEMP:             # a member: named with its struct's number
                    cv.n = cv.n + bytes([self.sn])
                    if flag == UNIT_STU:
                        self.add[self.i] += n
                    else:
                        cv.v &= 0xFFFF0000
                        if n > self.add[self.i]:
                            self.add[self.i] = n
                else:
                    self.add[self.i] += n
            else:                               # a function: its parameters counted
                start = self.p
                self.p += 1
                cv.t = LVM_SUB
                cv.v = 0
                self.fn += 1
                cv.d = [self.fn, 0, 0, 0, 0]
                while True:
                    c = self.ch()
                    self.p += 1
                    if c == 41:
                        break
                    if self.ch() in b',)':
                        cv.d[1] += 1
                if self.ch() != 59:             # its body follows: the head is read there
                    self.p = start
                    return
            if self.sav_var():
                raise Error(f'{cv.n.decode()} declared twice')
            if self.ch() != 44:
                break
        while self.ch() == 59:
            self.p += 1

    def par_write(self, mode, sn):
        c = self.ch()
        self.p += 1
        if c == 38:
            mode += V_POINT
        self.str_get()
        cv = self.cv
        if self.ch() == 91:
            kind = UNIT_ARR
            cv.d = [0] * DIM_MAX
            self.p += 1
            if self.ch() != 93:
                self.calc()
            cv.d[0] = 1
            while True:
                self.p += 1
                if self.ch() != 91:
                    break
                self.p += 1
                cv.d[cv.d[0]] = self.calc()
                cv.d[0] += 1
        else:
            kind = UNIT_VAR
        cv.t = mode + kind
        cv.v = (sn << 16) | self.add[self.i]
        self.add[self.i] += 4
        if self.sav_var():
            raise Error(f'{cv.n.decode()} declared twice')

    def var_init(self, late):
        """An array's initial values: a string, or { } of numbers, strings and more { }; what
        they took, in bytes."""
        put = self.tput if late else self.put
        written = (lambda: len(self.tmp)) if late else (lambda: self.offset)
        cv = self.cv
        start = written()
        if self.ch() == 34:
            while True:
                self.p += 1
                c = self.ch()
                if c == 34:
                    break
                if c == 92:
                    self.p += 1
                    c = {110: 10, 114: 13, 116: 9, 98: 8}.get(self.ch(), self.ch())
                put(c, 1)
            put(0, 1)
            if cv.d[0] > 1:                     # a row of a table of strings: filled out
                m = cv.d[cv.d[0] - 1] + start - written()
                if m > 0:
                    if late:
                        self.tmp += bytes(m)
                    else:
                        self.move(m)
        else:
            self.p += 1
            while True:
                c = self.ch()
                if isdigit(c) or c == 45:
                    put(self.num_get(), cv.b)
                elif c == 44:
                    self.p += 1
                elif c in b'{"':
                    self.var_init(late)
                elif c == 125:
                    break
                else:
                    raise Error('an initial value that is no number')
        self.p += 1
        return written() - start

    # The token reader.
    def mark(self):
        while True:
            self.o = [0, 0]
            c = self.ch()
            if c == 95 or isalpha(c):
                self.str_get()
                if self.cv.n == b'System' and self.ch() == 46:     # System.Name
                    self.p += 1
                    w, self.p = word_at(self.s, self.p)
                    self.cv.n = b'System.' + bytes(w)
                if self.chk_byte(self.cv.n) != -2:
                    self.head_write()
                    continue
                if self.ch() == 58:             # a label
                    self.p += 1
                    cv = self.cv
                    cv.t, cv.v, cv.d = LVM_LABEL, self.offset, [self.ln, 0, 0, 0, 0]
                    self.ln += 1
                    if self.sav_var():          # gone to before: those jumps filled in (the label's
                        self.ln -= 1            # place is kept a byte up, as yan's compiler does)
                        lab = self.found
                        if lab.v:
                            raise Error(f'{cv.n.decode()}: a label twice')
                        lab.v = (lab.v & 0xFF) | ((self.offset & 0xFFFFFF) << 8)
                        while self.seek_jmp(lab.d[0] + (JP_LABEL << 13), 0):
                            pass
                    continue
                if not self.seek_var():
                    return self.cv.t
                if self.cv.n in KEYWORDS:
                    return KEYWORDS[self.cv.n]
                raise Error(f'{self.cv.n.decode("gb18030")}: not declared')
            if isdigit(c):
                self.cv.v = self.num_get()
                return NUMBER
            return self.sign_get()

    def sign_get(self):
        c = self.ch()
        k = SIG.find(bytes([c])) if c else -1
        if k >= 0:
            self.o = [1 if c == 40 else 10, 0]
            self.p += 1
            return POINT + k
        two = bytes(self.s[self.p:self.p + 2])
        self.p += 1
        at = OP_TEXT.find(two)
        if at >= 0:
            self.p += 1
        else:
            at = OP_TEXT.find(bytes([c]) + b'@')
            if at < 0:
                if c == 35:
                    return self.directive()
                raise Error(f'a sign the compiler does not take: {chr(c)!r}')
        k = at // 3
        self.o = [OP_LEVEL[k], OP_CODE[k]]
        if k in (2, 3):                         # ++ and -- after a name: after it is read
            before = self.s[self.p - 3]
            if (isalnum(before) or before in b'_])') and not isalnum(self.ch()):
                self.o[1] += 2
        return LVM_SIGN

    def directive(self):
        self.str_get()
        n = self.cv.n
        if n == b'loadall':
            self.la = 1
            if self.ch() == 32:
                self.p += 1
            return LVM_NULL
        if n == b'code':
            if self.ch() != 123:
                raise Error('#code without {')
            while True:
                c = self.ch()
                self.p += 1
                if c == 125:
                    break
                if self.ch() == 34:
                    while True:
                        self.p += 1
                        c = self.ch()
                        if c == 34:
                            break
                        if c == 92:
                            self.p += 1
                            c = {110: 10, 114: 13, 116: 9, 98: 8}.get(self.ch(), self.ch())
                        self.put(c, 1)
                    self.p += 1
                else:
                    self.put(self.calc(), 1)
            if self.ch() != 59:
                raise Error('#code{...} without ;')
            self.p += 1
            return LVM_NULL
        if n == b'loaddata':                    # #loaddata name=...; or address=...;
            if self.ch() != 32:
                raise Error('#loaddata without what to load')
            self.p += 1
            self.put(65, 1)
            if self.ch() == 95 or isalpha(self.ch()):
                self.str_get()
                if self.seek_var():
                    raise Error(f'{self.cv.n.decode()}: not declared')
                if self.cv.t & 1:
                    raise Error('#loaddata into a local')
            else:
                self.cv.v = self.calc()
                self.cv.b = 1
                self.cv.t = 255
            self.put(self.cv.v, 2)
            self.load_data()
            if self.ch() != 59:
                raise Error('#loaddata without ;')
            self.p += 1
            return LVM_NULL
        if n in (b'begin', b'skip', b'delete'):
            if self.ch() != 32:
                raise Error(f'#{n.decode()} without what')
            self.p += 1
        if n == b'begin':                       # the next variables from an address
            self.add[VBACKUP] = self.add[self.i]
            self.add[self.i] = self.calc()
        elif n == b'end':
            self.add[self.i] = self.add[VBACKUP]
        elif n == b'skip':                      # some bytes left out
            self.add[self.i] += self.calc()
        elif n == b'delete':                    # a name forgotten
            if self.ch() != 95 and not isalpha(self.ch()):
                raise Error('#delete without a name')
            self.str_get()
            if self.locals is not None and self.cv.n in self.locals:
                del self.locals[self.cv.n]
            elif self.cv.n in self.globals:
                del self.globals[self.cv.n]
            elif self.cv.n in self.functions:
                self.functions = dict(self.functions)
                del self.functions[self.cv.n]
            else:
                raise Error(f'{self.cv.n.decode()}: not declared')
        else:
            raise Error(f'#{n.decode()}')
        if self.ch() == 32:
            self.p += 1
        return LVM_NULL

    def load_data(self):
        """#loaddata's values: =load("file", start, size), or as initial values are given."""
        if self.ch() != 61:
            raise Error('#loaddata without =')
        self.p += 1
        if isalpha(self.ch()):
            self.str_get()
            if self.cv.n != b'load':
                raise Error('#loaddata =' + self.cv.n.decode())
            if self.ch() != 40 or self.ch(1) != 34:
                raise Error('load( without "')
            self.p += 2
            e = self.p
            while self.ch() != 34:
                self.p += 1
            name = bytes(self.s[e:self.p]).decode('gb18030')
            self.p += 1
            start = size = 0
            if self.ch() == 44:
                self.p += 1
                start = self.calc()
                if self.ch() == 44:
                    self.p += 1
                    size = self.calc()
            if self.ch() != 41:
                raise Error('load(...) without )')
            self.p += 1
            if self.open_file is None:
                raise Error(f'load("{name}"): no files here')
            data = self.open_file(name)
            data = data[start:] if start > 0 else data
            if size > 0:
                data = data[:size]
            self.put(len(data), 2)
            self.out += data
            return
        at = self.offset
        self.put(self.cv.b, 2)
        if self.cv.t == GLOB_VAR or isdigit(self.ch()):
            self.put(self.calc(), self.cv.b)
        else:
            self.w_jmp(at, self.var_init(False), 2)
        if self.i == VGLOBOLE:
            self.ary += self.offset - at + 3

    # Expressions: values pushed as they come, operators kept on a stack by level and written
    # when one of a lower level (or the end) comes. A number after an operator that takes one
    # joins it (45-51). Unary - * & are told by the character before them.
    def index_into(self, e):
        """The indexes after an array's [: each times the rest of the dimensions, added up.
        Returns how many, and the token after the last ]."""
        i = 0
        while True:
            self.exp(self.mark())
            if i:
                self.put(33, 1)
                self.hp -= 1
            i += 1
            if i < e.d[0]:
                self.put(71, 1)
                self.put(e.d[i], 2)
            elif i > e.d[0]:
                raise Error(f'{e.n.decode("gb18030")}: more indexes than dimensions')
            cmd = self.mark()
            if cmd != L_M_BRAC:
                return i, cmd

    def amp_before(self):
        """&(&a): an & two places before the name just read."""
        return self.s[self.p - len(self.cv.n) - 4] == 38

    def exp(self, cmd):
        e = Var()
        ev = i = j = k = f = tv = sv = 0
        o = []
        st = 'START'
        while True:
            if st == 'START':
                if cmd <= V_POINT + P_UNI_A:
                    if cmd <= PART_VAR:         # a variable
                        j = cmd
                        cmd = self.mark()
                        st = 'VAR_DEAL'
                        continue
                    if cmd <= PART_ARR:         # an array
                        if self.ch() != 91:
                            st = 'NUM_DEAL' if cmd == GLOB_ARR else 'ADD_GET'
                            continue
                        self.p += 1
                        e = self.cv.copy()
                        j = cmd
                        sv += 1
                        i, cmd = self.index_into(e)
                        if i == e.d[0]:
                            if e.b > 1:
                                self.put(74 | (e.b << 7), 3)
                            if o:
                                k = o[-1][1]
                                if k in (30, 29):
                                    st = 'ARR_GIVE'
                                    continue
                                if k == 20:
                                    o.pop()
                                    self.put((j + 19) | (e.v << 8), 3)
                                    st = 'POP'
                                    continue
                                if k == 54 and self.o[0] == 9:
                                    st = 'ARR_GET'
                                    continue
                            st = 'ARR_GIVE' if self.o[0] in (9, 2) else 'ARR_GET'
                            continue
                        for k in range(i + 1, e.d[0]):
                            e.d[i] *= e.d[k]
                        self.move(-2)
                        self.put(e.d[i] * e.b, 2)
                        self.put((j + 19) | (e.v << 8), 3)
                        st = 'POP'
                        continue
                    if cmd <= P_UNI_A or cmd >= V_POINT + G_STU_V:     # a struct or union
                        j = cmd & 1
                        if self.ch() not in b'.[':
                            self.cv.v &= 0xFFFF
                            if cmd >= V_POINT + G_STU_V:
                                st = 'ADPT_GET'
                            elif j:
                                st = 'ADD_GET'
                            else:
                                st = 'NUM_DEAL'
                            continue
                        e = self.cv.copy()
                        ev = e.v
                        e.v = f = 0
                        tv = sv
                        st = 'STU_LOOP'
                        continue
                    if cmd <= V_POINT + PART_VAR:   # a reference to a variable
                        j = cmd & 1
                        cmd = self.mark()
                        st = 'VPT_DEAL'
                        continue
                    j = cmd & 1                 # a reference to an array
                    if self.ch() != 91:
                        st = 'ADPT_GET'
                        continue
                    self.p += 1
                    e = self.cv.copy()
                    sv += 1
                    i, cmd = self.index_into(e)
                    if i == e.d[0]:
                        if e.b > 1:
                            self.put(74 | (e.b << 7), 3)
                        if o:
                            k = o[-1][1]
                            if k in (30, 29):
                                st = 'APT_GIVE'
                                continue
                            if k == 20:
                                o.pop()
                                self.put((j * 10 + 5) | (e.v << 8), 3)
                                self.put(33, 1)
                                st = 'POP'
                                continue
                            if k == 54 and self.o[0] == 9:
                                st = 'APT_GET'
                                continue
                        st = 'APT_GIVE' if self.o[0] in (9, 2) else 'APT_GET'
                        continue
                    for k in range(i + 1, e.d[0]):
                        e.d[i] *= e.d[k]
                    self.move(-2)
                    self.put(e.d[i] * e.b, 2)
                    self.put((j * 10 + 5) | (e.v << 8), 3)
                    self.put(33, 1)
                    self.put(23, 3)
                    st = 'POP'
                    continue
                if cmd == NUMBER:
                    st = 'NUM_DEAL'
                    continue
                if cmd in (LVM_SUB, LVM_FUN):   # a call
                    e = self.cv.copy()
                    i = 0
                    self.p += 1
                    if self.ch() != 41:
                        while True:
                            self.exp(self.mark())
                            i += 1
                            if self.s[self.p - 1] != 44:
                                break
                    else:
                        self.p += 1
                    if e.d[1] != i and e.v not in (184, 130):
                        raise Error(f'{e.n.decode("gb18030")}: {i} parameters, not {e.d[1]}')
                    if cmd == LVM_FUN:
                        if e.v in (184, 130):
                            self.put(1, 1)
                            self.put(i, 1)
                        elif e.v & 0xFF == SYSTEM_CODE:     # System.Name: its number, then System
                            self.put(1, 1)
                            self.put(e.v >> 8, 1)
                        self.put(e.v, 1)
                    else:
                        self.put(61, 1)
                        if e.v:
                            self.put(e.v, 3)
                        else:
                            self.sav_jmp(e.d[0] + (JP_SUB << 13), self.offset)
                            self.put(0, 3)
                    if e.b:
                        sv += 1
                    self.hp += (1 if e.b else 0) - i
                    cmd = self.mark()
                    st = 'POP'
                    continue
                if cmd == LVM_SIGN:
                    c = self.o[1]
                    if c in (42, 34, 35):       # * - &: unary after no value
                        before = self.s[self.p - 2]
                        if not (isalnum(before) or before in b'_])') or not sv:
                            if c == 34:
                                if isdigit(self.ch()):
                                    self.cv.v = -self.num_get()
                                    st = 'NUM_DEAL'
                                    continue
                                self.o[1] = 28
                            elif c == 35:
                                self.o[1] = 20
                            else:
                                self.o[1] = 54
                            self.o[0] = 2
                    while o and sv >= 2:
                        top = o.pop()
                        if top[0] == 9:         # = binds from the right
                            top[0] = 10
                        if top[0] <= self.o[0]:
                            self.put(top[1], 1)
                            sv -= 1
                            self.hp -= 1
                        else:
                            o.append(top)
                            break
                    o.append(list(self.o))
                    st = 'END'
                    continue
                if cmd == L_S_BRAC:
                    self.exp(self.mark())
                    sv += 1
                    cmd = self.mark()
                    st = 'POP'
                    continue
                if R_M_BRAC <= cmd <= R_B_BRAC:     # ] ) , ; }: the end
                    while o and sv > 1:
                        if o[-1][0] <= self.o[0]:
                            top = o.pop()
                            self.put(top[1], 1)
                            if top[0] != 2:
                                sv -= 1
                                self.hp -= 1
                        else:
                            break
                    if self.hp and cmd == LVM_SEMI:
                        self.hp = 0
                        self.put(56, 1)
                    if o or sv > 1:
                        raise Error('an expression left unfinished')
                    return
                if cmd == STRING:
                    self.put(13, 1)
                    while self.ch() != 34:
                        c = self.ch()
                        if c == 92:
                            self.p += 1
                            c = {110: 10, 114: 13, 116: 9, 98: 8}.get(self.ch(), self.ch())
                        self.put(c, 1)
                        self.p += 1
                    self.put(0, 1)
                    self.p += 1
                    self.hp += 1
                    sv += 1
                    st = 'END'
                    continue
                if cmd == LVM_SIZE:
                    self.p += 1
                    self.str_get()
                    self.p += 1
                    v = self.chk_byte(self.cv.n)
                    if v > 4:
                        self.str_get()
                        self.p += 1
                        if self.seek_var():
                            raise Error(f'struct {self.cv.n.decode()}: none')
                        v = self.cv.b
                    elif v < 0:
                        if self.seek_var():
                            raise Error(f'{self.cv.n.decode()}: not declared')
                        v = self.cv.d[self.cv.d[0]] * self.cv.b if self.cv.t in (GLOB_ARR, PART_ARR) \
                            else self.cv.b
                    self.cv.v = v
                    st = 'NUM_DEAL'
                    continue
                if LVM_TEXT <= cmd <= LVM_GBUF and cmd in (LVM_TEXT, LVM_GRAPH, LVM_GBUF):
                    self.put(cmd - _LVM_T, 1)
                    sv += 1
                    self.hp += 1
                    st = 'END'
                    continue
                if cmd != LVM_NULL:
                    raise Error(f'not in an expression: {cmd}')
                st = 'END'
                continue

            if st == 'VAR_DEAL':
                self.hp += 1
                sv += 1
                if o:
                    k = o[-1][1]
                    if k in (30, 29):
                        st = 'VAR_GIVE'
                        continue
                    if k == 20:
                        o.pop()
                        self.put((j * 23 + 2) | (self.cv.v << 8), 3)
                        st = 'POP'
                        continue
                    if k == 54 and self.o[0] == 9:
                        st = 'VAR_GET'
                        continue
                st = 'VAR_GIVE' if self.o[0] in (9, 2) else 'VAR_GET'
                continue
            if st == 'VAR_GIVE':
                self.put(3, 1)
                self.put(self.cv.v | (self.cv.b << 16) | (j << 23), 4)
                if self.o[0] == 2:
                    self.put(self.o[1], 1)
                    cmd = self.mark()
                st = 'POP'
                continue
            if st == 'VAR_GET':
                self.put(((self.cv.b >> 1) + j * 10 + 4) | (self.cv.v << 8), 3)
                st = 'POP'
                continue
            if st == 'ADD_GET':
                self.hp += 1
                sv += 1
                self.put(25 | (self.cv.v << 8), 3)
                cmd = self.mark()
                st = 'POP'
                continue
            if st == 'ARR_GIVE':
                self.put(((e.b >> 1) + j * 10 - 30) | (e.v << 8), 3)
                if self.o[0] == 2:
                    self.put(self.o[1], 1)
                    cmd = self.mark()
                st = 'POP'
                continue
            if st == 'ARR_GET':
                self.put(((e.b >> 1) + j * 10 - 33) | (e.v << 8), 3)
                st = 'POP'
                continue
            if st == 'STU_LOOP':
                if e.t >= V_POINT:              # through a reference: its value first
                    f |= 1
                    if self.ch() not in b'.[' and o and not i and o[-1][1] == 20:
                        o.pop()
                        e.b = 2
                        e.t = PART_VAR
                        st = 'SPT_START'
                        continue
                    if sv == tv:
                        self.hp += 1
                        sv += 1
                        self.put(j * 10 + 5, 1)
                    else:
                        self.put(8, 1)
                    self.put(ev, 2)
                    ev &= 0xFFFF0000
                    e.t -= V_POINT
                st = 'SPT_START'
                continue
            if st == 'SPT_START':
                cmd = self.mark()
                i = 0
                if cmd == L_M_BRAC:
                    i, cmd = self.index_into(e)
                    sv += 1
                    if i == e.d[0]:
                        if e.t <= PART_ARR:
                            if e.b > 1:
                                self.put(74 | (e.b << 7), 3)
                        elif e.b:
                            self.put(71 | (e.b << 8), 3)
                        i = 2
                    else:
                        for k in range(i + 1, e.d[0]):
                            e.d[i] *= e.d[k]
                        self.move(-2)
                        self.put(e.d[i] * e.b, 2)
                        i = 1
                while sv > tv + 1:
                    self.put(33, 1)
                    sv -= 1
                    self.hp -= 1
                if cmd == POINT:                # a member
                    self.str_get()
                    self.cv.n += bytes([(ev >> 16) & 0xFF])
                    if self.seek_var():
                        raise Error(f'{self.cv.n[:-1].decode()}: no such member')
                    ev = (ev & 0xFFFF) + self.cv.v
                    e = self.cv.copy()
                    st = 'STU_LOOP'
                    continue
                if sv == tv and e.t <= PART_VAR:    # a plain variable after all
                    self.cv.b = e.b
                    self.cv.v = ev & 0xFFFF
                    if self.amp_before():
                        o.append([2, 20])
                    st = 'VAR_DEAL'
                    continue
                if e.t <= PART_VAR or (i == 2 and e.t <= PART_ARR):
                    if f:
                        j = 0
                    if o:
                        k = o[-1][1]
                        if k in (30, 29):
                            st = 'STU_GIVE'
                            continue
                        if k == 20:
                            o.pop()
                            self.put((69 if f else j + 23) | (ev << 8), 3)
                            st = 'POP'
                            continue
                        if k == 54 and self.o[0] == 9:
                            st = 'STU_GET'
                            continue
                    st = 'STU_GIVE' if self.o[0] in (9, 2) else 'STU_GET'
                    continue
                if i:
                    self.put(69 if f or not j else 24, 1)
                elif sv == tv:
                    self.hp += 1
                    sv += 1
                    self.put(j * 23 + 2, 1)
                else:
                    self.put(69, 1)
                self.put(ev, 2)
                st = 'POP'
                continue
            if st == 'STU_GIVE':
                if f and e.b == 1:
                    self.put(69 | (ev << 8), 3)
                    self.put(55, 1)
                else:
                    self.put(((e.b >> 1) + j * 10 + 10) | (ev << 8), 3)
                if self.o[0] == 2:
                    self.put(self.o[1], 1)
                    cmd = self.mark()
                st = 'POP'
                continue
            if st == 'STU_GET':
                if f and e.b == 1:
                    self.put(69 | (ev << 8), 3)
                    self.put(54, 1)
                else:
                    self.put(((e.b >> 1) + j * 10 + 7) | (ev << 8), 3)
                st = 'POP'
                continue
            if st == 'VPT_DEAL':
                self.hp += 1
                sv += 1
                if o:
                    k = o[-1][1]
                    if k in (30, 29):
                        st = 'VPT_GIVE'
                        continue
                    if k == 20:                 # &: the reference's own value
                        o.pop()
                        if self.amp_before():
                            o.append([2, 20])
                        self.hp -= 1
                        sv -= 1
                        self.cv.b = 2
                        st = 'VAR_DEAL'
                        continue
                    if k == 54 and self.o[0] == 9:
                        st = 'VPT_GET'
                        continue
                st = 'VPT_GIVE' if self.o[0] in (9, 2) else 'VPT_GET'
                continue
            if st == 'VPT_GIVE':
                self.put((j * 10 + 5) | (self.cv.v << 8), 3)
                if self.cv.b == 1:
                    self.put(55, 1)
                else:
                    self.put((self.cv.b >> 1) + 10, 3)
                if self.o[0] == 2:
                    self.put(self.o[1], 1)
                    cmd = self.mark()
                st = 'POP'
                continue
            if st == 'VPT_GET':
                self.put((j * 10 + 5) | (self.cv.v << 8), 3)
                if self.cv.b == 1:
                    self.put(54, 1)
                else:
                    self.put((self.cv.b >> 1) + 7, 3)
                st = 'POP'
                continue
            if st == 'ADPT_GET':
                cmd = self.mark()
                if o and o[-1][1] == 20:        # &: the reference's own value
                    o.pop()
                    if self.amp_before():
                        o.append([2, 20])
                    self.cv.b = 2
                    st = 'VAR_DEAL'
                    continue
                self.hp += 1
                sv += 1
                self.put((j * 10 + 5) | (self.cv.v << 8), 3)
                st = 'POP'
                continue
            if st == 'APT_GIVE':
                self.put((j * 10 + 5) | (e.v << 8), 3)
                self.put(33, 1)
                if e.b == 1:
                    self.put(55, 1)
                else:
                    self.put((e.b >> 1) + 10, 3)
                if self.o[0] == 2:
                    self.put(self.o[1], 1)
                    cmd = self.mark()
                st = 'POP'
                continue
            if st == 'APT_GET':
                self.put((j * 10 + 5) | (e.v << 8), 3)
                self.put(33, 1)
                if e.b == 1:
                    self.put(54, 1)
                else:
                    self.put((e.b >> 1) + 7, 3)
                st = 'POP'
                continue
            if st == 'NUM_DEAL':
                v = self.cv.v
                if v < -32768 or v >= 32768:
                    self.put(3, 1)
                    self.put(v, 4)
                else:
                    if o:
                        c = o[-1][1]
                        if len(o) > sv:         # !1, ~1
                            if c == 41:
                                self.cv.v = -1 if self.cv.v == 0 else 0
                                o.pop()
                            elif c == 37:
                                self.cv.v = ~self.cv.v
                                o.pop()
                            st = 'NUM'
                            continue
                        if c == 33:
                            c = 69
                        elif c == 34:
                            c = 70
                        elif 42 <= c <= 52:
                            c = c + 29 if c <= 47 else 77 if c == 48 else 130 - c if c <= 50 else c + 27
                        else:
                            st = 'NUM'
                            continue
                        ev2 = self.cv.v
                        cmd = self.mark()
                        if self.o[0] < o[-1][0]:    # what follows binds tighter: a value of its own
                            if ev2 >> 8:
                                self.put(2 | (ev2 << 8), 3)
                            else:
                                self.put(1 | (ev2 << 8), 2)
                            self.hp += 1
                            sv += 1
                            st = 'START'
                            continue
                        self.put(c | (ev2 << 8), 3)
                        o.pop()
                        st = 'START'
                        continue
                    st = 'NUM'
                    continue
                self.hp += 1
                sv += 1
                cmd = self.mark()
                st = 'POP'
                continue
            if st == 'NUM':
                v = self.cv.v
                if v >> 8:
                    self.put(2 | (v << 8), 3)
                else:
                    self.put(1 | (v << 8), 2)
                self.hp += 1
                sv += 1
                cmd = self.mark()
                st = 'POP'
                continue
            if st == 'END':
                cmd = self.mark()
                st = 'START'
                continue
            if st == 'POP':                     # unary operators after their value
                while o:
                    top = o.pop()
                    k = top[1]
                    if top[0] == 2:
                        if k == 54:
                            if self.o[0] == 9:
                                k = 55
                            elif cmd == R_S_BRAC:
                                if (self.ch() == 43 and self.ch(1) == 43) or (self.ch() == 45 and self.ch(1) == 45):
                                    k = 55
                            elif o and o[-1][1] in (29, 30):
                                k = 55
                        elif k == 20:
                            continue
                        self.put(k, 1)
                    else:
                        o.append(top)
                        break
                st = 'START'
                continue
            raise Error(f'state {st}')

    # Statements. A construct is closed after the statement that follows its head; a jump to a
    # place not reached yet is kept by its kind and nesting and filled in when it comes.
    def take_or_fail(self):
        if self.hp:
            self.hp = 0
            self.put(56, 1)
        else:
            raise Error('a condition without a value')

    def fun_deal(self):
        dp = self.jp_j
        while True:
            cmd = self.mark()
            if cmd <= LVM_SEMI:
                self.exp(cmd)
                if self.hp:
                    raise Error('values left on the stack')
            elif cmd == LVM_IF:
                self.jp_j += 1
                self.jp_f[self.jp_j] = cmd
                self.p += 1
                self.exp(self.mark())
                self.take_or_fail()
                self.sav_jmp(self.jp_j + (JP_IF << 13), self.offset + 1)
                self.put(57, 4)
                continue
            elif cmd == LVM_WHILE:
                self.jp_j += 1
                self.jp_f[self.jp_j] = cmd
                self.jp_t[self.jp_i] = self.offset
                self.jp_i += 1
                self.p += 1
                self.exp(self.mark())
                self.take_or_fail()
                self.sav_jmp(self.jp_j + (JP_WHILE << 13), self.offset + 1)
                self.put(57, 4)
                continue
            elif cmd == LVM_DO:
                self.jp_j += 1
                self.jp_f[self.jp_j] = cmd
                self.jp_t[self.jp_i] = self.offset
                self.jp_i += 1
                if self.ch() == 32:
                    self.p += 1
                continue
            elif cmd == LVM_FOR:
                self.jp_j += 1
                self.jp_f[self.jp_j] = cmd
                self.p += 1
                self.exp(self.mark())
                self.jp_t[self.jp_i] = self.offset
                self.jp_i += 1
                step_jump = 0
                if self.ch() != 59:             # the condition
                    self.exp(self.mark())
                    cmd = 0
                    self.sav_jmp(self.jp_j + (JP_FOR << 13), self.offset + 1)
                    self.put(57, 4)
                else:
                    self.p += 1
                if self.ch() != 41:             # the step, jumped over the first time
                    step_jump = self.offset + 1
                    self.put(59, 4)
                    self.jp_i -= 1
                    first = self.jp_t[self.jp_i]
                    self.jp_t[self.jp_i] = self.offset
                    self.jp_i += 1
                    self.exp(self.mark())
                    self.take_or_fail()
                    if not cmd:
                        self.put(59, 1)
                        self.put(first, 3)
                else:
                    self.p += 1
                if step_jump:
                    self.w_jmp(step_jump, self.offset, 3)
                continue
            elif cmd == R_B_BRAC:
                return
            elif cmd == L_B_BRAC:
                self.fun_deal()
            elif cmd == LVM_BRK:
                if not self.jp_i:
                    raise Error('break outside a loop')
                self.sav_jmp(self.jp_i + (JP_BRK << 13), self.offset + 1)
                self.put(59, 4)
                self.p += 1
            elif cmd == LVM_CONT:
                t = self.jp_j
                while self.jp_f[t] <= LVM_ELSE and t:
                    t -= 1
                if self.jp_f[t] == LVM_DO:
                    self.sav_jmp(self.jp_i + (JP_CONT << 13), self.offset + 1)
                    self.put(59, 4)
                elif self.jp_i:
                    self.put(59, 1)
                    self.put(self.jp_t[self.jp_i - 1], 3)
                else:
                    raise Error('continue outside a loop')
                self.p += 1
            elif cmd == LVM_GOTO:
                self.p += 1
                self.cv.v = 0
                self.str_get()
                if self.seek_var():
                    cv = self.cv
                    cv.t, cv.v, cv.d = LVM_LABEL, 0, [self.ln, 0, 0, 0, 0]
                    self.ln += 1
                    self.sav_var()
                    self.sav_jmp(cv.d[0] + (JP_LABEL << 13), self.offset + 1)
                    self.put(59, 4)
                elif not self.cv.v:
                    self.sav_jmp(self.cv.d[0] + (JP_LABEL << 13), self.offset + 1)
                    self.put(59, 4)
                else:
                    self.put(59, 1)
                    self.put(self.cv.v, 3)
                self.p += 1
            elif cmd == LVM_RET:
                if self.sub:
                    if self.ch() == 59:
                        raise Error('return without its value')
                    if self.ch() == 32:
                        self.p += 1
                    self.exp(self.mark())
                    if not self.hp:             # the take at its ; is the return's
                        self.p -= 1
                        if self.out[-1] != 56:
                            raise Error('return without a value')
                        self.move(-1)
                    self.hp = 0
                    self.put(63, 1)
                elif self.ch() == 59:
                    self.put(64 if self.ma else 63, 1)
                else:
                    raise Error('a value returned from a void function')
                self.p += 1
            elif cmd != LVM_NULL:
                raise Error(f'not a statement: {cmd}')
            # after a statement: the constructs it ends
            restart = False
            while self.jp_j > dp:
                kind = self.jp_f[self.jp_j]
                if kind <= LVM_ELSE:
                    if self.ch() == 101:
                        self.str_get()
                        if self.cv.n == b'else' and kind != LVM_ELSE:
                            self.seek_jmp(self.jp_j + (JP_IF << 13), 4)
                            self.sav_jmp(self.jp_j + (JP_IF << 13), self.offset + 1)
                            self.put(59, 4)
                            if self.ch() == 32:
                                self.p += 1
                            self.jp_f[self.jp_j] = LVM_ELSE
                            restart = True
                            break
                        self.p -= len(self.cv.n)
                    self.seek_jmp(self.jp_j + (JP_IF << 13), 0)
                else:
                    if kind <= LVM_WHILE:
                        self.put(59, 1)
                        self.jp_i -= 1
                        self.put(self.jp_t[self.jp_i], 3)
                        self.seek_jmp(self.jp_j + ((JP_FOR if kind == LVM_FOR else JP_WHILE) << 13), 0)
                    else:
                        while self.seek_jmp(self.jp_i + (JP_CONT << 13), 0):
                            pass
                        self.mark()
                        self.p += 1
                        self.exp(self.mark())
                        self.take_or_fail()
                        self.put(58, 1)
                        self.jp_i -= 1
                        self.put(self.jp_t[self.jp_i], 3)
                    while self.seek_jmp(self.jp_i + (JP_BRK << 13) + 1, 0):
                        pass
                self.jp_j -= 1
            if restart:
                continue

    def compile(self):
        while True:
            self.i = VGLOBOLE
            self.add[VPART] = 5
            self.fun_deal()
            self.w_jmp(self.jp_sub, self.add[VPART], 2)
            if self.sub:
                self.put(1, 2)
            self.put(64 if self.ma else 63, 1)
            self.locals = None
            self.ln = 0
            self.sn = self.ts
            for kind, at in self.jumps:
                if kind >> 13 != JP_SUB:
                    raise Error('a jump to nowhere (a label gone to and not there?)')
            if not self.ch():
                break
        if self.jumps:
            raise Error('a call of a function never defined')
        if not self.mai:
            raise Error('no main')
        if self.add[VGLOBOLE] > 0x7800:
            raise Error('too many globals')
        self.w_jmp(self.jp_var, self.add[VGLOBOLE], 2)
        if self.la:
            v = self.offset - self.ary
            self.w_jmp(5, 0x80 - ((v + 0xFE) >> 8), 1)
            self.w_jmp(6, self.ary + 0x11, 2)
        if self.tmp:                            # initial values given late, then main
            self.w_jmp(self.jp_var + 3, self.offset, 3)
            self.out += self.tmp
            self.ary += len(self.tmp)
            main = self.globals[b'main']
            self.put((main.v << 8) | 0x3B, 4)
        return bytes(self.out)


def gb_text(raw):
    """A source's bytes in GB2312: a file in UTF-8 with more than ASCII in it is turned into it
    (a GB2312 file is hardly ever good UTF-8), any other kept as it is."""
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError:
        return raw
    return text.encode('gb18030') if not text.isascii() else raw


def compile_source(src, table='gp160', folder=None):
    """Source bytes (GB2312) to a .lav's bytes. Headers (#include) and #loaddata's files are
    read from folder, if given."""
    def read(name):
        return open(os.path.join(folder, name), 'rb').read()
    found = read if folder is not None else None
    return Compiler(preprocess(src, include=found), function_table(table), found).compile()


def main():
    args = sys.argv[1:]
    table = 'gp160'
    if '--table' in args:
        k = args.index('--table')
        table = args[k + 1]
        del args[k:k + 2]
    if len(args) != 2:
        sys.exit('usage: lavac.py SOURCE.txt OUT.lav [--table gp160|common|lavax35]')
    try:
        data = compile_source(gb_text(open(args[0], 'rb').read()), table, os.path.dirname(os.path.abspath(args[0])))
    except (Error, OSError) as e:
        sys.exit(f'{args[0]}: {e}')
    open(args[1], 'wb').write(data)


if __name__ == '__main__':
    main()
