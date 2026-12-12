# Try LAVA programs on the GP160: convert the NC1020's LAVA interpreter, and for each program
# install the interpreter and the program on a booted GP160 in the probe, choose the program from
# the interpreter's list, press some keys, and save what the screen showed.
# Usage: python3 lava_try.py OUTDIR LAVA.bin [--keys FILE] [--data FILE]... PROGRAM.lav...
#
# Needs what tools/nc1020_try.py needs. LAVA.bin is the NC1020 interpreter (see lava_port.py); it is
# converted into OUTDIR/LAVA.bin. Each program goes into the folder LAVA, and into LavaData go
# the --data files and the files beside the program that look like its data (not .lav, .txt and
# the like), each as a package lava_port.py makes. The interpreter lists ".." first, so the
# program is one down. The commands in FILE run after that (a few keys and pictures if none is
# given); the interpreter's buttons are ← → 帮助 空格 at y 118 and F1-F4 at y 134, x 20 to 140
# every 40. Out come OUTDIR/NAME.png and OUTDIR/all.png, and for each program the CPU's state
# wherever the commands ask (halted=1: the GP160 switched itself off).
import concurrent.futures
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import lava_port as L
import nc1020_port as P
import nc1020_try as T

KEYS = ('snap\nkey confirm\nrun 2\nsnap\ntap 136 168\nrun 1\ntap 20 118\nrun 1\nsnap\ntap 60 118\nrun 1\n'
        'key down\nrun 1\nsnap\nkey confirm\nrun 2\nsnap\ncpu\n')
NOT_DATA = {'.lav', '.txt', '.doc', '.rar', '.zip', '.exe', '.htm', '.html', '.chm', '.jpg', '.gif', '.png',
            '.bmp', '.ini', '.db', '.c', '.h', '.bas', '.ebk', '.pac'}


def data_beside(path):
    """Files next to a program that look like its data."""
    folder = os.path.dirname(os.path.abspath(path))
    return [os.path.join(folder, f) for f in sorted(os.listdir(folder))
            if os.path.isfile(os.path.join(folder, f)) and os.path.splitext(f)[1].lower() not in NOT_DATA
            and not f.startswith('.') and 8 <= os.path.getsize(os.path.join(folder, f)) <= 200000]


def try_one(out, key, path, data, keys):
    stem = os.path.splitext(os.path.basename(path))[0].replace(' ', '_')  # the probe's words end at spaces
    installs = ''
    for k, f in enumerate([path] + data + data_beside(path)):
        name = os.path.basename(f)
        if len(name.encode('gb18030', 'replace')) > 16:
            continue
        package = f'{out}/packages/{stem}-{k}.bin'
        open(package, 'wb').write(L.pack(key, 'LAVA' if k == 0 else 'LavaData', name, L.LAVA_TYPE, open(f, 'rb').read()))
        installs += f'install {package}\n'
    log = T.probe(f'load {out}/boot.state\ninstall {out}/LAVA.bin\n{installs}{T.START}run 24\n'
                  f'key down\nrun 1\nkey confirm\nrun 3\n{keys}sheet {out}/{stem}.png\n')
    lines = [line for line in log.split('\n') if line.startswith(('pc=', 'install: -', 'install: can'))]
    return stem, '\n'.join(lines)


def main():
    args = sys.argv[1:]
    keys, data = KEYS, []
    while '--keys' in args:
        at = args.index('--keys'); keys = open(args[at + 1]).read(); del args[at:at + 2]
    while '--data' in args:
        at = args.index('--data'); data.append(os.path.abspath(args[at + 1])); del args[at:at + 2]
    if len(args) < 3:
        sys.exit('usage: lava_try.py OUTDIR LAVA.bin [--keys FILE] [--data FILE]... PROGRAM.lav...')
    out, interpreter, programs = os.path.abspath(args[0]), args[1], [os.path.abspath(a) for a in args[2:]]
    os.makedirs(f'{out}/packages', exist_ok=True)
    key = P.ggv_tables()
    done = subprocess.run([sys.executable, f'{T.ROOT}/lava/lava_port.py', interpreter, f'{out}/LAVA.bin'],
                          capture_output=True, text=True)
    print((done.stdout + done.stderr).strip())
    if done.returncode:
        sys.exit(1)
    if not os.path.exists(f'{out}/boot.state'):
        T.probe(f'{T.BOOT}save {out}/boot.state\n')
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda path: try_one(out, key, path, data, keys), programs))
    for stem, states in results:
        print(stem)
        for line in states.split('\n'):
            print('    ' + line)
    sheets = [f'{out}/{stem}.png' for stem, _ in results if os.path.exists(f'{out}/{stem}.png')]
    if sheets:
        T.stack(sheets, f'{out}/all.png')


if __name__ == '__main__':
    main()
