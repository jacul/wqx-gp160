"""Reject overlong paths without opening or deleting a truncated name.

Usage: python3 -I lava/tests/check_paths.py NEW_SCRATCH_DIR
Tests the PC machine and native interpreter through the headless probe.
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import lavac
import lavarun
import nc1020_try as T


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    name = 'abcdefghijklmnop'
    long_path = './' * 24 + name  # 64 bytes, each component within the 16-byte limit
    exact_path = '/' + './' * 23 + name  # exactly 63 bytes
    source = f'''
void check(int ok,int n){{if(!ok){{*0x2401=n;*0x2400=165;while(1){{}}}}}}
void main(){{int f;
f=fopen("{name}","w");check(f,1);check(putc(65,f)==65,2);fclose(f);
check(!DeleteFile("{name}q"),3);
f=fopen("{name}","r");check(f,4);check(getc(f)==65,5);fclose(f);
check(!fopen("{name}q","w"),6);
check(!fopen("{long_path}","w"),7);
check(!DeleteFile("{long_path}"),8);
f=fopen("{name}","r");check(f,9);check(getc(f)==65,10);fclose(f);
check(MakeDir("1234567890123456"),11);check(ChDir("1234567890123456"),12);
check(ChDir(".."),13);check(!ChDir("12345678901234567"),14);
check(!MakeDir("12345678901234567"),15);
check(!ChDir("1234567890123456/{name}q"),20);
f=fopen("{name}","r");check(f,21);fclose(f);
f=fopen("{exact_path}","w");check(f,16);check(putc(66,f)==66,17);fclose(f);
f=fopen("{exact_path}","r");check(f,18);check(getc(f)==66,19);fclose(f);
*0x2400=165;while(1){{}}}}
'''
    data = lavac.compile_source(source.encode())
    (work / 'paths.lav').write_bytes(data)
    root = work / 'pc'
    (root / 'LAVA').mkdir(parents=True)
    pc = lavarun.Machine(data, str(root), quiet=True)
    pc.run(most=200000)
    assert pc.mem[0x2400:0x2402] == b'\xa5\0', ('PC path check', pc.mem[0x2401])
    commands = (f'{T.BOOT}install {T.ROOT}/build/lava/LAVA160.bin\n'
                f'put LAVA paths.lav DFF9 {work}/paths.lav\n'
                f'{T.START}run 24\nkey confirm\nrun 10\ncpu\ndump {work}/paths.ram\n')
    (work / 'probe.log').write_text(T.probe(commands))
    ram = (work / 'paths.ram').read_bytes()
    assert ram[0x2400:0x2402] == b'\xa5\0', ('native path check', ram[0x2401])
    print('16-byte names and 63-byte paths work; longer names and paths cannot alter existing files: pass')


if __name__ == '__main__':
    main()
