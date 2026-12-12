"""yan's compile directives against his help (its page on preprocessor commands): #skip, #begin and #end,
#loaddata's three forms, on both compilers.

No program we know uses them where a program of his compiler's could be compared, so the
reference is what the help says and its examples (directives/directives.c). The program runs on
the PC machine; where each variable lies and what #loaddata gave it is read from its memory.
The GP160's compiler must write the same bytes as lavac.py.
Usage: python3 -I lava/tests/check_directives.py NEW_SCRATCH_DIR
"""
from pathlib import Path
import shutil
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import lavac
import lavarun

SOURCE = HERE / 'directives'


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    code = lavac.compile_source(lavac.gb_text((SOURCE / 'directives.c').read_bytes()), 'gp160', str(SOURCE))
    (work / 'LAVA').mkdir()
    m = lavarun.Machine(code, str(work), quiet=True)
    m.run(most=100000)
    mem = m.mem
    word = lambda at: struct.unpack_from('<h', mem, at)[0]
    # Globals from $2000 up: a (2), 16 skipped, b (2), then c, pic, s, r; x and y at $3000.
    assert word(0x2000) == -3, 'a=-3'
    assert word(0x3400) == 0x2000 + 2 + 0x10, f'#skip 0x10 after a: b at {word(0x3400):#x}'
    assert word(0x3402) == word(0x3400) + 2, f'#end: c straight after b: {word(0x3402):#x}'
    assert mem[0x3000:0x3004] == bytes([1, 2, 3, 4]), '#begin 0x3000: x={1,2,3,4}'
    assert struct.unpack_from('<i', mem, 0x3004)[0] == 100000, 'y after x, =100000'
    assert mem[word(0x3402):word(0x3402) + 3] == b'Hi\0', 'c="Hi"'
    assert mem[0x3100:0x3104] == bytes([1, 2, 3, 6]) and mem[0x3110] == 7, 'into addresses'
    assert struct.unpack_from('<5h', mem, word(0x3406)) == (-1, 2000, 30, 50, 6000), 's={...}'
    rows = [bytes(mem[word(0x3408) + 10 * k:word(0x3408) + 10 * k + 7]).split(b'\0')[0] for k in range(3)]
    assert rows == [b'TC800', b'NC3000', b'PC2000'], f'r={{strings}}: {rows}'
    assert mem[word(0x3404):word(0x3404) + 4] == b'2345', 'pic=load("d.dat",2,4)'
    print('#skip, #begin and #end, #loaddata of values, strings, addresses and a file: as yan\'s help says: pass')
    root = work / 'gp160'
    for d in ('LAVA', 'src', 'out'):
        (root / d).mkdir(parents=True)
    shutil.copy(SOURCE / 'directives.c', root / 'src/x.txt')
    shutil.copy(SOURCE / 'd.dat', root / 'src/d.dat')
    (root / 'LAVA/lavac.job').write_text('/src/x.txt\n/out/x.lav\n')
    compiler = lavac.compile_source(lavac.gb_text((HERE.parent / 'lavac.c').read_bytes()), 'gp160', str(HERE.parent))
    lavarun.Machine(compiler, str(root), b'', quiet=True).run(most=500_000_000)
    assert (root / 'out/x.lav').read_bytes() == code, 'the GP160\'s compiler writes other bytes'
    print('the GP160\'s compiler writes the same bytes: pass')


if __name__ == '__main__':
    main()
