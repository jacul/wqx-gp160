# Read GMUD's data: the GP160 version's NPCs, messages and 2D rooms, and any GGV program's text,
# byte patterns and references. What it finds is written up in GMUD.md.
#
#   gmud_data.py unpack PACKAGE.bin OUT.raw                a package's program, unscrambled
#   gmud_data.py npcs GP160.OBJ                            NPC numbers and names (mask ROM $9F/$A0)
#   gmud_data.py messages GP160.OBJ [GMUD.raw]             numbered messages (ROM $A0), with the
#                                                          places the program shows each one
#   gmud_data.py rooms GMUD.raw [GP160.OBJ]                the 2D rooms with their NPCs and doors
#   gmud_data.py where GMUD.raw GP160.OBJ NPC...           where NPCs (hex numbers) stand
#   gmud_data.py strings FILE [BANK [LO HI]]               GB2312 text, by bank and address
#   gmud_data.py find FILE HEX                             where a byte pattern is
#   gmud_data.py xref FILE BANK:ADDR...                    code or tables that load an address
#   gmud_data.py refs FILE LO HI                           absolute operands in LO-HI
#   gmud_data.py calls FILE FN GRP                         BRK FN GRP system calls
#
# Programs (.raw) are large GGV programs: 32 KiB banks seen by the CPU at $4000-$BFFF, so bank n,
# address a is at file offset n * $8000 + a - $4000. The mask ROM image (gp160.obj) keeps each bank
# with its halves swapped, as the core loads it.
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dis6502

BANK = 0x8000
MAP_BANK = 3          # the GP160 version's rooms


def at(data, bank, address):
    return bank * BANK + address - 0x4000


def word(data, bank, address):
    o = at(data, bank, address)
    return data[o] | data[o + 1] << 8


def rom_banks(obj_path):
    """The GMUD banks of the GP160 mask ROM ($9F, $A0) as the CPU sees them."""
    img = open(obj_path, 'rb').read()
    out = b''
    for bank in (0x9F, 0xA0):
        page = img[bank * BANK:(bank + 1) * BANK]
        out += page[0x4000:] + page[:0x4000]
    return out


def cstr(data, bank, address):
    o, out = at(data, bank, address), bytearray()
    while data[o] not in (0, 0xFF):
        out.append(data[o]); o += 1
    return out.decode('gb2312', 'replace')


# Room objects: map entries numbered from $C8, each picking a room action (first bank $580A). The
# game gives them no names (the ROM's list of NPCs runs on into item descriptions past $C1), so
# they are named here by what they do.
OBJECTS = {0xC8: 'object C8 (nothing; 毛笔 with gmud_gold.py)', 0xC9: 'object C9 (联机对战, nothing here)', 0xCA: 'object CA (扫地)',
           0xCB: 'object CB (挑水)', 0xCC: 'object CC (劈柴)', 0xCD: 'object CD (井水)', 0xCE: 'object CE (钓鱼)',
           0xCF: 'object CF (上吊)', 0xD0: 'object D0 (告示)'}


def npc_names(obj_path):
    """NPC number -> name. Numbers from $7F on are in bank $A0, counted from $7F; the list's NPCs
    end at $C1, and room objects from $C8 have the names above."""
    rom, names = rom_banks(obj_path), {}
    for bank in (0, 1):
        base = word(rom, bank, 0x4000)
        for k in range(0x80):
            p = word(rom, bank, base + 2 * k)
            if bank and k + 0x7F > 0xC1:
                break
            if not 0x4000 <= p < 0xC000:  # an empty place: $7D is the bounty's villain, named in RAM
                continue
            names[k + 0x7F if bank else k] = cstr(rom, bank, p)
    names.update(OBJECTS)
    return names


def messages(obj_path):
    """Message number -> (address in ROM $A0, text with lines joined by ' / ')."""
    rom = rom_banks(obj_path)
    table, out, n = word(rom, 1, 0x4014), {}, 0
    while True:
        p = word(rom, 1, table + 2 * n)
        if not 0x4000 <= p < 0xC000 or (out and table + 2 * n >= min(a for a, _ in out.values())):
            break
        lines, q = [], p
        while len(lines) < 12:
            text = cstr(rom, 1, q)
            lines.append(text)
            q += len(text.encode('gb2312', 'replace')) + 1
            if rom[at(rom, 1, q)] == 0:
                break
        out[n] = (p, ' / '.join(lines))
        n += 1
    return out


def message_uses(program):
    """Message number -> places that load it into $A6/$A7 (LDA #lo STA $A6 LDA #hi STA $A7)."""
    uses = {}
    for m in re.finditer(rb'\xA9(.)\x85\xA6\xA9(.)\x85\xA7', program, re.S):
        n = m.group(1)[0] | m.group(2)[0] << 8
        if n < 0x4000:
            uses.setdefault(n, []).append('%d:%04X' % (m.start() // BANK, 0x4000 + m.start() % BANK))
    return uses


class Map:
    """The GP160 version's map bank: from byte 7, word offsets (from $4000) to its records. Record 0
    is the door table (6 bytes: a word, the room, x, y), record 1 the NPC table (3 bytes: a picture
    word, the NPC number), records 2 on the rooms: width, height, 00 00, picture words, the name at
    +18, then width x height tile words at +34. A tile's kind is (high byte >> 2) & 7: 0 floor,
    1 object, 2 door (low byte: a door table entry), 3 NPC (low byte: an NPC table entry). The game
    numbers rooms from the first room record: room n is record n + 2."""
    def __init__(self, program):
        self.b = program[MAP_BANK * BANK:(MAP_BANK + 1) * BANK]
        self.offsets, i = [], 7
        while True:
            o = self.b[i] | self.b[i + 1] << 8
            if self.offsets and o <= self.offsets[-1]:
                break
            self.offsets.append(o); i += 2
        self.doors = self.b[self.offsets[0]:self.offsets[1]]
        self.npcs = self.b[self.offsets[1]:self.offsets[2]]

    def rooms(self):
        for record in range(2, len(self.offsets)):
            o = self.offsets[record]
            w, h = self.b[o], self.b[o + 1]
            name = self.b[o + 18:o + 34].split(b'\0')[0].decode('gb2312', 'replace')
            tiles = [self.b[o + 34 + 2 * k] | self.b[o + 35 + 2 * k] << 8 for k in range(w * h)]
            yield record - 2, name, w, h, tiles

    def door(self, index):
        e = self.doors[6 * index:6 * index + 6]
        return e[2] | e[3] << 8, e[4], e[5]

    def npc(self, index):
        return self.npcs[3 * index + 2]


def strings(data, banks, lo=0x4000, hi=0xC000):
    for bank in banks:
        b = data[bank * BANK:(bank + 1) * BANK]
        i, end = lo - 0x4000, min(hi - 0x4000, len(b))
        while i < end:
            j, out, hanzi = i, '', 0
            while j < end:
                c = b[j]
                if c >= 0xA1 and j + 1 < len(b) and b[j + 1] >= 0xA1:
                    try:
                        out += b[j:j + 2].decode('gb2312'); j += 2; hanzi += 1; continue
                    except UnicodeDecodeError:
                        break
                if 32 <= c < 127:
                    out += chr(c); j += 1; continue
                break
            if hanzi >= 2:
                print('%d %04X %s' % (bank, 0x4000 + i, out))
                i = j
            else:
                i += 1


def where(data, offset):
    return '%d:%04X' % (offset // BANK, 0x4000 + offset % BANK)


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(open(__file__).read().split('\nimport')[0])
    cmd = a[0]
    if cmd == 'unpack':
        import nc1020_port
        data = nc1020_port.unpack(nc1020_port.ggv_tables(), open(a[1], 'rb').read())[4]
        open(a[2], 'wb').write(data)
        print('%d bytes' % len(data))
    elif cmd == 'npcs':
        for n, name in sorted(npc_names(a[1]).items()):
            print('%3d %02X %s' % (n, n, name))
    elif cmd == 'messages':
        uses = message_uses(open(a[2], 'rb').read()) if len(a) > 2 else {}
        for n, (p, text) in sorted(messages(a[1]).items()):
            print('%3X %04X %-22s %s' % (n, p, ','.join(uses.get(n, []))[:22], text[:100]))
    elif cmd in ('rooms', 'where'):
        m = Map(open(a[1], 'rb').read())
        names = npc_names(a[2]) if len(a) > 2 else {}
        wanted = {int(v, 16) for v in a[3:]} if cmd == 'where' else None
        for room, name, w, h, tiles in m.rooms():
            found = []
            for k, t in enumerate(tiles):
                kind, x, y = (t >> 10) & 7, k % w, k // w
                if kind == 3:
                    n = m.npc(t & 0xFF)
                    if wanted is None or n in wanted:
                        found.append('%s(%d,%d)' % (names.get(n, '%02X' % n), x, y))
                elif kind == 2 and wanted is None:
                    to, tx, ty = m.door(t & 0xFF)
                    found.append('door(%d,%d)->room %d (%d,%d)' % (x, y, to, tx, ty))
            if found:
                print('room %2d %-12s %2dx%-2d %s' % (room, name, w, h, ' '.join(found)))
    elif cmd == 'strings':
        data = open(a[1], 'rb').read()
        banks = [int(a[2])] if len(a) > 2 else range(len(data) // BANK)
        strings(data, banks, *(int(v, 16) for v in a[3:5]))
    elif cmd == 'find':
        data, pat, i = open(a[1], 'rb').read(), bytes.fromhex(a[2]), -1
        while (i := data.find(pat, i + 1)) >= 0:
            print(where(data, i))
    elif cmd == 'xref':
        data = open(a[1], 'rb').read()
        for arg in a[2:]:
            bank, start = arg.split(':')
            bank, start = int(bank), int(start, 16)
            b, hits = data[bank * BANK:(bank + 1) * BANK], []
            for address in range(start, start - 6, -1):  # text often starts a few bytes in
                lo, hi = address & 0xFF, address >> 8
                for i in range(len(b) - 1):
                    if b[i] in (0xA9, 0xA2, 0xA0) and b[i + 1] == lo and any(
                            b[j] in (0xA9, 0xA2, 0xA0) and b[j + 1] == hi
                            for j in range(max(0, i - 8), min(len(b) - 1, i + 9)) if j != i):
                        hits.append('$%04X: code $%04X' % (address, 0x4000 + i))
                    if b[i] == lo and b[i + 1] == hi:
                        hits.append('$%04X: word $%04X' % (address, 0x4000 + i))
            print('%s  %s' % (arg, ', '.join(hits[:8]) or 'none'))
    elif cmd == 'refs':
        data, lo, hi = open(a[1], 'rb').read(), int(a[2], 16), int(a[3], 16)
        for i in range(len(data) - 2):
            op = data[i]
            if op in dis6502.OPCODES and dis6502.OPCODES[op][1] in ('abs', 'abx', 'aby'):
                w = data[i + 1] | data[i + 2] << 8
                if lo <= w <= hi and i % BANK < BANK - 2:
                    name, mode = dis6502.OPCODES[op]
                    print('%s %s $%04X%s' % (where(data, i), name, w, {'abs': '', 'abx': ',X', 'aby': ',Y'}[mode]))
    elif cmd == 'calls':
        data, i = open(a[1], 'rb').read(), -1
        pat = bytes((0, int(a[2], 16), int(a[3], 16)))
        while (i := data.find(pat, i + 1)) >= 0:
            print('%s  %s | BRK' % (where(data, i), data[max(0, i - 6):i].hex(' ')))
    else:
        sys.exit('unknown command %s' % cmd)


if __name__ == '__main__':
    main()
