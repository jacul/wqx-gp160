"""Select native interpreter programs by touch, including a scrolled list.

Usage: python3 -I lava/tests/check_program_list.py NEW_SCRATCH_DIR
Uses the headless probe, without live UI access.
"""
from pathlib import Path
import sys
import re

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import lavac
import nc1020_try as T


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    commands = f'{T.BOOT}install {T.ROOT}/build/lava/LAVA160.bin\n'
    for index in range(1, 11):
        path = work / f'p{index:03d}.lav'
        path.write_bytes(lavac.compile_source(f'void main(){{*0x2400={index};while(1){{}}}}'.encode()))
        commands += f'put LAVA {path.name} DFF9 {path}\n'
    commands += f'{T.START}run 24\nsave {work}/list.state\n'
    setup = T.probe(commands + 'peek a 1\n')
    (work / 'setup.log').write_text(setup)
    bios = int(re.search(r'000A: ([0-9A-F]{2})', setup)[1], 16)
    assert setup.count('put: 0') == 10, setup
    commands = ''
    cases = [('first', '', 'tap 80 22', 1), ('second', '', 'tap 80 38', 2),
             ('eighth', '', 'tap 80 134', 8),
             ('scrolled', 'key down\n' * 8, 'tap 80 22', 2),
             ('scrolled-last', 'key down\n' * 8, 'tap 80 134', 9)]
    for name, keys, touch, expected in cases:
        commands += (f'load {work}/list.state\n{keys}{touch}\nrun 1\n'
                     f'cpu\ndump {work}/{name}.ram\n')
    # The supplied flash image cannot hold 160 separate program files. Exercise the
    # same native chooser with a synthetic entry table repeating our ten real files.
    labels = {}
    for line in (Path(T.ROOT) / 'build/lava/lava160.labels').read_text().splitlines():
        _, address, label = line.split()
        if label in ('.count', '.chosen', '.top'):
            labels[label] = int(address, 16)
    navigation = [(160, 127, 'key down', 128), (160, 128, 'key up', 127),
                  (160, 125, 'tap 120 168', 133), (160, 133, 'tap 104 168', 125),
                  (160, 159, 'key down', 159), (255, 250, 'tap 120 168', 254),
                  (255, 250, 'key up', 249), (255, 3, 'tap 104 168', 0)]
    for index, (count, start, key, expected) in enumerate(navigation):
        commands += f'load {work}/list.state\npoke a 1\npoke {labels[".count"]:x} {count:x}\n'
        commands += ''.join(f'poke {0xC7C0 + n:x} {n % 10:x}\n' for n in range(count))
        commands += (f'poke {labels[".chosen"]:x} {start:x}\n'
                     f'poke {labels[".top"]:x} {max(0, start - 7):x}\npoke a {bios:x}\n{key}\npoke a 1\n'
                     f'dump {work}/navigate-{index}.ram\n')
    (work / 'probe.log').write_text(T.probe(commands))
    for name, _, _, expected in cases:
        ram = (work / f'{name}.ram').read_bytes()
        assert ram[0x2400] == expected, (name, ram[0x2400], expected)
    for index, (_, _, _, expected) in enumerate(navigation):
        ram = (work / f'navigate-{index}.ram').read_bytes()
        assert ram[labels['.chosen']] == expected, ('navigation', index, ram[labels['.chosen']], expected)
        assert ram[labels['.top']] <= expected < ram[labels['.top']] + 8
    print('program list touches, scrolling and unsigned index bounds through 254: pass')


if __name__ == '__main__':
    main()
