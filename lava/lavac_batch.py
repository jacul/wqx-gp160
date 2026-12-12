# Compile many LAVA sources with lavac.py and compare each with the .lav of the same name beside
# it, where there is one: the same, the same but for the final FF that yan's older build added, or
# where they first differ (past the header's load page and the opening jump, which move with any
# difference in size), with the instructions around it. A folder stands for the sources in it
# and under it: the .txt and .c files with a main(.
# Usage: python3 lavac_batch.py [--table gp160|common|lavax35] [--out DIR] SOURCE|FOLDER...
#
# With --out, each program compiled goes into DIR (NAME.lav), and DIR/report.txt has a line for
# each source.
import collections
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lavac
import lavdis


def sources(paths):
    for p in paths:
        if not os.path.isdir(p):
            yield p
            continue
        for d, dirs, files in os.walk(p):
            dirs.sort()
            for f in sorted(files):
                if os.path.splitext(f)[1].lower() in ('.txt', '.c'):
                    q = os.path.join(d, f)
                    with open(q, 'rb') as fh:
                        if b'main(' in fh.read(1 << 20):
                            yield q


def beside(path):
    stem = os.path.splitext(path)[0]
    return next((stem + x for x in ('.lav', '.LAV', '.Lav') if os.path.exists(stem + x)), None)


def first_difference(got, want):
    """Where got first differs from want, past what moves with the code's size."""
    skip = set(range(5, 8))
    for at, n, text in lavdis.instructions(want):
        if want[at] == 0x3B:
            skip |= set(range(at + 1, at + 4))
            break
    n = min(len(got), len(want))
    return next((k for k in range(n) if got[k] != want[k] and k not in skip), n)


def around(data, k):
    lines = list(lavdis.instructions(data))
    at_k = next((i for i, (at, n, text) in enumerate(lines) if at + n > k), len(lines) - 1)
    return [f'    {at:06X}  {data[at:at + n][:8].hex(" "):24} {text}' for at, n, text in lines[max(0, at_k - 4):at_k + 3]]


def main():
    args = sys.argv[1:]
    table, out = 'gp160', None
    for flag in ('--table', '--out'):
        if flag in args:
            k = args.index(flag)
            if flag == '--table':
                table = args[k + 1]
            else:
                out = args[k + 1]
            del args[k:k + 2]
    if not args:
        sys.exit('usage: lavac_batch.py [--table gp160|common|lavax35] [--out DIR] SOURCE|FOLDER...')
    if out:
        os.makedirs(out, exist_ok=True)
    counts, errors, report, names = collections.Counter(), collections.Counter(), [], set()
    for path in sources(args):
        try:
            got = lavac.compile_source(open(path, 'rb').read(), table, os.path.dirname(os.path.abspath(path)))
        except (lavac.Error, OSError) as e:
            counts['error'] += 1
            errors[str(e)] += 1
            report.append(f'error      {path}: {e}')
            continue
        if out:
            stem = name = os.path.splitext(os.path.basename(path))[0]
            k = 2
            while name.lower() in names:
                name, k = f'{stem}{k}', k + 1
            names.add(name.lower())
            open(os.path.join(out, name + '.lav'), 'wb').write(got)
        lav = beside(path)
        if lav is None:
            counts['compiled'] += 1
            report.append(f'compiled   {path} ({len(got)} bytes)')
            continue
        want = open(lav, 'rb').read()
        if got == want or got + b'\xff' == want:
            counts['the same'] += 1
            report.append(f'the same   {path}')
            continue
        counts['different'] += 1
        k = first_difference(got, want)
        report.append(f'different  {path}: from {k:#x} (ours {len(got)} bytes, the .lav {len(want)})')
        report += ['  ours:'] + around(got, k) + ['  the .lav:'] + around(want, k)
    text = '\n'.join(report) + '\n'
    if out:
        open(os.path.join(out, 'report.txt'), 'w').write(text)
    print(text, end='')
    print(', '.join(f'{n} {what}' for what, n in counts.items()))
    for e, n in errors.most_common():
        print(f'{n:4}  {e}')


if __name__ == '__main__':
    main()
