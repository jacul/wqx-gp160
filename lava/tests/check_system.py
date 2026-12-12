"""LAVA 3.0's System functions and SetList (system.c), as LeeSoft's LavaX has them: on the GP160's
interpreter in the probe (FileList chosen twice), on the PC machine (all but FileList and the
tick, which it doesn't wait for), and compiled to the same bytes by the GP160's compiler.

Usage: python3 -I lava/tests/check_system.py NEW_SCRATCH_DIR
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import lavac
import lavarun
import nc1020_try as T


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    source = (HERE / 'system.c').read_bytes()
    code = lavac.compile_source(lavac.gb_text(source), 'gp160', str(HERE))
    (work / 'system.lav').write_bytes(code)

    T.probe(f'{T.BOOT}save {work}/boot.state\n')
    log = T.probe(f'load {work}/boot.state\ninstall {T.ROOT}/build/lava/LAVA160.bin\n'
                  f'put LAVA system.lav DFF9 {work}/system.lav\n{T.START}run 24\nkey confirm\nrun 15\n'
                  f'png {work}/list.png\nkey confirm\nrun 3\nkey confirm\nrun 3\ndump {work}/system.ram\n')
    (work / 'probe.log').write_text(log)
    ram = (work / 'system.ram').read_bytes()
    failed, first, second, ticks = ram[0x2400:0x2404]
    assert failed == 0, f'check {failed} of system.c failed on the GP160'
    print('System: GetPID, brightness, serial port, sound and PY2GB as the GP160 has none of them: pass')
    print('System: GetFileNumEx and FindFileEx with extensions, * and !d/!f, names cut to a length: pass')
    print('System: GetFileAttributes of a file, a folder and none; FlmDecode of kinds 0, 1 and 2: pass')
    assert 120 <= ticks <= 136, f'GetTickCount: {ticks} ticks over half a second'
    print(f'System: GetTickCount, {ticks} ticks over half a second: pass')
    assert (first, second) == (ord('a'), ord('a')), f'FileList chose {chr(first)!r} and {chr(second)!r}'
    print('SetList: FileList opens on the entry asked for, then where it was left: pass')

    pc = source.split(b' t=System.GetTickCount()')[0] + b'}'
    (work / 'pc' / 'LAVA').mkdir(parents=True)
    m = lavarun.Machine(lavac.compile_source(lavac.gb_text(pc), 'gp160', str(HERE)), str(work / 'pc'), quiet=True)
    m.run(most=5_000_000)
    assert m.mem[0x2400] == 0, f'check {m.mem[0x2400]} of system.c failed on the PC machine'
    print('the PC machine gives the same: pass')

    root = work / 'gp160'
    for d in ('LAVA', 'src', 'out'):
        (root / d).mkdir(parents=True)
    (root / 'src/x.txt').write_bytes(lavac.gb_text(source))
    (root / 'LAVA/lavac.job').write_text('/src/x.txt\n/out/x.lav\n')
    compiler = lavac.compile_source(lavac.gb_text((HERE.parent / 'lavac.c').read_bytes()), 'gp160', str(HERE.parent))
    lavarun.Machine(compiler, str(root), b'', quiet=True).run(most=500_000_000)
    assert (root / 'out/x.lav').read_bytes() == code, 'the GP160\'s compiler writes other bytes'
    print('the GP160\'s compiler writes the same bytes for System.Name(...) and SetList: pass')


if __name__ == '__main__':
    main()
