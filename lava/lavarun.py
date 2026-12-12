# Run a LAVA program on the PC: the machine as the GP160's interpreter has it (README.md, The
# machine; vm/ is the judge where this leaves a question), its text printed, its files in a folder.
# For testing programs, the compiler above all, quickly and without the probe. The screen, the
# drawing and the sound do nothing here; keys come from --keys.
# Usage: python3 lavarun.py PROGRAM.lav [--root DIR] [--keys TEXT] [--quiet] [--profile]
#
# The root stands for the GP160's top folder (default: the folder the program is in, which is
# then its folder LAVA's place too); the program starts in ROOT/LAVA if there is one, else in
# ROOT. Keys: the characters of TEXT one by one (\n for Enter, 13); when they run out, a program
# asking for a key ends. What the program printed goes to the standard output as it comes.
# --profile: then how many instructions ran in each function (by where its func instruction is)
# and in the busiest places, to find what to make faster.
import math
import os
import sys
import time

TEXT, SCREEN_TOP, GBUF = 0x02C0, 0x11A0, 0x6EC0
RING, RING_END = 0x7A00, 0x7C00             # the ring of strings, as programs see it
PROGRAM_START, PROGRAM_END = 0x2000, 0x66C0  # end is exclusive
STACK_MOST = 63
FILES_OPEN = 3
NAME_MOST = 16


class Stop(Exception):
    """The program stopped: by its end, by exit, or by something wrong (message)."""
    def __init__(self, message=None):
        super().__init__(message or 'end')
        self.message = message


def s32(v):
    v &= 0xFFFFFFFF
    return v - 0x100000000 if v & 0x80000000 else v


class Files:
    """The GP160's file system as the interpreter shows it: folders and files under a root, a
    current folder that a path's folders change, names of up to 16 bytes, three files open."""

    def __init__(self, root, start):
        self.root = os.path.abspath(root)
        self.here = start                  # the current folder, as a list of names
        self.open = {}                      # handle: [path, mode, data, place]

    def host(self, folder, name=None):
        parts = [p.decode('gb18030') for p in folder + ([name] if name is not None else [])]
        return os.path.join(self.root, *parts)

    def enter(self, name):
        """Into the folder name from the current one: .. up, . or nothing here."""
        if name in (b'', b'.'):
            return True
        if name == b'..':
            if self.here:
                self.here = self.here[:-1]
            return True
        if not os.path.isdir(self.host(self.here, name)):
            return False
        self.here = self.here + [name]
        return True

    def walk(self, path):
        """The path's folders entered (from the top if it starts with /); its last name, or None
        if a folder is not there."""
        if len(path) > 63 or any(len(name) > NAME_MOST for name in path.split(b'/')):
            return None
        if path.startswith(b'/'):
            self.here = []
            path = path[1:]
        names = path.split(b'/')
        for name in names[:-1]:
            if not self.enter(name):
                return None
        return names[-1]

    @staticmethod
    def mode(text):
        base = {b'r': 0, b'w': 4, b'a': 8}.get(text[:1])
        if base is None:
            return 0
        rest = text[1:]
        if any(c not in b'b+' for c in rest):
            return 0
        return base + 1 + (b'b' in rest) + 2 * (b'+' in rest)

    def fopen(self, name, mode_text):
        mode = self.mode(mode_text)
        name = self.walk(name)
        if name is None or mode == 0 or not name:
            return 0
        free = [h for h in range(0x80, 0x80 + FILES_OPEN) if h not in self.open]
        if not free:
            return 0
        path = self.host(self.here, name)
        if self.is_open(path):
            return 0
        if 5 <= mode <= 8:
            if os.path.isdir(path):
                return 0
            data = bytearray()
            open(path, 'wb').close()
        else:
            if not os.path.isfile(path):
                return 0
            data = bytearray(open(path, 'rb').read())
        self.open[free[0]] = [path, mode, data, len(data) if mode >= 9 else 0]
        return free[0]

    def is_open(self, path):
        return any(f[0] == path for f in self.open.values())

    def save(self, h):
        path, mode, data, place = self.open[h]
        open(path, 'wb').write(data)

    def fclose(self, h):
        if h in self.open:
            del self.open[h]

    def read(self, h, n):
        f = self.open.get(h)
        if f is None or f[1] in (5, 6, 9, 10) or f[3] >= len(f[2]):
            return b''
        data = bytes(f[2][f[3]:f[3] + n])
        f[3] += len(data)
        return data

    def write(self, h, data):
        f = self.open.get(h)
        if f is None or not 5 <= f[1] <= 10:    # r, r+ and a+ open to read: no writing
            return 0
        if f[3] < len(f[2]):
            raise Stop('a write over bytes already in a file (on the GP160 a slow rewrite of flash, '
                       'and fwrite gives 0)')
        f[2][f[3]:f[3] + len(data)] = data
        f[3] += len(data)
        self.save(h)
        return len(data)

    def seek(self, h, offset, base):
        f = self.open.get(h)
        if f is None:
            return -1
        at = offset + (0 if base == 0 else f[3] if base == 1 else len(f[2]))
        if at < 0 or at > len(f[2]):
            return -1
        f[3] = at
        return at


class Machine:
    def __init__(self, code, root, keys=b'', quiet=False, folder=None):
        if code[:3] != b'LAV':
            raise Stop('not a LAVA program')
        self.code = code
        self.mem = bytearray(0x10000)
        self.stack = []
        self.pc = 16
        self.frame = 0
        self.next = 0x2000
        self.result = 0
        self.strkey = 0
        self.ring = RING
        self.keys = list(keys)
        self.quiet = quiet
        self.printed = bytearray()
        self.seed = 1
        self.files = Files(root, folder if folder is not None else
                           ([b'LAVA'] if os.path.isdir(os.path.join(root, 'LAVA')) else []))
        self.exit_code = 0
        self.exec_depth = 0
        self.exec_locked = False
        self.command_line = b''             # what Exec gave this program (GetCommandLine)
        self.steps = 0
        self.counts = None                  # set to [0] * len(code): instructions run at each place

    # Memory.
    def load(self, at, size, signed=True):
        at &= 0xFFFF
        if size == 1:
            return self.mem[at]
        v = int.from_bytes(self.mem[at:at + size], 'little')
        if size == 2 and signed and v & 0x8000:
            v -= 0x10000
        elif size == 4:
            v = s32(v)
        return v

    def store(self, at, size, v):
        at &= 0xFFFF
        self.mem[at:at + size] = (v & (1 << 8 * size) - 1).to_bytes(size, 'little')

    def string(self, at):
        at &= 0xFFFF
        e = self.mem.index(0, at)
        return bytes(self.mem[at:e])

    def put_string(self, at, data):
        at &= 0xFFFF
        self.mem[at:at + len(data) + 1] = data + b'\0'

    def out(self, data):
        self.printed += data
        if not self.quiet:
            sys.stdout.write(data.decode('gb18030', 'replace'))
            sys.stdout.flush()

    def push(self, v):
        if len(self.stack) >= STACK_MOST:
            raise Stop('the value stack is full')
        self.stack.append(s32(v))

    def pop(self):
        if not self.stack:
            raise Stop('a value taken from the empty stack')
        return self.stack.pop()

    def key(self):
        if not self.keys:
            raise Stop()
        return self.keys.pop(0)

    # The run.
    def run(self, most=None):
        code, mem, stack = self.code, self.mem, self.stack
        load, store, push, pop = self.load, self.store, self.push, self.pop
        counts = self.counts
        try:
            while True:
                pc = self.pc
                op = code[pc]
                if counts is not None:
                    counts[pc] += 1
                pc += 1
                self.steps += 1
                if most is not None and self.steps > most:
                    raise Stop('ran too long')
                if op >= 0x80:
                    self.pc = pc
                    self.function(op)
                    continue
                if op == 0x01:
                    push(code[pc]); pc += 1
                elif op == 0x02:
                    v = code[pc] | code[pc + 1] << 8
                    push(v - 0x10000 if v & 0x8000 else v); pc += 2
                elif op == 0x03:
                    push(int.from_bytes(code[pc:pc + 4], 'little')); pc += 4
                elif op == 0x0D:
                    push(self.push_string(pc))
                    pc = self.string_end
                elif 0x04 <= op <= 0x16:
                    a = code[pc] | code[pc + 1] << 8
                    pc += 2
                    if op <= 0x06:
                        push(load(a, (1, 2, 4)[op - 4]))
                    elif op <= 0x09:
                        push(load(a + pop(), (1, 2, 4)[op - 7]))
                    elif op <= 0x0C:
                        push((a + pop()) & 0xFFFF | (1, 2, 4)[op - 0x0A] << 16)
                    elif op <= 0x10:
                        push(load(self.frame + a, (1, 2, 4)[op - 0x0E]))
                    elif op <= 0x13:
                        push(load(self.frame + a + pop(), (1, 2, 4)[op - 0x11]))
                    else:
                        push((self.frame + a + pop()) & 0xFFFF | (1, 2, 4)[op - 0x14] << 16)
                elif op == 0x38:
                    self.result = pop()
                elif op == 0x39 or op == 0x3A or op == 0x3B:
                    target = code[pc] | code[pc + 1] << 8 | code[pc + 2] << 16
                    pc += 3
                    if op == 0x3B or (self.result == 0) == (op == 0x39):
                        pc = target
                elif 0x45 <= op <= 0x51:
                    b = code[pc] | code[pc + 1] << 8
                    if b & 0x8000:
                        b -= 0x10000
                    pc += 2
                    a = pop()
                    push(self.binary((0x21, 0x22, 0x2A, 0x2B, 0x2C, 0x2D, 0x2E, 0x2F, 0x30, 0x33, 0x34,
                                      0x32, 0x31)[op - 0x45], a, b))
                elif 0x21 <= op <= 0x34 and op not in (0x25, 0x29):
                    b = pop()
                    a = pop()
                    push(self.binary(op, a, b))
                elif op == 0x35:
                    v = pop()
                    ref = pop()
                    store(self.ref_address(ref), ref >> 16 & 0x7F, v)
                    push(v)
                elif op == 0x17:
                    a = code[pc] | code[pc + 1] << 8; pc += 2
                    push((a + pop()) & 0xFFFF)
                elif op == 0x18:
                    a = code[pc] | code[pc + 1] << 8; pc += 2
                    push((self.frame + a + pop()) & 0xFFFF)
                elif op == 0x19:
                    a = code[pc] | code[pc + 1] << 8; pc += 2
                    push((self.frame + a) & 0xFFFF)
                elif op == 0x1A:
                    push(TEXT)
                elif op == 0x1B:
                    push(SCREEN_TOP)
                elif op == 0x42:
                    push(GBUF)
                elif op == 0x1C:
                    push(-pop())
                elif op == 0x25:
                    push(~pop())
                elif op == 0x29:
                    push(-1 if pop() == 0 else 0)
                elif 0x1D <= op <= 0x20:
                    ref = pop()
                    at, size = self.ref_address(ref), ref >> 16 & 0x7F
                    v = load(at, size, False) if size in (1, 2, 4) else 0
                    n = v + (1 if op in (0x1D, 0x1F) else -1)
                    push(n if op <= 0x1E else v)
                    if size:
                        store(at, size, n)
                elif op == 0x36:
                    push(mem[pop() & 0xFFFF])
                elif op == 0x37:
                    push(pop() & 0xFFFF | 1 << 16)
                elif op == 0x3C:
                    base = code[pc] | code[pc + 1] << 8; pc += 2
                    if not PROGRAM_START <= base <= PROGRAM_END:
                        raise Stop('program memory full')
                    self.next = base
                elif op == 0x3D:
                    target = code[pc] | code[pc + 1] << 8 | code[pc + 2] << 16
                    pc += 3
                    if not PROGRAM_START <= self.next <= PROGRAM_END - 4:
                        raise Stop('program memory full')
                    store(self.next, 4, pc)
                    pc = target
                elif op == 0x3E:
                    size = code[pc] | code[pc + 1] << 8
                    count = code[pc + 2]
                    pc += 3
                    if (size < 5 + 4 * count or count > STACK_MOST or
                            not PROGRAM_START <= self.next <= PROGRAM_END - size):
                        raise Stop('program memory full')
                    caller = self.frame
                    self.frame = self.next
                    store(self.frame + 3, 2, caller)
                    self.next = self.frame + size
                    if count:
                        if len(stack) < count:
                            raise Stop('a value taken from the empty stack')
                        values = stack[-count:]
                        del stack[-count:]
                        for k, v in enumerate(values):
                            store(self.frame + 5 + 4 * k, 4, v)
                elif op == 0x3F:
                    self.next = self.frame
                    pc = load(self.frame, 4) & 0xFFFFFF
                    self.frame = load(self.frame + 3, 2, False)
                elif op == 0x40:
                    raise Stop()
                elif op == 0x41:
                    a = code[pc] | code[pc + 1] << 8
                    n = code[pc + 2] | code[pc + 3] << 8
                    pc += 4
                    for k in range(n):
                        mem[(a + k) & 0xFFFF] = code[pc + k]
                    pc += n
                elif op == 0x43:
                    self.strkey = code[pc]; pc += 1
                elif op in (0x00, 0x44):
                    pass
                else:
                    raise Stop(f'instruction {op:02X} at {pc - 1:#x}')
                self.pc = pc
        except Stop as e:
            for h in list(self.files.open):
                self.files.fclose(h)
            return e.message

    def push_string(self, pc):
        """0D: the string at pc copied into the ring of strings; its address, marked $10."""
        if self.ring >= RING_END - 0x100:
            self.ring = RING
        at = start = self.ring
        while True:
            c = self.code[pc] ^ self.strkey
            pc += 1
            if at < RING_END:
                self.mem[at] = c
                at += 1
            if c == 0:
                break
        if at >= RING_END:
            self.mem[RING_END - 1] = 0
        self.ring = at
        self.string_end = pc
        return start | 0x100000

    def ref_address(self, ref):
        at = ref & 0xFFFF
        if ref & 0x800000:
            at += self.frame
        return at & 0xFFFF

    @staticmethod
    def binary(op, a, b):
        if op == 0x21:
            return a + b
        if op == 0x22:
            return a - b
        if op == 0x23:
            return a & b
        if op == 0x24:
            return a | b
        if op == 0x26:
            return a ^ b
        if op == 0x27:
            return -1 if a and b else 0
        if op == 0x28:
            return -1 if a or b else 0
        if op == 0x2A:
            return a * b
        if op in (0x2B, 0x2C):
            ua, ub = abs(a) & 0xFFFFFFFF, abs(b) & 0xFFFFFFFF
            q, r = (0xFFFFFFFF, ua) if ub == 0 else divmod(ua, ub)
            if op == 0x2B:
                return -q if (a < 0) != (b < 0) else q
            return -r if a < 0 else r
        if op in (0x2D, 0x2E):
            n = b & 0xFFFFFFFF
            if n >= 32:
                return 0
            return a << n if op == 0x2D else (a & 0xFFFFFFFF) >> n
        return -1 if ((a == b, a != b, a <= b, a >= b, a > b, a < b)[op - 0x2F]) else 0

    # The built-in functions.
    def function(self, op):
        pop, push, mem = self.pop, self.push, self.mem
        if op in (0x82, 0xB8):                  # printf, sprintf
            n = pop()
            args = self.stack[-n:] if n else []
            del self.stack[-n:]
            if op == 0xB8:
                to, args = args[0], args[1:]
            text = self.format(self.string(args[0]), args[1:])
            if op == 0x82:
                self.out(text)
            else:
                self.put_string(to, text)
            return
        if op == lavac.SYSTEM_CODE:             # System: the number pushed last picks one
            name = SYSTEM_NAMES.get(pop())
            if name is None:
                push(0)
                return
        else:
            name = FUNCTION_NAMES.get(op)
        if name is None:
            raise Stop(f'function {op:02X}')
        params, value = SIGNATURES[name]
        args = [pop() for _ in range(params)][::-1]
        r = getattr(self, 'fn_' + name.replace('.', '_'), None)
        if r is None:
            if name in QUIET or name.startswith('System.'):     # (system.s: 0, or -1 for these)
                if value:
                    push(-1 if name in ('System.ComGetc', 'System.SndIfEnd') else 0)
                return
            raise Stop(f'function {name} is not here')
        v = r(*args)
        if value:
            push(v if v is not None else 0)

    def format(self, fmt, args):
        out, k, n = bytearray(), 0, 0
        while k < len(fmt):
            c = fmt[k]
            k += 1
            if c != 37 or k >= len(fmt):
                if c != 37:
                    out.append(c)
                continue
            c = fmt[k]
            k += 1
            if c in b'dcs':
                v = args[n] if n < len(args) else 0
                n += 1
                if c == 100:
                    out += str(v).encode()
                elif c == 99:
                    out.append(v & 0xFF)
                else:
                    out += self.string(v)
            else:
                out.append(c)
        return bytes(out)

    def fn_putchar(self, c):
        self.out(bytes([c & 0xFF]))

    def fn_getchar(self):
        return self.key()

    def fn_Inkey(self):
        return self.keys.pop(0) if self.keys else 0

    def fn_exit(self, code):
        self.exit_code = s32(code)
        raise Stop()

    def fn_Exec(self, path, param, flags):
        if self.exec_locked or self.exec_depth >= 8:
            return -1
        here = list(self.files.here)
        name = self.files.walk(self.string(path))
        if name is None:
            self.files.here = here
            return -1
        for handle in list(self.files.open):
            self.files.fclose(handle)
        try:
            code = open(self.files.host(self.files.here, name), "rb").read()
        except OSError:
            code = b""
        if not code.startswith(b"LAV\x12"):
            self.files.here = here
            return -1
        child = Machine(code, self.files.root, b"", self.quiet, list(self.files.here))
        child.keys = self.keys
        child.exec_depth = self.exec_depth + 1
        child.exec_locked = bool(flags & 128)
        child.command_line = self.string(param)[:255] if param & 0xFFFF else b''  # GetCommandLine's
        stopped = child.run()
        self.steps += child.steps
        self.printed += child.printed
        self.files.here = here
        return -1 if stopped else child.exit_code

    def fn_strcpy(self, to, frm):
        self.put_string(to, self.string(frm))

    def fn_AsciiRun(self, s, most):
        n = 0
        while n < (most & 0xffff) and 32 <= self.load((s + n) & 0xffff, 1) < 128:
            n += 1
        return n

    def fn_strlen(self, s):
        return len(self.string(s))

    def fn_strcat(self, to, frm):
        self.put_string((to + len(self.string(to))) & 0xFFFF, self.string(frm))

    def fn_strchr(self, s, c):
        text = self.string(s)
        k = text.find(bytes([c & 0xFF])) if c & 0xFF else -1
        return (s + k) & 0xFFFF if k >= 0 else 0

    def fn_strcmp(self, a, b):
        x, y = self.string(a), self.string(b)
        return (x > y) - (x < y)

    def fn_strstr(self, a, b):
        k = self.string(a).find(self.string(b))
        return (a + k) & 0xFFFF if k >= 0 else 0

    def fn_memset(self, to, c, n):
        to &= 0xFFFF
        n &= 0xFFFF
        self.mem[to:to + n] = bytes([c & 0xFF]) * n

    def fn_memcpy(self, to, frm, n):
        to, frm, n = to & 0xFFFF, frm & 0xFFFF, n & 0xFFFF
        for k in range(n):                      # byte after byte, as the NC1020's
            self.mem[(to + k) & 0xFFFF] = self.mem[(frm + k) & 0xFFFF]

    def fn_memmove(self, to, frm, n):
        to, frm, n = to & 0xFFFF, frm & 0xFFFF, n & 0xFFFF
        self.mem[to:to + n] = self.mem[frm:frm + n]

    def classed(self, c, test):
        c &= 0xFF
        return 1 if c < 128 and test(chr(c)) else 0

    def fn_isalnum(self, c): return self.classed(c, str.isalnum)
    def fn_isalpha(self, c): return self.classed(c, str.isalpha)
    def fn_iscntrl(self, c): return self.classed(c, lambda x: ord(x) < 32 or ord(x) == 127)
    def fn_isdigit(self, c): return self.classed(c, str.isdigit)
    def fn_isgraph(self, c): return self.classed(c, lambda x: 32 < ord(x) < 127)
    def fn_islower(self, c): return self.classed(c, str.islower)
    def fn_isprint(self, c): return self.classed(c, lambda x: 32 <= ord(x) < 127)
    def fn_ispunct(self, c): return self.classed(c, lambda x: 32 < ord(x) < 127 and not x.isalnum())
    def fn_isspace(self, c): return self.classed(c, lambda x: x in ' \t\n\v\f\r')
    def fn_isupper(self, c): return self.classed(c, str.isupper)
    def fn_isxdigit(self, c): return self.classed(c, lambda x: x in '0123456789abcdefABCDEF')

    def fn_tolower(self, c):
        return c | 0x20 if 65 <= c & 0xFF <= 90 else c

    def fn_toupper(self, c):
        return c & ~0x20 if 97 <= c & 0xFF <= 122 else c

    def fn_abs(self, x):
        return -x if x < 0 else x

    def fn_rand(self):
        self.seed = (self.seed * 0x015A4E35 + 1) & 0xFFFFFFFF
        return self.seed >> 16 & 0x7FFF

    def fn_srand(self, seed):
        self.seed = seed & 0xFFFFFFFF

    def fn_Getms(self):
        return int(time.time() * 256) & 0xFF

    def fn_Sin(self, d):
        return round(1024 * math.sin(math.radians(d % 360)))

    def fn_Cos(self, d):
        return round(1024 * math.cos(math.radians(d % 360)))

    def fn_Crc16(self, at, n):
        crc = 0
        for k in range(n & 0xFFFF):
            crc ^= self.mem[(at + k) & 0xFFFF] << 8
            for _ in range(8):
                crc = (crc << 1 ^ 0x1021 if crc & 0x8000 else crc << 1) & 0xFFFF
        return crc

    def fn_Secret(self, at, n, key):
        k = self.string(key)
        for i in range(n & 0xFFFF):
            if k:
                self.mem[(at + i) & 0xFFFF] ^= k[i % len(k)]

    def fn_GetTime(self, t):
        now = time.localtime()
        self.store(t, 2, now.tm_year)
        for k, v in enumerate((now.tm_mon, now.tm_mday, now.tm_hour, now.tm_min, now.tm_sec,
                               (now.tm_wday + 1) % 7)):
            self.mem[(t + 2 + k) & 0xFFFF] = v

    def fn_SetGraphMode(self, mode):
        return 1 if mode in (0, 1) else 0

    def fn_SetPalette(self, start, n, colours):
        return 0

    def fn_GetCommandLine(self, line):
        self.put_string(line, self.command_line)

    # Files.
    def fn_fopen(self, name, mode):
        return self.files.fopen(self.string(name), self.string(mode))

    def fn_fclose(self, h):
        self.files.fclose(h)

    def fn_fread(self, at, size, n, h):
        data = self.files.read(h, n & 0xFFFF)
        at &= 0xFFFF
        self.mem[at:at + len(data)] = data
        return len(data)

    def fn_fwrite(self, at, size, n, h):
        at, n = at & 0xFFFF, n & 0xFFFF
        return self.files.write(h, bytes(self.mem[at:at + n]))

    def fn_fseek(self, h, offset, base):
        return self.files.seek(h, offset, base & 0xFF)

    def fn_ftell(self, h):
        f = self.files.open.get(h)
        return f[3] if f else -1

    def fn_feof(self, h):
        f = self.files.open.get(h)
        return -1 if f is None or f[3] >= len(f[2]) else 0

    def fn_rewind(self, h):
        if h in self.files.open:
            self.files.open[h][3] = 0

    def fn_getc(self, h):
        data = self.files.read(h, 1)
        return data[0] if data else -1

    def fn_putc(self, c, h):
        return c & 0xFF if self.files.write(h, bytes([c & 0xFF])) else -1

    def fn_MakeDir(self, path):
        name = self.files.walk(self.string(path))
        if not name:
            return 0
        try:
            os.mkdir(self.files.host(self.files.here, name))
        except OSError:
            return 0
        return -1

    def fn_DeleteFile(self, path):
        name = self.files.walk(self.string(path))
        p = self.files.host(self.files.here, name) if name else None
        if not p or not os.path.isfile(p) or self.files.is_open(p):
            return 0
        os.remove(p)
        return -1

    def fn_ChDir(self, path):
        name = self.files.walk(self.string(path))
        return -1 if name is not None and self.files.enter(name) else 0

    def fn_GetFileNum(self, path):
        here = self.files.here
        name = self.files.walk(self.string(path))
        n = 0
        if name is not None and self.files.enter(name):
            n = len(os.listdir(self.files.host(self.files.here)))
        self.files.here = here
        return n

    def fn_FindFile(self, start, n, names, length=16, extensions=None):
        """Entry 0 is .., the files from 1 (files.s); with extensions, the entries they take
        only, length bytes a name (the last one left)."""
        folder = self.files.host(self.files.here)
        found = [e for e in sorted(os.listdir(folder)) if self.passes(folder, e, extensions)]
        entries = (['..'] + found)[start:start + n]
        written = length if extensions is None else max(length - 1, 0)
        for k, e in enumerate(entries):
            name = e.encode('gb18030')[:NAME_MOST].ljust(NAME_MOST, b'\0')
            at = names + length * k
            for i in range(written):
                self.mem[(at + i) & 0xFFFF] = name[i] if i < NAME_MOST else 0
        return len(entries)

    def passes(self, folder, entry, extensions):
        """Whether the filter at extensions takes entry (files.s): LAV;TXT, * any, +h or +s
        first (no entry is hidden or system's), !d or !f folders or files only."""
        if extensions is None:
            return True
        f = self.string(extensions)
        only = None
        while f[:1] in (b'+', b'!'):
            c = f[1:2].lower()
            if f[:1] == b'!' and c not in (b'd', b'f'):
                f = f[1:]
                break
            if f[:1] == b'!':
                only = c == b'd'
            f = f[2:]
        if only is not None and os.path.isdir(os.path.join(folder, entry)) != only:
            return False
        if f[:1] == b'*':
            return True
        name = entry.encode('gb18030')[:NAME_MOST]
        ext = name.rsplit(b'.', 1)[1] if b'.' in name else b''
        return ext.upper() in [e.upper() for e in f.split(b';')]

    def fn_System_FindFileEx(self, start, n, names, length, extensions):
        return self.fn_FindFile(start, n, names, length & 0xFF if 0 <= length < 256 else 255, extensions)

    def fn_System_GetFileNumEx(self, path, extensions):
        here = self.files.here
        name = self.files.walk(self.string(path))
        n = 0
        if name is not None and self.files.enter(name):
            folder = self.files.host(self.files.here)
            n = sum(1 for e in os.listdir(folder) if self.passes(folder, e, extensions))
        self.files.here = here
        return n

    def fn_System_GetFileAttributes(self, path, at):
        """A byte of attributes ($10 a folder), the size, then the date three times (files.s)."""
        here = self.files.here
        name = self.files.walk(self.string(path))
        p = self.files.host(self.files.here, name) if name else None
        self.files.here = here
        if not p or not os.path.exists(p):
            return 0
        when = time.localtime(os.path.getmtime(p))
        date = when.tm_year.to_bytes(2, 'little') + bytes([when.tm_mon, when.tm_mday]) + bytes(4)
        size = 0 if os.path.isdir(p) else os.path.getsize(p)
        info = bytes([0x10 if os.path.isdir(p) else 0]) + size.to_bytes(4, 'little') + date * 3
        for k, b in enumerate(info):
            self.mem[(at + k) & 0xFFFF] = b
        return 1

    def fn_System_GetTickCount(self):
        now = time.localtime()
        return ((now.tm_hour * 60 + now.tm_min) * 60 + now.tm_sec) * 256 + int(time.time() * 256) % 256

    def fn_System_FlmDecode(self, src, to):
        """LeeSoft's packed pictures (system.s)."""
        mem = self.mem
        head = mem[src & 0xFFFF] | mem[(src + 1) & 0xFFFF] << 8
        kind, end, src = head >> 13, src + (head & 0x1FFF), src + 2
        while src < end:
            if kind == 0:
                mem[to & 0xFFFF] = mem[src & 0xFFFF]
                src, to = src + 1, to + 1
                continue
            if kind > 2:
                break
            b = mem[src & 0xFFFF]
            src += 1
            what, n = b >> 6, (b & 0x3F) or 64
            if what == 3:
                t = mem[src & 0xFFFF]
                src += 1
            for _ in range(n):
                if what == 2:
                    t = mem[src & 0xFFFF]
                    src += 1
                v = (0, 0xFF, None, None)[what] if what < 2 else t
                if kind == 2:
                    if what == 0:
                        to += 1
                        continue
                    v = (mem[to & 0xFFFF] + v) & 0xFF
                mem[to & 0xFFFF] = v
                to += 1
        return 0


# The functions by code, and what each takes and gives (lavac.py's tables).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lavac  # noqa: E402

SIGNATURES = {n.decode(): (params, value) for n, (code, params, value) in lavac.function_table('gp160').items()}
FUNCTION_NAMES = {code: n.decode() for n, (code, params, value) in lavac.function_table('gp160').items()}
SYSTEM_NAMES = {code >> 8: n for code, n in FUNCTION_NAMES.items() if code & 0xFF == lavac.SYSTEM_CODE}
# The screen's, the keys' and the sound's, which do nothing here.
QUIET = {'SetScreen', 'UpdateLCD', 'Delay', 'WriteBlock', 'Refresh', 'TextOut', 'Block', 'Rectangle',
         'ClearScreen', 'Locate', 'Point', 'GetPoint', 'Line', 'Box', 'Circle', 'Ellipse', 'Beep',
         'XDraw', 'GetBlock', 'FillArea', 'CheckKey', 'ReleaseKey', 'SetBgColor', 'SetFgColor', 'Fade',
         'WholeScreen', 'PenX', 'PenY', 'InputSession', 'SetTime', 'SetList'}


def show_profile(m):
    import bisect
    import lavdis
    listing = {at: text for at, n, text in lavdis.instructions(m.code)}
    starts = sorted(at for at in listing if m.code[at] == 0x3E)
    per = {}
    for at, n in enumerate(m.counts):
        if n:
            k = bisect.bisect_right(starts, at) - 1
            f = starts[k] if k >= 0 else 0
            per[f] = per.get(f, 0) + n
    total = sum(per.values()) or 1
    print(f'\n{total} instructions; by function (where its func is):')
    for f, n in sorted(per.items(), key=lambda x: -x[1])[:15]:
        print(f'  {f:06X}  {n:10}  {100 * n / total:5.1f}%')
    print('the busiest places:')
    for at in sorted(sorted(range(len(m.counts)), key=lambda a: -m.counts[a])[:25]):
        print(f'  {at:06X}  {m.counts[at]:10}  {listing.get(at, "")}')


def main():
    args = sys.argv[1:]
    root, keys, quiet = None, b'', False
    if '--root' in args:
        k = args.index('--root')
        root = args[k + 1]
        del args[k:k + 2]
    if '--keys' in args:
        k = args.index('--keys')
        keys = args[k + 1].replace('\\n', '\r').encode('gb18030')
        del args[k:k + 2]
    if '--quiet' in args:
        args.remove('--quiet')
        quiet = True
    profile = '--profile' in args
    if profile:
        args.remove('--profile')
    if len(args) != 1:
        sys.exit('usage: lavarun.py PROGRAM.lav [--root DIR] [--keys TEXT] [--quiet] [--profile]')
    if root is None:
        root = os.path.dirname(os.path.abspath(args[0]))
    m = Machine(open(args[0], 'rb').read(), root, keys, quiet)
    if profile:
        m.counts = [0] * len(m.code)
    message = m.run()
    if profile:
        show_profile(m)
    if message:
        sys.exit(f'\nstopped: {message} (after {m.steps} instructions)')


if __name__ == '__main__':
    main()
