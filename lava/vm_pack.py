# Pack the GP160's own LAVA interpreter, as ld65 writes it, into a GGV package that installs it
# as a GP160 program: the folder Application, LAVA160.bin (beside the converted NC1020
# interpreter's LAVA.bin, which it does not replace).
# Usage: python3 vm_pack.py lava160.prg LAVA160.bin
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import lava_port as L
import nc1020_port as P

FOLDER, NAME = 'Application', 'LAVA160.bin'
PROGRAM_TYPE = 0xDFF8  # the type of the programs in Application


def main():
    if len(sys.argv) != 3:
        sys.exit('usage: vm_pack.py lava160.prg LAVA160.bin')
    program = open(sys.argv[1], 'rb').read()
    if program[:3] != b'\xAE\xEE\xEA':
        sys.exit(f'{sys.argv[1]}: not a large program')
    open(sys.argv[2], 'wb').write(L.pack(P.ggv_tables(), FOLDER, NAME, PROGRAM_TYPE, program))
    print(f'{NAME}: {len(program)} bytes')


if __name__ == '__main__':
    main()
