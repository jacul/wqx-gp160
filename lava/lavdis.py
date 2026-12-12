# Disassemble a LAVA program (.lav): each instruction with its file offset, its bytes and its
# operands, by the names lavasm.py takes. Usage: python3 lavdis.py PROGRAM.lav [FROM [TO]]
# (FROM and TO file offsets in hexadecimal.)
import sys

from lavasm import BY_CODE, FUNCTION_CODES

NAMES = {code: name for name, code in FUNCTION_CODES.items()}


def instructions(data, start=16, end=None):
    """(offset, length, text) for each instruction from start, read straight on."""
    end = len(data) if end is None else end
    at = start
    while at < end:
        op = data[at]
        n, text = 1, None
        if op >= 0x80:
            text = NAMES.get(op, f'function ${op:02X}')
        elif op == 0x0D:
            e = data.index(0, at + 1) if 0 in data[at + 1:] else len(data)
            text = 'str ' + repr(data[at + 1:e].decode('gb18030', 'replace'))
            n = e + 1 - at
        elif op == 0x41:
            address, count = data[at + 1] | data[at + 2] << 8, data[at + 3] | data[at + 4] << 8
            shown = data[at + 5:at + 5 + min(count, 16)].hex(' ')
            text = f'init ${address:04X} {count}: {shown}{" ..." if count > 16 else ""}'
            n = 5 + count
        elif op in BY_CODE:
            name, sizes = BY_CODE[op]
            values = []
            for size in sizes:
                values.append(int.from_bytes(data[at + n:at + n + size], 'little'))
                n += size
            if op == 0x03 and values[0] >> 16 & 0x7F in (1, 2, 4) and not values[0] >> 24:
                v = values[0]
                text = f'push4 ${v:08X}  ; {"refl" if v & 0x800000 else "ref"} ${v & 0xFFFF:04X} {v >> 16 & 0x7F}'
            elif op in (0x02, 0x45, 0x46, 0x47, 0x48, 0x49, 0x4A, 0x4B, 0x4C, 0x4D, 0x4E, 0x4F, 0x50, 0x51):
                v = values[0] - 0x10000 if values[0] & 0x8000 else values[0]
                text = f'{name} {v}'
            else:
                text = ' '.join([name] + [f'${v:0{2 * s}X}' for v, s in zip(values, sizes)])
        else:
            text = f'byte ${op:02X}'
        yield at, n, text
        at += n


def main():
    if len(sys.argv) < 2:
        sys.exit('usage: lavdis.py PROGRAM.lav [FROM [TO]]')
    data = open(sys.argv[1], 'rb').read()
    start = int(sys.argv[2], 16) if len(sys.argv) > 2 else 16
    end = int(sys.argv[3], 16) if len(sys.argv) > 3 else None
    print('header', data[:16].hex(' '))
    for at, n, text in instructions(data, start, end):
        print(f'{at:06X}  {data[at:at + n][:10].hex(" "):30} {text}')


if __name__ == '__main__':
    main()
