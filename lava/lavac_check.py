# Compare the GP160 compiler with lavac.py, source by source, on the PC LAVA machine.
# Run with python3 -I when reading sources from other people. --preprocess compares only the compact line.
# Sources enter a fresh emulated file system as GB2312, with headers beside them.
import os
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lavac
import lavac_batch
import lavarun

HERE = os.path.dirname(os.path.abspath(__file__))
FAILED = '\n错误:'.encode('gb2312')


def main():
    args = sys.argv[1:]
    preprocessor = '--preprocess' in args
    if preprocessor:
        args.remove('--preprocess')
    quiet = '--quiet' in args
    if quiet:
        args.remove('--quiet')
    if not args:
        sys.exit('usage: lavac_check.py [--quiet] [--preprocess] SOURCE|FOLDER...')
    code = lavac.compile_source(lavac.gb_text(open(os.path.join(HERE, 'lavac.c'), 'rb').read()), 'gp160', HERE)
    work = tempfile.mkdtemp(prefix='lavac_check')
    same = refused = differ = steps = 0
    start = time.time()
    for path in lavac_batch.sources(args):
        raw = open(path, 'rb').read()
        folder = os.path.dirname(os.path.abspath(path))
        try:
            want = (lavac.preprocess(lavac.gb_text(raw), include=lambda f: open(os.path.join(folder, f), 'rb').read())
                    if preprocessor else lavac.compile_source(lavac.gb_text(raw), 'gp160', folder))
        except (lavac.Error, OSError, IndexError):
            want = None
        root = os.path.join(work, 'root')
        shutil.rmtree(root, ignore_errors=True)
        for d in ('LAVA', 'src', 'out'):
            os.makedirs(os.path.join(root, d))
        open(os.path.join(root, 'src', 'x.txt'), 'wb').write(lavac.gb_text(raw))
        for f in os.listdir(folder):
            if f.lower().endswith('.h') and os.path.isfile(os.path.join(folder, f)):
                shutil.copy(os.path.join(folder, f), os.path.join(root, 'src', f))
        output = 'x.i' if preprocessor else 'x.lav'
        open(os.path.join(root, 'LAVA', 'lavac.job'), 'w').write('/src/x.txt\n/out/' + output + '\n')
        m = lavarun.Machine(code, root, b'', quiet=True)
        stopped = m.run(most=500_000_000)
        steps += m.steps
        out = os.path.join(root, 'out', output)
        got = open(out, 'rb').read() if os.path.exists(out) else None
        failed = FAILED in m.printed or stopped
        said = m.printed.decode('gb18030', 'replace').strip().split('\n')[-1]
        if want is None and failed:
            refused += 1
        elif want is None:
            differ += 1
            print(f'only lavac.py refuses  {path}')
        elif failed:
            differ += 1
            print(f'only lavac.c refuses   {path}: {said} {stopped or ""}')
        elif got == want:
            same += 1
        else:
            differ += 1
            k = next((i for i in range(min(len(got or b''), len(want))) if got[i] != want[i]), min(len(got or b''), len(want)))
            print(f'different              {path}: from byte {k} (lavac.c {len(got or b'')} bytes, lavac.py {len(want)})')
            if not quiet:
                print(f'    lavac.c:  {(got or b'')[max(0, k - 40):k + 40]}')
                print(f'    lavac.py: {want[max(0, k - 40):k + 40]}')
    shutil.rmtree(work, ignore_errors=True)
    print(f'the same {same}, refused by both {refused}, different {differ}; '
          f'{steps} instructions, {time.time() - start:.0f} s')
    return 1 if differ else 0


if __name__ == '__main__':
    sys.exit(main())
