# Run our compiler on the GP160 interpreter, then export and compare its output.
# Sources from other people are data only. Run this script with python3 -I.
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'tools'))
import lavac
import nc1020_try as T


def check(source, work, seconds=2400):
    work.mkdir(parents=True, exist_ok=False)
    raw = lavac.gb_text(source.read_bytes())
    expected = lavac.compile_source(raw, 'gp160', str(source.parent))
    code = lavac.compile_source(lavac.gb_text((HERE / 'lavac.c').read_bytes()), 'gp160', str(HERE))
    (work / 'lavac.lav').write_bytes(code)
    (work / 'source.txt').write_bytes(raw)
    (work / 'lavac.job').write_text('/src/x.txt\n/out/x.lav\n')
    # put creates a folder. Its marker must contain at least one byte.
    (work / 'marker').write_bytes(b'0')
    commands = (f'{T.BOOT}save {work}/boot.state\n'
                f'install {HERE.parent}/build/lava/LAVA160.bin\n'
                f'put LAVA lavac.lav DFF9 {work}/lavac.lav\n'
                f'put LAVA lavac.job DFF9 {work}/lavac.job\n'
                f'put src x.txt DFF9 {work}/source.txt\n'
                f'put out marker DFF9 {work}/marker\n')
    for k, header in enumerate(sorted(source.parent.iterdir())):
        if header.suffix.lower() == '.h' and header.is_file():
            local = work / f'header{k}'
            local.write_bytes(header.read_bytes())
            commands += f'put src {header.name} DFF9 {local}\n'
    commands += f'{T.START}run 24\nkey confirm\n'
    for elapsed in range(0, seconds, 20):
        commands += f'run {min(20, seconds-elapsed)}\ncpu\ndump {work}/at{elapsed}.ram\n'
    commands += f'save {work}/end.state\ndump {work}/end.ram\nexport {work}/export\n'
    log = T.probe(commands)
    (work / 'probe.log').write_text(log)
    output = work / 'export/out/x.lav'
    if not output.exists():
        ram = (work / 'end.ram').read_bytes()
        # A later idle power-off can clear the text. Keep the last useful diagnostic.
        for checkpoint in sorted(work.glob('at*.ram'), key=lambda p: int(p.stem[2:])):
            candidate = checkpoint.read_bytes()
            if candidate[0x2c0:0x360].strip(b'\0 '):
                ram = candidate
        raise RuntimeError(f'No output: {ram[0x2c0:0x360].decode("gb18030", "replace")!r}; see {work}/probe.log')
    actual = output.read_bytes()
    if actual != expected:
        first = next((k for k, (a, b) in enumerate(zip(actual, expected)) if a != b), min(len(actual), len(expected)))
        raise RuntimeError(f'Output differs at {first}: got {len(actual)}, expected {len(expected)} bytes; see {work}')
    print(f'{source}: GP160 output matches, {len(actual)} bytes')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('work', type=Path, help='new empty scratch directory')
    parser.add_argument('--seconds', type=int, default=2400, help='emulated runtime')
    args = parser.parse_args()
    check(args.source.resolve(), args.work.resolve(), args.seconds)


if __name__ == '__main__':
    main()
