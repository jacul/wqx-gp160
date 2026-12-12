# A small assembler for LAVA's instructions (README.md has them), to write test programs for the
# interpreter until there is a compiler. Usage: python3 lavasm.py PROGRAM.s PROGRAM.lav
#
# A line is a label (name:), an instruction and its operands, or both; ; starts a comment.
# Operands are numbers (12, -3, $1F, 0x1F, 'a'), labels, or for str a string in double quotes
# (\n \t \\ \" and \xNN; the text is GB2312). Besides the instructions by the names below:
#   push N          the shortest of push1, push2 and push4 for N, as the compiler chooses
#   ref ADDR SIZE   a global's reference (push4 with the size in the third byte)
#   refl OFF SIZE   a local's reference (the same with bit 7 of the third byte set)
#   init ADDR B...  initial bytes, each a number or a string
#   byte B...       bytes as they are
# and the built-in functions by name (putchar, printf, ...), which take nothing in the code:
# their parameters are pushed before them (printf and sprintf: then how many).
import sys

# Instructions: name, code, operand sizes ('s' a string, 'b' bytes to the end).
INSTRUCTIONS = [
    ('push1', 0x01, [1]), ('push2', 0x02, [2]), ('push4', 0x03, [4]),
    ('ldg1', 0x04, [2]), ('ldg2', 0x05, [2]), ('ldg4', 0x06, [2]),
    ('ldgx1', 0x07, [2]), ('ldgx2', 0x08, [2]), ('ldgx4', 0x09, [2]),
    ('refgx1', 0x0A, [2]), ('refgx2', 0x0B, [2]), ('refgx4', 0x0C, [2]),
    ('str', 0x0D, ['s']),
    ('ldl1', 0x0E, [2]), ('ldl2', 0x0F, [2]), ('ldl4', 0x10, [2]),
    ('ldlx1', 0x11, [2]), ('ldlx2', 0x12, [2]), ('ldlx4', 0x13, [2]),
    ('reflx1', 0x14, [2]), ('reflx2', 0x15, [2]), ('reflx4', 0x16, [2]),
    ('addv', 0x17, [2]), ('addframe', 0x18, [2]), ('laddr', 0x19, [2]),
    ('text', 0x1A, []), ('graph', 0x1B, []), ('neg', 0x1C, []),
    ('preinc', 0x1D, []), ('predec', 0x1E, []), ('postinc', 0x1F, []), ('postdec', 0x20, []),
    ('add', 0x21, []), ('sub', 0x22, []), ('and', 0x23, []), ('or', 0x24, []), ('not', 0x25, []),
    ('xor', 0x26, []), ('land', 0x27, []), ('lor', 0x28, []), ('lnot', 0x29, []),
    ('mul', 0x2A, []), ('div', 0x2B, []), ('mod', 0x2C, []), ('shl', 0x2D, []), ('shr', 0x2E, []),
    ('eq', 0x2F, []), ('ne', 0x30, []), ('le', 0x31, []), ('ge', 0x32, []), ('gt', 0x33, []),
    ('lt', 0x34, []), ('assign', 0x35, []), ('peek', 0x36, []), ('refb', 0x37, []),
    ('take', 0x38, []), ('jz', 0x39, [3]), ('jnz', 0x3A, [3]), ('jmp', 0x3B, [3]),
    ('base', 0x3C, [2]), ('call', 0x3D, [3]), ('func', 0x3E, [2, 1]), ('ret', 0x3F, []),
    ('end', 0x40, []), ('init', 0x41, ['b']), ('gbuf', 0x42, []), ('key', 0x43, [1]),
    ('loadall', 0x44, []),
    ('addi', 0x45, [2]), ('subi', 0x46, [2]), ('muli', 0x47, [2]), ('divi', 0x48, [2]),
    ('modi', 0x49, [2]), ('shli', 0x4A, [2]), ('shri', 0x4B, [2]), ('eqi', 0x4C, [2]),
    ('nei', 0x4D, [2]), ('gti', 0x4E, [2]), ('lti', 0x4F, [2]), ('gei', 0x50, [2]), ('lei', 0x51, [2]),
]
BY_NAME = {name: (code, sizes) for name, code, sizes in INSTRUCTIONS}
BY_CODE = {code: (name, sizes) for name, code, sizes in INSTRUCTIONS}

# The built-in functions, 80 on, as the NC1020 has them, then LAVA 3.0's.
FUNCTIONS = ('putchar getchar printf strcpy strlen SetScreen UpdateLCD Delay WriteBlock Refresh TextOut '
             'Block Rectangle exit ClearScreen abs rand srand Locate Inkey Point GetPoint Line Box Circle '
             'Ellipse Beep isalnum isalpha iscntrl isdigit isgraph islower isprint ispunct isspace isupper '
             'isxdigit strcat strchr strcmp strstr tolower toupper memset memcpy fopen fclose fread fwrite '
             'fseek ftell feof rewind getc putc sprintf MakeDir DeleteFile Getms CheckKey memmove Crc16 '
             'Secret ChDir FileList GetTime SetTime GetWord XDraw ReleaseKey GetBlock Sin Cos FillArea '
             'SetGraphMode SetBgColor SetFgColor SetList Fade Exec FindFile GetFileNum System Math SetPalette '
             'GetCommandLine').split()
FUNCTION_CODES = {name: 0x80 + k for k, name in enumerate(FUNCTIONS)}
FUNCTION_CODES.update({'WholeScreen': 0xE0, 'PenX': 0xE1, 'PenY': 0xE2, 'InputSession': 0xE3, 'AsciiRun': 0xE4})  # the GP160's own


def tokens(line):
    """A line's words, a string in double quotes kept as one (with its quotes)."""
    out, k = [], 0
    while k < len(line):
        c = line[k]
        if c == ';':
            break
        if c.isspace() or c == ',':
            k += 1
        elif c == '"':
            e = k + 1
            while line[e] != '"':
                e += 2 if line[e] == '\\' else 1
            out.append(line[k:e + 1]); k = e + 1
        elif c == "'":
            out.append(line[k:k + 3]); k += 3
        else:
            e = k
            while e < len(line) and not line[e].isspace() and line[e] not in ',;':
                e += 1
            out.append(line[k:e]); k = e
    return out


def string(token):
    """A string token's bytes, without a 0 after."""
    text, out, k = token[1:-1], bytearray(), 0
    while k < len(text):
        if text[k] == '\\':
            c = text[k + 1]
            if c == 'x':
                out.append(int(text[k + 2:k + 4], 16)); k += 4; continue
            out += {'n': b'\n', 't': b'\t', 'r': b'\r', '0': b'\0'}.get(c, c.encode()); k += 2
        else:
            out += text[k].encode('gb2312'); k += 1
    return bytes(out)


def assemble(source):
    code, labels, fixups = bytearray(), {}, []

    def value(token, size, at):
        if token.startswith("'"):
            return ord(token[1])
        for prefix, base in (('$', 16), ('0x', 16), ('-$', -16)):
            if token.lower().startswith(prefix):
                n = int(token[len(prefix):], abs(base))
                return -n if base < 0 else n
        if token.lstrip('-').isdigit():
            return int(token)
        fixups.append((at, size, token))
        return 0

    def put(n, size):
        code.extend((n & (1 << 8 * size) - 1).to_bytes(size, 'little'))

    for number, line in enumerate(source.split('\n'), 1):
        words = tokens(line)
        while words and words[0].endswith(':'):
            labels[words.pop(0)[:-1]] = 16 + len(code)
        if not words:
            continue
        op, operands = words[0], words[1:]
        try:
            if op == 'push':
                n = value(operands[0], 4, None)
                if 0 <= n < 256:
                    code.append(0x01); put(n, 1)
                elif -32768 <= n < 32768:
                    code.append(0x02); put(n, 2)
                else:
                    code.append(0x03); put(n, 4)
            elif op in ('ref', 'refl'):
                code.append(0x03)
                at = len(code)
                address = value(operands[0], 2, at)
                put(address | int(operands[1]) << 16 | (0x800000 if op == 'refl' else 0), 4)
            elif op in ('init', 'byte'):
                if op == 'init':
                    code.append(0x41)
                    put(value(operands[0], 2, len(code)), 2)
                    operands = operands[1:]
                data = bytearray()
                for t in operands:
                    data += string(t) if t.startswith('"') else bytes([value(t, 1, None) & 0xFF])
                if op == 'init':
                    put(len(data), 2)
                code.extend(data)
            elif op in FUNCTION_CODES:
                code.append(FUNCTION_CODES[op])
            else:
                c, sizes = BY_NAME[op]
                code.append(c)
                for size, t in zip(sizes, operands):
                    if size == 's':
                        code += string(t) + b'\0'
                    else:
                        put(value(t, size, len(code)), size)
        except (KeyError, IndexError, ValueError) as e:
            sys.exit(f'line {number}: {line.strip()}: {e!r}')
    for at, size, label in fixups:
        if label not in labels:
            sys.exit(f'no label {label}')
        n = labels[label]
        code[at:at + size] = n.to_bytes(4, 'little')[:size]
    return b'LAV\x12' + bytes(12) + bytes(code)


def main():
    if len(sys.argv) != 3:
        sys.exit('usage: lavasm.py PROGRAM.s PROGRAM.lav')
    open(sys.argv[2], 'wb').write(assemble(open(sys.argv[1], encoding='utf-8').read()))


if __name__ == '__main__':
    main()
