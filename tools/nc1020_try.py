# Try converted NC1020 games on the GP160: convert each package, install it on a booted GP160
# in the probe, start it, press some keys, and save what the screen showed.
# Usage: python3 nc1020_try.py OUTDIR [--gp160] [--keys FILE] PACKAGE.bin...
#
# Needs build/gp160-probe and, in firmware/, gp160.obj and gp160.obj.nor. Each
# package is converted with nc1020_port.py into OUTDIR, or with --gp160 installed as it is: a
# GP160 package, such as GGV's own GP160 version of the same game, to set beside the conversion.
# The GP160 is booted once to its main menu and kept in OUTDIR/boot.state. For each package the
# probe then opens 网络, the folder and the program, and runs the commands in FILE (the probe's:
# key, tap, run, snap, cpu and so on; a few keys and four pictures if none is given). The printed
# keys under the screen are taps at y 168: 跳出 at x 70, 输入 88, ⇞ 104, ⇟ 120, ▲ 136, ▼ 152. A
# converted game's buttons are four to a row from x 20 every 40, the last row at y 134, one
# before it at 118; "tap X Y 2" holds the pen for 2 s, "key up 2" the dial. Out come
# OUTDIR/NAME.png, the pictures side by side, and OUTDIR/all.png, every game's row at half size.
# Printed for each game: the converter's report, and the CPU's state wherever the commands ask
# (halted=1 means the GP160 switched itself off).
import concurrent.futures
import os
import struct
import subprocess
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBE = [f'{ROOT}/build/gp160-probe', f'{ROOT}/firmware/gp160.obj']
BOOT = f'flash {ROOT}/firmware/gp160.obj.nor\nrun 12\nkey cancel\nrun 10\ntap 80 80\nrun 2\n'
START = 'run 1\ntap 20 6\nrun 2\ntap 40 22\nrun 2\ntap 40 22\n'  # 网络, its folder, the program
KEYS = ('snap\ncpu\nkey confirm\nrun 3\nsnap\nkey down\nrun 1\nkey down\nrun 1\nkey confirm\nrun 3\nsnap\n'
        'tap 20 134\nrun 2\ntap 100 60\nrun 3\nsnap\ncpu\n')


def probe(commands):
    return subprocess.run(PROBE, input=commands, capture_output=True, text=True).stdout


def try_one(out, path, as_it_is, keys):
    name = os.path.splitext(os.path.basename(path))[0]
    package, report = path, ''
    if not as_it_is:
        package = f'{out}/{name}.bin'
        done = subprocess.run([sys.executable, f'{ROOT}/tools/nc1020_port.py', path, package],
                              capture_output=True, text=True)
        report = (done.stdout + done.stderr).strip()
        if done.returncode:
            return name, report, ''
    wait = 24 if os.path.getsize(path) > 9000 else 5  # a large program is moved into place first
    log = probe(f'load {out}/boot.state\ninstall {package}\n{START}run {wait}\n{keys}sheet {out}/{name}.png\n')
    return name, report, '\n'.join(line for line in log.split('\n') if line.startswith('pc='))


def rows_of(path):
    """A PNG's rows as grey bytes (the probe writes 8-bit RGB), and its width."""
    data, at, packed = open(path, 'rb').read(), 8, b''
    while at < len(data):
        length, kind = struct.unpack('>I4s', data[at:at + 8])
        if kind == b'IHDR':
            width, height, depth, colour = struct.unpack('>IIBB', data[at + 8:at + 18])
        elif kind == b'IDAT':
            packed += data[at + 8:at + 8 + length]
        at += 12 + length
    step = {0: 1, 2: 3, 6: 4}[colour]
    raw, stride, rows, before = zlib.decompress(packed), width * step, [], bytearray(width * step)
    for y in range(height):
        kind, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for x in range(stride):
            left, up, corner = (line[x - step] if x >= step else 0), before[x], (before[x - step] if x >= step else 0)
            nearest = min((left, up, corner), key=lambda v: abs(left + up - corner - v))
            line[x] = (line[x] + (0, left, up, (left + up) // 2, nearest)[kind]) & 0xFF
        rows.append(bytes(line[x + (1 if step >= 3 else 0)] for x in range(0, stride, step)))
        before = line
    return rows, width


def stack(paths, out):
    """Every picture at half size, one under another, as a grey PNG."""
    pictures = [rows_of(path) for path in paths]
    width = max(w for rows, w in pictures) // 2
    lines = []
    for rows, w in pictures:
        lines += [bytes(row[::2]).ljust(width, b'\xFF') for row in rows[::2]] + [bytes(width)]

    def chunk(kind, body):
        return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))
    open(out, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, len(lines), 8, 0, 0, 0, 0))
                          + chunk(b'IDAT', zlib.compress(b''.join(b'\0' + line for line in lines))) + chunk(b'IEND', b''))


def main():
    args = sys.argv[1:]
    as_it_is = '--gp160' in args
    keys = KEYS
    if '--keys' in args:
        keys = open(args[args.index('--keys') + 1]).read()
        del args[args.index('--keys'):args.index('--keys') + 2]
    args = [arg for arg in args if arg != '--gp160']
    if len(args) < 2:
        sys.exit('usage: nc1020_try.py OUTDIR [--gp160] [--keys FILE] PACKAGE.bin...')
    out, packages = os.path.abspath(args[0]), args[1:]
    os.makedirs(out, exist_ok=True)
    if not os.path.exists(f'{out}/boot.state'):
        probe(f'{BOOT}save {out}/boot.state\n')
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda path: try_one(out, path, as_it_is, keys), packages))
    for name, report, states in results:
        print(name)
        for line in (report + '\n' + states).strip().split('\n'):
            print('    ' + line)
    sheets = [f'{out}/{name}.png' for name, _, _ in results if os.path.exists(f'{out}/{name}.png')]
    if sheets:
        stack(sheets, f'{out}/all.png')


if __name__ == '__main__':
    main()
