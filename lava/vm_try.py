# Try LAVA programs on the GP160's own interpreter in the probe: install the interpreter
# (build/lava/LAVA160.bin, from make lava) and a program, start it, run the program, press the
# keys given, and save the screen and the RAM. With --reference, run the program the same way on
# the NC1020's interpreter as lava_port.py converts it, and compare the two text screens and,
# with --ram, a range of memory (hexadecimal, as 2000-3CFF).
# Usage: python3 vm_try.py OUTDIR [--reference LAVA.bin [--ram FROM-TO]] [--keys FILE] PROGRAM.lav...
#        (a PROGRAM.s is assembled with lavasm.py first, a PROGRAM.c compiled with lavac.py)
#
# Needs what tools/nc1020_try.py needs. Out come OUTDIR/NAME.png (and NAME-ref.png), all.png, and
# for each program the CPU's state at the end and, with --reference, whether the first 100 bytes
# of the text buffer (the NC1020's five rows) are the same.
import concurrent.futures
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import lava_port as L
import lavac
import lavasm
import nc1020_port as P
import nc1020_try as T

VM = f'{T.ROOT}/build/lava/LAVA160.bin'
KEYS = 'run 2\nsnap\n'
TEXT, TEXT_SHOWN = 0x02C0, 100


def run(out, stem, interpreter, program, keys, reference):
    """One run in the probe: its log, the RAM dumped into OUTDIR/STEM.ram."""
    pick = 'key down\nrun 1\nkey confirm\nrun 3\n' if reference else 'key confirm\nrun 3\n'
    return T.probe(f'load {out}/boot.state\ninstall {interpreter}\ninstall {program}\n{T.START}run 24\n'
                   f'{pick}{keys}cpu\ndump {out}/{stem}.ram\nsheet {out}/{stem}.png\n')


def differences(ours, theirs, start, most=12):
    """Where two dumps differ, 4 bytes at a time, as lines."""
    lines = []
    for at in range(0, len(ours), 4):
        if ours[at:at + 4] != theirs[at:at + 4]:
            if len(lines) == most:
                lines.append('      ...')
                break
            lines.append(f'      ${start + at:04X}: ours {ours[at:at + 4].hex(" ")}, theirs {theirs[at:at + 4].hex(" ")}')
    return lines


def try_one(out, key, path, keys, reference, ram):
    stem = os.path.splitext(os.path.basename(path))[0].replace(' ', '_')
    if path.endswith('.lav'):
        data = open(path, 'rb').read()
    elif path.endswith('.c'):
        data = lavac.compile_source(lavac.gb_text(open(path, 'rb').read()), 'gp160', os.path.dirname(os.path.abspath(path)))
    else:
        data = lavasm.assemble(open(path, encoding='utf-8').read())
    package = f'{out}/packages/{stem}.bin'
    open(package, 'wb').write(L.pack(key, 'LAVA', stem[:12] + '.lav', L.LAVA_TYPE, data))
    log = run(out, stem, VM, package, keys, False)
    lines = [line for line in log.split('\n') if line.startswith(('pc=', 'install: -', 'install: can'))]
    if reference:
        run(out, stem + '-ref', f'{out}/LAVA.bin', package, keys, True)
        dumps = [open(f'{out}/{s}.ram', 'rb').read() for s in (stem, stem + '-ref')]
        ours, theirs = (d[TEXT:TEXT + TEXT_SHOWN] for d in dumps)
        lines.append('text: the same as the NC1020 interpreter\'s' if ours == theirs else
                     f'text differs:\n      ours   {ours.decode("gb18030", "replace")!r}\n'
                     f'      theirs {theirs.decode("gb18030", "replace")!r}')
        if ram:
            first, last = ram
            found = differences(dumps[0][first:last + 1], dumps[1][first:last + 1], first)
            lines.append(f'RAM ${first:04X}-${last:04X}: ' + ('the same' if not found else 'differs'))
            lines += found
    return stem, '\n'.join(lines)


def main():
    args = sys.argv[1:]
    keys, reference, ram = KEYS, None, None
    while '--keys' in args:
        at = args.index('--keys'); keys = open(args[at + 1]).read(); del args[at:at + 2]
    while '--ram' in args:
        at = args.index('--ram'); ram = [int(x, 16) for x in args[at + 1].split('-')]; del args[at:at + 2]
    while '--reference' in args:
        at = args.index('--reference'); reference = args[at + 1]; del args[at:at + 2]
    if len(args) < 2:
        sys.exit('usage: vm_try.py OUTDIR [--reference LAVA.bin [--ram FROM-TO]] [--keys FILE] PROGRAM.lav...')
    out, programs = os.path.abspath(args[0]), [os.path.abspath(a) for a in args[1:]]
    if not os.path.exists(VM):
        sys.exit(f'{VM}: run make lava first')
    os.makedirs(f'{out}/packages', exist_ok=True)
    key = P.ggv_tables()
    if reference:
        done = subprocess.run([sys.executable, f'{T.ROOT}/lava/lava_port.py', reference, f'{out}/LAVA.bin'],
                              capture_output=True, text=True)
        if done.returncode:
            sys.exit(done.stdout + done.stderr)
    if not os.path.exists(f'{out}/boot.state'):
        T.probe(f'{T.BOOT}save {out}/boot.state\n')
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda path: try_one(out, key, path, keys, reference, ram), programs))
    for stem, lines in results:
        print(stem)
        for line in lines.split('\n'):
            print('    ' + line)
    sheets = [f'{out}/{s}.png' for stem, _ in results for s in (stem, stem + '-ref') if os.path.exists(f'{out}/{s}.png')]
    if sheets:
        T.stack(sheets, f'{out}/all.png')


if __name__ == '__main__':
    main()
