"""Compare native drawing bytes with a pixel model through the headless probe.

Usage: python3 -I lava/tests/check_drawing.py NEW_SCRATCH_DIR
No live desktop or browser is used.
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import lavac
import nc1020_try as T


def picture_model(rows, x, y, width, height, data, mode=1):
    image = bytearray([0x5A] * (20 * rows))
    stride = (width + 7) // 8
    for py in range(height):
        for px in range(width):
            dx, dy = x + px, y + py
            if not (0 <= dx < 160 and 0 <= dy < rows):
                continue
            sx = width - 1 - px if mode & 32 else px
            bit = bool(data[py * stride + sx // 8] & (128 >> (sx % 8)))
            if mode & 8 or mode & 7 == 2:
                bit = not bit
            at, mask = dy * 20 + dx // 8, 128 >> (dx % 8)
            old = bool(image[at] & mask)
            op = mode & 7
            bit = (old or bit) if op == 3 else (old and bit) if op == 4 else (old != bit) if op == 5 else bit
            image[at] = (image[at] | mask) if bit else (image[at] & ~mask)
    return bytes(image)


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    (work / 'boot.log').write_text(T.probe(f'{T.BOOT}save {work}/boot.state\n'))

    def run(name, source):
        path = work / f'{name}.lav'
        path.write_bytes(lavac.compile_source(source.encode()))
        log = T.probe(f'load {work}/boot.state\ninstall {T.ROOT}/build/lava/LAVA160.bin\n'
                      f'put LAVA draw.lav DFF9 {path}\n{T.START}run 24\nkey confirm\nrun 4\n'
                      f'cpu\ndump {work}/{name}.ram\n')
        (work / f'{name}.log').write_text(log)
        ram = (work / f'{name}.ram').read_bytes()
        assert ram[0x2400] == 165, (name, 'program did not finish', log)
        return ram

    for rows in (80, 144):
        cases = [(addr, 248, 3, -5, rows - 2, 1) for addr in (0x2FF0, 0x3FF0, 0x5FF0)]
        cases += [(0x3FF0, 13, 5, 3, -2, mode) for mode in (2, 3, 4, 5, 33, 41)]
        cases += [(0x3FF0, 160, rows, 0, 0, 1)]
        for addr, width, height, x, y, mode in cases:
            data = bytes((i * 37 + 11) & 255 for i in range(((width + 7) // 8) * height))
            name = f'picture-{rows}-{addr:04x}-{width}-{mode}'
            source = (f'void main(){{int i;WholeScreen({int(rows == 144)});'
                      f'memset(_GBUF,90,{rows * 20});'
                      f'for(i=0;i<{len(data)};i++)*({addr}+i)=(i*37+11)&255;'
                      f'WriteBlock({x},{y},{width},{height},{mode},{addr});'
                      '*0x2400=165;while(1){}}')
            ram = run(name, source)
            expected = picture_model(rows, x, y, width, height, data, mode)
            actual = ram[0xCEC0:0xCEC0 + rows * 20]
            assert actual == expected, (name, [(i, a, b) for i, (a, b) in enumerate(zip(actual, expected)) if a != b][:12])
            print(f'{name}: pass', flush=True)

    for rows in (80, 144):
        for mode in (0, 1, 4, 5):
            name = f'xdraw-{rows}-{mode}'
            source = (f'void main(){{int i;WholeScreen({int(rows == 144)});'
                      f'for(i=0;i<{rows * 20};i++)*(_GBUF+i)=(i*37+11)&255;'
                      f'XDraw({mode});*0x2400=165;while(1){{}}}}')
            ram = run(name, source)
            original = bytes((i * 37 + 11) & 255 for i in range(rows * 20))
            expected = bytearray(rows * 20)
            for y in range(rows):
                for x in range(160):
                    sx, sy = ((x + 1, y) if mode == 0 else (x - 1, y) if mode == 1
                              else (159 - x, y) if mode == 4 else (x, rows - 1 - y))
                    if 0 <= sx < 160 and original[sy * 20 + sx // 8] & (128 >> (sx % 8)):
                        expected[y * 20 + x // 8] |= 128 >> (x % 8)
            assert ram[0xCEC0:0xCEC0 + rows * 20] == expected, name
            print(f'{name}: pass', flush=True)

    for rows in (80, 144):
        cases = [(-8, -1, 32, 4), (-1, rows - 2, 32, 4),
                 (256, 0, 32, 2), (-256, 0, 32, 2), (152, 0, 32, 2),
                 (0, 0, 160, rows), (32767, 0, 32, 2), (-32768, 0, 32, 2)]
        for index, (x, y, width, height) in enumerate(cases):
            dest = 0x3FF8 if index % 2 else 0x5FF8
            size = (width // 8) * height
            name = f'capture-{rows}-{index}'
            source = (f'void main(){{int i;WholeScreen({int(rows == 144)});'
                      f'for(i=0;i<{rows * 20};i++)*(_GBUF+i)=(i*37+11)&255;'
                      f'Refresh();GetBlock({x},{y},{width},{height},{64 if index % 2 else 0},{dest});'
                      f'memcpy(0x2800,{dest},{size});'
                      '*0x2400=165;while(1){}}')
            ram = run(name, source)
            expected = bytes(((sy * 20 + sx) * 37 + 11) & 255
                             if 0 <= sy < rows and 0 <= sx < 20 else 0
                             for sy in range(y, y + height)
                             for sx in range(x // 8, x // 8 + width // 8))
            assert ram[0x2800:0x2800 + size] == expected, name
            print(f'{name}: pass', flush=True)


if __name__ == '__main__':
    main()
