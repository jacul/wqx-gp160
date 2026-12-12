"""Compare native lines with an integer Bresenham model, including signed 16-bit endpoints.

Usage: python3 -I lava/tests/check_lines.py NEW_SCRATCH_DIR
Uses only the headless probe.
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import lavac
import nc1020_try as T


def model(rows, x, y, end_x, end_y):
    image = bytearray(rows * 20)
    dx, dy = abs(end_x - x), -abs(end_y - y)
    sx, sy = (1 if x < end_x else -1), (1 if y < end_y else -1)
    error = dx + dy
    while True:
        if 0 <= x < 160 and 0 <= y < rows:
            image[y * 20 + x // 8] |= 128 >> (x % 8)
        if (x, y) == (end_x, end_y):
            return bytes(image)
        twice = error * 2
        if twice >= dy:
            error += dy
            x += sx
        if twice <= dx:
            error += dx
            y += sy


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    commands = f'{T.BOOT}save {work}/boot.state\n'
    cases = []
    endpoints = [(-30000, 30, 30000, 30), (80, -30000, 80, 30000),
                 (-32768, -32768, 32767, 32767), (-16000, -80, 16000, 80),
                 (-20, -3, 175, 146), (159, 143, 0, 0), (0, 0, 0, 0)]
    for rows in (80, 144):
        for index, ends in enumerate(endpoints):
            for reverse in (False, True):
                x, y, ex, ey = ends[2:] + ends[:2] if reverse else ends
                name = f'line-{rows}-{index}-{int(reverse)}'
                source = (f'void main(){{WholeScreen({int(rows == 144)});ClearScreen();'
                          f'Line({x},{y},{ex},{ey},65);*0x2400=165;while(1){{}}}}')
                path = work / f'{name}.lav'
                path.write_bytes(lavac.compile_source(source.encode()))
                commands += (f'load {work}/boot.state\ninstall {T.ROOT}/build/lava/LAVA160.bin\n'
                             f'put LAVA line.lav DFF9 {path}\n{T.START}run 24\nkey confirm\n'
                             f'run 15\ncpu\ndump {work}/{name}.ram\n')
                cases.append((name, rows, model(rows, x, y, ex, ey)))
    (work / 'probe.log').write_text(T.probe(commands))
    for name, rows, expected in cases:
        ram = (work / f'{name}.ram').read_bytes()
        assert ram[0x2400] == 165, (name, 'line did not finish')
        assert ram[0xCEC0:0xCEC0 + rows * 20] == expected, name
    print(f'signed endpoint direction, large errors and clipping in both screen sizes: {len(cases)} cases pass')


if __name__ == '__main__':
    main()
