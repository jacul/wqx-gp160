"""Keys as a program polls them: different printed (strip) keys, the screen and the dial in turn.

Each touch must give its own key, in order, and a strip key once: after a strip tap the GP160's
system keeps its pen flag for half a second and says nothing of the lift, and a key once touched
used to count as held wherever the pen went next (NC1020.md, The NC1020's keys on the GP160).
Then the pen polled without a pause: at the system's first report of a screen touch its pen flag
is not set yet, and a tap, short or long, must still read down once (pentap.c). Then the dial
held for a second each way and pressed: held for as long as it is (dialhold.c). Then the power
key: the system hands it back instead of switching off (NC1020.md), and the interpreter must
switch off for it (powerkey.c).
Usage: python3 -I lava/tests/check_keys.py NEW_SCRATCH_DIR
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import lavac
import nc1020_try as T

UP, DOWN, PAGE_UP, PAGE_DOWN, PEN, ESC = 20, 21, 19, 14, 1, 27
# The strip under the screen (y 168): 跳出 (Esc) at x 70, ▲ 136, ▼ 152, PgUp 104, PgDn 120.
TOUCHES = [('tap 136 168', UP), ('tap 80 60', PEN), ('tap 70 168', ESC), ('tap 152 168', DOWN), ('tap 104 168', PAGE_UP),
           ('tap 120 168', PAGE_DOWN), ('tap 90 100', PEN), ('key up', UP), ('key down', DOWN)]


TAPS = ['tap 80 60', 'tap 80 60 2', 'tap 90 100 0.05', 'tap 30 30 0.5', 'tap 150 140']
HELD = [('key up 1', UP), ('key down 1', DOWN), ('key confirm 1', 13)]


def run(work, name, steps, log=None):
    """The program NAME.c run in the probe through steps; its RAM (and the probe's output in log)."""
    code = lavac.compile_source(lavac.gb_text((HERE / f'{name}.c').read_bytes()), 'gp160', str(HERE))
    (work / f'{name}.lav').write_bytes(code)
    said = T.probe(f'{T.BOOT}install {T.ROOT}/build/lava/LAVA160.bin\nput LAVA {name}.lav DFF9 {work}/{name}.lav\n'
                   f'{T.START}run 24\nkey confirm\nrun 1\n{steps}dump {work}/{name}.ram\n')
    (work / f'{name}.log').write_text(said)
    if log is not None:
        log.append(said)
    return (work / f'{name}.ram').read_bytes()


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    ram = run(work, 'keyseq', ''.join(f'{t}\nrun 1\n' for t, _ in TOUCHES))
    changes = list(ram[0x2000:0x2000 + ram[0x2078]])
    keys = [k for k in changes if k]
    runs = [k for i, k in enumerate(keys) if i == 0 or k != keys[i - 1]]
    assert runs == [k for _, k in TOUCHES], f'keys in turn: {changes}'
    for k in (PAGE_UP, PAGE_DOWN):
        assert changes.count(k) == 1, f'strip key {k} more than once: {changes}'
    # (a touch on the strip after one on the screen read for a moment as the screen still held:
    # the system's pen flag comes before the new touch's place)
    assert changes.count(PEN) == 2, f'the screen once a tap, not again at the next touch: {changes}'
    assert changes.count(UP) == 2 and changes.count(DOWN) == 2, f'▲ ▼ and the dial once each: {changes}'
    print('strip keys, screen taps and the dial in turn: each its own key, a strip key once: pass')
    ram = run(work, 'pentap', ''.join(f'{t}\nrun 1\n' for t in TAPS))
    changes = list(ram[0x2000:0x2000 + ram[0x2078]])
    assert changes == [2, 1] * len(TAPS), f'pen down and up: {changes}'
    print('the pen polled without a pause: each tap down once: pass')
    ram = run(work, 'dialhold', ''.join(f'{t}\nrun 0.3\n' for t, _ in HELD))
    samples = list(ram[0x2000:0x2000 + 250])
    runs = []
    for k in samples:
        if runs and runs[-1][0] == k:
            runs[-1][1] += 1
        else:
            runs.append([k, 1])
    held = [(k, count) for k, count in runs if k]
    assert [k for k, _ in held] == [k for _, k in HELD], f'the dial in turn: {runs}'
    assert all(15 <= count <= 25 for _, count in held), f'each held about a second (20 readings): {runs}'
    print('the dial held up, down and pressed: down for as long as it is held: pass')
    said = []
    ram = run(work, 'powerkey', 'peek 2000 4\npower\nrun 2\ncpu\npower\nrun 3\ncpu\npeek 2000 4\nrun 2\npeek 2000 4\n', said)
    lines = said[0].split('\n')
    counts = [line for line in lines if line.startswith('2000:')]
    halted = [line.split('halted=')[1][0] for line in lines if 'halted=' in line]
    assert halted == ['1', '0'], f'off, then on: {halted}'
    assert counts[1] == counts[2] and counts[0] != counts[1], f'the program left: {counts}'
    print('the power key while a program asks for keys: off, and on again the program left: pass')


if __name__ == '__main__':
    main()
