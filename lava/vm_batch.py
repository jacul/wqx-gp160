# Run many LAVA programs on the GP160's own interpreter and on the NC1020's converted one, with
# the same keys, and compare what they show: at each checkpoint of the keys, the program's 160 by
# 80 picture (the screen's rows 16-95) in the two. Each program goes into the folder LAVA (its
# name cut to the GP160's 16 bytes), and the files beside it that look like its data into
# LavaData, as lava_try.py puts them.
# Usage: python3 vm_batch.py OUTDIR LAVA.bin [--keys FILE] PROGRAM.lav...
#
# LAVA.bin is the NC1020 interpreter (converted into OUTDIR/LAVA.bin). The keys run after each
# program has started; "check" in them marks a checkpoint (the default presses Enter, taps ▲ on
# the strip, ← and → on the buttons, turns the dial, presses Enter again). Out come, for each
# program, OUTDIR/NAME.png: the picture at each checkpoint, ours on the left, the NC1020's on the
# right; and OUTDIR/report.txt, a line a program: the differing bytes at each checkpoint, and
# what stopped it if something did.
import concurrent.futures
import os
import struct
import subprocess
import sys
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import lava_port as L
import lava_try
import nc1020_port as P
import nc1020_try as T

VM = f'{T.ROOT}/build/lava/LAVA160.bin'
KEYS = ('run 2\ncheck\nkey confirm\nrun 2\ncheck\ntap 136 168\nrun 1\ntap 20 118\nrun 1\ncheck\n'
        'tap 60 118\nrun 1\nkey down\nrun 1\ncheck\nkey confirm\nrun 2\ncheck\n')
SCREEN, ROW = 0x1060, 20
PICTURE = slice(SCREEN + 16 * ROW, SCREEN + 96 * ROW)
TEXT = 0x02C0
STOPS = {'还没有这个函数'.encode('gb2312'): 'function', '不认识的指令'.encode('gb2312'): 'instruction'}


def run(out, stem, interpreter, packages, keys, reference):
    """One run: the RAM at each checkpoint into OUTDIR/STEM-K.ram, the screens into STEM.png."""
    pick = 'key down\nrun 1\nkey confirm\nrun 3\n' if reference else 'key confirm\nrun 3\n'
    k, body = 0, ''
    for line in keys.split('\n'):
        if line.strip() == 'check':
            body += f'dump {out}/{stem}-{k}.ram\nsnap\n'
            k += 1
        elif line.strip():
            body += line + '\n'
    installs = ''.join(f'install {p}\n' for p in packages)
    log = T.probe(f'load {out}/boot.state\ninstall {interpreter}\n{installs}{T.START}run 24\n{pick}{body}cpu\n')
    dumps = [open(f'{out}/{stem}-{i}.ram', 'rb').read() for i in range(k) if os.path.exists(f'{out}/{stem}-{i}.ram')]
    state = next((line for line in log.split('\n') if line.startswith('pc=')), '')
    return dumps, state


def data_beside(path):
    """Files next to a program that look like its data (as lava_try.py finds them, up to 1 MiB)."""
    folder = os.path.dirname(os.path.abspath(path))
    return [os.path.join(folder, f) for f in sorted(os.listdir(folder))
            if os.path.isfile(os.path.join(folder, f)) and os.path.splitext(f)[1].lower() not in lava_try.NOT_DATA
            and not f.startswith('.') and 8 <= os.path.getsize(os.path.join(folder, f)) <= 1 << 20]


def packages_for(out, key, path, stem):
    """The program's package, and its data's."""
    made = []
    for k, f in enumerate([path] + data_beside(path)):
        name = os.path.basename(f)
        if k == 0:                                      # a program's name made to fit
            while len(name.encode('gb18030', 'replace')) > 16:
                name = name[:-5] + '.lav'
        if len(name.encode('gb18030', 'replace')) > 16:
            continue                                    # a data file goes by its name
        package = f'{out}/packages/{stem}-{k}.bin'
        open(package, 'wb').write(L.pack(key, 'LAVA' if k == 0 else 'LavaData', name, L.LAVA_TYPE, open(f, 'rb').read()))
        made.append(package)
    return stem, made


def picture(pairs, path):
    """The programs' pictures, a row a checkpoint: ours, then theirs (dumps), as a grey PNG."""
    width, lines = 160 * 2 + 8, []
    for ours, theirs in pairs:
        for y in range(16, 96):
            line = bytearray()
            for dump in (ours, theirs):
                row = dump[SCREEN + y * ROW:SCREEN + (y + 1) * ROW]
                line += bytes(0x30 if row[x >> 3] & 0x80 >> (x & 7) else 0xC8 for x in range(160))
                line += b'\xFF' * 4
            lines.append(bytes(line))
        lines += [bytes(width)] * 2

    def chunk(kind, body):
        return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, len(lines), 8, 0, 0, 0, 0))
                           + chunk(b'IDAT', zlib.compress(b''.join(b'\0' + line for line in lines))) + chunk(b'IEND', b''))


def stopped(dump):
    """What our interpreter stopped with, from its text, or None."""
    text = dump[TEXT:TEXT + 40]
    for message, what in STOPS.items():
        if text.startswith(message):
            return f'{what} {text[20:22].decode("ascii", "replace")}'
    return None


def try_one(out, key, path, stem, keys):
    stem, packages = packages_for(out, key, path, stem)
    ours, state = run(out, stem, VM, packages, keys, False)
    theirs, ref_state = run(out, stem + '-ref', f'{out}/LAVA.bin', packages, keys, True)
    counts = [sum(a != b for a, b in zip(o[PICTURE], t[PICTURE])) for o, t in zip(ours, theirs)]
    picture(list(zip(ours, theirs)), f'{out}/{stem}.png')
    notes = []
    stop = next((s for s in map(stopped, ours) if s), None)
    if stop:
        notes.append('ours stopped: ' + stop)
    if 'halted=1' in state:
        notes.append('ours switched off')
    if 'halted=1' in ref_state:
        notes.append('theirs switched off')
    if any(b'NC1020' in t[TEXT:TEXT + 200] for t in theirs):
        notes.append('theirs: too large')               # the converted interpreter's own message
    return stem, counts, notes


def main():
    args = sys.argv[1:]
    keys = KEYS
    while '--keys' in args:
        at = args.index('--keys'); keys = open(args[at + 1]).read(); del args[at:at + 2]
    if len(args) < 3:
        sys.exit('usage: vm_batch.py OUTDIR LAVA.bin [--keys FILE] PROGRAM.lav...')
    out, reference, programs = os.path.abspath(args[0]), args[1], [os.path.abspath(a) for a in args[2:]]
    if not os.path.exists(VM):
        sys.exit(f'{VM}: run make lava first')
    os.makedirs(f'{out}/packages', exist_ok=True)
    key = P.ggv_tables()
    done = subprocess.run([sys.executable, f'{T.ROOT}/lava/lava_port.py', reference, f'{out}/LAVA.bin'],
                          capture_output=True, text=True)
    if done.returncode:
        sys.exit(done.stdout + done.stderr)
    if not os.path.exists(f'{out}/boot.state'):
        T.probe(f'{T.BOOT}save {out}/boot.state\n')
    stems, seen = [], {}
    for path in programs:       # a name for each; the same name twice (case aside, as the Mac's
        stem = os.path.splitext(os.path.basename(path))[0].replace(' ', '_')     # files) gets -2
        seen[stem.lower()] = seen.get(stem.lower(), 0) + 1
        stems.append(stem if seen[stem.lower()] == 1 else f'{stem}-{seen[stem.lower()]}')
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda job: try_one(out, key, job[0], job[1], keys), zip(programs, stems)))
    lines = [f'{stem}: ' + ' '.join(str(c) for c in counts) + ''.join(f'; {n}' for n in notes)
             for stem, counts, notes in sorted(results)]
    open(f'{out}/report.txt', 'w').write('\n'.join(lines) + '\n')
    print('\n'.join(lines))
    print(f'{sum(1 for _, c, n in results if not any(c) and not n)} of {len(results)} the same')


if __name__ == '__main__':
    main()
