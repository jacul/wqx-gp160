# Convert the NC1020's LAVA interpreter into a GP160 program, and pack LAVA programs and their data
# files as packages to install (README.md here has what LAVA is and how the interpreter works).
# Usage: python3 lava_port.py LAVA.bin GP160-LAVA.bin
#        python3 lava_port.py --pack FILE PACKAGE.bin
#
# LAVA.bin is lee's interpreter for the NC1020 (lava1020.bin, LAVA原版.BIN, 通用程序.bin: the
# same program but for the folder it lists). It is converted as tools/nc1020_port.py converts a game,
# and then as the interpreter needs: it lists the folder LAVA; the code reached only through its
# tables of instructions is converted too; its own variables, which sit in what is screen memory
# on the GP160, go to the extra RAM it maps at $C000, but for the two buffers it hands the file
# functions, which go to low RAM the file functions can see; a program that writes past the
# NC1020's RAM is stopped with a message instead of a crash; and CheckKey and ReleaseKey, which
# read the NC1020's keyboard, read the GP160's pen and key byte instead.
#
# --pack makes a package that installs a .lav program in the folder LAVA, or any other file in
# LavaData, where LAVA programs look for their data, as a file of the type LAVA gives the files it
# makes. Install it like any other package.
import hashlib
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import nc1020_port as P

SIGNATURES = 0x40A8  # the file types the interpreter knows: BMP 07, FLM 10, LAV 12
FOLDER = 0x40E0  # the folder it lists, 16 bytes
INSTRUCTIONS, FUNCTIONS = 0x4866, 0x490E  # its tables of routines: instructions 01-51, functions 80-CA
MORE = [0x5226]  # the file list's routine for 输入, which it hands its menu routine in $CA/$CB
NAMES = 0x515E  # where the file list keeps the five names it shows: a table of their addresses
# TextOut's small font: the interpreter reads the dots of a character (12x12, 6x12) out of the
# NC1020's ROM itself, where the GP160's ROM holds other things. The GP160's firmware has the same
# two routines, for where its ROM keeps the fonts: call those.
FONTS = {0x5C5C: (0x88, 0x08), 0x6355: (0x88, 0x4E)}
# Its variables at $1500-$16FF: a folder entry and a file's first 16 bytes, which the file
# functions write, to low RAM; the rest to the extra RAM ($C000-$DFFF, BIOS window 1), which the
# interpreter uses up to $CE3F and the GP160's firmware not at all.
RAM_MOVES = [(0x155D, 0x157C, 0x0F00 - 0x155D), (0x162C, 0x163B, 0x0F20 - 0x162C),
             (0x1500, 0x16FF, 0xD000 - 0x1500)]
GUARD = 0x4780  # LDA $81 / CMP #$40 / BCC / $03: a write at $4000 or above runs into BRK A5 84
GUARD_CODE = bytes.fromhex('A581C940900103')
CHECK_KEY, RELEASE_KEY = 0xBC, 0xC6  # functions
POP, PUSH, TRUE, FALSE, END = 0x4A6C, 0x4AAB, 0x4C0A, 0x4BF2, 0x471E  # the interpreter's routines
# Until there is a keyboard: the keys LAVA programs use most that the GP160 lacks.
PANEL = (['left', 'right', 'help', 'space', 'F1', 'F2', 'F3', 'F4'], False, False)
LAVA_TYPE = 0xDFF9  # the type LAVA's fopen gives the files it makes


def word(d, address):
    return d[address - 0x4000] | d[address - 0x4000 + 1] << 8


def lava_code(m, poll):
    """The added routines: the guard and its message, CheckKey and ReleaseKey."""
    key, pen = P.KEY, P.PEN
    m.here('guard')                                          # in place of the NC1020's trap
    m.b(0xA5, 0x81, 0xC9, 0x40); m.r(0xB0, 'too_big'); m.b(0x60)
    m.here('too_big')                                        # say so, wait for a key, end the program
    m.b(0x00, P.CLEAR[1], P.CLEAR[0])
    m.b(0xA2, len(MESSAGE))
    m.here('message'); m.a(0xBD, 'text_1'); m.a(0x9D, 0x02C0 + 20 - 1); m.b(0xCA); m.r(0xD0, 'message')
    m.b(0xA9, 0xFF); m.a(0x8D, 0x0436); m.a(0x8D, 0x0437)
    m.b(0x00, 0x0C, 0x88)                                    # show the text
    m.b(0x00, P.WAIT_KEY[1], P.WAIT_KEY[0])
    m.a(0x4C, END)
    # CheckKey(key): is it down? The NC1020 reads its keyboard; here a key waiting counts once
    # (and is taken), and so does the last key for as long as the pen stays on it. CheckKey(128
    # or more): the code of the key that is down, or 0.
    m.here('check_key')
    m.a(0x20, POP); m.a(0x20, poll)
    m.b(0xA5, 0x80); m.r(0x30, 'any_key')
    m.b(0xA5, key, 0x29, 0x7F, 0xC5, 0x80); m.r(0xD0, 'not_down')
    m.b(0xA5, key); m.r(0x10, 'held')
    m.b(0x29, 0x7F, 0x85, key); m.r(0x10, 'down')            # taken
    m.here('held')
    m.a(0xAD, pen); m.b(0x29, 0x04); m.r(0xF0, 'not_down')
    m.here('down')
    m.a(0x20, TRUE); m.a(0x4C, PUSH)
    m.here('not_down')
    m.a(0x20, FALSE); m.a(0x4C, PUSH)
    m.here('any_key')
    m.b(0xA5, key); m.r(0x30, 'any_waiting')
    m.a(0xAD, pen); m.b(0x29, 0x04); m.r(0xF0, 'not_down')
    m.b(0xA5, key)
    m.here('any_waiting')
    m.b(0x29, 0x7F, 0x85, key); m.r(0xF0, 'not_down')
    m.b(0x85, 0x80, 0xA9, 0x00, 0x85, 0x81, 0x85, 0x82, 0x85, 0x83); m.a(0x4C, PUSH)
    # ReleaseKey(key): forget it, so that it counts again only when pressed again; 128 or more:
    # whatever key it is.
    m.here('release_key')
    m.a(0x20, POP)
    m.b(0xA5, 0x80); m.r(0x30, 'forget')
    m.b(0xA5, key, 0x29, 0x7F, 0xC5, 0x80); m.r(0xD0, 'kept')
    m.here('forget')
    m.b(0xA9, 0x00, 0x85, key)
    m.here('kept')
    m.b(0x60)
    m.here('text')
    m.labels['text_1'] = m.labels['text'] - 1
    m.b(*MESSAGE)


# Three lines of the text buffer, 20 bytes each.
MESSAGE = ''.join(line.ljust(20 - sum(ord(c) > 127 for c in line)) for line in (
    '这个程序要的内存', '比NC1020的多。', '按任一键回到列表。')).encode('gb2312')


def convert(key, pkg, out):
    n, file_key, split, records, data = P.unpack(key, pkg)
    data = bytearray(data)
    if bytes(data[SIGNATURES - 0x4000:SIGNATURES - 0x4000 + 12]) != b'BMP\x07FLM\x10LAV\x12':
        sys.exit('not the NC1020 LAVA interpreter')
    if bytes(data[GUARD - 0x4000:GUARD - 0x4000 + len(GUARD_CODE)]) != GUARD_CODE:
        sys.exit('not the LAVA interpreter this knows')
    data[FOLDER - 0x4000:FOLDER - 0x4000 + 16] = b'LAVA'.ljust(16)
    P.MOVED[:0] = RAM_MOVES
    p = P.Program(data)
    entries = [word(data, INSTRUCTIONS + 2 * op) for op in range(0x01, 0x52)]
    entries += [word(data, FUNCTIONS + 2 * (op - 0x80)) for op in range(0x80, 0xCB)]
    code, calls, relocated, pointers, left, copies, nc_calls, for_ram = P.convert(
        p, P.LOWER, [address - 0x4000 for address in entries + MORE])
    boxes = P.lower_boxes(p, code, P.LOWER)
    P.row_tables(p, code, P.LOWER)
    added = P.add_code(p, code, nc_calls, P.LOWER, PANEL)
    if not added or added[2] or 'poll' not in added[5]:
        sys.exit('no room for the added code')
    d = p.data
    for off in code:
        if d[off] == 0x20 and d[off + 1] | d[off + 2] << 8 in FONTS:
            group, function = FONTS[d[off + 1] | d[off + 2] << 8]
            d[off:off + 3] = bytes((0x00, function, group))
    for at in range(NAMES - 0x4000, NAMES - 0x4000 + 10, 2):
        to = P.moved(d[at] | d[at + 1] << 8)
        d[at], d[at + 1] = to & 0xFF, to >> 8
    m = P.Asm(0x4000 + len(d))
    lava_code(m, added[5]['poll'])
    blob = m.build()
    if len(d) + len(blob) > 0x8000:
        sys.exit('no room for the added code')
    d.extend(blob)
    guard = m.labels['guard']
    d[GUARD - 0x4000:GUARD - 0x4000 + len(GUARD_CODE)] = bytes((0x20, guard & 0xFF, guard >> 8)) + b'\xEA' * 4
    for function, label in ((CHECK_KEY, 'check_key'), (RELEASE_KEY, 'release_key')):
        at = FUNCTIONS + 2 * (function - 0x80) - 0x4000
        d[at], d[at + 1] = m.labels[label] & 0xFF, m.labels[label] >> 8
    open(out, 'wb').write(P.repack(key, pkg, n, file_key, split, records, d))
    print(f'{len(code)} instructions; {calls} calls renumbered, {relocated} addresses and {pointers} pointers moved')
    print('on-screen keys:', ' '.join(P.LABELS.get(k, k.upper()) for k in PANEL[0]))
    if boxes:
        print(f'{boxes} message box(es) moved down with the picture')
    if left:
        print('calls left alone that may differ on the GP160:',
              ', '.join(f'{g:02X}:{f:02X} x{c}' for (g, f), c in sorted(left.items())))


def field(text):
    """16 bytes of a package record: GB2312, padded with spaces."""
    raw = text.encode('gb2312')
    if len(raw) > 16:
        sys.exit(f'{text}: longer than 16 bytes')
    return raw.ljust(16)


def pack(key, folder, name, kind, data):
    """A GGV package that installs data as the file name, of type kind, in folder. Each record
    ends with the XOR and the sum of its 16 bytes, as GGV's do. The file key is any bytes; the
    plain bytes the key is kept with are the file's first, so the file needs at least 8."""
    n = 8
    if len(data) < n:
        sys.exit(f'{name}: a package needs a file of at least {n} bytes')
    size = len(data).to_bytes(3, 'little')
    attr = kind.to_bytes(2, 'little') + b'\xFF' * 6 + size + b'\xFF' * 5
    records = bytearray()
    for tag, body in ((b'ggvroot/', field(folder)), (b'ggvfile/', field(name)), (b'ggvattr/', attr)):
        xor = 0
        for b in body:
            xor ^= b
        records += tag + body + bytes((xor, sum(body) & 0xFF))
    file_key = hashlib.md5(name.encode('utf-8') + data).digest()[:n]
    prefix = bytes([n]) + bytes(n) + b'\0\0'  # the plain bytes right where the file starts
    return P.repack(key, prefix, n, file_key, n + 0x51, records, data)


def main():
    args = sys.argv[1:]
    if len(args) == 3 and args[0] == '--pack':
        name = os.path.basename(args[1])
        folder = 'LAVA' if name.lower().endswith('.lav') else 'LavaData'
        open(args[2], 'wb').write(pack(P.ggv_tables(), folder, name, LAVA_TYPE, open(args[1], 'rb').read()))
        print(f'{name} for the folder {folder}')
    elif len(args) == 2:
        convert(P.ggv_tables(), open(args[0], 'rb').read(), args[1])
    else:
        sys.exit('usage: lava_port.py LAVA.bin GP160-LAVA.bin\n'
                 '       lava_port.py --pack FILE PACKAGE.bin')


if __name__ == '__main__':
    main()
