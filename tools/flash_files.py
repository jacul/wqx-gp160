# List what the GP160's flash holds: the blocks in use and every folder's entries.
# Usage: python3 flash_files.py FILE
#
# FILE is a flash image (gp160.obj.nor) or a save state of the emulator (gp160.obj.state).
#
# The flash is 1 MiB: 256 blocks of 4 KiB, of which 0-31 are the system's. The CPU reads them
# through a 32 KiB window that swaps the halves of each 32 KiB, so block n lies in the file at
# (n >> 3) * $8000 + ((n & 7) ^ 4) * $1000. One block is the table of the rest: "WQXFlashSX", then
# from byte 16 four bytes a block: the file's number, the block's state ($5E in use, $1E retired
# and waiting to be erased), which piece of the file it is, and the kind ($06 the top folder, $04
# a folder, $C2 a file, others the organizer's record files). FF FF FF FF is a free block.
#
# A folder is a file of 32-byte entries from byte 32: type (2), name (16, GB2312), date (3: year
# from 1881, month and day from 0), 3 spare, size (3), the file's number (2), 3 spare. Entries are
# only ever added: a changed file gets a new one and the old one loses bit 7 of its first byte;
# a deleted one loses bit 6 as well.
import sys

FLASH_SIZE = 0x100000
STATE_MAGIC = b'GP160ST\0'
STATE_FLASH = 72  # where a save state keeps the flash (core/gp160.c, state version 1)
KINDS = {0x06: 'top folder', 0x04: 'folder', 0xC2: 'file'}


def main():
    if len(sys.argv) != 2:
        sys.exit('usage: python3 flash_files.py FILE   (gp160.obj.nor or gp160.obj.state)')
    with open(sys.argv[1], 'rb') as f:
        data = f.read()
    if data[:8] == STATE_MAGIC and len(data) >= STATE_FLASH + FLASH_SIZE:
        flash = data[STATE_FLASH:STATE_FLASH + FLASH_SIZE]
    elif len(data) == FLASH_SIZE:
        flash = data
    else:
        sys.exit('not a flash image or a save state')

    def block(n):
        at = (n >> 3) * 0x8000 + ((n & 7) ^ 4) * 0x1000
        return flash[at:at + 0x1000]
    tables = [n for n in range(256) if block(n)[:10] == b'WQXFlashSX']
    if not tables:
        sys.exit('no block table: the flash has not been formatted')
    for table in tables:
        tags = [block(table)[16 + 4 * n:20 + 4 * n] for n in range(256)]
        print('block table in block %d' % table)
        for n, (number, state, piece, kind) in enumerate(tags):
            if state in (0x5E, 0x1E):
                print('  block %3d  file %3d piece %2d  %-10s %s' % (
                    n, number, piece, KINDS.get(kind, 'kind $%02X' % kind), '' if state == 0x5E else 'retired'))
        for n, (number, state, piece, kind) in enumerate(tags):
            if state != 0x5E or kind not in (0x04, 0x06) or piece:
                continue
            print('folder, file %d, in block %d' % (number, n))
            entries = block(n)[32:]
            for e in range(0, len(entries) - 31, 32):
                entry = entries[e:e + 32]
                if entry[:2] == b'\xff\xff':
                    break
                what = 'now' if entry[0] & 0x80 else 'old' if entry[0] & 0x40 else 'deleted'
                name = entry[2:18].decode('gb2312', 'replace').rstrip()
                print('  %-7s type %02X%02X  file %3d  %8d bytes  %04d-%02d-%02d  %s' % (
                    what, entry[1], entry[0], entry[27] | entry[28] << 8, int.from_bytes(entry[24:27], 'little'),
                    1881 + entry[18], entry[19] + 1, entry[20] + 1, name))


if __name__ == '__main__':
    main()
