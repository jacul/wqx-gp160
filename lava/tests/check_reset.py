"""A child must start with zero globals in RAMB, then restore its caller.

Usage: python3 -I lava/tests/check_reset.py NEW_SCRATCH_DIR
Uses the headless probe, without a live app or desktop.
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import lavac
import nc1020_try as T


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    parent = (b'void main(){int r,i;memset(0x4000,165,8192);'
              b'r=Exec("/LAVA/clean.lav",0,128);*0x2401=(r==0);'
              b'r=0;for(i=0;i<8192;i++)if(*(0x4000+i)!=165)r++;'
              b'*0x2402=(r==0);*0x2400=165;while(1){}}')
    child = (b'#begin 0x4000\nchar data[8192];\n#end\n'
             b'void main(){int i;for(i=0;i<8192;i++)if(data[i]!=0)exit(17);exit(0);}')
    for name, source in (('parent', parent), ('clean', child)):
        (work / f'{name}.lav').write_bytes(lavac.compile_source(source))
    commands = (f'{T.BOOT}install {T.ROOT}/build/lava/LAVA160.bin\n'
                f'put LAVA parent.lav DFF9 {work}/parent.lav\n'
                f'put LAVA clean.lav DFF9 {work}/clean.lav\n'
                f'{T.START}run 24\nkey confirm\nrun 300\ncpu\ndump {work}/reset.ram\n')
    (work / 'probe.log').write_text(T.probe(commands))
    ram = (work / 'reset.ram').read_bytes()
    assert ram[0x2400] == 165, 'parent did not resume'
    assert ram[0x2401] == 255, 'child inherited nonzero RAMB globals'
    assert ram[0x2402] == 255, 'caller RAMB was not restored'
    print('Exec child starts with zero RAMB globals; all caller RAMB bytes return intact: pass')


if __name__ == '__main__':
    main()
