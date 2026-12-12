# Put a changed GMUD program into an emulator save state, for testing it with build/gp160-probe.
# Usage: python3 gmud_test_state.py STATE ORIGINAL.bin CHANGED.bin OUT.state [DOOR ROOM X Y]
#
# STATE must have the original GMUD installed (running or not). Its program is replaced in the
# flash 4 KiB block by block, found through the flash's block table (the file and piece of each
# block), so a running game carries on with the new code at once. With DOOR ROOM X Y, door table
# entry DOOR also leads to that room, a shortcut for walking to an NPC (rooms and entries:
# gmud_data.py rooms). For example, entry 96 is 武当山's south exit, and 44 2 2 is 平安镇渡口 just
# below 石料管事. In larger rooms you don't always land on that tile (in 茅山, 53 3 7 lands at
# (3,12)), so a few steps may still be needed. The game's self-check total is updated to match.
# A running game keeps the map bank's record offsets from when it started, so after a change that
# moves rooms (as gmud_gold.py's added NPCs do), start GMUD again before walking anywhere.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gmud_gold
import nc1020_port

FLASH = 72                 # where a core save state keeps the 1 MiB flash
MAP_BANK = 3 * 0x8000


def main():
    a = sys.argv[1:]
    if len(a) not in (4, 8):
        sys.exit('usage: gmud_test_state.py STATE ORIGINAL.bin CHANGED.bin OUT.state [DOOR ROOM X Y]')
    key = nc1020_port.ggv_tables()
    old = nc1020_port.unpack(key, open(a[1], 'rb').read())[4]
    new = bytearray(nc1020_port.unpack(key, open(a[2], 'rb').read())[4])
    if len(a) == 8:
        entry, room, x, y = (int(v) for v in a[4:8])
        doors = MAP_BANK + (new[MAP_BANK + 7] | new[MAP_BANK + 8] << 8)
        new[doors + 6 * entry + 2:doors + 6 * entry + 6] = bytes((room & 0xFF, room >> 8, x, y))
        total = sum(new[0x200:]) & 0xFFFFFFFF
        for i in range(4):
            new[gmud_gold.bank_offset(0, gmud_gold.CHECKSUM) + 4 * i] = total >> (8 * i) & 0xFF
    state = bytearray(open(a[0], 'rb').read())
    flash = bytes(state[FLASH:FLASH + 0x100000])
    # The flash's block table (see flash_files.py) says which file and piece each block holds;
    # a block of the program that is found only once gives the program's file number.
    where = lambda n: (n >> 3) * 0x8000 + ((n & 7) ^ 4) * 0x1000
    table = next((where(n) for n in range(256) if flash[where(n):where(n) + 10] == b'WQXFlashSX'), None)
    if table is None:
        sys.exit('no block table in the state\'s flash')
    owner = {n: flash[table + 16 + 4 * n:table + 20 + 4 * n] for n in range(256)}
    file_number = None
    for k in range(0, len(old), 0x1000):
        i = flash.find(old[k:k + 0x1000])
        if i >= 0 and flash.find(old[k:k + 0x1000], i + 1) < 0 and i % 0x1000 == 0:
            n = next(n for n in range(256) if where(n) == i)
            if owner[n][2] == k // 0x1000:
                file_number = owner[n][0]
                break
    if file_number is None:
        sys.exit('the state has no copy of the original GMUD')
    done = 0
    for n in range(256):
        number, status, piece, kind = owner[n]
        if number == file_number and status == 0x5E and kind == 0xC2 and piece * 0x1000 < len(new):
            if flash[where(n):where(n) + 0x1000] != old[piece * 0x1000:(piece + 1) * 0x1000]:
                sys.exit('block %d is not piece %d of the original GMUD' % (n, piece))
            state[FLASH + where(n):FLASH + where(n) + 0x1000] = new[piece * 0x1000:(piece + 1) * 0x1000]
            done += 1
    if done != len(old) // 0x1000:
        sys.exit('found %d of the program\'s %d blocks' % (done, len(old) // 0x1000))
    open(a[3], 'wb').write(state)
    print('%s: all %d blocks of GMUD replaced' % (a[3], done))


if __name__ == '__main__':
    main()
