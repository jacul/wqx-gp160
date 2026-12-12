# Convert an NC1020 game (a GGV .bin package) into one for the GP160.
# Usage: python3 nc1020_port.py NC1020-GAME.bin GP160-GAME.bin
#
# GGV ported its own games mostly by patching (see TODO.md, "Games from other GGV models"), and
# this does the same: it finds the program's instructions by following the code from its entry,
# from routine addresses kept in tables and from routines the program copies into RAM, renumbers
# the system calls that differ, moves the RAM addresses the GP160 firmware keeps elsewhere
# (including pointers built from two immediates), puts the NC1020's picture under the GP160's
# title row, and sets the model to 160. It then adds code that gets the pen's keys for the game,
# a keypad of on-screen buttons below the game for the NC1020 keys the GP160 lacks, and a
# stand-in for the NC1020's menu where the game opens one; in a bank of its own if the program
# has no room. Small programs (header AA A5 5A, run from RAM at $2000) and large ones (AE EE EA,
# run from flash in 32 KiB banks) are both converted; TODO.md has which games play and what the
# others miss. The result is a package the app installs like any other; the tool lists calls it
# left alone that may differ.
import sys

import os
import re

RECORDS = 0x4E
TABLES = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'core', 'ggv_tables.h')


def ggv_tables():
    """GGV's 256 substitution tables for .bin packages, as core/ggv_tables.h holds them."""
    body = open(TABLES).read().split('{', 1)[1]
    return bytes(int(b, 16) for b in re.findall(r'0x([0-9A-F]{2})', body))


def unpack(key, pkg):
    """The package's layout (see core/gp160_bin.c) and its unscrambled records and file."""
    n = pkg[0] if pkg else 0
    if len(pkg) < 0x5A or not 8 <= n <= 24 or len(pkg) < n + 3 + RECORDS:
        sys.exit('not a GGV .bin package')
    split = (pkg[n + 1] | pkg[n + 2] << 8) + n + 0x51
    if split + n > len(pkg):
        sys.exit('not a GGV .bin package')
    file_key = [pkg[1 + i] ^ pkg[split + i] for i in range(n)]
    unscramble = [[0] * 256 for _ in range(256)]
    for t in range(256):
        for i in range(256):
            unscramble[t][key[t * 256 + i]] = i
    turn = 0
    records = bytearray()
    for b in pkg[n + 3:n + 3 + RECORDS]:
        records.append(unscramble[file_key[turn % n]][b]); turn += 1
    data = bytearray()
    pos = n + 3 + RECORDS
    while pos < len(pkg):
        if pos == split:
            data += pkg[pos:pos + n]; pos += n
        else:
            data.append(unscramble[file_key[turn % n]][pkg[pos]]); turn += 1; pos += 1
    if records[0:8] != b'ggvroot/' or records[26:34] != b'ggvfile/' or records[52:60] != b'ggvattr/':
        sys.exit('not a GGV .bin package')
    return n, file_key, split, records, data


def repack(key, pkg, n, file_key, split, records, data):
    """The package with new contents (possibly longer), scrambled with the same file key."""
    records = bytearray(records)
    records[68:71] = bytes((len(data) & 0xFF, len(data) >> 8 & 0xFF, len(data) >> 16))  # ggvattr/ size
    out = bytearray(pkg[:n + 3])
    turn = 0
    for b in records:
        out.append(key[file_key[turn % n] * 256 + b]); turn += 1
    k = 0
    while k < len(data):
        if len(out) == split:
            out += data[k:k + n]; k += n
        else:
            out.append(key[file_key[turn % n] * 256 + data[k]]); turn += 1; k += 1
    for i in range(n):  # the key bytes are stored XORed with the plain bytes at the split
        out[1 + i] = file_key[i] ^ out[split + i]
    return bytes(out)


# 6502 instruction lengths by addressing mode; BRK is followed by two bytes (function, group).
def op_lengths():
    lengths = {}
    groups = [0x00, 0x20, 0x40, 0x60, 0x80, 0xA0, 0xC0, 0xE0]  # ORA AND EOR ADC STA LDA CMP SBC
    for b in groups:
        for o, n in ((1, 2), (5, 2), (9, 2), (0xD, 3), (0x11, 2), (0x15, 2), (0x19, 3), (0x1D, 3)):
            lengths[b + o] = n
    del lengths[0x89]
    for b in (0x00, 0x20, 0x40, 0x60):  # ASL ROL LSR ROR
        for o, n in ((6, 2), (0xA, 1), (0xE, 3), (0x16, 2), (0x1E, 3)):
            lengths[b + o] = n
    for op, n in ((0x86, 2), (0x8E, 3), (0x96, 2), (0xA2, 2), (0xA6, 2), (0xAE, 3), (0xB6, 2), (0xBE, 3),
                  (0x84, 2), (0x8C, 3), (0x94, 2), (0xA0, 2), (0xA4, 2), (0xAC, 3), (0xB4, 2), (0xBC, 3),
                  (0xC6, 2), (0xCE, 3), (0xD6, 2), (0xDE, 3), (0xE6, 2), (0xEE, 3), (0xF6, 2), (0xFE, 3),
                  (0xE0, 2), (0xE4, 2), (0xEC, 3), (0xC0, 2), (0xC4, 2), (0xCC, 3), (0x24, 2), (0x2C, 3),
                  (0x4C, 3), (0x6C, 3), (0x20, 3), (0x00, 3)):
        lengths[op] = n
    for op in (0x10, 0x30, 0x50, 0x70, 0x90, 0xB0, 0xD0, 0xF0):
        lengths[op] = 2
    for op in (0x40, 0x60, 0x08, 0x28, 0x48, 0x68, 0x88, 0xA8, 0xC8, 0xE8, 0x18, 0x38, 0x58, 0x78,
               0x98, 0xB8, 0xD8, 0xF8, 0x8A, 0x9A, 0xAA, 0xBA, 0xCA, 0xEA):
        lengths[op] = 1
    return lengths


LENGTHS = op_lengths()
BRANCHES = {0x10, 0x30, 0x50, 0x70, 0x90, 0xB0, 0xD0, 0xF0}
ABSOLUTE = {op for op, n in LENGTHS.items() if n == 3 and op not in (0x20, 0x4C, 0x6C, 0x00)}
LOAD_IMMEDIATE = {0xA9: 'A', 0xA2: 'X', 0xA0: 'Y'}
ZERO_PAGE = {op for op, n in LENGTHS.items() if n == 2 and op not in BRANCHES
             and op not in (0x09, 0x29, 0x49, 0x69, 0xA9, 0xC9, 0xE9, 0xA2, 0xA0, 0xE0, 0xC0)}
STORE_ZP = {0x85: 'A', 0x86: 'X', 0x84: 'Y'}
INDIRECT = {0x01, 0x11, 0x21, 0x31, 0x41, 0x51, 0x61, 0x71, 0x81, 0x91, 0xA1, 0xB1, 0xC1, 0xD1, 0xE1, 0xF1}
INDEXED = {0x1D, 0x3D, 0x5D, 0x7D, 0x9D, 0xBD, 0xDD, 0xFD, 0x1E, 0x3E, 0x5E, 0x7E, 0xDE, 0xFE, 0xBC,
           0x19, 0x39, 0x59, 0x79, 0x99, 0xB9, 0xD9, 0xF9, 0xBE}  # absolute,X and absolute,Y
STORE_ABSOLUTE = {0x8D: 'A', 0x8E: 'X', 0x8C: 'Y'}
FILE_BUFFER = 0x120D  # the file functions' block: where a read goes to or a write comes from

def call_table(text):
    """'GG:FF>gg:ff' pairs, NC1020 call > GP160 call ('>--': the NC1020's routine does nothing)."""
    table = {}
    for pair in text.split():
        nc, gp = pair.split('>')
        g, f = (int(x, 16) for x in nc.split(':'))
        table[(g, f)] = None if gp == '--' else tuple(int(x, 16) for x in gp.split(':'))
    return table


# System calls the GP160 numbers differently, from comparing the two firmwares routine by routine
# (nc1020_calls.py; TODO.md has the method): the GP160 routine whose code is the same, or the
# call the GP160's firmware makes where the NC1020's makes this one. A few are GGV's own, from
# its ports (8A:12, 8A:14, 8A:1F, 8A:21, 8A:2F, 8A:31, 8A:33, C0:07, C2:0D), or read from the
# code: C0:06 does nothing; C0:0C has no counterpart and gets the nearest; 8A:13 (a Chinese
# character's dots, the same routine as 8A:12) and 8A:20 (draw an 8x16 character, between 8A:1F
# and 8A:21) are the GP160's 88:07 and 88:16. 8A:31 shows a number on the four digits beside the
# NC1020's screen; the GP160's 88:27 shows it at the left of the status bar. ROM group 9E and the
# menu C3:14 have no counterpart at all.
CALLS = call_table('''
    C0:04>C0:03 C0:06>-- C0:07>C0:04 C0:08>C0:04 C0:09>C0:05 C0:0A>C0:06 C0:0B>C0:07
    C0:0C>C0:08 C0:0D>C0:08 C0:0E>C0:09 C0:0F>C0:0A C0:10>C0:0B C0:11>C0:0C C0:12>C0:0D
    C0:13>C0:0E C0:14>C0:0F C0:15>C0:10 C0:16>C0:11 C0:17>C0:12 C0:18>C0:13 C0:19>C0:14
    C0:1A>C0:15 C0:1B>C0:16 C0:1C>C0:17 C0:1D>C0:18 C0:1E>C0:19 C0:1F>C0:1A C0:20>C0:1B
    C0:21>C0:1C C0:22>C0:1D C0:24>C0:1F C0:25>C0:20 C0:26>C0:21 C0:27>C0:22 C0:28>C0:23
    C0:29>C0:24 C0:2A>C0:25 C2:01>C4:09 C2:02>C4:0A C2:03>C4:0B C2:04>C4:0B C2:06>C6:04
    C2:09>C6:05 C2:0A>C6:06 C2:0B>C4:08 C2:0D>C6:01 C2:0E>C6:02 C2:11>C4:07 C2:12>C2:01
    C2:13>C2:02 C2:14>C2:03 C2:15>C2:04 C2:16>C2:05 C3:15>C7:0C C3:17>C4:0D C3:18>C4:0E
    C4:09>C7:04 C4:0A>C7:05 C4:0B>C5:0B C4:0C>C5:0C C4:0D>C4:11 C5:0B>93:05 C5:11>C5:0D
    C5:14>C7:08 C6:02>03:22 C6:03>03:23 C6:04>03:24 C6:05>03:25 C6:06>03:26 02:05>02:04
    02:08>02:07 02:09>02:08 02:0A>02:09 02:16>02:15 02:1A>02:1F 02:1B>02:20 02:1D>02:1C
    02:1E>02:1D 02:1F>02:1E 02:21>02:32 02:2B>94:02 02:2C>94:03 02:2D>94:04 02:2E>94:05
    02:2F>94:06 02:30>94:07 02:31>94:08 02:32>94:09 03:02>03:07 03:04>03:03 03:06>03:02
    03:08>03:0E 03:0E>03:09 03:0F>95:3F 03:10>95:40 03:11>95:41 03:12>95:42 03:13>95:43
    03:14>95:44 03:17>03:21 03:19>03:2C 03:1A>03:2D 03:1B>03:2E 03:1C>03:2F 03:1D>03:30
    03:1E>03:31 83:08>83:04 83:09>83:05 83:0A>83:06 83:0B>83:07 83:0C>83:08 83:0D>83:09
    83:11>83:0A 83:12>83:0B 83:15>83:0E 84:09>85:01 85:01>84:06 85:02>84:05 88:07>97:02
    88:08>97:03 89:06>88:3B 89:07>88:3C 89:08>88:3D 89:09>88:3E 89:0A>88:3F 89:0C>88:41
    89:0D>88:42 89:0E>88:43 89:0F>88:44 89:10>88:45 89:11>88:46 89:12>88:47 89:13>88:48
    89:14>88:49 89:15>88:4A 8A:02>88:32 8A:03>88:33 8A:04>88:34 8A:11>88:0A 8A:12>88:06
    8A:13>88:07 8A:14>88:0B 8A:15>88:0C 8A:1A>88:10 8A:1B>88:11 8A:1C>88:12 8A:1D>88:13 8A:1E>88:14
    8A:1F>88:15 8A:20>88:16 8A:21>88:17 8A:22>88:18 8A:24>88:1A 8A:25>88:1B 8A:26>88:1C 8A:27>88:1D
    8A:28>88:1E 8A:29>88:1F 8A:2A>88:20 8A:2B>88:21 8A:2C>88:22 8A:2D>88:23 8A:2E>88:24
    8A:2F>88:25 8A:30>88:26 8A:31>88:27 8A:32>88:28 8A:33>88:29 8A:35>88:2A 8A:36>88:2B
    8A:37>88:2C 8A:38>88:2D 8A:39>88:4B 8A:3A>8C:28 8A:3B>8C:28 8A:3D>8C:29 8B:01>94:0A
    8B:02>94:0B 8B:03>94:0C 8B:04>94:0D 8B:09>8C:13 8B:0A>8C:14 8B:0B>8C:15 8B:0C>8C:16
    8B:0D>95:3A 8B:0F>95:38 8D:09>8C:0A 8D:0A>8C:0B 8E:08>88:4D 8F:01>8E:01 8F:02>8E:02
    8F:03>8E:03 8F:04>8E:04 8F:0B>8E:0A 8F:0D>8E:0C 8F:0E>8E:0D 8F:0F>8E:0E 8F:14>8E:13
    8F:15>8E:14 8F:18>8E:16 8F:19>8E:1B 8F:1A>8E:1C 8F:1B>8E:1D 8F:1C>8E:1E 8F:1D>8E:1F
    8F:1E>8E:20 8F:1F>8E:21 8F:20>8E:22 8F:21>8E:23 8F:25>8E:27 8F:26>8E:28 8F:27>8E:29
    8F:28>8E:2A 8F:29>8E:2B 8F:2A>8E:2C 8F:2B>8E:2D 8F:2D>8E:30 8F:2E>8E:31 8F:2F>8E:32
    8F:30>8E:33 8F:31>8E:34 8F:32>8E:35 8F:35>8E:38 8F:39>8E:3C 8F:3A>8E:3D 8F:3E>8E:41
    90:01>8F:01 90:02>8F:02 90:03>8F:03 90:08>8F:06 90:0B>8F:09 90:0C>8F:0A 90:0D>8F:0B
    90:0E>8F:0C 90:0F>8F:0D 90:10>8F:0E 90:11>8F:0F 90:12>8F:10 90:13>8F:11 90:14>8F:12
    90:15>8F:13 90:1A>8F:18 90:1B>8F:19 90:20>8F:1E 90:22>8F:21 90:23>8F:22 90:27>8E:18
    90:28>8E:19 91:01>91:02 91:02>91:01 91:05>03:21 91:07>91:05 91:08>91:0F 91:09>03:16
    91:0A>03:17 91:0C>03:19 91:0D>91:09 91:0E>91:06 91:10>91:0B 91:11>91:0C 91:12>91:0E
    91:15>91:08 91:18>91:17 92:03>99:03 92:04>99:02 92:05>99:38 92:06>99:40 92:09>99:0B
    92:0B>99:19 92:0E>99:1C 92:0F>99:2C 92:11>99:1D 92:15>99:07 92:16>99:08 92:17>99:0C
    92:18>99:0D 92:19>99:0E 92:1A>99:0F 92:1B>99:0E 92:1C>99:0D 92:1D>99:0E 92:21>99:1E
    92:22>99:1F 92:23>99:10 92:26>99:12 92:27>99:11 92:2A>99:0E 92:2E>99:14 92:34>99:15
    92:35>99:2D 92:36>99:2E 92:37>99:2F 92:38>99:30 92:39>99:31 92:3A>99:32 92:42>99:39
    92:43>99:3C 92:44>99:3D 92:45>99:3E 92:46>99:3F 92:47>99:3A 92:48>99:3B 92:51>99:27
    92:52>99:28 92:53>99:29 92:54>99:2A 92:56>99:22 92:57>99:23 92:58>99:24 92:59>99:33
    92:5A>91:16 92:5B>99:34 92:5C>99:35 92:5D>99:36 92:5E>99:37 93:01>98:01 93:02>98:02
    93:03>98:03 93:04>98:04 93:05>98:05 93:06>98:06 93:07>98:07 93:08>98:08 93:09>98:09
    93:0A>98:0A 93:0B>98:0B 93:0C>98:0C 93:0D>98:0D 93:0E>98:0E 93:0F>98:0F 93:10>98:10
    93:11>98:11 93:13>98:1E 93:16>98:12 93:1B>98:13 93:1D>98:13 93:1F>98:13 93:20>98:14
    93:26>98:15 93:27>98:16 93:28>98:17 93:29>98:18 93:2A>98:19 93:2B>98:1A 93:2D>98:1C
    93:2E>98:1D 93:37>98:01 93:38>98:02 93:39>98:03 93:3A>98:04 93:3B>98:05 93:3C>98:06
    93:3D>98:07 93:3E>98:08 93:3F>98:09 93:40>98:0A 93:41>98:0B 93:42>98:0C 93:43>98:0D
    93:44>98:0E 93:45>98:0F 93:46>98:10 93:47>98:11 94:05>95:0A 94:08>95:49 94:0F>95:3C
    94:1B>95:05 94:1C>95:06 94:1E>95:33 94:20>95:35 94:21>95:51 94:22>95:52 94:2B>03:2C
    94:2C>03:2D 94:2E>03:2E 94:2F>03:2F 94:30>03:30 94:31>03:31 94:32>95:1F 94:35>95:22
    94:38>95:25 94:39>95:26 94:3A>95:27 94:3B>95:28 94:3C>95:29 94:3D>95:2A 94:3E>95:2B
    94:3F>95:2C 94:43>95:30 94:44>95:31 94:52>95:40 94:53>95:41 94:55>95:2A 94:56>95:2B
    94:59>95:32 94:5A>95:07 94:5B>95:08 94:5C>95:09 94:63>95:0B 94:64>95:0C 94:65>95:0D
    94:67>95:0F 94:6A>95:1C 94:6B>95:1D 94:6C>95:1E 94:6D>95:01 94:6E>95:02 94:6F>95:03
    94:70>95:04 95:01>96:01 95:02>96:02 96:01>A2:01 96:02>A2:02 96:03>A2:03 96:04>A2:04
    97:01>A3:01 98:01>97:14 98:05>97:16 98:06>97:13 98:09>97:0E 98:0D>97:12 98:0E>97:06
    98:0F>97:0A 98:10>97:07 98:11>97:0B 98:12>97:05 98:13>97:04 98:14>97:08 99:03>8A:0D
    99:04>8A:0C 99:05>8A:0E 99:0C>8C:02 99:0D>8C:03 99:0F>03:34 99:11>97:01 9B:03>A1:03
    9B:05>A1:05 9B:06>A1:06 9B:08>A1:08 9B:09>A1:09 9B:0A>A1:0A 9B:0C>A1:0D 9B:0E>A1:0F
    9B:10>A1:10 9B:13>A1:13 9B:17>A1:16 9B:19>A1:18 9B:1A>A1:19 9D:01>87:01 9D:02>87:02
    9D:03>87:03 9D:05>87:04 9D:06>87:05 9D:07>87:06 9D:08>87:07 9D:09>87:08 9D:0C>87:0B
    9D:10>87:0D 9D:11>87:0E 9D:12>87:0F 9D:13>87:10 9D:14>87:11 9D:18>87:15 9D:19>87:16
    9D:1D>87:1A 9D:1E>87:1B 9D:1F>87:1C 9D:20>87:1D 9D:21>87:1E 9D:22>87:1F 9D:23>87:20
    9D:24>87:21 9D:28>87:24 9D:29>87:25 9D:2A>87:26
''')
# Calls that do the same on both: drawing, and 02:01, which quits to the menu.
SAME = set(call_table(' '.join(f'{c}>{c}' for c in '''
    C0:01 C3:01 C3:02 C3:03 C3:04 C3:05 C3:06 C3:07 C3:08 C3:09 C3:0A C3:0B C3:0C C3:0D C3:0E
    C3:0F C3:10 C3:11 C3:12 C3:13 C4:01 C4:02 C4:03 C5:01 C5:02 C5:03 C5:04 C5:05 C5:06 C5:07
    C5:08 C5:09 C5:0A 02:01 82:02 82:03 82:04 82:05 82:07 82:08 82:09 82:0A 82:0B 82:0C 82:0D
    82:0F 82:10 82:11 82:12 84:01 84:02 91:03 FF:9A
'''.split())))

# The zero page above the ports is the same on both up to $AD, and so is the key at $C7. The
# NC1020's keyboard scan counts in $BB, which games read for random numbers and timing, and
# steps its row in $BA; the GP160 counts in $C2, where GGV's ports read it, and keeps the row in
# $C8. The pointer for reading another bank (gysdata) is at $C8 on the NC1020 and $BA on the
# GP160. The rest of what moved (nc1020_calls.py lists it) is the system's own.
ZERO_PAGE_MOVED = {0xBA: 0xC8, 0xBB: 0xC2, 0xC8: 0xBA, 0xC9: 0xBB}

# The jump table in the fixed page ($E006 on). The GP160 put a new entry in at $E057 and another
# at $E069 and dropped get_next_data ($E06C), so the NC1020's later entries are elsewhere: ProcKey,
# Proc_Key, case, TwoHz, gysdata, playdt, set_alarm_on, disp_icon, cspeed, mspeed (see NC1020.md).
JUMP_TABLE = {0xE057: 0xE05A, 0xE05A: 0xE05D, 0xE05D: 0xE060, 0xE060: 0xE063, 0xE063: 0xE066,
              0xE066: 0xE06C, 0xE069: 0xE06F, 0xE06F: 0xE072, 0xE072: 0xE075, 0xE075: 0xE078}

# RAM the GP160 firmware keeps elsewhere: (first, last, how far it moved). From the game pairs,
# and from the two firmwares' matching routines.
MOVED = [(0x033A, 0x0387, 0x0E40 - 0x033A),  # free on the NC1020, text on the GP160: as GGV moved it
         (0x0400, 0x0400, 2),  # the arrow signs: where GGV's own GP160 versions write them
         (0x03F8, 0x041E, 8),  # the other icons, the font flags and which characters are inverse
         (0x042D, 0x043E, 9), (0x043F, 0x045D, 0x0B),
         (0x045F, 0x0468, 0x0F), (0x0469, 0x047B, 0x10), (0x0492, 0x0497, 0x0F),
         (0x04B5, 0x04B9, 2),
         (0x04C1, 0x04E8, -7),  # includes the key-wait routine the BIOS copies to RAM ($04CF -> $04C8)
         (0x05AC, 0x05C7, -0x73),  # includes the program's first bank ($05C4 -> $0551)
         (0x072A, 0x072A, 0x06AE - 0x072A),
         (0x1000, 0x1066, 0x0E40 - 0x1000), (0x11D0, 0x11D0, 0x0ED0 - 0x11D0),
         (0x1200, 0x1231, 0x1D00 - 0x1200)]


def moved(address, extra=(), lower=0):
    """Where the GP160 has an NC1020 address, or None if it is the same. The NC1020's screen goes
    to the GP160's, lower rows of dots down it (see LOWER)."""
    if NC_SCREEN[0] <= address < NC_SCREEN[1]:
        return address - NC_SCREEN[0] + SCREEN[0] + 20 * lower
    for first, last, by in list(MOVED) + list(extra):
        if first <= address <= last:
            return address + by
    return None


class Program:
    """A program's bytes, and how its file offsets map to CPU addresses. A small program (AA A5 5A)
    runs from RAM at $2000; a large one (AE EE EA) runs from flash, each 32 KiB of it a bank seen
    at $4000-$BFFF, the first one when it starts."""
    def __init__(self, data):
        self.data = data
        self.large = data[:3] == b'\xAE\xEE\xEA'

    def address(self, off):
        return 0x4000 + (off & 0x7FFF) if self.large else 0x2000 + off

    def bank(self, off):
        return off >> 15 if self.large else 0

    def offset(self, bank, address):
        """The file offset of an address as seen while a bank is mapped, or None."""
        if self.large:
            off = bank * 0x8000 + address - 0x4000 if 0x4000 <= address < 0xC000 else None
        else:
            off = address - 0x2000 if 0x2000 <= address < 0x4000 else None
        return off if off is not None and off < len(self.data) else None

    def entry(self):
        return self.offset(0, self.address(7))


def own_bank_call(p, off):
    """Where a large program's call into its own banks at this offset goes, or None."""
    d = p.data
    if not p.large or not 0x10 <= d[off + 2] < 0x80:
        return None
    to, slot = d[off + 2] & 0x0F, p.offset(d[off + 2] & 0x0F, 0x4000 + 2 * (d[off + 1] & 0x7F))
    return p.offset(to, d[slot] | d[slot + 1] << 8) if slot is not None and slot + 1 < len(d) else None


def follow(p, entries, code):
    """Add to code (offset: length) the instructions reachable from the entries, following jumps,
    calls, branches and a large program's calls into its own banks (BRK fn grp, grp $10-$7F:
    bank grp & 15, whose table of routines starts at $4000)."""
    d, work = p.data, list(entries)
    while work:
        off = work.pop()
        while off is not None and off < len(d) - 2 and off not in code:
            op = d[off]
            if op not in LENGTHS:
                break
            code[off] = LENGTHS[op]
            bank, address = p.bank(off), p.address(off)
            operand = d[off + 1] | d[off + 2] << 8
            if op in BRANCHES:
                work.append(p.offset(bank, (address + 2 + ((d[off + 1] ^ 0x80) - 0x80)) & 0xFFFF))
            if op in (0x20, 0x4C):
                work.append(p.offset(bank, operand))
            if op == 0x00:
                work.append(own_bank_call(p, off))
            if op in (0x4C, 0x6C, 0x60, 0x40) or (op == 0x00 and d[off + 1] == 0):
                break  # jump, return, or BRK 00 (power off)
            off += LENGTHS[op]
    return code


BIOS_WINDOWS = {0xC0, 0xC2, 0xC3, 0xC4, 0xC5, 0xC6, 0xC7, 0xCE}  # the ones with routines


def likely_call(p, group, function):
    """Whether BRK with these two bytes after it is a system call an NC1020 program would make:
    not powering off (function 0), and into the kernel's flash banks, the program's own banks if
    it is a large one, the ROM, a BIOS window, or the background music (FF)."""
    if group == 0xFF:
        return function != 0
    banks = (len(p.data) + 0x7FFF) // 0x8000 if p.large else 0
    return 0 < function < 0x80 and (group in (2, 3) or 0x10 <= group < 0x40 and group & 15 < banks
                                    or 0x80 <= group <= 0xA0 or group in BIOS_WINDOWS)


def routine_at(p, start, code, inside, least=3):
    """The instructions of a routine starting at an offset, or None if that is no routine: every
    path from it must decode, clear of the instructions already known (code, and the bytes inside
    them), to a return, a jump or known code, and it must be more than a couple of instructions
    that happen to end in $60 (least)."""
    d, own, work, window = p.data, {}, [start], (0x4000, 0xC000) if p.large else (0x2000, 0x4000)
    while work:
        off = work.pop()
        while off not in code and off not in own:
            if off is None or off >= len(d) - 2 or d[off] not in LENGTHS:
                return None
            op, n = d[off], LENGTHS[d[off]]
            if off in inside or any(o in inside or o in code or o in own for o in range(off + 1, off + n)):
                return None
            if op == 0x00 and not likely_call(p, d[off + 2], d[off + 1]):
                return None
            own[off] = n
            bank, operand = p.bank(off), d[off + 1] | d[off + 2] << 8
            if op in BRANCHES:
                work.append(p.offset(bank, (p.address(off) + 2 + ((d[off + 1] ^ 0x80) - 0x80)) & 0xFFFF))
            if op in (0x20, 0x4C):
                if window[0] <= operand < window[1]:
                    work.append(p.offset(bank, operand))
                elif operand < 0x0200 or 0x4000 <= operand < 0xC000:
                    return None  # not RAM (a large program's includes $2000-$3FFF) or the BIOS
            if op in (0x4C, 0x6C, 0x60, 0x40):
                break
            off += n
    return own if len(own) >= least else None


def find_code(p, entries):
    """The program's instructions (offset: length): what the entries reach, and routines reached
    only through addresses kept in tables, as games keep each kind of object's routine. Any two
    bytes outside the code the entries reach that give an address in the program are tried. Two
    bytes that only look like an address can point into the middle of an instruction of a real
    routine and still decode, so a candidate that starts inside another's instruction is
    dropped if that other is unchallenged itself; candidates that challenge each other are both
    left out."""
    d, code = p.data, follow(p, entries, {})
    inside = {o for off, n in code.items() for o in range(off + 1, off + n)}
    routines = {}
    for at in range(16, len(d) - 1):
        if at in code or at in inside or at + 1 in code or at + 1 in inside:
            continue
        to = p.offset(p.bank(at), d[at] | d[at + 1] << 8)
        if to is not None and to >= 16 and to not in code and to not in inside and to not in routines:
            routines[to] = routine_at(p, to, code, inside)
    routines = {start: own for start, own in routines.items() if own}
    covering = {}
    for start, own in routines.items():
        for off, n in own.items():
            for o in range(off + 1, off + n):
                covering.setdefault(o, set()).add(start)
    challengers = {start: covering.get(start, set()) - {start} for start in routines}
    real, chance = set(), set()
    while True:
        more = {s for s in routines if s not in real and s not in chance and challengers[s] <= chance}
        real |= more
        fewer = {s for s in routines if s not in real and s not in chance and challengers[s] & real}
        chance |= fewer
        if not more and not fewer:
            break
    for start in sorted(real):
        if not any(off in inside or any(o in code or o in inside for o in range(off + 1, off + n))
                   for off, n in routines[start].items() if off not in code):
            code.update(routines[start])
            inside.update(o for off, n in routines[start].items() for o in range(off + 1, off + n))
    return follow(p, [own_bank_call(p, off) for off in list(code) if d[off] == 0x00], code)


SCREEN = (0x1060, 0x1CDF)
NC_SCREEN = (0x09C0, 0x1000)  # the NC1020's, and the address after it
# The GP160's screen is twice as tall. Its programs leave the top 16 rows for a title and start
# their text under it, and so does the firmware's text drawing. GGV's own GP160 versions of most
# of its NC1020 games put the whole NC1020 picture under the title, 16 rows down, which keeps
# pictures and text together; the converter does the same: screen memory 16 rows further on, 16
# added to the heights handed to drawing calls (by code added with the keypad, see DRAWING), and
# message boxes 16 lower. A program with no room for added code gets the picture at the top
# instead, where text comes out 16 rows below the pictures it belongs with.
LOWER = 16


def copied_routines(p, code):
    """Routines the program copies (LDA source,X / STA dest,X) from itself into NC1020 RAM that is
    screen memory on the GP160: (offset of the STA, offset of the source, source, dest, length)."""
    d, found = p.data, []
    for off in sorted(code):
        if d[off] != 0xBD or off + 3 not in code or d[off + 3] != 0x9D:
            continue
        src, dst = d[off + 1] | d[off + 2] << 8, d[off + 4] | d[off + 5] << 8
        src_off = p.offset(p.bank(off), src)
        if src_off is not None and SCREEN[0] <= dst <= SCREEN[1] and moved(dst) is None:
            length = d[off - 1] + 1 if off - 2 in code and d[off - 2] == 0xA2 else 0x40  # LDX #n before
            found.append((off + 3, src_off, src, dst, length))
    return found


def routines_for_ram(p, code):
    """Routines a large program copies from itself into its RAM to run them there, as 坦克大战
    does with its delay and its drawing: LDA source,X / STA dest,X in a loop counting X down, to
    1 (DEX, BNE: the first byte is at source+1) or to 0. Nothing calls them where they sit in the
    program, so following the code does not find them. Returns their offsets."""
    d, found = p.data, []
    inside = {o for off, n in code.items() for o in range(off + 1, off + n)}
    for off in sorted(code):
        if not p.large or d[off] != 0xBD or off + 3 not in code or d[off + 3] != 0x9D:
            continue
        src, dst = d[off + 1] | d[off + 2] << 8, d[off + 4] | d[off + 5] << 8
        to_one = bytes(d[off + 6:off + 8]) == b'\xCA\xD0'
        start = p.offset(p.bank(off), src + to_one)
        if (0x2000 <= dst < 0x4000 and start is not None and start not in code and start not in inside
                and routine_at(p, start, code, inside, least=1)):
            found.append(start)
    return found


def convert(p, lower=0, more=()):
    """Convert the program's code in place. more: offsets of routines nothing in the program shows
    the way to, which the caller knows of (an interpreter's tables of its instructions)."""
    d = p.data
    code = find_code(p, [p.entry()] + list(more))
    # Run such routines where they sit in the program: copy them onto themselves, send calls and
    # jumps from the same bank to them there, and treat them as code so their addresses get moved.
    copies = copied_routines(p, code)
    for sta, src_off, src, dst, length in copies:
        d[sta + 1], d[sta + 2] = src & 0xFF, src >> 8
    redirect = {}
    for sta, src_off, src, dst, length in copies:
        redirect.setdefault(p.bank(src_off), []).append((dst, dst + length - 1, src - dst))
    entries = [p.entry()] + list(more) + [c[1] for c in copies]
    for_ram = routines_for_ram(p, find_code(p, entries))
    entries += for_ram
    code = find_code(p, entries)
    order = sorted(code)
    calls = relocated = pointers = 0
    left, nc_calls = {}, {}
    for off in order:
        op = d[off]
        if op == 0x00:
            call = nc_calls[off] = (d[off + 2], d[off + 1])
            if call in CALLS:
                if CALLS[call] is None:
                    d[off:off + 3] = b'\xEA\xEA\xEA'  # NOPs
                else:
                    d[off + 2], d[off + 1] = CALLS[call]
                calls += 1
            elif call not in SAME and call != MENU and not 0x10 <= call[0] < 0x80 and call[1]:  # not its own
                left[call] = left.get(call, 0) + 1
        elif op in ZERO_PAGE and d[off + 1] in ZERO_PAGE_MOVED:
            d[off + 1] = ZERO_PAGE_MOVED[d[off + 1]]
            relocated += 1
        elif op in (0x20, 0x4C) and (d[off + 1] | d[off + 2] << 8) in JUMP_TABLE:
            to = JUMP_TABLE[d[off + 1] | d[off + 2] << 8]
            d[off + 1], d[off + 2] = to & 0xFF, to >> 8
            relocated += 1
        elif op in ABSOLUTE or (op in (0x20, 0x4C) and d[off + 2] < 0x20):  # incl. calls into RAM
            address, extra = d[off + 1] | d[off + 2] << 8, redirect.get(p.bank(off), ())
            to = moved(address, extra, lower)
            after = moved(address + 1, extra, lower) if op in INDEXED else None
            if after is not None and to != after - 1:
                to = after - 1  # indexed from 1 (LDX #n ... DEX, BNE): the region starts a byte on
            if to is not None:
                d[off + 1], d[off + 2] = to & 0xFF, to >> 8
                relocated += 1
    # Addresses built from two immediates: LDx #low, STx zp, then within a few instructions
    # LDx #high, STx zp+1. And the screen's address added to a row's offset the same way: ADC #low,
    # STA zp, then ADC #high, STA zp+1. Only where the program reads or writes through that pair:
    # two numbers kept side by side (推土机's 20 columns and 10 rows) can look like an address.
    add = {0x69: 'A'}
    pointers_used = {d[off + 1] for off in order if d[off] in INDIRECT}
    for k, off in enumerate(order[:-1]):
        op, low, nxt = d[off], d[off + 1], order[k + 1]
        kind = LOAD_IMMEDIATE if op in LOAD_IMMEDIATE else add
        if op not in kind or STORE_ZP.get(d[nxt]) != kind[op] or d[nxt + 1] not in pointers_used:
            continue
        zp = d[nxt + 1]
        for m in range(k + 2, min(k + 8, len(order) - 1)):
            a, b = order[m], order[m + 1]
            if d[a] in kind and STORE_ZP.get(d[b]) == kind[d[a]] and d[b + 1] == (zp + 1) & 0xFF:
                address = low | d[a + 1] << 8
                first = NC_SCREEN[0] if kind is add else 0x0200
                to = moved(address, lower=lower) if first <= address < (NC_SCREEN[1] if kind is add else 0x2000) else None
                if to is not None:
                    d[off + 1], d[a + 1] = to & 0xFF, to >> 8
                    pointers += 1
                break
    # The file functions' buffer address, which programs also set with two immediates (LDA #low,
    # STA $120D, LDA #high, STA $120E), and which points into RAM that may have moved.
    buffer = moved(FILE_BUFFER)
    for k in range(len(order) - 3):
        a, b, c, e = order[k:k + 4]
        if (d[a] in LOAD_IMMEDIATE and d[c] in LOAD_IMMEDIATE and STORE_ABSOLUTE.get(d[b]) == LOAD_IMMEDIATE[d[a]]
                and STORE_ABSOLUTE.get(d[e]) == LOAD_IMMEDIATE[d[c]] and d[b + 1] | d[b + 2] << 8 == buffer
                and d[e + 1] | d[e + 2] << 8 == buffer + 1):
            to = moved(d[a + 1] | d[c + 1] << 8, lower=lower)
            if to is not None:
                d[a + 1], d[c + 1] = to & 0xFF, to >> 8
                pointers += 1
    d[10], d[11] = 160, 0  # the model
    return find_code(p, entries), calls, relocated, pointers, left, copies, nc_calls, len(for_ram)


def row_tables(p, code, lower=0):
    """Move tables of the screen's rows, which 大炮对射, LAVA and Super Mario keep to find a
    row's address: eight or more words running, each a row (20 bytes) further into the NC1020's
    screen. GGV's own GP160 大炮对射 has the same tables from $1060. Returns how many."""
    d, used = p.data, set()
    for off in code:
        used.update(range(off, off + LENGTHS.get(d[off], 1)))

    def row(at):
        """The word at an offset if it is data and an address in the NC1020's screen."""
        if at + 2 > len(d) or at in used or at + 1 in used:
            return None
        word = d[at] | d[at + 1] << 8
        return word if NC_SCREEN[0] <= word < NC_SCREEN[1] else None

    tables, at = 0, 0
    while at < len(d):
        n = 1 if row(at) is not None else 0
        while n and row(at + 2 * n) == row(at) + 20 * n:
            n += 1
        if n >= 8:
            for k in range(n):
                to = moved(row(at + 2 * k), lower=lower)
                d[at + 2 * k], d[at + 2 * k + 1] = to & 0xFF, to >> 8
            tables += 1
        at += 2 * n if n >= 8 else 1
    return tables


MESSAGE_BOX = (0xC3, 0x12)
BOX_TOP = 11  # the least the GP160 accepts for kinds 0 and 3


def lower_boxes(p, code, lower=0):
    """Move message boxes (C3:12: kind in A, a description at X/Y) down with the picture, or,
    where the picture stays at the top, just those too near the top for the GP160, which shows
    错误 instead: it adds 5 to the top for kinds 0 and 3 (25 for kinds 1 and 2) and wants at
    least 16, the row its own programs keep for their title. The description is $80, two bytes,
    left, top, width in characters, lines, and the text's address. Its address is loaded with
    LDX #low and LDY #high before the call, or before a JSR to a routine that makes the call.
    Returns how many were moved down."""
    d, order, moved_down = p.data, sorted(code), set()
    index = {off: k for k, off in enumerate(order)}

    def loaded(k, stop=None):
        """A, X and Y as loaded by the few instructions before order[k], back to stop."""
        found = {}
        for before in reversed(order[max(0, k - 6):k]):
            if stop is not None and before < stop:
                break
            if d[before] in LOAD_IMMEDIATE:
                found.setdefault(LOAD_IMMEDIATE[d[before]], d[before + 1])
        return found

    callers = {}
    for off in order:
        if d[off] == 0x20:
            callers.setdefault(p.offset(p.bank(off), d[off + 1] | d[off + 2] << 8), []).append(off)
    for k, off in enumerate(order):
        if d[off] != 0x00 or (d[off + 2], d[off + 1]) != MESSAGE_BOX:
            continue
        sites = [loaded(k)]
        if 'X' not in sites[0] or 'Y' not in sites[0]:  # set by whoever calls this routine
            start = max((t for t in callers if t is not None and t <= off and off - t < 32), default=None)
            sites = [{**loaded(index[site]), **loaded(k, start)} for site in callers.get(start, [])]
        for registers in sites:
            if 'X' not in registers or 'Y' not in registers:
                continue
            at = p.offset(p.bank(off), registers['X'] | registers['Y'] << 8)
            if at is None or at + 8 >= len(d) or d[at] not in (0x80, 0x82) or at in moved_down:
                continue
            if lower:
                d[at + 4] = min(d[at + 4] + lower, 255)
                moved_down.add(at)
            elif registers.get('A') not in (1, 2) and d[at + 4] < BOX_TOP:
                d[at + 4] = BOX_TOP
                moved_down.add(at)
    return len(moved_down)


# ---------------------------------------------------------------------------------------------
# Keys. NC1020 games expect a keyboard. On the GP160 only the dial (up, down, Enter) and 取消
# (Esc) are keys as the NC1020's are, whose codes the interrupt puts in the key byte. The printed
# keys under the screen (跳出, 输入, ⇞, ⇟, ▲, ▼) are places for the pen, and so are buttons drawn
# on the screen: a touch becomes a key's code only when a program asks the system for a key. So
# code added to the program asks: where the game waits for a key, where it asks the system
# whether one is waiting, and where it reads the key byte without asking, as many do (lda key,
# bpl back). After that the key byte holds what the NC1020 would have put there.
#
# The printed keys send the NC1020's own codes (目录, 名片, 发音 and 热键 switch programs). ⇞ and
# ⇟ also stand in for ← and →, as in GMUD, unless the game uses the page keys itself. The other
# keys a game looks for go on a panel of buttons at the bottom of the screen's lower half, which
# NC1020 games (160x80) leave empty. The firmware draws such panels (count at $080C, a style byte
# per button from $080D, rectangles from $0830, labels at ($D4), call C3:14) and turns a tap on
# button N into key code $60+N, as GGV's own GP160 games use it; the added code turns that into
# the key's NC1020 code, and draws the panel again after the game clears the screen or shows a
# message box.

KEY = 0xC7  # the key byte: a key's code, with bit 7 set until a program takes it
KEY_CODES = {'left': 0x17, 'right': 0x16, 'help': 0x19, 'space': 0x20, 'switch': 0x1A,
             'F1': 0x1C, 'F2': 0x1D, 'F3': 0x1E, 'F4': 0x1F}
ENTER, ESC, UP, DOWN, PAGE_UP, PAGE_DOWN = 0x0D, 0x1B, 0x14, 0x15, 0x13, 0x0E  # the GP160 has these
TYPED = '.0123456789abcdefghijklmnopqrstuvwxyz'  # keys whose code is their character
# 中英数 is 切换 in GGV's help texts: its games turn their sound on and off with it.
LABELS = {'left': '←', 'right': '→', 'help': '帮助', 'space': '空格', 'switch': '切换'}
# The fixed page's routines that look a key up in a table and go where the table says, by their
# GP160 addresses: ProcKey and Proc_Key (the key in X; Y codes at ($80), then Y addresses), and
# case (A; $80 values at ($81), their addresses at ($83)).
KEY_TABLES = {0xE05A: 'X', 0xE05D: 'X', 0xE060: 'A'}
COLUMNS = [(2, 38), (42, 78), (82, 118), (122, 158)]
# Below the NC1020's picture and text, which are at y 16-95; the firmware ignores taps from
# y 144 down (the status bar).
ROWS = [(96, 110), (112, 126), (128, 142)]  # the panel uses the lowest of these it needs
WAIT_KEY, KEY_PRESSED = (0xC0, 0x04), (0xC0, 0x08)  # the GP160's: wait for a key; is one waiting
NC_WAIT_KEY = {(0xC0, 0x07), (0xC0, 0x08)}  # the NC1020's calls that wait for a key,
NC_KEY_PRESSED, NC_KEY_DOWN = (0xC0, 0x0D), (0xC0, 0x0C)  # see to one waiting, tell if one is down
MENU = (0xC3, 0x14)  # on the NC1020; the GP160's C3:14 draws the button panel
CLEAR = (0x88, 0x24)  # clears the screen, but on the GP160 not its top 16 rows
CLEAR_DOTS = (0x88, 0x23)  # clears every dot above the status bar
REDRAW_AFTER = {(0x88, 0x24), (0x88, 0x23), (0x88, 0x0C), (0xC3, 0x12)}  # clears, text refresh, box
# The drawing calls (group C3) that are handed a height, and where: a dot's in the drawing
# parameters' sixth byte; two corners' or a centre's in their second and fourth bytes; or in A
# and Y; or in Y alone. Where the picture is put lower, added code adds the rows to those
# before the call and, for the parameters, which games go on using, takes them off after.
DRAWING = {0x04: 'dot', 0x05: 'dot', 0x06: 'registers', 0x07: 'registers', 0x08: 'registers',
           0x09: 'corners', 0x0A: 'corners', 0x0B: 'corners', 0x0C: 'corners', 0x0D: 'y',
           0x0E: 'centre', 0x0F: 'centre', 0x10: 'centre', 0x11: 'centre'}
HEIGHTS = {'dot': (0x044F,), 'corners': (0x044B, 0x044D), 'centre': (0x044B,)}  # on the GP160
# Calls handed an address in the program (a message box's description, a picture): they are made
# from the program's own bank, the only place that address means what the program meant.
POINTERS = {(0xC3, 0x12), (0xC3, 0x0D)}
FIRST_BANK = 0x0551  # the GP160's: where the system keeps the number of the program's first bank
PEN = 0x0990  # the GP160's pen flags: bit 2 is set from when the system sees the pen down until it lifts
TICKS = 0xC2  # the GP160's count of keyboard scans (the NC1020's is at $BB)

LOADS = {0xA5: 'A', 0xAD: 'A', 0xA6: 'X', 0xAE: 'X', 0xA4: 'Y', 0xAC: 'Y'}
STORES = {0x85: 'A', 0x8D: 'A', 0x86: 'X', 0x8E: 'X', 0x84: 'Y', 0x8C: 'Y'}
COMPARES = {0xC9: 'A', 0xE0: 'X', 0xC0: 'Y'}
COPIES = {0xAA: 'AX', 0xA8: 'AY', 0x8A: 'XA', 0x98: 'YA'}  # TAX TAY TXA TYA: from, to
# Instructions that leave something else in a register: loads, arithmetic, pulls, shifts, counts.
CHANGES = {base + mode: 'A' for base in (0x00, 0x20, 0x40, 0x60, 0xA0, 0xE0)
           for mode in (0x01, 0x05, 0x09, 0x0D, 0x11, 0x15, 0x19, 0x1D)}
CHANGES.update({op: 'A' for op in (0x68, 0x0A, 0x4A, 0x2A, 0x6A)})
CHANGES.update({op: 'X' for op in (0xA2, 0xA6, 0xB6, 0xAE, 0xBE, 0xBA, 0xE8, 0xCA)})
CHANGES.update({op: 'Y' for op in (0xA0, 0xA4, 0xB4, 0xAC, 0xBC, 0xC8, 0x88)})
READS = {0xA5, 0xA6, 0xA4, 0x24, 0xC5, 0xE4, 0xC4, 0x05, 0x25, 0x45}  # of a zero-page byte


def target(p, off):
    """Where the branch, jump or call at an offset goes, as an offset, or None."""
    d = p.data
    if d[off] in BRANCHES:
        return p.offset(p.bank(off), (p.address(off) + 2 + ((d[off + 1] ^ 0x80) - 0x80)) & 0xFFFF)
    return p.offset(p.bank(off), d[off + 1] | d[off + 2] << 8)


def keys_compared(p, code, nc_calls):
    """The values the program compares a key with, and for each where it goes when they are equal
    ({value: offsets, None where that is not plain to see}). A key is followed from where the
    program gets one: after a call that waits for a key, after it loads the key byte or a
    variable it stored a key in, after a call to a routine of its own that returns with one in
    A. From there through compares, branches and jumps, for as long as a register holds it, or
    the stack does across a call (PHA, JSR, PLA). The system's own routines that look a key up
    in a table count as compares with every code in the table."""
    d, order = p.data, sorted(code)
    after = dict(zip(order, order[1:]))

    def operand(off):
        return d[off + 1] | (d[off + 2] << 8 if code[off] == 3 else 0)

    def goes(off):  # CMP, BEQ there; or CMP, BNE past, then a JMP there or the code itself
        test = after.get(off)
        if test is not None and d[test] == 0xF0:
            return target(p, test)
        if test is not None and d[test] == 0xD0:
            equal = after.get(test)
            return target(p, equal) if equal is not None and d[equal] == 0x4C else equal
        return None

    def table(k):  # the codes in the table handed to the call at order[k], and where each goes
        set_to = {}
        for a, b in zip(order[max(0, k - 12):k], order[max(0, k - 12) + 1:k + 1]):
            if d[a] == 0xA0:
                set_to['Y'] = d[a + 1]
            elif d[a] == 0xA9 and d[b] == 0x85:
                set_to[d[b + 1]] = d[a + 1]
        if KEY_TABLES[operand(order[k])] == 'X':
            count, codes, places = set_to.get('Y'), (0x80, 0x81), (0x80, 0x81)
        else:
            count, codes, places = set_to.get(0x80), (0x81, 0x82), (0x83, 0x84)
        if count is None or any(zp not in set_to for zp in codes + places):
            return {}
        bank = p.bank(order[k])
        at = p.offset(bank, set_to[codes[0]] | set_to[codes[1]] << 8)
        to = p.offset(bank, set_to[places[0]] | set_to[places[1]] << 8)
        if at is None or to is None:
            return {}
        to += count if places == codes else 0
        return {d[at + i]: p.offset(bank, d[to + 2 * i] | d[to + 2 * i + 1] << 8) for i in range(count)
                if to + 2 * i + 1 < len(d)}

    index = {off: k for k, off in enumerate(order)}
    routines = sorted({target(p, off) for off in order if d[off] == 0x20} - {None})
    kept, returning, found = {KEY}, set(), {}
    while True:
        size = len(kept), len(returning), sum(len(to) for to in found.values())
        work, seen = [], set()
        for off in order:
            op = d[off]
            if op == 0x00 and nc_calls.get(off) in NC_WAIT_KEY or op == 0x20 and target(p, off) in returning:
                work.append((after.get(off), 'A'))
            elif op in LOADS and operand(off) in kept:
                work.append((after.get(off), LOADS[op]))
        while work:
            off, holds = work.pop()
            while off in code and holds and (off, holds) not in seen:
                seen.add((off, holds))
                op = d[off]
                if COMPARES.get(op, '-') in holds:
                    found.setdefault(d[off + 1], set()).add(goes(off))
                if op == 0x20 and KEY_TABLES.get(operand(off), '-') in holds:
                    for value, there in table(index[off]).items():
                        found.setdefault(value, set()).add(there)
                if STORES.get(op, '-') in holds and 0x40 <= operand(off) < 0x4000:
                    kept.add(operand(off))
                if op in COPIES:
                    source, register = COPIES[op]
                    holds = holds.replace(register, '') + (register if source in holds else '')
                elif op in LOADS and operand(off) in kept:
                    holds = holds.replace(LOADS[op], '') + LOADS[op]
                elif op == 0x68 and 'S' in holds:            # PLA: the key it pushed
                    holds = holds.replace('S', '').replace('A', '') + 'A'
                elif op in CHANGES and bytes(d[off:off + 2]) not in (b'\x29\x7F', b'\x09\x80'):
                    holds = holds.replace(CHANGES[op], '')  # but AND #$7F and ORA #$80 leave the code
                elif op in (0x48, 0x08, 0x28):               # PHA: the key is on the stack, the last pushed
                    holds = holds.replace('S', '') + ('S' if op == 0x48 and 'A' in holds else '')
                elif op in (0x20, 0x00):                     # a call: only what is on the stack is known after
                    holds = 'S' if 'S' in holds else ''
                holds = ''.join(sorted(holds))
                if op in BRANCHES:
                    work.append((target(p, off), holds))
                if op == 0x60 and 'A' in holds:
                    returning.update(routines[k - 1:k] if (k := sum(r <= off for r in routines)) else ())
                if op in (0x60, 0x40, 0x6C) or op == 0x00 and d[off + 1] == 0:
                    break
                off = target(p, off) if op == 0x4C else after.get(off)
        if size == (len(kept), len(returning), sum(len(to) for to in found.values())):
            return found


def keypad_keys(p, code, nc_calls):
    """The panel's keys; whether ⇞ and ⇟ are to stand in for ← and →; and whether the game
    takes them for ← and → itself. A key the game looks for is left out if the GP160 has it, or
    if the game does the same for it as for one the GP160 has (坦克大战 fires on Enter or S, and
    turns on ← or page up)."""
    looked = {}
    for value, goes in keys_compared(p, code, nc_calls).items():
        looked.setdefault(value & 0x7F, set()).update(goes)
    if any(p.data[off] == 0x00 and (p.data[off + 2], p.data[off + 1]) == MENU for off in code):
        looked.setdefault(KEY_CODES['help'], set())  # the menu shows an item's help
    pages_free = PAGE_UP not in looked and PAGE_DOWN not in looked

    def alike(a, b):
        return bool(looked.get(a, set()) & looked.get(b, set()) - {None})

    has = [ENTER, ESC, UP, DOWN, PAGE_UP, PAGE_DOWN]
    same = alike(PAGE_UP, KEY_CODES['left']) and alike(PAGE_DOWN, KEY_CODES['right'])
    if pages_free or same:
        has += [KEY_CODES['left'], KEY_CODES['right']]
    keys = [k for k in KEY_CODES if KEY_CODES[k] in looked] + [c for c in TYPED if ord(c) in looked]
    keys = [k for k in keys if not any(KEY_CODES.get(k, ord(k[0])) == h or alike(KEY_CODES.get(k, ord(k[0])), h)
                                       for h in has)]
    return keys[:len(COLUMNS) * len(ROWS)], pages_free, same


def key_reads(p, code, nc_calls, hooked):
    """Where the program reads the key byte to see what has come, without asking the system:
    the offsets, and how many more could not be changed. Not where it takes a key it knows of
    (LDA key, AND #$7F, STA key), nor a few instructions after a call that asks. The instruction
    after the read goes with it into added code, so it must not be one the program jumps to."""
    d, order = p.data, sorted(code)
    asks = NC_WAIT_KEY | {NC_KEY_PRESSED, NC_KEY_DOWN}
    targets = {target(p, off) for off in order if d[off] in BRANCHES or d[off] in (0x20, 0x4C)}
    reads, left = [], 0
    for k, off in enumerate(order[:-2]):
        if d[off] not in READS or d[off + 1] != KEY:
            continue
        nxt, third = order[k + 1], order[k + 2]
        if d[off] == 0xA5 and bytes(d[nxt:nxt + 2]) == b'\x29\x7F' and bytes(d[third:third + 2]) == bytes((0x85, KEY)):
            continue
        if any(d[b] == 0x00 and nc_calls.get(b) in asks for b in order[max(0, k - 6):k]):
            continue
        if nxt != off + 2 or nxt in targets or nxt in hooked or (reads and reads[-1] == order[k - 1]):
            left += 1
        else:
            reads.append(off)
    return reads, left


class Asm:
    """Just enough of an assembler for the added code: bytes, labels and fixups."""
    def __init__(self, origin):
        self.origin, self.out, self.labels, self.fixups = origin, bytearray(), {}, []

    def here(self, name):
        self.labels[name] = self.origin + len(self.out)

    def b(self, *values):
        self.out += bytes(values)

    def w(self, target):  # a 16-bit address
        self.fixups.append((len(self.out), target, 'word')); self.out += b'\0\0'

    def a(self, op, target):  # opcode + 16-bit address (a number or a label)
        self.out.append(op); self.w(target)

    def r(self, op, target):  # branch
        self.out.append(op); self.fixups.append((len(self.out), target, 'rel')); self.out.append(0)

    def lo(self, op, target):  # opcode + #<label
        self.out.append(op); self.fixups.append((len(self.out), target, 'lo')); self.out.append(0)

    def hi(self, op, target):  # opcode + #>label
        self.out.append(op); self.fixups.append((len(self.out), target, 'hi')); self.out.append(0)

    def build(self):
        for pos, target, kind in self.fixups:
            v = self.labels[target] if isinstance(target, str) else target
            if kind == 'word':
                self.out[pos], self.out[pos + 1] = v & 0xFF, v >> 8
            elif kind == 'lo':
                self.out[pos] = v & 0xFF
            elif kind == 'hi':
                self.out[pos] = v >> 8
            else:
                d = v - (self.origin + pos + 1)
                assert -128 <= d <= 127
                self.out[pos] = d & 0xFF
        return bytes(self.out)


SELECTED = 0x053B  # the menu's selection: $05AE on the NC1020, where programs set and read it
MENU_TEXT = 0x02C0 + 3 * 20 + 2  # the GP160's text buffer: line 3 from column 2, as on the NC1020


def menu_code(m, lower):
    """A stand-in for the NC1020's menu, which the GP160 lacks. X/Y point to its description:
    a byte with the number of items in bits 0-5, bit 6 (run an item's routine as soon as it is
    chosen) and bit 7 (one record for all items); the items' names, 20 bytes each; then a record
    per item: the address of its routine and of its help text. The NC1020 shows the chosen
    name under a slider and runs its routine on Enter, moves with the arrow keys, shows the help
    text on the help key, and returns on Esc. This shows the name between ↑ and ↓ and does the
    same; the routine is called with the stack as the NC1020 leaves it, because games save the
    stack pointer there to come back to the menu. It uses what the NC1020's menu uses: $A8/$A9,
    $80/$81, $A6/$A7 and the selection's byte."""
    def unless(value, label):  # CMP #value / BNE past / JMP label
        m.b(0xC9, value, 0xD0, 0x03); m.a(0x4C, label)

    m.b(0x86, 0xA8, 0x84, 0xA9)                              # STX $A8 / STY $A9
    m.b(0xA0, 0x00, 0xB1, 0xA8, 0x29, 0x3F)                  # the number of items
    m.a(0xCD, SELECTED); m.b(0xF0, 0x02, 0xB0, 0x05)         # more than the selection? else
    m.b(0xA9, 0x00); m.a(0x8D, SELECTED)                     # start from the first
    m.here('menu_show')
    m.a(0x20, 'menu_draw')
    m.here('menu_key')
    m.a(0x20, 'wait'); m.b(0x29, 0x7F)                       # a key, as the NC1020 codes it
    m.b(0xC9, 0x1B, 0xD0, 0x01, 0x60)                        # Esc: back to the game
    unless(0x0D, 'menu_enter'); unless(KEY_CODES['help'], 'menu_help')
    for key in (0x14, KEY_CODES['left'], PAGE_UP):
        unless(key, 'menu_previous')
    for key in (0x15, KEY_CODES['right'], PAGE_DOWN):
        unless(key, 'menu_next')
    m.a(0x4C, 'menu_key')
    m.here('menu_previous')
    m.a(0xAD, SELECTED); m.b(0xD0, 0x03); m.a(0x4C, 'menu_key')
    m.a(0xCE, SELECTED); m.a(0x4C, 'menu_moved')
    m.here('menu_next')
    m.a(0xAE, SELECTED); m.b(0xE8)                           # LDX selection / INX
    m.b(0xA0, 0x00, 0xB1, 0xA8, 0x29, 0x3F, 0x85, 0x80, 0xE4, 0x80)  # CPX the number of items
    m.b(0x90, 0x03); m.a(0x4C, 'menu_key')
    m.a(0x8E, SELECTED)
    m.here('menu_moved')
    m.b(0xA0, 0x00, 0xB1, 0xA8, 0x29, 0x40, 0xD0, 0x03); m.a(0x4C, 'menu_show')
    m.here('menu_enter')
    m.a(0x20, 'menu_record')
    m.b(0xA5, 0xA8, 0x48, 0xA5, 0xA9, 0x48); m.a(0xAD, SELECTED); m.b(0x48)
    m.b(0xA0, 0x01, 0xB1, 0x80, 0x48, 0x88, 0xB1, 0x80, 0x85, 0x80, 0x68, 0x85, 0x81)  # its routine
    m.b(0xA9, 0x0D); m.a(0x20, 'menu_jump')
    m.b(0x68); m.a(0x8D, SELECTED); m.b(0x68, 0x85, 0xA9, 0x68, 0x85, 0xA8)
    m.a(0x4C, 'menu_show')
    m.here('menu_jump')
    m.b(0x6C, 0x80, 0x00)                                    # JMP ($0080)
    m.here('menu_help')
    m.a(0x20, 'menu_record')
    m.b(0xA0, 0x02, 0xB1, 0x80, 0x85, 0xA6, 0xC8, 0xB1, 0x80, 0x85, 0xA7)
    m.b(0xA5, 0xA8, 0x48, 0xA5, 0xA9, 0x48)
    m.b(0x00, 0x01, 0xC6)                                    # BRK C6:01, the help text at ($A6)
    m.b(0x68, 0x85, 0xA9, 0x68, 0x85, 0xA8)
    m.a(0x4C, 'menu_show')
    m.here('menu_names')                                     # $80/$81 = the first name
    m.b(0x18, 0xA5, 0xA8, 0x69, 0x01, 0x85, 0x80, 0xA5, 0xA9, 0x69, 0x00, 0x85, 0x81, 0x60)
    m.here('menu_add')                                       # $80/$81 += A, X times (X not 0)
    m.b(0x85, 0xA6)
    m.here('menu_adding')
    m.b(0x18, 0xA5, 0x80, 0x65, 0xA6, 0x85, 0x80, 0x90, 0x02, 0xE6, 0x81, 0xCA); m.r(0xD0, 'menu_adding')
    m.b(0x60)
    m.here('menu_record')                                    # $80/$81 = the chosen item's record
    m.a(0x20, 'menu_names')
    m.b(0xA0, 0x00, 0xB1, 0xA8, 0x29, 0x3F, 0xAA, 0xF0, 0x05, 0xA9, 20); m.a(0x20, 'menu_add')
    m.b(0xA0, 0x00, 0xB1, 0xA8, 0x30, 0x0A)                  # one record for all?
    m.a(0xAE, SELECTED); m.b(0xF0, 0x05, 0xA9, 4); m.a(0x20, 'menu_add')
    m.b(0x60)
    m.here('menu_draw')
    m.b(0x00, CLEAR[1], CLEAR[0])                            # clear the screen
    if not lower:
        m.a(0x20, 'clear_top')
    m.a(0x20, 'menu_names')
    m.a(0xAE, SELECTED); m.b(0xF0, 0x05, 0xA9, 20); m.a(0x20, 'menu_add')
    m.b(0xA0, 17)
    m.here('menu_name')
    m.b(0xB1, 0x80); m.a(0x99, MENU_TEXT); m.b(0x88); m.r(0x10, 'menu_name')
    up, down = '↑'.encode('gb2312'), '↓'.encode('gb2312')
    for byte, at in ((up[0], -20 + 7), (up[1], -20 + 8), (down[0], 20 + 7), (down[1], 20 + 8)):
        m.b(0xA9, byte); m.a(0x8D, MENU_TEXT + at)
    m.b(0xA9, 0xFF); m.a(0x8D, 0x0436); m.a(0x8D, 0x0437)    # every line
    m.b(0x00, 0x0C, 0x88)                                    # BRK 88:0C, show the text
    m.a(0x4C, 'draw')                                        # and the panel again


class Plan:
    """What a program needs of the added code."""
    def __init__(self, keys, pages_free, entry, lower, uses, redraw, drawing):
        self.keys, self.pages_free, self.entry, self.lower = keys, pages_free, entry, lower
        self.uses = uses  # of 'wait', 'pressed', 'down', 'read', 'menu'
        self.redraw, self.drawing = redraw, drawing  # calls the panel is drawn again after; drawing calls


def call(m, far, label, back=False):
    """Call one of the added routines, or jump to it where its return is to be the caller's own.
    JSR or JMP if it is in the same bank. If the added code is in a bank of its own (far: each
    routine's number in that bank's table, and the bank's group), through the system: BRK,
    number, group, which hands A, X, Y and the flags over and back."""
    if far is None:
        m.a(0x4C if back else 0x20, label)
    else:
        m.b(0x00, far[label][1], far[label][0])
        if back:
            m.b(0x60)


def hook_code(m, plan, what, far=None):
    """What stands in for a system call the program makes: the call and the panel drawn again
    after it, or a drawing call handed heights greater by the rows the picture is lower."""
    (group, function), lower = what, plan.lower
    if what in plan.redraw:
        m.b(0x00, function, group)
        if what == CLEAR and not lower:
            call(m, far, 'clear_top')
        call(m, far, 'below' if what == MESSAGE_BOX and lower else 'draw', back=True)
    elif DRAWING[function] == 'registers':                   # A and Y
        m.b(0x18, 0x69, lower, 0x48, 0x98, 0x18, 0x69, lower, 0xA8, 0x68, 0x00, function, group, 0x60)
    elif DRAWING[function] == 'y':                           # Y
        m.b(0x98, 0x18, 0x69, lower, 0xA8, 0x00, function, group, 0x60)
    else:
        call(m, far, DRAWING[function] + '_in'); m.b(0x00, function, group)
        call(m, far, DRAWING[function] + '_out', back=True)


def main_code(m, plan, elsewhere=()):
    """The added routines, and which stands in for what: {a call or 'wait' and so on: label}.
    They write nothing to themselves, so they can run from flash: the key translation keeps its
    values on the stack. Calls in elsewhere are left to near_code."""
    keys, lower, uses, n = plan.keys, plan.lower, plan.uses, len(plan.keys)
    rows = ROWS[len(ROWS) - (n + len(COLUMNS) - 1) // len(COLUMNS):]
    hooks = {}
    m.here('start')                                          # before the game: then draw the panel
    if lower:
        m.b(0x00, CLEAR_DOTS[1], CLEAR_DOTS[0])              # from an empty screen and title
        # After a message box: the NC1020's screen ends 80 rows down, and a box that reaches
        # further is cut off there. Here it would show, and stay when the game puts its 80 rows
        # back. Clear the 32 rows under the picture, then draw the panel. Keeps A, X, Y and P.
        m.here('below')
        m.b(0x08, 0x48, 0x8A, 0x48, 0xA9, 0x00, 0xA2, 160)   # PHP PHA TXA PHA / LDA #0 / LDX #160
        m.here('clearing')
        for quarter in range(4):
            m.a(0x9D, SCREEN[0] + 20 * (lower + 80) + 160 * quarter - 1)
        m.b(0xCA); m.r(0xD0, 'clearing')
        m.b(0x68, 0xAA, 0x68, 0x28)                          # PLA TAX PLA PLP
    m.here('draw')                                           # draw the panel; keeps A, X, Y, P, $D4/5
    if not n:
        m.b(0x60)                                            # no panel: nothing to draw
    else:
        m.b(0x08, 0x48, 0x8A, 0x48, 0x98, 0x48, 0xA5, 0xD4, 0x48, 0xA5, 0xD5, 0x48)
        m.b(0xA2, 4 * n)                                     # LDX #4n
        m.here('rect'); m.a(0xBD, 'rects_1'); m.a(0x9D, 0x082F)  # LDA rects-1,X / STA $082F,X
        m.b(0xCA); m.r(0xD0, 'rect')                         # DEX / BNE
        m.b(0xA2, n, 0xA9, 0x01)                             # LDX #n / LDA #1 (style: plain button)
        m.here('style'); m.a(0x9D, 0x080C); m.b(0xCA); m.r(0xD0, 'style')
        m.b(0xA9, n); m.a(0x8D, 0x080C)                      # the count
        m.lo(0xA9, 'labels'); m.b(0x85, 0xD4); m.hi(0xA9, 'labels'); m.b(0x85, 0xD5)
        m.b(0x00, 0x14, 0xC3)                                # BRK C3:14, draw the panel
        m.b(0x68, 0x85, 0xD5, 0x68, 0x85, 0xD4, 0x68, 0xA8, 0x68, 0xAA, 0x68, 0x28, 0x60)
    if uses & {'wait', 'pressed', 'down', 'read', 'menu'}:
        # A: a key's code as the firmware gives it for a touch -> the NC1020's. Keeps bit 7, X, Y
        # and C; N/Z follow A. On the stack: P, A, X; the translated code replaces the saved A.
        m.here('xlat')
        m.b(0x08, 0x48, 0x8A, 0x48, 0xBA, 0xBD, 0x02, 0x01, 0x29, 0x7F)   # PHP PHA TXA PHA TSX LDA $0102,X
        if plan.pages_free:                                  # ⇞ -> ←, ⇟ -> →
            m.b(0xC9, PAGE_UP); m.r(0xD0, 'not_up'); m.b(0xA9, KEY_CODES['left']); m.r(0xD0, 'merge')
            m.here('not_up')
            m.b(0xC9, PAGE_DOWN); m.r(0xD0, 'not_down'); m.b(0xA9, KEY_CODES['right']); m.r(0xD0, 'merge')
            m.here('not_down')
        if n:
            m.b(0x38, 0xE9, 0x60); m.r(0x90, 'keep')         # SEC / SBC #$60: a button?
            m.b(0xC9, n); m.r(0xB0, 'keep')
            m.b(0xAA); m.a(0xBD, 'table')                    # TAX / LDA table,X
        m.here('merge')                                      # A = code: keep the saved bit 7
        m.b(0xBA, 0x5D, 0x02, 0x01, 0x29, 0x7F, 0x5D, 0x02, 0x01, 0x9D, 0x02, 0x01)
        m.here('keep')
        m.b(0x68, 0xAA, 0x68, 0x28, 0x09, 0x00, 0x60)        # PLA TAX PLA PLP / ORA #0 / RTS
    if uses & {'wait', 'menu'}:
        # Wait for a key: A and the key byte = its code. A key that is waiting is coded as the
        # NC1020 codes it already (see poll); one that comes while the system waits may be a
        # touch, coded as the firmware codes it. A touch on nothing comes back as 0: wait on.
        hooks['wait'] = 'wait'
        m.here('wait')
        m.b(0xA5, KEY, 0xC9, 0x81); m.r(0xB0, 'waiting')     # LDA key / CMP #$81 / BCS
        m.b(0x00, WAIT_KEY[1], WAIT_KEY[0], 0xA5, KEY); m.r(0xF0, 'wait')
        m.a(0x20, 'xlat'); m.b(0x85, KEY, 0x60)
        m.here('waiting')
        m.b(0x00, WAIT_KEY[1], WAIT_KEY[0], 0xA5, KEY, 0x60)
    if uses & {'pressed', 'down', 'read'}:
        # Let the system see to what it has to, and to the pen: it leaves a touch in the key
        # byte as key $80 (here, or earlier from inside one of its delays), and makes that the
        # code of what was touched when asked to wait for a key. That is left waiting in the key
        # byte as the NC1020 codes it. Keeps A, X and Y.
        m.here('poll')
        m.b(0x48, 0x8A, 0x48, 0x98, 0x48)                    # PHA TXA PHA TYA PHA
        if lower and n <= 2 * len(COLUMNS):
            # A game that draws things part way off the bottom of its screen (坦克大战, 8 rows at
            # a time) writes past the NC1020's screen memory, which shows nowhere there. Here it
            # shows under the picture. Clear the 16 rows there, an eighth of the time: games ask
            # for keys all through their delays, and some count their delays in such asks.
            m.b(0xA5, TICKS, 0x29, 0x07); m.r(0xD0, 'tidy')  # LDA ticks / AND #7 / BNE
            m.b(0xA2, 160)                                   # LDX #160 (A is 0)
            m.here('tidying')
            for half in range(2):
                m.a(0x9D, SCREEN[0] + 20 * (lower + 80) + 160 * half - 1)
            m.b(0xCA); m.r(0xD0, 'tidying')
            m.here('tidy')
        m.b(0x00, KEY_PRESSED[1], KEY_PRESSED[0])
        m.b(0xA5, KEY, 0xC9, 0x80); m.r(0xD0, 'polled')      # nothing new, or a key
        m.b(0x00, WAIT_KEY[1], WAIT_KEY[0], 0xA5, KEY); m.r(0xF0, 'polled')  # a touch on nothing
        m.a(0x20, 'xlat'); m.b(0x09, 0x80, 0x85, KEY)
        m.here('polled')
        m.b(0x68, 0xA8, 0x68, 0xAA, 0x68, 0x60)              # PLA TAY PLA TAX PLA RTS
    if 'pressed' in uses:                                    # the NC1020's: a key is left in the key byte
        hooks['pressed'] = 'pressed'
        m.here('pressed')
        m.a(0x20, 'poll'); m.b(0xA5, KEY, 0x60)
    if 'down' in uses:
        # The NC1020's: carry clear if a key is waiting or one is held down, set if not; A is
        # kept. Games ask this to go on acting while a key is held. The GP160's firmware has
        # nothing like it (GGV's own GP160 金矿探宝 acts once for a press), but it knows while the
        # pen is down, which is how the printed keys and the buttons are held. Not the dial.
        hooks['down'] = 'down'
        m.here('down')
        m.a(0x20, 'poll'); m.b(0x48, 0xA5, KEY); m.r(0x30, 'is_down')        # PHA / LDA key / BMI
        m.a(0xAD, PEN); m.b(0x29, 0x04); m.r(0xD0, 'is_down')                # LDA pen / AND #4 / BNE
        m.b(0x68, 0x38, 0x60)                                # PLA SEC RTS
        m.here('is_down')
        m.b(0x68, 0x18, 0x60)                                # PLA CLC RTS
    for what in sorted((plan.redraw | plan.drawing) - set(elsewhere)):
        hooks[what] = 'hook_%02X%02X' % what
        m.here(hooks[what])
        hook_code(m, plan, what)
    if lower:
        # The picture sits lower: hand the drawing calls their heights that much greater. A
        # routine for each kind adds it to the drawing parameters (keeping A and P), another
        # takes it off again after the call.
        for kind in sorted({DRAWING[function] for group, function in plan.drawing} & set(HEIGHTS)):
            for label, carry, op in ((kind + '_in', 0x18, 0x69), (kind + '_out', 0x38, 0xE9)):
                m.here(label)
                m.b(0x08, 0x48)                              # PHP PHA
                for address in HEIGHTS[kind]:                # CLC/SEC, LDA, ADC/SBC #lower, STA
                    m.b(carry); m.a(0xAD, address); m.b(op, lower); m.a(0x8D, address)
                m.b(0x68, 0x28, 0x60)                        # PLA PLP RTS
    elif CLEAR in plan.redraw or 'menu' in uses:
        # The GP160 keeps its top 16 rows for a title and doesn't clear them with the rest; here
        # NC1020 games draw there, so clear them too. Keeps A, X, Y and P.
        m.here('clear_top')
        m.b(0x08, 0x48, 0x8A, 0x48, 0xA9, 0x00, 0xA2, 160)   # PHP PHA TXA PHA / LDA #0 / LDX #160
        m.here('clearing')
        m.a(0x9D, SCREEN[0] - 1); m.a(0x9D, SCREEN[0] + 159); m.b(0xCA); m.r(0xD0, 'clearing')
        m.b(0x68, 0xAA, 0x68, 0x28, 0x60)                    # PLA TAX PLA PLP RTS
    if 'menu' in uses:
        hooks['menu'] = 'menu'
        m.here('menu')
        menu_code(m, lower)
    m.here('table'); m.b(*(KEY_CODES.get(k, ord(k[0])) for k in keys))
    m.here('rects')
    m.labels['rects_1'] = m.labels['rects'] - 1
    for i in range(n):
        (x1, x2), (y1, y2) = COLUMNS[i % len(COLUMNS)], rows[i // len(COLUMNS)]
        m.b(x1, y1, x2, y2)
    m.here('labels')
    for k in keys:
        text = LABELS.get(k, k.upper()).encode('gb2312')
        m.b(len(text), *text)
    return hooks


def near_code(m, p, code, plan, bank, reads, far=None):
    """What has to be in the same bank as the code it serves, and which stands in for what: the
    way in before the game starts, in the first bank; a piece for each place the program reads
    the key byte itself; and, when the rest is in a bank of its own, the calls handed an address
    in the program."""
    d, hooks = p.data, {}
    if bank == 0:
        m.here('init')
        call(m, far, 'start'); m.a(0x4C, plan.entry)
    for what in sorted((plan.redraw | plan.drawing) & POINTERS) if far is not None else ():
        hooks[what] = 'hook_%02X%02X' % what
        m.here(hooks[what])
        hook_code(m, plan, what, far)
    for off in reads:
        # The program jumps here in place of its read and the instruction after it: let the
        # system see to the pen, then do those two and go back.
        hooks[off] = 'read_%X' % off
        m.here(hooks[off])
        nxt = off + 2
        back = p.address(nxt + code[nxt])
        call(m, far, 'poll')
        m.b(d[off], KEY)
        if d[nxt] in BRANCHES:                               # the branch, to where it went
            there = (p.address(nxt) + 2 + ((d[nxt + 1] ^ 0x80) - 0x80)) & 0xFFFF
            m.b(d[nxt], 0x03); m.a(0x4C, back); m.a(0x4C, there)
        else:
            m.b(*d[nxt:nxt + code[nxt]])
            if d[nxt] not in (0x60, 0x40, 0x4C, 0x6C):       # unless it returns or jumps itself
                m.a(0x4C, back)
    return hooks


def far_code(plan, group):
    """The added routines for a bank of their own: its table of addresses at $4000 (60 EA, then
    function 1's), the routines, and for near_code and the program's calls each routine's group
    and number, and which stands in for what."""
    hooks = main_code(Asm(0x4000), plan, POINTERS)
    names = (['start', 'draw'] + ['below'] * bool(plan.lower) + ['poll'] * ('read' in plan.uses)
             + sorted(set(hooks.values())))
    m = Asm(0x4000)
    m.b(0x60, 0xEA)
    for name in names:
        m.w(name)
    main_code(m, plan, POINTERS)
    return m.build(), {name: (group, k + 1) for k, name in enumerate(names)}, hooks


def place(p, bank, size, touched):
    """Where a bank has room for size bytes of added code: (offset, address), or None. At the
    end of the bank if that is unused padding ($FF); otherwise at the top of a small program's
    RAM, or after a large program's last byte if that is in this bank. Not where the program
    reads or writes (touched: bank and address)."""
    d = p.data
    start, end = (bank * 0x8000, min(len(d), bank * 0x8000 + 0x8000)) if p.large else (0, len(d))
    free = end
    while free > start and d[free - 1] == 0xFF:
        free -= 1
    if end - free >= size + 16:
        at = end - size
    elif not p.large and len(d) <= 0x2000 - size:
        at = 0x2000 - size  # the top of its RAM: games keep buffers right after their own end
    elif p.large and len(d) == end and len(d) <= bank * 0x8000 + 0x8000 - size:
        at = end  # after the last byte
    else:
        return None
    origin = (0x4000 if p.large else 0x2000) + at % 0x8000
    below = 0x100 if at > len(d) else 0  # room for a buffer indexed from below
    if any(b == bank and origin - below <= t < origin + size for b, t in touched):
        return None
    return at, origin


def add_code(p, code, nc_calls, lower=0, keys=None):
    """Add the code for keys and the keypad, and with it what puts the picture lower. Each bank
    that needs it gets its own copy (a large program's other banks are out of sight while one
    runs) where place() finds room. If a bank of a large program has none, the routines go in a
    new bank after the program's last, which the program calls through the system as it calls
    its own banks, and each bank gets only what has to be near. Returns None if there is no room
    even so; else the panel's keys, what ⇞ and ⇟ do ('arrows' made of them here, 'arrows too' in
    the game itself, or 'pages'), whether a bank was added, how many reads of the key byte were
    changed and how many could not be, and the first bank's labels (where its added routines
    are). keys: the panel's keys, whether ⇞ and ⇟ stand in for ← and →, and whether the game
    takes them so itself, where the caller knows better than the program's compares (an
    interpreter's are its own, not those of the programs it runs)."""
    d = p.data
    if not p.large and len(d) > (d[3] | d[4] << 8):
        return None  # a small program with data after it: only its first part is put in RAM
    keys, pages_free, same = keys or keypad_keys(p, code, nc_calls)
    calls = {}
    for off in code:
        if d[off] == 0x00:
            calls.setdefault((d[off + 2], d[off + 1]), []).append(off)
    redraw = {c for c in REDRAW_AFTER if c in calls} if keys else set()
    redraw |= {MESSAGE_BOX if lower else CLEAR} & set(calls)  # the rows under a box, or the top ones
    drawing = {c for c in calls if c[0] == 0xC3 and c[1] in DRAWING} if lower else set()
    sites = [(off, c) for c in redraw | drawing for off in calls[c]] + [(off, 'menu') for off in calls.get(MENU, [])]
    for off, nc in nc_calls.items():
        if off in code and d[off] == 0x00 and nc in NC_WAIT_KEY | {NC_KEY_PRESSED, NC_KEY_DOWN}:
            sites.append((off, 'wait' if nc in NC_WAIT_KEY else 'pressed' if nc == NC_KEY_PRESSED else 'down'))
    reads, unread = key_reads(p, code, nc_calls, {off for off, what in sites})
    plan = Plan(keys, pages_free, d[8] | d[9] << 8, lower, {what for off, what in sites if isinstance(what, str)}
                | ({'read'} if reads else set()), redraw, drawing)
    banks = sorted({0} | {p.bank(off) for off, what in sites} | {p.bank(off) for off in reads})
    touched = {(p.bank(off), d[off + 1] | d[off + 2] << 8) for off in code if d[off] in ABSOLUTE}

    def bank_code(bank, origin, far=None):
        """The code for one of the program's banks, and what each place in it is to call."""
        m = Asm(origin)
        hooks = near_code(m, p, code, plan, bank, [off for off in reads if p.bank(off) == bank], far)
        if far is None:
            hooks.update(main_code(m, plan))
        return m.build(), m.labels, {what: m.labels[label] for what, label in hooks.items()}

    def find_room(far=None):
        sizes = {bank: len(bank_code(bank, 0x4000, far)[0]) for bank in banks}
        return {bank: place(p, bank, size, touched) for bank, size in sizes.items() if size}

    places = find_room()
    far = far_blob = first_labels = None
    if None in places.values():
        group = 0x10 + (len(d) + 0x7FFF) // 0x8000  # the bank after the program's last
        if not p.large or 'menu' in plan.uses or group > 0x1F:
            return None  # the menu's stand-in reads the program's own tables
        far_blob, far, far_hooks = far_code(plan, group)
        places = find_room(far)
        if None in places.values():
            return None
        # GGV's one-bank games clear the number of the program's first bank when they start,
        # which nothing of theirs needs; calls into the added bank need it.
        for off in code:
            if d[off] in (0x8D, 0x8E, 0x8C) and d[off + 1] | d[off + 2] << 8 == FIRST_BANK:
                d[off:off + 3] = b'\xEA\xEA\xEA'
    for bank in banks:
        at, origin = places.get(bank, (0, 0))
        blob, labels, to = bank_code(bank, origin, far)
        first_labels = labels if bank == 0 else first_labels
        if at + len(blob) > len(d):
            d.extend(bytes(at + len(blob) - len(d)))
        d[at:at + len(blob)] = blob
        if bank == 0:
            d[8], d[9] = labels['init'] & 0xFF, labels['init'] >> 8   # the header's JMP
        for off, what in sites:
            if p.bank(off) != bank:
                continue
            if what in to:
                d[off:off + 3] = bytes((0x20, to[what] & 0xFF, to[what] >> 8))
            else:  # in the added bank: BRK, number, group
                d[off:off + 3] = bytes((0x00, far[far_hooks[what]][1], far[far_hooks[what]][0]))
        for off in reads:
            if p.bank(off) == bank:
                n = 2 + code[off + 2]
                d[off:off + n] = bytes((0x4C, to[off] & 0xFF, to[off] >> 8)) + b'\xEA' * (n - 3)
    if far is not None:
        d.extend(b'\xFF' * (-len(d) % 0x8000))
        d.extend(far_blob)
    if not p.large:
        d[3], d[4] = len(d) & 0xFF, len(d) >> 8   # the load size
    pages = 'arrows' if pages_free else 'arrows too' if same else 'pages'
    return keys, pages, far is not None, len(reads), unread, first_labels


def main():
    if len(sys.argv) != 3:
        sys.exit('usage: nc1020_port.py NC1020-GAME.bin GP160-GAME.bin')
    key = ggv_tables()
    pkg = open(sys.argv[1], 'rb').read()
    n, file_key, split, records, data = unpack(key, pkg)
    model = data[10] | data[11] << 8
    if data[:3] not in (b'\xAA\xA5\x5A', b'\xAE\xEE\xEA'):
        sys.exit('not a program')
    if model != 880:
        sys.exit(f'not an NC1020 program (model {model})')
    for lower in (LOWER, 0):  # the picture under the title's rows if the added code fits
        p = Program(bytearray(data))
        code, calls, relocated, pointers, left, copies, nc_calls, for_ram = convert(p, lower)
        boxes = lower_boxes(p, code, lower)
        rows = row_tables(p, code, lower)
        added = add_code(p, code, nc_calls, lower)
        if added:
            break
    open(sys.argv[2], 'wb').write(repack(key, pkg, n, file_key, split, records, p.data))
    banks = f' in {(len(p.data) + 0x7FFF) // 0x8000} bank(s)' if p.large else ''
    print(f'{len(code)} instructions{banks}; {calls} calls renumbered, {relocated} addresses and {pointers} pointers moved')
    if not lower:
        print('no room for the code that puts the picture under the title\'s rows: it is at the top of '
              'the screen, with text 16 rows below its place')
    if not added:
        print('no room for the code that reads the pen: only the dial and 取消 work everywhere')
    else:
        keys, pages, far, reads, unread, labels = added
        if far:
            print('no room in the program for the added code: it is in a bank of its own after the program\'s')
        print({'arrows': '⇞ ⇟ under the screen work as ← →',
               'arrows too': '⇞ ⇟ under the screen work as ← → (the game takes page up and down for them itself)',
               'pages': '⇞ ⇟ stay page up and down (the game uses them)'}[pages])
        print('on-screen keys:', ' '.join(LABELS.get(k, k.upper()) for k in keys) if keys else 'none needed')
        if reads or unread:
            print(f'{reads} place(s) where the game reads the key itself now ask the system for the pen\'s'
                  + (f'; {unread} could not be changed' if unread else ''))
    for sta, src_off, src, dst, length in copies:
        print(f'routine copied to ${dst:04X} (GP160 screen memory) runs in place at ${src:04X} ({length} bytes)')
    if for_ram:
        print(f'{for_ram} routine(s) the program copies into its RAM converted with the rest')
    if boxes:
        print(f'{boxes} message box(es) moved down' + (' with the picture' if lower else ', clear of the GP160\'s top row'))
    if rows:
        print(f'{rows} table(s) of screen rows moved')
    if left:
        print('calls left alone that may differ on the GP160:',
              ', '.join(f'{g:02X}:{f:02X} x{c}' for (g, f), c in sorted(left.items())))


if __name__ == '__main__':
    main()
