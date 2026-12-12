# Writes core/ggv_tables.h, GGV's tables for unscrambling .bin packages, from a program that
# carries them: GGV's simulator wqxsim.exe, its HotLink link software, or a fan tool such as
# ftplink.exe.
# Usage: python3 -I tools/make_ggv_tables.py wqxsim.exe
import os
import sys

SIZE = 65536
CHECKSUM = 0x7A6956DB  # FNV-1a of the tables
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'core', 'ggv_tables.h')


def fnv1a(data):
    h = 2166136261
    for b in data:
        h = ((h ^ b) * 16777619) & 0xFFFFFFFF
    return h


def find(program):
    for off in range(0, len(program) - SIZE + 1, 4):
        if len(set(program[off:off + 256])) == 256 and fnv1a(program[off:off + SIZE]) == CHECKSUM:
            return off
    sys.exit('no tables in that file (give GGV\'s wqxsim.exe or another program that carries them)')


def main():
    if len(sys.argv) != 2:
        sys.exit('usage: make_ggv_tables.py wqxsim.exe')
    program = open(sys.argv[1], 'rb').read()
    off = find(program)
    tables = program[off:off + SIZE]
    lines = [
        "/* GGV's 256 substitution tables for .bin packages (see gp160_bin.c): row t is the table for",
        " * key byte t, taking a plain byte to its scrambled one. They are in GGV's own programs (its",
        " * simulator, its HotLink link software), in fans' tools that copied them, and published with",
        " * other WQX emulators and packers. Made by tools/make_ggv_tables.py; FNV-1a 0x7A6956DB. */",
        'static const uint8_t ggv_tables[256][256] = {',
    ]
    for t in range(256):
        lines.append('    {')
        for r in range(0, 256, 16):
            row = tables[t * 256 + r:t * 256 + r + 16]
            lines.append('        ' + ', '.join('0x%02X' % b for b in row) + ',')
        lines.append('    },')
    lines.append('};')
    with open(OUT, 'w') as f:
        f.write('\n'.join(lines) + '\n')
    print(f'tables at 0x{off:X} in {os.path.basename(sys.argv[1])}, FNV-1a 0x{fnv1a(tables):08X}')
    print(f'wrote {os.path.normpath(OUT)} ({os.path.getsize(OUT)} bytes)')


main()
