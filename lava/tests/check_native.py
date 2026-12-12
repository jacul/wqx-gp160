"""Our compiler and interpreter regressions in the headless GP160 probe.

Usage: python3 -I lava/tests/check_native.py NEW_SCRATCH_DIR
No desktop, app, browser, or outside program or script is used.
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import lavac
import lavasm
import nc1020_try as T


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    boot = T.probe(f'{T.BOOT}save {work}/boot.state\n')
    (work / 'boot.log').write_text(boot)

    def compile_file(source, name):
        data = lavac.compile_source(lavac.gb_text(source.read_bytes()), 'gp160', str(source.parent))
        (work / name).write_bytes(data)
        return data

    def run(name, data, seconds=10, extra='', keys=''):
        path = work / f'{name}.lav'
        path.write_bytes(data)
        commands = (f'load {work}/boot.state\ninstall {T.ROOT}/build/lava/LAVA160.bin\n'
                    f'put LAVA {name}.lav DFF9 {path}\n{extra}{T.START}run 24\nkey confirm\n'
                    f'run {seconds}\n{keys}cpu\ndump {work}/{name}.ram\nexport {work}/{name}-files\n')
        (work / f'{name}.log').write_text(T.probe(commands))
        return (work / f'{name}.ram').read_bytes()

    ram = run('edges', lavasm.assemble((HERE / 'bank_edges.s').read_text()))
    assert ram[0x2400:0x2418] == bytes.fromhex('78563412') * 6
    assert ram[0x2420:0x2428] == bytes.fromhex('feffffff') * 2
    print('scalar reads and writes across RAM banks: pass', flush=True)

    ram = run('seek', compile_file(HERE / 'seek.c', 'seek.lav'))
    assert ram[0x2400:0x2406] == b'\xff' * 6
    print('relative seeks and writes from RAMB over 64 bytes: pass', flush=True)
    crossing = (HERE / 'seek.c').read_bytes().replace(b'0x4100', b'0x3f00')
    ram = run('crossing', lavac.compile_source(crossing))
    assert ram[0x2400:0x2406] == b'\xff' * 6
    print('file reads and writes across a RAM bank edge: pass', flush=True)

    scan = (b'void main(){int k;'
            b'memcpy(0x3ffc,"abcdEFGH",9);memcpy(0x5ffc,"abcdEFGH",9);'
            b'if(AsciiRun(0x3ffc,20)!=8)exit(1);if(AsciiRun(0x5ffc,6)!=6)exit(2);'
            b'if(AsciiRun("abc",0)!=0)exit(3);if(AsciiRun("a\\tb",8)!=1)exit(4);'
            b'if(AsciiRun("a\\nb",8)!=1)exit(5);'
            b'*0x3fff=128;if(AsciiRun(0x3ffc,8)!=3)exit(6);'
            b'for(k=0;k<6;k++)*(0x2400+k)=255;}')
    ram = run('ascii', lavac.compile_source(scan))
    assert ram[0x2400:0x2406] == b'\xff' * 6
    print('AsciiRun bounds, controls, GB2312 and both RAM bank edges: pass', flush=True)

    compile_file(HERE / 'exec_child.c', 'child.lav')
    compile_file(HERE / 'exec_args.c', 'args.lav')
    ram = run('parent', compile_file(HERE / 'exec_parent.c', 'parent.lav'), seconds=180,
              extra=f'put LAVA child.lav DFF9 {work}/child.lav\nput LAVA args.lav DFF9 {work}/args.lav\n')
    assert ram[0x2400:0x2407] == b'\x25\xff\xff\xff\xff\x01\x02', ram[0x2400:0x2407].hex()
    print('Exec return status, caller RAM, missing file, nesting and bit 7: pass', flush=True)
    print('GetCommandLine: empty from the list, Exec\'s line with files open, cut to 255: pass', flush=True)

    hello = b'void main(){char fp;fp=fopen("/LavaData/ran.dat","w");fwrite("ran",1,3,fp);fclose(fp);printf("compiled here");getchar();}'
    (work / 'hello.txt').write_bytes(hello)
    code = compile_file(HERE.parent / 'lavac.c', 'compiler.lav')
    extra = f'put LavaData hello.txt DFF9 {work}/hello.txt\n'
    # FileList starts on ..; choose hello.txt, compile, then run the result and return.
    keys = ('key down\nkey confirm\nkey confirm\nrun 25\nkey confirm\nrun 12\nkey confirm\nrun 12\n'
            'key confirm\nrun 2\nkey cancel\nrun 2\n')
    run('compiler', code, seconds=2, extra=extra, keys=keys)
    files = work / 'compiler-files'
    assert (files / 'LAVA/hello.lav').read_bytes() == lavac.compile_source(hello)  # named after hello.txt
    assert (files / 'LavaData/ran.dat').read_bytes() == b'ran'
    print('source chooser, compilation, run and return: pass', flush=True)


if __name__ == '__main__':
    main()
