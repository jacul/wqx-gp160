# Work out how the NC1020's system calls and RAM map onto the GP160's by comparing the two
# machines' firmware (see TODO.md, "Games from other GGV models"). The tables in nc1020_port.py
# came from this.
# Usage: python3 nc1020_calls.py GP160.nor GP160.obj NC1020.nor NC1020.obj [FAN-FILE...]
#
# The four images are the flash and ROM of GGV's two simulators: the ones the app uses, and
# flash.ini and obj_lu.bin from the NC1020's (the payload of Sim_NC1020.exe is a Microsoft
# cabinet, which mscab.py unpacks; the InstallShield cabinet data1.cab inside it needs
# unshield). Fans' files can replace parts of the NC1020's flash with the versions real
# NC1020s ran: the repair tool's .CORE files (BIOS: bank 0, kernel: banks 1-3), or a kernel
# upgrade package (.bin, banks 1-3).
#
# Both machines lay their flash out alike: bank 0 holds BIOS windows 0, 2 and 3 and the fixed
# page at $E000, bank 1 windows 4-7, and banks 2 and 3 routines called by group 02 and 03. A
# system call is BRK, function, group; the group picks a BIOS window (Cx), a flash bank (0x) or
# a ROM bank (8x-Bx), whose first bytes are 60 EA and then a table of routine addresses.
#
# Method: pair each NC1020 table entry with the GP160 entry whose instructions agree best
# (leaving out the addresses, which differ), then walk each good pair side by side into the
# routines it calls. Where both make a system call at the same place, that pairs the two calls;
# where both use a RAM address, that pairs the addresses. A second pass lets zero-page addresses
# differ too and starts from the fixed page's jump table and interrupt handlers as well, to pair
# the zero page.
import difflib
import sys
from collections import Counter, defaultdict

from nc1020_port import BRANCHES, LENGTHS, ZERO_PAGE, ggv_tables, unpack

BANK = 0x8000
WINDOW = [0x0000, 0x2000, 0x4000, 0x6000]  # BIOS window n: this far into flash bank n >> 2
FIXED = 0x2000                             # the page at $E000: this far into flash bank 0
ENDS = (0x60, 0x40, 0x4C, 0x6C)            # RTS, RTI, JMP: a routine's straight line ends here


def core_file(data):
    """A repair-tool .CORE file -> {bank: its 32 KiB as seen at $4000-$BFFF}. It is 264-byte
    blocks: 00, $80 + bank, 00, address high byte, 00 01, a check byte, 256 bytes, their XOR."""
    banks = {}
    if not data or len(data) % 264:
        sys.exit('not a .CORE file')
    for i in range(0, len(data), 264):
        block = data[i:i + 264]
        check = 0
        for b in block[7:263]:
            check ^= b
        if block[0] or not 0x40 <= block[3] < 0xC0 or check != block[263]:
            sys.exit('not a .CORE file')
        image = banks.setdefault(block[1] & 0x7F, bytearray(b'\xFF' * BANK))
        at = (block[3] << 8) - 0x4000
        image[at:at + 256] = block[7:263]
    return banks


def kernel_package(key, pkg):
    """A kernel upgrade package: a 128 KiB program whose banks 1-3 are the kernel's."""
    data = unpack(key, pkg)[4]
    if len(data) != 4 * BANK:
        sys.exit('not a kernel upgrade package')
    return {bank: bytearray(data[bank * BANK:(bank + 1) * BANK]) for bank in (1, 2, 3)}


def as_seen(page):
    """A 32 KiB page of a GP160 image, reordered as the CPU sees it at $4000-$BFFF."""
    return bytearray(page[0x4000:] + page[:0x4000])


class View:
    """Memory during a call: a flash or ROM bank at $4000, a BIOS window at $C000, or neither,
    and the fixed page at $E000."""
    def __init__(self, flash, bank=None, window=None):
        self.bank, self.fixed = bank, flash.get(0)
        self.window = flash.get(window >> 2) if window is not None else None
        self.window_at = WINDOW[window & 3] if window is not None else 0

    def place(self, address):
        """Where an address lives: (the bank's bytes, offset), or (None, 0) for RAM and gaps."""
        if address >= 0xE000:
            return self.fixed, FIXED + address - 0xE000
        if address >= 0xC000:
            return self.window, self.window_at + address - 0xC000
        if address >= 0x4000:
            return self.bank, address - 0x4000
        return None, 0

    def byte(self, address):
        source, offset = self.place(address & 0xFFFF)
        return source[offset] if source is not None else 0xFF

    def word(self, address):
        return self.byte(address) | self.byte(address + 1) << 8


def table(view, base, group, found):
    """Add a group's routines to found: {(group, function): (view, address)}. The table starts
    60 EA at base and ends where the first routine it points to begins; FFFF is an unused slot."""
    if view.byte(base) != 0x60 or view.byte(base + 1) != 0xEA:
        return
    end, function = base + 0x2000 if base == 0xC000 else base + BANK, 1
    while base + 2 * function + 1 < end and function < 0x80:
        address = view.word(base + 2 * function)
        if address != 0xFFFF:
            if not (base <= address < (0xE000 if base == 0xC000 else 0xC000) or address >= 0xE000):
                break
            found[(group, function)] = (view, address)
            if base + 2 * function < address < 0xE000:  # not the RTS at base, used for "nothing"
                end = min(end, address)
        function += 1


def tables(flash, rom=None):
    found = {}
    for window in range(16):
        if window != 1 and window >> 2 in flash:  # window 1 is RAM
            table(View(flash, window=window), 0xC000, 0xC0 | window, found)
    for bank in range(2, 16):
        if bank in flash:
            table(View(flash, bank=flash[bank]), 0x4000, bank, found)
    if rom:
        for bank in range(0x80, 0xC0):
            table(View(flash, bank=as_seen(rom[bank * BANK:(bank + 1) * BANK])), 0x4000, bank, found)
    return found


def routine(view, address, limit=64):
    """The instructions in a straight line from an address: (address, opcode, operand, length).
    A routine that is only a JMP is the routine it jumps to."""
    for _ in range(3):
        if view.byte(address) == 0x4C and view.word(address + 1) >= 0x4000:
            address = view.word(address + 1)
    out = []
    while len(out) < limit:
        op = view.byte(address)
        if op not in LENGTHS:
            break
        length = LENGTHS[op]
        out.append((address, op, view.word(address + 1) if length == 3 else view.byte(address + 1), length))
        if op in ENDS or (op == 0x00 and view.byte(address + 1) == 0):
            break
        address = (address + length) & 0xFFFF
    return out


def shape(instruction, loose=False):
    """What must agree for two instructions to count as the same: the opcode, and the operand
    unless it is an address in RAM or the firmware, a branch, or a system call's numbers. Loose,
    a zero-page address above the ports need not agree either: that finds the ones that moved."""
    address, op, operand, length = instruction
    if length == 3 and op not in (0x00, 0x20, 0x4C):
        return (op, operand) if operand < 0x40 else (op, 'ram' if operand < 0x4000 else 'firmware')
    if length == 2 and op not in BRANCHES:
        return (op, 'zero page') if loose and op in ZERO_PAGE and operand >= 0x40 else (op, operand)
    return (op,)


def match_tables(nc, gp, loose=False):
    """For each NC1020 call, the GP160 calls whose routines look most like it, best first:
    {call: [(ratio, GP160 call), ...]}, leaving out routines too short to tell apart."""
    mine = {call: [shape(i, loose) for i in routine(*where)] for call, where in nc.items()}
    mine = {call: shapes for call, shapes in mine.items() if len(shapes) >= 3}
    best = {call: [] for call in mine}
    m = difflib.SequenceMatcher(None, autojunk=False)
    for other, where in gp.items():
        m.set_seq2([shape(i, loose) for i in routine(*where)])
        for call, shapes in mine.items():
            m.set_seq1(shapes)
            if m.real_quick_ratio() >= 0.5 and m.quick_ratio() >= 0.5 and m.ratio() >= 0.5:
                best[call].append((m.ratio(), other))
    for call, scores in best.items():
        scores.sort(key=lambda s: (-s[0], s[1] != call, s[1][0] != call[0], s[1]))
    return best


def inside(view, address):
    """The shapes of the routines a routine calls. A short routine is often a wrapper, alike
    for every function of a group, around the one that does the work."""
    shapes = []
    for at, op, operand, length in routine(view, address):
        if op == 0x20 and operand >= 0x4000:
            shapes += [shape(i) for i in routine(view, operand, 32)]
    return shapes


def decide(nc, gp, best, calls):
    """Split the matches into calls that are the same on both, calls renumbered (one clear best
    match of 0.9 or more, over at least 4 instructions), and ties. A tie goes to the candidate
    the firmwares' own calls point to (see walk), else to the one whose inner routines match
    best, else to the one that keeps step with a decided neighbour, as tables were mostly moved
    in runs."""
    same, renumbered, ties = set(), {}, {}
    for call, scores in best.items():
        top = [other for ratio, other in scores if scores[0][0] >= 0.9 and ratio >= scores[0][0] - 0.05]
        seen = calls[call].most_common(1)[0][0] if call in calls else None
        if len(top) > 1 and seen not in top:
            mine = inside(*nc[call])
            deep = sorted(((difflib.SequenceMatcher(None, mine, inside(*gp[other]), autojunk=False).ratio(),
                            other == call, other) for other in top), reverse=True)
            if mine and deep[0][0] >= 0.8 and deep[0][0] - deep[1][0] >= 0.05:
                top = [deep[0][2]]
        if seen in top:
            top = [seen]
        if call in top and (len(top) == 1 or seen is None):
            same.add(call)
        elif len(routine(*nc[call])) < 4:
            continue
        elif len(top) == 1:
            renumbered[call] = top[0]
        elif top:
            ties[call] = top
    changed = True
    while changed:
        changed = False
        for (group, function), candidates in sorted(ties.items()):
            for step in (-1, 1):
                near = (group, function + step)
                near = renumbered.get(near, near if near in same else None)
                if near and (near[0], near[1] - step) in candidates:
                    if (near[0], near[1] - step) == (group, function):
                        same.add((group, function))
                    else:
                        renumbered[(group, function)] = (near[0], near[1] - step)
                    del ties[(group, function)]
                    changed = True
                    break
    return same, renumbered, ties


def walk(nc, gp, best, loose=False, more=()):
    """Walk well-matched routines side by side, and the routines they call: the system calls,
    the RAM addresses and (loose) the zero-page addresses found at the same places, each as
    {NC1020 thing: Counter of GP160 things}. more is further pairs of routines to start from,
    as (view, address, view, address)."""
    calls, ram, zero, done = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter), set()
    work = [nc[call] + gp[scores[0][1]] for call, scores in best.items() if scores and scores[0][0] >= 0.75]
    work += more
    while work:
        view, address, other, other_address = work.pop()
        key = (view.place(address), other.place(other_address))
        key = tuple((id(source), offset) for source, offset in key)
        if key in done:
            continue
        done.add(key)
        mine, theirs = routine(view, address), routine(other, other_address)
        m = difflib.SequenceMatcher(None, [shape(i, loose) for i in mine],
                                    [shape(i, loose) for i in theirs], autojunk=False)
        if m.ratio() < 0.6:
            continue
        for tag, i1, i2, j1, j2 in m.get_opcodes():
            if tag != 'equal':
                continue
            for a, b in zip(mine[i1:i2], theirs[j1:j2]):
                op = a[1]
                if op == 0x00:  # the operand read as a word is (group << 8) | function
                    calls[(a[2] >> 8, a[2] & 0xFF)][(b[2] >> 8, b[2] & 0xFF)] += 1
                elif op in (0x20, 0x4C):
                    if a[2] >= 0x4000 and b[2] >= 0x4000:
                        work.append((view, a[2], other, b[2]))
                elif op in BRANCHES:
                    work.append((view, (a[0] + 2 + ((a[2] ^ 0x80) - 0x80)) & 0xFFFF,
                                 other, (b[0] + 2 + ((b[2] ^ 0x80) - 0x80)) & 0xFFFF))
                elif a[3] == 3 and 0x40 <= a[2] < 0x4000:
                    ram[a[2]][b[2]] += 1
                elif a[3] == 2 and op in ZERO_PAGE and a[2] >= 0x40:
                    zero[a[2]][b[2]] += 1
    return calls, ram, zero


def jump_table(view):
    """The three-byte jumps in the fixed page from $E006: [(the slot's address, where it jumps)]."""
    slots, address = [], 0xE006
    while view.byte(address) == 0x4C:
        slots.append((address, view.word(address + 1)))
        address += 3
    return slots


def match_jumps(nc_view, gp_view):
    """Each slot of the NC1020's jump table with the GP160 slot whose routine looks most like
    its own, the same slot winning a tie: [(NC1020 slot, GP160 slot or None, ratio)]."""
    theirs = [(slot, [shape(i) for i in routine(gp_view, to)]) for slot, to in jump_table(gp_view)]
    out = []
    for slot, to in jump_table(nc_view):
        mine = [shape(i) for i in routine(nc_view, to)]
        scores = sorted(((difflib.SequenceMatcher(None, mine, shapes, autojunk=False).ratio(),
                          other == slot, -abs(other - slot), other) for other, shapes in theirs), reverse=True)
        ratio, other = (scores[0][0], scores[0][3]) if scores else (0, None)
        out.append((slot, other if ratio >= 0.6 and len(mine) >= 3 else None, ratio))
    return out


def name(call):
    return f'{call[0]:02X}:{call[1]:02X}'


def wrapped(items, width=96):
    line = '   '
    for item in items:
        if len(line) + 1 + len(item) > width:
            print(line)
            line = '   '
        line += ' ' + item
    if line.strip():
        print(line)


def flash_banks(image):
    return {bank: as_seen(image[bank * BANK:(bank + 1) * BANK]) for bank in range(len(image) // BANK)}


def main():
    if len(sys.argv) < 5:
        sys.exit('usage: nc1020_calls.py GP160.nor GP160.obj NC1020.nor NC1020.obj [FAN-FILE...]')
    gp_nor, gp_rom, nc_nor, nc_rom = (open(path, 'rb').read() for path in sys.argv[1:5])
    gp_flash, nc_flash = flash_banks(gp_nor), flash_banks(nc_nor)
    fans = [open(path, 'rb').read() for path in sys.argv[5:]]
    for data in fans:
        if len(data) % 264 == 0 and data[0] == 0 and data[1] & 0x80:
            nc_flash.update(core_file(data))
        else:
            nc_flash.update(kernel_package(ggv_tables(), data))
    nc, gp = tables(nc_flash, nc_rom), tables(gp_flash, gp_rom)
    best = match_tables(nc, gp)
    calls, ram, _ = walk(nc, gp, best)
    same, renumbered, ties = decide(nc, gp, best, calls)

    print(f'NC1020: {len(nc)} routines in flash and ROM; GP160: {len(gp)}')
    print('\nThe same on both:')
    wrapped(name(c) for c in sorted(same))
    print('\nRenumbered, by matching code (NC1020>GP160):')
    wrapped(f'{name(c)}>{name(renumbered[c])}' for c in sorted(renumbered))
    print('\nRenumbered, by the calls the two firmwares make at the same places (times seen):')
    wrapped(f'{name(c)}>' + '/'.join(f'{name(to)}x{n}' for to, n in calls[c].most_common()) for c in sorted(calls))
    print('\nTies left:')
    wrapped(f'{name(c)}>' + '/'.join(name(t) for t in ties[c][:3]) + (f'/+{len(ties[c]) - 3}' if len(ties[c]) > 3 else '')
            for c in sorted(ties))
    print('\nNo clear match (best ratio; short routines match many):')
    wrapped(f'{name(c)}>{name(best[c][0][1])}={best[c][0][0]:.2f}' if best[c] else f'{name(c)}>?'
            for c in sorted(best) if c not in same and c not in renumbered and c not in ties)
    print('\nRAM that moved (NC1020 addresses, how far, times seen; ? = not every use agrees):')
    runs = []
    for address in sorted(ram):
        (to, seen), = ram[address].most_common(1)
        unsure = len(ram[address]) > 1
        if runs and runs[-1][2] == to - address and address - runs[-1][1] <= 8:
            runs[-1][1], runs[-1][3], runs[-1][4] = address, runs[-1][3] + seen, runs[-1][4] or unsure
        else:
            runs.append([address, address, to - address, seen, unsure])
    wrapped(f'${first:04X}-${last:04X}{by:+#x}x{seen}{"?" if unsure else ""}'
            for first, last, by, seen, unsure in runs if by)

    # The fixed page: its jump table, and the handlers the three vectors point to. The handlers
    # are where the keyboard is scanned and the counters kept, which no table entry reaches.
    nc_fixed, gp_fixed = View(nc_flash), View(gp_flash)
    jumps = match_jumps(nc_fixed, gp_fixed)
    print('\nThe fixed page\'s jump table (NC1020>GP160 where the slot differs; ? = no clear match):')
    wrapped(f'${slot:04X}>' + (f'${other:04X}' if other else '?') for slot, other, ratio in jumps if other != slot)
    there = dict(jump_table(gp_fixed))
    more = [(nc_fixed, to, gp_fixed, there[other]) for (slot, to), (_, other, _) in zip(jump_table(nc_fixed), jumps)
            if other]
    more += [(nc_fixed, nc_fixed.word(vector), gp_fixed, gp_fixed.word(vector)) for vector in (0xFFFA, 0xFFFC, 0xFFFE)]
    _, _, zero = walk(nc, gp, match_tables(nc, gp, loose=True), loose=True, more=more)
    print('\nZero page that moved (NC1020>GP160, times seen at the same place, other places in brackets):')
    wrapped(f'${address:02X}>' + ' '.join((f'${to:02X}x{seen}' if n == 0 else f'[${to:02X}x{seen}]')
                                           for n, (to, seen) in enumerate(zero[address].most_common(3)))
            for address in sorted(zero) if zero[address].most_common(1)[0][0] != address
            and sum(zero[address].values()) >= 3)
    print('\nZero page found in the same place on both:')
    wrapped(f'${address:02X}' for address in sorted(zero) if zero[address].most_common(1)[0][0] == address
            and sum(zero[address].values()) >= 3)


if __name__ == '__main__':
    main()
