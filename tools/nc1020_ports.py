# Check the NC1020 converter against GGV's own work: GGV published some of its NC1020 games for
# the GP160 too, and where the two versions of a game run in step, what GGV changed is what a
# conversion has to change (see NC1020.md).
# Usage: python3 nc1020_ports.py NC1020-GAME.bin GP160-GAME.bin [NC1020 GP160]...
#
# Each pair is the same game's package for the two machines. The two programs' instructions are
# lined up by opcode; where they agree, the system call, zero-page address, RAM address or
# firmware routine in the NC1020 version is set against the GP160 version's, and against what
# nc1020_port.py would write there. Printed: how much of each game lines up, then every place
# the converter and GGV differ. Many of those are GGV's own changes to a game (buttons for the
# pen, a title moved, a delay retuned) and show up once; a difference seen at many places or in
# many games is a rule the converter lacks or has wrong.
import difflib
import os
import sys
from collections import Counter, defaultdict

from nc1020_port import (BRANCHES, CALLS, JUMP_TABLE, LENGTHS, SAME, ZERO_PAGE, ZERO_PAGE_MOVED,
                         Program, find_code, ggv_tables, moved, unpack)


def instructions(key, path):
    """A package's code in address order: (opcode, operand, length)."""
    data = bytes(unpack(key, open(path, 'rb').read())[4])
    program, out = Program(bytearray(data)), []
    for at in sorted(find_code(program, [program.entry()])):
        op = data[at]
        length = LENGTHS.get(op, 1)
        if at + length <= len(data):
            out.append((op, data[at + 1] | (data[at + 2] << 8 if length == 3 else 0) if length > 1 else 0, length))
    return out


def shape(instruction):
    """What must agree to line two instructions up: the opcode, and an immediate's value."""
    op, operand, length = instruction
    return (op,) if length == 3 or op in BRANCHES or op in ZERO_PAGE else (op, operand)


def kind(instruction):
    """What an instruction refers to that can differ between the machines, or None."""
    op, operand, length = instruction
    if op == 0x00:
        return 'call'
    if op in (0x20, 0x4C):
        return 'routine' if operand < 0x2000 or operand >= 0xC000 else None  # not the program's own
    if length == 3:
        return 'RAM' if operand < 0x2000 else None
    return 'zero page' if op in ZERO_PAGE else None


def converted(what, value):
    """What the converter writes for an NC1020 value, or None for a call it takes out."""
    if what == 'call':  # the operand read as a word is (group << 8) | function
        call = (value >> 8, value & 0xFF)
        if call in SAME or call not in CALLS:
            return value
        return CALLS[call][0] << 8 | CALLS[call][1] if CALLS[call] else None
    if what == 'zero page':
        return ZERO_PAGE_MOVED.get(value, value)
    if what == 'routine' and value in JUMP_TABLE:
        return JUMP_TABLE[value]
    to = moved(value) if value < 0x2000 else None
    return value if to is None else to


def text(what, value):
    if value is None:
        return 'nothing'
    if what == 'call':
        return f'{value >> 8:02X}:{value & 0xFF:02X}'
    return f'${value:02X}' if what == 'zero page' else f'${value:04X}'


def main():
    if len(sys.argv) < 3 or len(sys.argv) % 2 == 0:
        sys.exit('usage: nc1020_ports.py NC1020-GAME.bin GP160-GAME.bin [NC1020 GP160]...')
    key = ggv_tables()
    seen, differ = defaultdict(Counter), defaultdict(lambda: defaultdict(set))
    for nc_path, gp_path in zip(sys.argv[1::2], sys.argv[2::2]):
        game = os.path.splitext(os.path.basename(nc_path))[0]
        nc, gp = instructions(key, nc_path), instructions(key, gp_path)
        match = difflib.SequenceMatcher(None, [shape(i) for i in nc], [shape(i) for i in gp], autojunk=False)
        in_step = 0
        for tag, i1, i2, j1, j2 in match.get_opcodes():
            if tag != 'equal':
                continue
            in_step += i2 - i1
            for mine, theirs in zip(nc[i1:i2], gp[j1:j2]):
                what = kind(mine)
                if what:
                    seen[what][(mine[1], theirs[1])] += 1
                    if converted(what, mine[1]) != theirs[1]:
                        differ[what][(mine[1], theirs[1])].add(game)
        print(f'{game}: {len(nc)} instructions on the NC1020, {len(gp)} on the GP160, {in_step} in step')
    for what in ('call', 'routine', 'zero page', 'RAM'):
        agreed = sum(times for (mine, theirs), times in seen[what].items() if converted(what, mine) == theirs)
        print(f'\n{what}: the converter writes what GGV wrote at {agreed} of {sum(seen[what].values())} places. '
              'Elsewhere (NC1020 > GGV\'s GP160, times, the converter\'s, games):')
        for (mine, theirs), games in sorted(differ[what].items()):
            print(f'    {text(what, mine)} > {text(what, theirs)} x{seen[what][(mine, theirs)]}, '
                  f'converter {text(what, converted(what, mine))}: {" ".join(sorted(games))}')


if __name__ == '__main__':
    main()
