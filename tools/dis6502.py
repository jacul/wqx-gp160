# Disassemble 6502 code from a file, with the GP160's system calls (BRK, function, group) kept whole.
# Usage: python3 dis6502.py FILE START END [BASE [OFFSET]]
#
# START and END are addresses and BASE is the address of the byte at file offset OFFSET, all in
# hex. BASE and OFFSET are 0 unless given, which suits a 64 KiB memory dump from build/gp160-probe.
# A large game copied out of the GP160 runs one 32 KiB bank at a time at $4000, so its banks are
# BASE 4000 with OFFSET 0, 8000, 10000 and so on. Bytes that are no instruction print as .db.
import sys

MODES = {
    'imp': 'RTI:40 RTS:60 PHP:08 PLP:28 PHA:48 PLA:68 DEY:88 TAY:A8 INY:C8 INX:E8 CLC:18 SEC:38 CLI:58 '
           'SEI:78 TYA:98 CLV:B8 CLD:D8 SED:F8 TXA:8A TXS:9A TAX:AA TSX:BA DEX:CA NOP:EA',
    'acc': 'ASL:0A ROL:2A LSR:4A ROR:6A',
    'imm': 'ORA:09 AND:29 EOR:49 ADC:69 LDA:A9 CMP:C9 SBC:E9 LDX:A2 LDY:A0 CPX:E0 CPY:C0',
    'zp': 'ORA:05 AND:25 EOR:45 ADC:65 STA:85 LDA:A5 CMP:C5 SBC:E5 ASL:06 ROL:26 LSR:46 ROR:66 STX:86 '
          'LDX:A6 DEC:C6 INC:E6 STY:84 LDY:A4 CPY:C4 CPX:E4 BIT:24',
    'zpx': 'ORA:15 AND:35 EOR:55 ADC:75 STA:95 LDA:B5 CMP:D5 SBC:F5 ASL:16 ROL:36 LSR:56 ROR:76 DEC:D6 '
           'INC:F6 STY:94 LDY:B4',
    'zpy': 'STX:96 LDX:B6',
    'abs': 'ORA:0D AND:2D EOR:4D ADC:6D STA:8D LDA:AD CMP:CD SBC:ED ASL:0E ROL:2E LSR:4E ROR:6E STX:8E '
           'LDX:AE DEC:CE INC:EE STY:8C LDY:AC CPY:CC CPX:EC BIT:2C JMP:4C JSR:20',
    'abx': 'ORA:1D AND:3D EOR:5D ADC:7D STA:9D LDA:BD CMP:DD SBC:FD ASL:1E ROL:3E LSR:5E ROR:7E DEC:DE '
           'INC:FE LDY:BC',
    'aby': 'ORA:19 AND:39 EOR:59 ADC:79 STA:99 LDA:B9 CMP:D9 SBC:F9 LDX:BE',
    'izx': 'ORA:01 AND:21 EOR:41 ADC:61 STA:81 LDA:A1 CMP:C1 SBC:E1',
    'izy': 'ORA:11 AND:31 EOR:51 ADC:71 STA:91 LDA:B1 CMP:D1 SBC:F1',
    'ind': 'JMP:6C',
    'rel': 'BPL:10 BMI:30 BVC:50 BVS:70 BCC:90 BCS:B0 BNE:D0 BEQ:F0',
}
OPERAND = {'imp': '', 'acc': ' A', 'imm': ' #$%02X', 'zp': ' $%02X', 'zpx': ' $%02X,X', 'zpy': ' $%02X,Y',
           'abs': ' $%04X', 'abx': ' $%04X,X', 'aby': ' $%04X,Y', 'izx': ' ($%02X,X)', 'izy': ' ($%02X),Y',
           'ind': ' ($%04X)', 'rel': ' $%04X'}
LENGTH = {'imp': 1, 'acc': 1, 'abs': 3, 'abx': 3, 'aby': 3, 'ind': 3}  # the rest are 2
OPCODES = {int(code, 16): (name, mode) for mode, ops in MODES.items()
           for name, code in (op.split(':') for op in ops.split())}


def disassemble(byte_at, pc, end):
    """Lines for the code from pc to end; byte_at(address) reads it."""
    lines = []
    while pc < end:
        op = byte_at(pc)
        if op == 0x00:
            lines.append('%04X: BRK %02X %02X' % (pc, byte_at(pc + 1), byte_at(pc + 2)))
            pc += 3
            continue
        if op not in OPCODES:
            lines.append('%04X: .db %02X' % (pc, op))
            pc += 1
            continue
        name, mode = OPCODES[op]
        length = LENGTH.get(mode, 2)
        value = byte_at(pc + 1) if length > 1 else 0
        if length > 2:
            value |= byte_at(pc + 2) << 8
        if mode == 'rel':
            value = (pc + 2 + (value ^ 0x80) - 0x80) & 0xFFFF
        lines.append('%04X: %s%s' % (pc, name, OPERAND[mode] % value if '%' in OPERAND[mode] else OPERAND[mode]))
        pc += length
        if name in ('RTS', 'RTI', 'JMP'):
            lines.append('')
    return lines


def main():
    if not 4 <= len(sys.argv) <= 6:
        sys.exit('usage: python3 dis6502.py FILE START END [BASE [OFFSET]]   (numbers in hex)')
    with open(sys.argv[1], 'rb') as f:
        data = f.read()
    start, end, base, offset = ([int(a, 16) for a in sys.argv[2:]] + [0, 0])[:4]

    def byte_at(address):
        at = address - base + offset
        return data[at] if 0 <= at < len(data) else 0xFF
    print('\n'.join(disassemble(byte_at, start, end)))


if __name__ == '__main__':
    main()
