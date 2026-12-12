# Give the NC1020's and the GP160's system routines the names GGV gave them (see NC1020.md, whose
# table of names this prints).
# Usage: python3 nc1020_names.py GP160.nor GP160.obj NC1020.nor NC1020.obj TC1000.udp DUMPS
#            1000brk.txt [common.s] [PROGRAM.bin SOURCE...]...
#
# No list of the NC1020's own functions is known, but GGV's list for a sibling, the TC1000, is
# (1000brk.txt: every function by BIOS window and bank, in table order), and
# it fits a TC1000 flash image entry for entry. So each TC1000 routine has a name, and an NC1020
# or GP160 routine that matches one, by nc1020_calls.py's method, takes it. The image is an
# upgrade file (.udp: a 256-byte header, then banks 2 on, each as the CPU sees it) and, for the
# two banks an upgrade leaves alone, a fan's dumps in the folder DUMPS: B0_C0XX.bin, B0_E0XX.bin
# and B0_00XX.bin (bank 0: BIOS window 0, the fixed page, and $8000-$BFFF) and B1_01XX.bin and
# B1_C7XX.bin (bank 1: $4000-$9FFF and BIOS window 7).
#
# Names come three ways, the surest last:
#   use     matched routines call the system at the same place: the NC1020's call there is the
#           one the TC1000's name belongs to. Kept only where three or more places all agree;
#   code    the routine's own instructions match the TC1000 routine's;
#   source  a program built for the NC1020 whose source survives (such as pctools,
#           two tools in GGV's style): the calls its source names, in order, are the calls in
#           the program, in order. Give the package and its sources in the order they were
#           linked.
# common.s is GGV's header of system variables for the NC2600 and TC1000. With it, the RAM and
# zero page the routines use at matching places are named too; the TC1000 image is a byte off
# from the header in stretches, so those names want a second witness.
import re
import sys

import nc1020_calls as calls_tool
from nc1020_calls import View, decide, flash_banks, match_tables, table, tables, walk, wrapped
from nc1020_port import CALLS, SAME, Program, follow, ggv_tables, unpack

BIOS_WINDOWS = {'bbs0': 0xC0, 'bbs7': 0xC7, 'bbs8': 0xC8, 'bbs9': 0xC9, 'bbsa': 0xCA, 'bbsb': 0xCB}
BANKS = '0123456789abcdefghijklmn'  # prom0_bank is flash bank 0, promn_bank is 23

# Settled by reading the NC1020's routine, where matching misleads: the TC1000 reads keys with
# _Brepeat_key in the places the NC1020 uses _Bwait_key, and has its two readers the other way
# round in the table.
READ = {(0xC0, 0x07): '_Brepeat_key', (0xC0, 0x09): '_Bunputkey', (0xC0, 0x0B): '_Bproc_sys_event',
        (0xC0, 0x0C): '_Bif_pushed', (0xC0, 0x0D): '_Bsys_key_proc',
        (0xC0, 0x0A): '(copies the wait loop to ram_exec)'}
# Names the matching gives that reading or the source contradicts.
WRONG = {(0xC0, 0x04), (0xC0, 0x06), (0x8A, 0x16), (0x8A, 0x18), (0x93, 0x29)}


def tc1000(udp, dumps):
    """The TC1000's flash banks as the CPU sees them, {bank: bytes}."""
    def dump(name):
        return open(f'{dumps}/{name}', 'rb').read()
    body = open(udp, 'rb').read()[0x100:]
    flash = {n + 2: bytearray(body[n * 0x8000:(n + 1) * 0x8000]) for n in range(len(body) // 0x8000)}
    flash[0] = bytearray(dump('B0_C0XX.bin') + dump('B0_E0XX.bin') + dump('B0_00XX.bin'))
    flash[1] = bytearray(dump('B1_01XX.bin') + dump('B1_C7XX.bin'))
    return flash


def tc1000_tables(flash):
    found = {}
    for group in BIOS_WINDOWS.values():
        table(View(flash, window=group & 0x0F), 0xC000, group, found)
    table(View(flash, bank=flash[0]), 0x8000, 0x00, found)  # bank 0 is seen only from $8000
    for bank in sorted(flash):
        if bank not in (0, 2):  # bank 2 is BIOS windows 8 to B
            table(View(flash, bank=flash[bank]), 0x4000, bank, found)
    return found


def listed(path):
    """GGV's names by call: {(group, function): name}. A table's first slot is function 1."""
    groups = dict(BIOS_WINDOWS, **{f'prom{c}_bank': n for n, c in enumerate(BANKS)})
    names, group, function = {}, None, 0
    for line in open(path, encoding='gb18030', errors='replace'):
        start = re.match(r'\s*DEF_(?:BBS|BANK)_\s+(\w+)', line)
        entry = re.match(r'\s*DEF_(?:BBS|BANK)_FUN\s+(\S+)', line)
        if start:
            group, function = groups.get(start.group(1)), 0
        elif entry:
            function += 1
            if group is not None:
                names[(group, function)] = entry.group(1)
    return names


def named(firmware, tc, tc_names):
    """{call: (name, 'code' or 'use')} for a firmware's routines, and the RAM and zero page its
    routines use where the TC1000's use theirs: {address: (TC1000 address, times, of how many)}."""
    best = match_tables(firmware, tc)
    made, _, _ = walk(firmware, tc, best)
    same, renumbered, _ = decide(firmware, tc, best, made)
    names = {}
    for call, seen in made.items():
        (other, times), = seen.most_common(1)
        if other in tc_names and times >= 3 and times == sum(seen.values()):
            names[call] = (tc_names[other], 'use')
    for call, other in list(renumbered.items()) + [(call, call) for call in same]:
        if other in tc_names:
            names[call] = (tc_names[other], 'code')
    _, ram, zero = walk(firmware, tc, match_tables(firmware, tc, loose=True), loose=True)
    places = {}
    for address, seen in list(ram.items()) + list(zero.items()):
        (other, times), = seen.most_common(1)
        if times >= 2 and times * 10 >= sum(seen.values()) * 7:
            places[address] = (other, times, sum(seen.values()))
    return names, places


def from_source(key, package, sources):
    """The calls a program makes, paired in order with the calls its source names."""
    data = bytes(unpack(key, open(package, 'rb').read())[4])
    program, code = Program(data), {}
    follow(program, [program.entry()], code)
    made = [(data[at + 2], data[at + 1]) for at in sorted(code) if data[at] == 0]
    said = []
    for path in sources:
        for line in open(path, encoding='gb18030', errors='replace'):
            call = re.search(r'\bBREAK_(?:FUN|BANK|BBS)\s+(\w+)', line.split(';')[0])
            if call:
                said.append(call.group(1))
    if len(made) != len(said):
        sys.exit(f'{package}: {len(made)} calls in the program but {len(said)} named in its source')
    pairs = dict(zip(made, said))
    if len(pairs) != len(set(zip(made, said))):
        sys.exit(f'{package}: its source gives one call two names')
    return pairs


def layout(path):
    """Where common.s puts each variable: {address: name}, its define lines summed up from each
    __base. Sizes and conditions are expressions of GGV's assembler; one that can't be worked
    out is skipped."""
    symbols, where, nesting = {}, {}, []

    def value(text):
        python = ''
        for token in re.findall(r'[A-Za-z_]\w*|[0-9][0-9a-fA-F]*[hHbB]?|[-+*/()]', text):
            if token in '+-*/()':
                python += token.replace('/', '//')
            elif re.fullmatch(r'[0-9][0-9a-fA-F]*[hH]', token):
                python += str(int(token[:-1], 16))
            elif re.fullmatch(r'[01]+[bB]', token):
                python += str(int(token[:-1], 2))
            elif token.isdigit():
                python += token
            else:
                python += str(symbols[token])
        return int(eval(python, {'__builtins__': {}}))

    for line in open(path, encoding='gb18030', errors='replace'):
        line = line.split(';')[0].strip()
        condition = re.match(r'if\s+(.*)', line, re.I)
        if condition:
            try:
                nesting.append(value(condition.group(1)) != 0)
            except (KeyError, SyntaxError):
                nesting.append(False)
        elif re.match(r'else\b', line, re.I) and nesting:
            nesting[-1] = not nesting[-1]
        elif re.match(r'endif\b', line, re.I) and nesting:
            nesting.pop()
        elif all(nesting):
            equate = re.match(r'(\w+)\s+(?:equ|=)\s+(.*)', line, re.I)
            define = re.match(r'define\s+([^,]+),\s*(\w+)', line, re.I)
            try:
                if equate:
                    symbols[equate.group(1)] = value(equate.group(2))
                elif define:
                    base, size = symbols['__base'], value(define.group(1))
                    symbols[define.group(2)], symbols['__base'] = base, base + size
                    for offset in range(size):
                        where.setdefault(base + offset, define.group(2) + (f'+{offset}' if offset else ''))
            except (KeyError, SyntaxError):
                pass
    return where


def main():
    if len(sys.argv) < 8:
        sys.exit('usage: nc1020_names.py GP160.nor GP160.obj NC1020.nor NC1020.obj TC1000.udp DUMPS '
                 '1000brk.txt [common.s] [PROGRAM.bin SOURCE...]...')
    gp_nor, gp_rom, nc_nor, nc_rom = (open(path, 'rb').read() for path in sys.argv[1:5])
    nc, gp = tables(flash_banks(nc_nor), nc_rom), tables(flash_banks(gp_nor), gp_rom)
    tc, tc_names = tc1000_tables(tc1000(sys.argv[5], sys.argv[6])), listed(sys.argv[7])
    rest, variables, programs = sys.argv[8:], None, []
    for path in rest:
        if path.lower().endswith('.bin'):
            programs.append((path, []))
        elif programs:
            programs[-1][1].append(path)
        else:
            variables = layout(path)

    print('How GGV\'s list fits the TC1000 image (group: routines in the image, names in the list):')
    groups = sorted({group for group, _ in tc} | {group for group, _ in tc_names})
    count = lambda calls, group: sum(1 for g, _ in calls if g == group)
    wrapped(f'{group:02X}:{count(tc, group)}/{count(tc_names, group)}' + ('' if count(tc, group) == count(tc_names, group) else '!')
            for group in groups)

    nc_names, nc_places = named(nc, tc, tc_names)
    gp_names, gp_places = named(gp, tc, tc_names)
    agree = [call for call in nc_names if (CALLS.get(call) or (call if call in SAME else None)) in gp_names]
    differ = [call for call in agree if nc_names[call][0] != gp_names[CALLS.get(call) or call][0]]
    print(f'\nNC1020: {len(nc)} routines, {len(nc_names)} named. GP160: {len(gp)} routines, {len(gp_names)} named.')
    print(f'Where the converter pairs two named calls, the names agree for {len(agree) - len(differ)} and differ for:')
    wrapped(f'{calls_tool.name(call)}={nc_names[call][0]}/{gp_names[CALLS.get(call) or call][0]}' for call in sorted(differ))

    rows = {call: found for call, found in nc_names.items() if call not in WRONG}
    rows.update({call: (name, 'read') for call, name in READ.items()})
    for package, sources in programs:
        rows.update({call: (name, 'source') for call, name in from_source(ggv_tables(), package, sources).items()})
    print('\nThe NC1020\'s names, as NC1020.md has them:\n')
    print('| NC1020 | GP160 | Name | Known from |\n|---|---|---|---|')
    for call in sorted(rows):
        name, how = rows[call]
        other = call if call in SAME else CALLS.get(call)
        print(f'| {calls_tool.name(call)} | {calls_tool.name(other) if other else "–"} | '
              + (name if name.startswith('(') else f'`{name}`') + f' | {how} |')

    print('\nThe GP160\'s names (call=name, * where only by use):')
    wrapped(f'{calls_tool.name(call)}={name}' + ('*' if how == 'use' else '') for call, (name, how) in sorted(gp_names.items()))

    if variables:
        back = {}
        for address, (other, times, total) in gp_places.items():
            back.setdefault(other, []).append((times, address))
        print('\nRAM and zero page by common.s, through the TC1000 (NC1020 address, the TC1000\'s, the name '
              'there in common.s, the GP160 address that pairs with the same TC1000 one, times seen):')
        for address in sorted(nc_places):
            other, times, total = nc_places[address]
            if other in variables:
                there = max(back[other])[1] if other in back else None
                width = 2 if address < 0x100 else 4
                print(f'    ${address:0{width}X}  ${other:0{width}X}  {variables[other]:28}'
                      + (f'${there:0{width}X}' if there is not None else '-').ljust(7) + f'{times}/{total}')


if __name__ == '__main__':
    main()
