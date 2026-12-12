"""Check parameter copies across RAM banks in the native interpreter.

Usage: python3 -I lava/tests/check_bank_frames.py NEW_SCRATCH_DIR
Uses only the headless probe and local firmware files.
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import lavasm
import nc1020_try as T


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    commands = f'{T.BOOT}save {work}/boot.state\n'
    cases = []
    for edge in (0x4000, 0x6000):
        for offset, count in ((-16, 2), (-8, 2), (-6, 2), (-5, 2), (-4, 2),
                              (-3, 2), (-2, 2), (-1, 2), (0, 2), (1, 2), (-128, 63)):
            base = edge + offset
            name = f'frame-{base:04x}-{count}'
            values = [0x12345678 + n * 0x01010101 for n in range(count)]
            source = f'base {base}\n' + ''.join(f'push {v}\n' for v in values)
            source += 'call f\ninit $2400 165\nwait: jmp wait\n'
            source += f'f: func {5 + count * 4} {count}\n'
            for n in range(count):
                source += f'ref {0x2800 + n * 4} 4\nldl4 {5 + n * 4}\nassign\ntake\n'
            source += 'ret\n'
            path = work / f'{name}.lav'
            path.write_bytes(lavasm.assemble(source))
            commands += (f'load {work}/boot.state\ninstall {T.ROOT}/build/lava/LAVA160.bin\n'
                         f'put LAVA frames.lav DFF9 {path}\n{T.START}run 24\nkey confirm\n'
                         f'run 2\ncpu\ndump {work}/{name}.ram\n')
            cases.append((name, b''.join(v.to_bytes(4, 'little') for v in values)))
    (work / 'probe.log').write_text(T.probe(commands))
    for name, expected in cases:
        ram = (work / f'{name}.ram').read_bytes()
        assert ram[0x2400] == 165, (name, 'did not return')
        assert ram[0x2800:0x2800 + len(expected)] == expected, name
    print(f'parameter copies and returns at both RAM bank boundaries: {len(cases)} cases pass')


if __name__ == '__main__':
    main()
