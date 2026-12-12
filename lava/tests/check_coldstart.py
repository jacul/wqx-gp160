"""Files a LAVA program makes must outlast a cold start of the GP160.

The system's create call takes a flags byte at $1D19 (GGV's programs pass $61). The interpreter
left it as it was, the blocks of its files got a kind of no file in the flash's block table, and
starting from cold the system dropped them: the folder kept the name and size, the data was gone.
Here a program makes a folder and two files (coldstart.c); every block of theirs must be an
ordinary file's or folder's, and after starting from that flash they must all still be there.
Usage: python3 -I lava/tests/check_coldstart.py NEW_SCRATCH_DIR
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import lavac
import nc1020_try as T

FILE, FOLDER = 0xC2, 0x04


def table(flash):
    """The block table's tags: file number, state, piece, kind for each block in use."""
    def block(n):
        at = (n >> 3) * 0x8000 + ((n & 7) ^ 4) * 0x1000
        return flash[at:at + 0x1000]
    at = next(n for n in range(256) if block(n)[:10] == b'WQXFlashSX')
    tags = block(at)[16:16 + 1024]
    return {n: tuple(tags[n * 4:n * 4 + 4]) for n in range(256) if tags[n * 4 + 1] == 0x5E}


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    code = lavac.compile_source(lavac.gb_text((HERE / 'coldstart.c').read_bytes()), 'gp160', str(HERE))
    (work / 'coldstart.lav').write_bytes(code)
    log = T.probe(f'{T.BOOT}install {T.ROOT}/build/lava/LAVA160.bin\n'
                  f'put LAVA coldstart.lav DFF9 {work}/coldstart.lav\ndumpflash {work}/before.nor\n'
                  f'{T.START}run 24\nkey confirm\nrun 10\ndump {work}/coldstart.ram\n'
                  f'key cancel\nrun 3\nkey cancel\nrun 3\ndumpflash {work}/made.nor\n')
    log += T.probe(f'flash {work}/made.nor\nrun 12\nkey cancel\nrun 10\ndumpflash {work}/cold.nor\n')
    (work / 'probe.log').write_text(log)
    assert (work / 'coldstart.ram').read_bytes()[0x2400] == 0xA5, 'the program made its files'
    before, made, cold = (table((work / f'{n}.nor').read_bytes()) for n in ('before', 'made', 'cold'))
    old = {tag[0] for tag in before.values()}
    new = {n: tag for n, tag in made.items() if tag[0] not in old}
    assert len(new) >= 5, f'the folder and two files of 5000 bytes: {new}'
    odd = {n: tag for n, tag in new.items() if tag[3] not in (FILE, FOLDER)}
    assert not odd, f'blocks of a kind of no file: {odd}'
    print('a program\'s folder and files: ordinary blocks in the block table: pass')
    kept = sorted(tag for tag in cold.values() if tag[0] in {t[0] for t in new.values()})
    assert kept == sorted(new.values()), f'after a cold start: {kept} of {sorted(new.values())}'
    print('after a cold start: every block of them still there: pass')


if __name__ == '__main__':
    main()
