"""Compare handle and EOF rules on the PC machine and native interpreter. A file open once is
refused a second time however the path names it (., .. and from the top). FindFile's entry 0
is .., the files from 1, as many as GetFileNum counts.

Usage: python3 -I lava/tests/check_files.py NEW_SCRATCH_DIR
Uses the headless probe, without live desktop access.
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import lavac
import lavarun
import nc1020_try as T

SOURCE = b'''
void check(int ok,int n){if(!ok){*0x2401=n;*0x2400=165;while(1){}}}
char nm[48];
void main(){int a,b,c,n;
a=fopen("a.dat","w+");b=fopen("b.dat","w+");c=fopen("c.dat","w+");
check(a==128&&b==129&&c==130,1);check(!fopen("d.dat","w"),2);
check(putc(65,a)==65,3);check(putc(66,b)==66,4);check(putc(67,c)==67,5);
rewind(a);rewind(b);rewind(c);
check(getc(a)==65,6);check(getc(b)==66,7);check(getc(c)==67,8);
check(feof(a)&&feof(b)&&feof(c),9);fclose(b);
check(!fopen("a.dat","r"),10);check(!fopen("a.dat","w"),11);
check(!DeleteFile("a.dat"),12);check(ftell(a)==1,13);check(getc(a)==-1,14);
check(fseek(c,0,0)==0,15);check(getc(c)==67,16);fclose(c);fclose(a);
a=fopen("a.dat","r");check(a,17);check(getc(a)==65,18);fclose(a);
a=fopen("a.dat","r");check(a,19);check(!fopen("a.dat","r"),20);
check(!fopen("/LAVA/a.dat","r"),23);check(!fopen("./a.dat","rb"),24);check(MakeDir("sub"),25);
check(!fopen("sub/../a.dat","r"),26);check(!DeleteFile("/LAVA/sub/../a.dat"),27);
check(getc(a)==65,21);fclose(a);check(DeleteFile("a.dat"),22);
n=GetFileNum("");check(n>0,28);check(FindFile(0,1,nm)==1&&nm[0]==46&&nm[1]==46&&!nm[2],29);
check(FindFile(1,1,nm)==1&&nm[0]!=46,30);check(FindFile(n,3,nm)==1&&FindFile(n+1,3,nm)==0,31);
c=FindFile(0,3,nm);check((n>=2&&c==3)||(n<2&&c==n+1),32);check(nm[0]==46&&nm[16]!=46,33);
*0x2400=165;while(1){}}
'''


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    data = lavac.compile_source(SOURCE)
    (work / 'files.lav').write_bytes(data)
    # Run the native checks first: its firmware defines the open-file rules.
    commands = (f'{T.BOOT}install {T.ROOT}/build/lava/LAVA160.bin\n'
                f'put LAVA files.lav DFF9 {work}/files.lav\n'
                f'{T.START}run 24\nkey confirm\nrun 10\ncpu\ndump {work}/files.ram\n')
    (work / 'probe.log').write_text(T.probe(commands))
    ram = (work / 'files.ram').read_bytes()
    assert ram[0x2400:0x2402] == b'\xa5\0', ('native file check', ram[0x2401])
    root = work / 'pc'
    (root / 'LAVA').mkdir(parents=True)
    pc = lavarun.Machine(data, str(root), quiet=True)
    pc.run(most=200000)
    assert pc.mem[0x2400:0x2402] == b'\xa5\0', ('PC file check', pc.mem[0x2401])
    assert (root / 'LAVA/b.dat').read_bytes() == b'B'
    assert (root / 'LAVA/c.dat').read_bytes() == b'C'
    assert not (root / 'LAVA/a.dat').exists()
    assert not (root / 'LAVA/d.dat').exists()
    print('three independent handles, handle reuse, EOF, duplicate opens (by any path), deleting open files and FindFile agree: pass')


if __name__ == '__main__':
    main()
