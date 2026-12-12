"""Check persistent input and ordinary GetWord on the real GP160 interpreter.

Usage: python3 -I lava/tests/check_input.py NEW_SCRATCH_DIR
Only our own fixtures run. Screen checks inspect the probe's saved RAM.
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import lavac
import nc1020_try as T

SCREEN = 0x1060
KEYBOARD = slice(SCREEN + 80 * 20, SCREEN + 144 * 20)
TOP = slice(SCREEN + 16 * 20, SCREEN + 48 * 20)


def ascii_case(work, whole, session):
    name = f'input-{whole}-{session}'
    source = (f'void main(){{int c;WholeScreen({whole});SetScreen(1);'
              f'TextOut(0,{100 if whole else 64},"MENU",1);Refresh();'
              f'memcpy(0x2600,{SCREEN + 80 * 20},1280);InputSession({session});'
              'ClearScreen();TextOut(0,0,"TYPE",1);Refresh();'
              'c=GetWord(0);*0x2400=1;*0x2401=c;Delay(1200);'
              'ClearScreen();TextOut(0,16,"CHANGED",1);Refresh();*0x2400=2;Delay(1200);'
              'c=GetWord(3);*0x2402=c;InputSession(0);*0x2400=3;getchar();}')
    (work / f'{name}.lav').write_bytes(lavac.compile_source(source.encode()))
    commands = (f'{T.BOOT}install {T.ROOT}/build/lava/LAVA160.bin\n'
                f'put LAVA {name}.lav DFF9 {work}/{name}.lav\n'
                f'{T.START}run 24\nkey confirm\nrun 3\n'
                f'dump {work}/{name}-before.ram\ntap 24 104\nrun 0.1\n'
                f'dump {work}/{name}-returned.ram\nrun 1.3\n'
                f'dump {work}/{name}-refresh.ram\nrun 2\n'
                f'dump {work}/{name}-waiting.ram\ntap 40 104\nrun 1\n'
                f'dump {work}/{name}-end.ram\n')
    (work / f'{name}.log').write_text(T.probe(commands))
    ram = {phase: (work / f'{name}-{phase}.ram').read_bytes()
           for phase in ('before', 'returned', 'refresh', 'waiting', 'end')}
    assert ram['returned'][0x2400:0x2402] == b'\x01q'
    assert ram['refresh'][0x2400:0x2402] == b'\x02q'
    assert ram['end'][0x2400:0x2403] == b'\x03qw'
    assert ram['refresh'][TOP] != ram['before'][TOP]
    for phase in ('returned', 'refresh', 'waiting'):
        equal = ram[phase][KEYBOARD] == ram['before'][KEYBOARD]
        assert equal == (session == 1 or phase == 'waiting'), (name, phase)
    assert ram['end'][KEYBOARD] != ram['before'][KEYBOARD]
    if session:
        assert ram['end'][KEYBOARD] == ram['end'][0x2600:0x2B00]
    print(f'{name}: character return, partial refresh, next character and close: pass', flush=True)


def chinese_case(work):
    source = ('void main(){long c;WholeScreen(1);SetScreen(1);'
              'TextOut(0,0,"PINYIN",1);Refresh();InputSession(1);'
              'c=GetWord(2);memcpy(0x2400,&c,4);Delay(1200);'
              'ClearScreen();TextOut(0,0,"AGAIN",1);Refresh();'
              'c=GetWord(3);memcpy(0x2404,&c,4);InputSession(0);getchar();}')
    (work / 'pinyin.lav').write_bytes(lavac.compile_source(source.encode()))
    # Compose ni, confirm the syllable, then tap its first candidate (你).
    compose = 'tap 126 136\nrun 0.2\ntap 126 104\nrun 0.2\nkey confirm\nrun 0.1\n'
    commands = (f'{T.BOOT}install {T.ROOT}/build/lava/LAVA160.bin\n'
                f'put LAVA pinyin.lav DFF9 {work}/pinyin.lav\n'
                f'{T.START}run 24\nkey confirm\nrun 3\n'
                f'dump {work}/pinyin-before.ram\n{compose}'
                f'dump {work}/pinyin-candidates.ram\ntap 20 72\nrun 0.1\n'
                f'dump {work}/pinyin-first.ram\nrun 2\n'
                f'dump {work}/pinyin-refresh.ram\n{compose}tap 20 72\nrun 1\n'
                f'dump {work}/pinyin-end.ram\n')
    (work / 'pinyin.log').write_text(T.probe(commands))
    ram = {phase: (work / f'pinyin-{phase}.ram').read_bytes()
           for phase in ('before', 'candidates', 'first', 'refresh', 'end')}
    character = '你'.encode('gb2312') + b'\0\0'
    assert ram['first'][0x2400:0x2404] == character
    assert ram['end'][0x2400:0x2408] == character * 2
    for phase in ('candidates', 'first', 'refresh'):
        assert ram[phase][KEYBOARD] == ram['before'][KEYBOARD], phase
    assert ram['end'][KEYBOARD] != ram['before'][KEYBOARD]
    print('pinyin composition, candidates, two complete GB2312 characters and close: pass', flush=True)


def exec_case(work):
    parent = ('void main(){long r;WholeScreen(1);InputSession(1);GetWord(0);'
              'r=Exec("/LAVA/child.lav",0,0);memcpy(0x2400,&r,4);Refresh();getchar();}')
    child = 'void main(){WholeScreen(1);InputSession(1);GetWord(0);exit(37);}'
    for name, source in (('parent', parent), ('child', child)):
        (work / f'{name}.lav').write_bytes(lavac.compile_source(source.encode()))
    commands = (f'{T.BOOT}install {T.ROOT}/build/lava/LAVA160.bin\n'
                f'put LAVA parent.lav DFF9 {work}/parent.lav\n'
                f'put LAVA child.lav DFF9 {work}/child.lav\n'
                f'{T.START}run 24\nkey confirm\nrun 4\ntap 24 104\nrun 12\n'
                f'tap 40 104\nrun 12\ndump {work}/exec.ram\n')
    (work / 'exec.log').write_text(T.probe(commands))
    ram = (work / 'exec.ram').read_bytes()
    assert ram[0x2400:0x2404] == b'\x25\0\0\0'
    assert ram[0x0806] == 0
    assert not any(ram[KEYBOARD])
    print('Exec and child exit close active sessions and preserve the return code: pass', flush=True)


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    for whole, session in ((1, 1), (0, 1), (1, 0)):
        ascii_case(work, whole, session)
    chinese_case(work)
    exec_case(work)


if __name__ == '__main__':
    main()
