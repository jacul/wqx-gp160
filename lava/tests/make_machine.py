# Write four tests for lavasm.py, which store what each gives at
# $2100 on, 4 bytes a result, to compare with what the NC1020's interpreter stores
# (vm_try.py --ram 2000-3AFF; the NC1020's interpreter leaves the RAM after that as it was):
# arith.s, the operations on two values, machine.s, the rest, library.s, the functions of the
# C library and the like, and pages.s, jumps and calls at the end of a 256-byte page of the file.
# Usage: python3 make_machine.py DIRECTORY (as build/lava/tests)
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import lavasm

VALUES = [0, 1, -1, 3, -7, 32767, -32768, 100000, -2147483648]
SHIFTS = [0, 1, 7, 8, 15, 16, 31, 32, 33, 255, 256, -1]
BINARY = ['add', 'sub', 'and', 'or', 'xor', 'mul', 'div', 'mod', 'eq', 'ne', 'le', 'ge', 'gt', 'lt', 'land', 'lor']
IMMEDIATE = ['addi', 'subi', 'muli', 'divi', 'modi', 'eqi', 'nei', 'gti', 'lti', 'gei', 'lei']
SMALL = [0, 1, -1, 7, -7, 1000, -32768, 32767]
RESULTS = 0x2100
G = 0x2000  # the tests' own globals: $2000-$20FF
BASE = 0x3C00  # where the frames start


class Test:
    def __init__(self):
        self.lines, self.n = [], 0

    def code(self, *lines):
        self.lines += ['        ' + line for line in lines]

    def label(self, name):
        self.lines.append(name + ':')

    def result(self, *code):
        """Code that leaves one value, stored as the next result."""
        self.code(f'ref ${RESULTS + 4 * self.n:04X} 4', *code, 'assign', 'take')
        self.n += 1

    def text(self):
        return '\n'.join(self.lines) + '\n'


def functions(t):
    # f(n) = n <= 1 ? 1 : n * f(n - 1): parameters, a local, recursion.
    t.label('fact')
    t.code('func 13 1', 'refl 9 4', 'ldl4 5', 'assign', 'take', 'ldl4 9', 'lei 1', 'take', 'jz fact_more',
           'push 1', 'ret')
    t.label('fact_more')
    t.code('ldl4 5', 'ldl4 5', 'subi 1', 'call fact', 'mul', 'ret')
    # Locals of every size and arrays of them, set through references and read back; the sum of
    # them and the parameters (9 and 8, the second times 100) is returned, and the addresses
    # made of the frame stored at $20C8 and $20CC.
    t.label('locals')
    t.code('func 48 2',
           'refl 13 1', 'push 300', 'assign', 'take',
           'refl 14 2', 'push -2', 'assign', 'take',
           'refl 16 4', 'push 123456', 'assign', 'take')
    for i in range(4):                                  # int a[4] at 20
        t.code(f'push {2 * i}', 'reflx2 20', f'push {i * 1000 - 1}', 'assign', 'take')
    for i in range(3):                                  # char b[3] at 28, long c[3] at 32
        t.code(f'push {i}', 'reflx1 28', f'push {i + 250}', 'assign', 'take')
        t.code(f'push {4 * i}', 'reflx4 32', f'push {-i - 70000}', 'assign', 'take')
    t.code(f'ref ${G + 200:04X} 4', 'laddr 20', 'assign', 'take',
           f'ref ${G + 204:04X} 4', 'push 2', 'addframe 20', 'assign', 'take',
           'ldl1 13', 'ldl2 14', 'add', 'ldl4 16', 'add', 'push 6', 'ldlx2 20', 'add',
           'push 2', 'ldlx1 28', 'add', 'push 8', 'ldlx4 32', 'add', 'ldl4 5', 'add',
           'ldl4 9', 'muli 100', 'add', 'ret')


def arith(t):
    for op in BINARY:
        for a in VALUES:
            for b in VALUES:
                if not (op in ('div', 'mod') and b == 0):
                    t.result(f'push {a}', f'push {b}', op)


def machine(t):
    for v in [0, 255, -1, -32768, 32767, 1000, 0x12345678, -100000, 0x7FFFFFFF]:
        t.result(f'push {v}')
    t.result('push1 200')
    t.result('push2 -2')
    t.result('push4 -3')
    for op in ('shl', 'shr'):
        for a in [1, -1, 0x12345678, -0x80000000]:
            for b in SHIFTS:
                t.result(f'push {a}', f'push {b}', op)
    for op in IMMEDIATE:
        for a in VALUES:
            for b in SMALL:
                if not (op in ('divi', 'modi') and b == 0):
                    t.result(f'push {a}', f'{op} {b}')
    for op in ('shli', 'shri'):
        for a in [1, -1, 0x12345678]:
            for b in [0, 1, 4, 31, 32]:
                t.result(f'push {a}', f'{op} {b}')
    for op in ('neg', 'not', 'lnot'):
        for a in VALUES:
            t.result(f'push {a}', op)
    # Globals of every size: what an assignment leaves, and what reading gives.
    for size, v in ((1, 300), (2, -2), (2, 40000), (4, -5)):
        t.result(f'ref ${G:04X} {size}', f'push {v}', 'assign')
        t.result(f'ldg{size} ${G:04X}')
    t.result(f'ref ${G + 8:04X} 4', 'push $11223344', 'assign')
    for size in (1, 2, 4):
        t.result(f'ldg{size} ${G + 8:04X}')
    # Arrays.
    for i in range(5):
        t.result(f'push {i}', f'refgx1 ${G + 16:04X}', f'push {i * 50 + 200}', 'assign')
    for i in range(5):
        t.result(f'push {i}', f'ldgx1 ${G + 16:04X}')
    for i in range(3):
        t.result(f'push {2 * i}', f'refgx2 ${G + 32:04X}', f'push {-1000 * i - 1}', 'assign')
        t.result(f'push {2 * i}', f'ldgx2 ${G + 32:04X}')
        t.result(f'push {4 * i}', f'refgx4 ${G + 48:04X}', f'push {70000 * i + 5}', 'assign')
        t.result(f'push {4 * i}', f'ldgx4 ${G + 48:04X}')
    # Addresses, and the byte at one.
    t.result('push 4', f'addv ${G + 64:04X}')
    t.result(f'push ${G + 16:04X}', 'peek')
    t.result(f'push ${G + 17:04X}', 'refb', 'push 77', 'assign')
    t.result(f'push ${G + 17:04X}', 'peek')
    # ++ and --, before and after, every size (an int holding -1 is read without its sign).
    for size, v in ((1, 255), (1, 0), (2, -1), (2, 32767), (4, -1), (4, 0x7FFFFFFF)):
        for op in ('preinc', 'predec', 'postinc', 'postdec'):
            t.result(f'ref ${G + 80:04X} {size}', f'push {v}', 'assign')
            t.result(f'ref ${G + 80:04X} {size}', op)
            t.result(f'ldg4 ${G + 80:04X}')
    # Locals (the frame stays in memory after the function returns), calls, recursion.
    t.result('push 9', 'push 8', 'call locals')
    t.result(f'ldg4 ${G + 200:04X}')
    t.result(f'ldg4 ${G + 204:04X}')
    for k in (0, 1, 5, 10, 12):
        t.result(f'push {k}', 'call fact')
    # Jumps.
    for v in (0, 1, -1):
        for jump in ('jz', 'jnz'):
            t.result(f'push {v}', 'take', 'push 111', f'{jump} j_{t.n}', 'push 222', 'add', f'j_{t.n}:')
    t.result('push 1', 'jmp j_far', 'push 5', 'add', 'j_far:')
    # Initial values; strings, plain and with a key.
    t.code(f'init ${G + 96:04X} 1 2 3 $FF "ab"')
    for k in range(6):
        t.result(f'push ${G + 96 + k:04X}', 'peek')
    t.code('str "xyz"', 'take', f'ref ${G + 120:04X} 2', 'str "Hello"', 'assign', 'take')
    for k in range(6):
        t.result(f'ldg2 ${G + 120:04X}', f'addi {k}', 'peek')
    # With the key $5A a string ends at the byte that gives 0: '2' and '?' are "he".
    t.code('key $5A', f'ref ${G + 120:04X} 2', 'byte $0D $32 $3F $5A', 'assign', 'take', 'key 0')
    for k in range(3):
        t.result(f'ldg2 ${G + 120:04X}', f'addi {k}', 'peek')
    t.code(f'ref ${G + 120:04X} 4', 'push 0', 'assign', 'take')    # where strings go differs


CLASSES = 'isalnum isalpha iscntrl isdigit isgraph islower isprint ispunct isspace isupper isxdigit'.split()
CHARACTERS = [0, 9, 10, 13, 31, 32, 33, 47, 48, 57, 58, 64, 65, 70, 71, 90, 91, 96, 97, 102, 103, 122, 123,
              126, 127, 128, 200, 255, 0x141, -1]


def library(t):
    """The functions of the C library and the like (step 7), but where ours differs on purpose:
    Crc16 with n % 256 from 2 up, Sin and Cos of negative angles, Delay under 4, the clock."""
    t.code(f'init ${G + 0x10:04X} "hello world" 0',
           f'init ${G + 0x20:04X} "abc" 0 "abd" 0 "ab" 0 0 $B0 "a" 0',
           f'init ${G + 0x30:04X} "aab" 0 "world" 0 "xyz" 0',
           f'init ${G + 0x70:04X} "foo" 0',
           f'init ${G + 0xA0:04X} ' + ' '.join(str(k) for k in range(16)),
           f'init ${G + 0xB0:04X} ' + ' '.join(str(k) for k in range(16)),
           f'init ${G + 0xC0:04X} "secret data!" 0')
    hello, abc, abd, ab, empty, high = G + 0x10, G + 0x20, G + 0x24, G + 0x28, G + 0x2B, G + 0x2C
    aab, world, xyz = G + 0x30, G + 0x34, G + 0x3A
    for a in (empty, abc, hello, world):
        t.result(f'push {a}', 'strlen')
    t.code(f'push {G + 0x50}', f'push {hello}', 'strcpy', f'push {G + 0x70}', f'push {world}', 'strcat')
    t.result(f'push {G + 0x70}', 'strlen')
    for c in ('l', 'h', 'd', 'z', 0, 0x16C):
        t.result(f'push {hello}', f'push {ord(c) if isinstance(c, str) else c}', 'strchr')
    for a, b in ((abc, abd), (abd, abc), (abc, abc), (ab, abc), (abc, ab), (empty, empty), (empty, ab),
                 (high, abc), (abc, high)):
        t.result(f'push {a}', f'push {b}', 'strcmp')
    for a, b in ((hello, world), (hello, empty), (hello, xyz), (aab, ab), (hello, hello), (empty, ab),
                 (ab, aab)):
        t.result(f'push {a}', f'push {b}', 'strstr')
    for name in CLASSES + ['tolower', 'toupper']:
        for c in CHARACTERS:
            t.result(f'push {c}', name)
    # Memory: within the globals, then larger blocks at $3000 on (all compared after).
    t.code(f'push {G + 0x80}', 'push $15A', 'push 10', 'memset',
           f'push {G + 0xA1}', f'push {G + 0xA0}', 'push 8', 'memcpy',
           f'push {G + 0xB3}', f'push {G + 0xB0}', 'push 8', 'memmove',
           f'push {G + 0xB8}', f'push {G + 0xBA}', 'push 5', 'memmove')
    for at, v, n in ((0x3000, 1, 200), (0x30C8, 2, 200), (0x3190, 3, 300), (0x32BC, 4, 1)):
        t.code(f'push {at}', f'push {v}', f'push {n}', 'memset')
    t.code('push $3010', 'push $3000', 'push 400', 'memmove',
           'push $3300', 'push $3310', 'push 300', 'memmove',
           'push $3500', 'push $3000', 'push 700', 'memcpy',
           'push $3900', 'push $3000', 'push 0', 'memcpy')
    for at, n in ((hello, 0), (hello, 1), (0x3000, 256), (0x3000, 257), (0x3100, 513)):
        t.result(f'push {at}', f'push {n}', 'Crc16')
    t.code(f'push {G + 0xC0}', 'push 12', f'push {ab}', 'Secret',
           f'push {G + 0xD0}', f'push {hello}', 'strcpy',
           f'push {G + 0xD0}', 'push 11', f'push {empty}', 'Secret')
    for v in (0, 5, -5, 0x7FFFFFFF, -0x7FFFFFFF, -0x80000000):
        t.result(f'push {v}', 'abs')
    for seed in (12345, 0, -1):
        t.code(f'push {seed}', 'srand')
        for _ in range(4):
            t.result('rand')
    for angle in (0, 1, 30, 45, 89, 90, 91, 135, 179, 180, 181, 269, 270, 271, 359, 360, 361, 720, 1000):
        t.result(f'push {angle}', 'Sin')
        t.result(f'push {angle}', 'Cos')


PAGE_CASES = [(op, end) for op in ('jz', 'jnz', 'jmp', 'call') for end in (0xFC, 0xFD, 0xFE)]
PADS = [0] * len(PAGE_CASES)


def pages(t):
    """Jumps and calls whose operand runs to the end of a 256-byte page of the file (a jump at
    $xxFC, $xxFD or $xxFE), each placed with nothings (00) before it; make_pads() works out
    how many. Each stores 100 + its number where it lands."""
    for k, (op, end) in enumerate(PAGE_CASES):
        r = f'${RESULTS + 4 * t.n:04X}'
        t.n += 1
        t.code(*['byte 0'] * PADS[k])
        if op == 'call':
            t.code(f'ref {r} 4', f'push ${0x7A5E0000 + k:08X}', 'take', f'call sub_{k}', 'assign', 'take',
                   f'jmp past_{k}')
            t.label(f'sub_{k}')
            t.code('func 5 0', f'push {100 + k}', 'ret')
        else:
            t.code(f'push ${0x7A5E0000 + k:08X}', 'take')
            if op == 'jz':
                t.code('push 0', 'take')
            t.code(f'{op} to_{k}', f'ref {r} 4', 'push -1', 'assign', 'take', f'jmp past_{k}')
            t.label(f'to_{k}')
            t.code(f'ref {r} 4', f'push {100 + k}', 'assign', 'take')
        t.label(f'past_{k}')


def make_pads():
    """PADS so that each of pages()'s jumps is where it should be."""
    for k, (op, end) in enumerate(PAGE_CASES):
        code = lavasm.assemble(program(pages))
        marker = code.find(bytes([0x03, k, 0, 0x5E, 0x7A]))
        at = marker + 5 + 1 + (3 if op == 'jz' else 0)
        PADS[k] += (end - at) % 256


def program(body):
    t = Test()
    t.lines.append(f'; {body.__name__}.s, from make_machine.py: results at ${RESULTS:04X} on, 4 bytes each.')
    t.code(f'base ${BASE:04X}', 'jmp main')
    functions(t)
    t.label('main')
    t.code('func 5 0')
    body(t)
    assert RESULTS + 4 * t.n <= BASE, 'too many results'
    t.code('str "done %d\\n"', f'push {t.n}', 'push 2', 'printf', 'getchar', 'take', 'end')
    return t.text()


def main():
    if len(sys.argv) != 2:
        sys.exit('usage: make_machine.py DIRECTORY')
    make_pads()
    for body in (arith, machine, library, pages):
        open(os.path.join(sys.argv[1], body.__name__ + '.s'), 'w').write(program(body))


if __name__ == '__main__':
    main()
