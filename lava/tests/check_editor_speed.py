"""Check editor buffering, retained drawing, and latency on the GP160 interpreter.

Run with python3 -I and a new scratch directory. All fixtures are our own.
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import lavac
import lavarun
import nc1020_try as T

PREFIX = lavac.gb_text((HERE.parent / 'lavaedit.c').read_bytes()).rsplit(b'void main()', 1)[0]


def buffer_test(work):
    root = work / 'model'
    (root / 'LAVA').mkdir(parents=True)
    (root / 'LavaData').mkdir()
    path = root / 'LavaData/x.c'
    original = b'first\r\nlast\r\n'
    path.write_bytes(original)
    body = ('void main(){int k;strcpy(path,"/LavaData/x.c");open_text(0);detect_eol();move_cursor(7);'
            'for(k=0;k<2300;k++){insert_code(65+k%26);'
            'if(k%100==0){invalidate();if(byte_at(cursor-1)!=65+k%26)exit(1);}}'
            'undo_edit();undo_edit();if(save_text()==0)exit(2);close_text();}')
    machine = lavarun.Machine(lavac.compile_source(PREFIX + body.encode()), str(root), b'', quiet=True)
    assert not machine.run(most=4_000_000)
    assert machine.exit_code == 0, machine.exit_code
    assert path.read_bytes() == original[:7] + bytes(65 + k % 26 for k in range(2300)) + original[7:]
    print('two insertion-buffer flushes, cache refill, undo, redo and save: pass', flush=True)

    # A full cache must drop its tail during insertion, without rereading flash on every key.
    path.write_bytes(b'void main()\n{\n  printf("hello");\n}\n' + b'// padding\n' * 9000)
    body = ('void main(){int k;strcpy(path,"/LavaData/x.c");open_text(0);detect_eol();'
            'move_cursor(5);input_mode=1;paint();Getms();'
            'for(k=0;k<8;k++)type_code(65+k);Getms();}')
    machine = lavarun.Machine(lavac.compile_source(PREFIX + body.encode()), str(root), b'', quiet=True)
    reads = []
    calls = 0
    fread = machine.fn_fread

    def count_read(*args):
        nonlocal calls
        calls += 1
        return fread(*args)

    def checkpoint():
        reads.append((calls, machine.steps))
        return 0

    machine.fn_fread = count_read
    machine.fn_Getms = checkpoint
    assert not machine.run(most=100_000)
    assert reads[0][0] == reads[1][0], reads
    assert (reads[1][1] - reads[0][1]) / 8 < 1100, reads
    assert (root / 'LAVA/edit.add').read_bytes() == b''
    print('typing in a 97 KiB source: no flash reads or writes after the first frame: pass', flush=True)


def native_tests(work):
    # Compare every incremental frame with a fresh full redraw, including shared GB2312 lead bytes.
    text = 'void main()\r\n{\r\n\tprintf("Hello, world");\r\n  中文中文\r\n}\r\n'.encode('gb2312')
    (work / 'x.c').write_bytes(text + b'// padding\r\n' * 200)
    operations = ['move_cursor(31);insert_code(88);', 'insert_code(89);', 'backspace();',
                  'newline();', 'undo_edit();', 'undo_edit();', 'jump_line(4);',
                  'insert_code(0xD0D6);', 'backspace();', 'move_cursor(0);delete_next();',
                  'move_cursor(size);insert_code(90);', 'page(0);', 'vertical(1);', 'vertical(0);',
                  'move_cursor(1);mark_text();move_cursor(5);', 'move_cursor(30);',
                  'input_mode=0;', 'input_mode=1;', 'copy_selected();',
                  'jump_line(5);mark_text();line_end();', 'mark_text();']
    body = 'void main(){long sum;int k,t;char fp;WholeScreen(1);SetScreen(1);'
    body += 'strcpy(path,"/LavaData/x.c");if(open_text(0)==0)exit(1);detect_eol();input_mode=1;paint();'
    for k, op in enumerate(operations):
        body += op + 'paint();memcpy(0x6000,0x6ec0,1280);sum=Crc16(0x6ec0,1280);screen_valid=0;memset(render_valid,0,ROWS);paint();'
        body += f'if(sum!=Crc16(0x6ec0,1280))exit({k + 10});'
    body += 'if(save_text()==0)exit(2);close_text();'
    # A short source makes the steady typing cost easy to reproduce.
    body += 'if(open_text(0)==0)exit(3);move_cursor(5);input_mode=1;paint();'
    body += 'for(k=0;k<8;k++){t=Getms();type_code(65+k);input[k]=(Getms()-t)&255;}'
    body += 'close_text();fp=fopen("/LavaData/ticks.dat","w");fwrite(input,1,8,fp);fclose(fp);}'
    helper = b'void fail_test(int n){char fp;close_text();fp=fopen("/LavaData/fail.dat","w");putc(n,fp);fclose(fp);fp=fopen("/LavaData/inc.dat","w");fwrite(0x6000,1,1280,fp);fclose(fp);fp=fopen("/LavaData/full.dat","w");fwrite(0x6ec0,1,1280,fp);fclose(fp);exit(n);}'
    code = lavac.compile_source(PREFIX + helper + body.replace('exit(', 'fail_test(').encode())
    (work / 'speed.lav').write_bytes(code)
    commands = (f'{T.BOOT}install {T.ROOT}/build/lava/LAVA160.bin\n'
                f'put LAVA speed.lav DFF9 {work}/speed.lav\nput LavaData x.c DFF9 {work}/x.c\n'
                f'{T.START}run 24\nkey confirm\nrun 180\ncpu\ndump {work}/end.ram\n'
                f'export {work}/files\n')
    (work / 'probe.log').write_text(T.probe(commands))
    failure = work / 'files/LavaData/fail.dat'
    assert not failure.exists(), list(failure.read_bytes()) if failure.exists() else ''
    ticks = (work / 'files/LavaData/ticks.dat').read_bytes()
    assert len(ticks) == 8
    assert ticks[0] < 115, ticks  # The first key initializes the insertion range.
    assert max(ticks[1:]) <= 25, ticks  # Consecutive keys stay below 100 ms (256 ticks/second).
    print('incremental frames equal full redraws after edits, undo, wrapping and movement: pass', flush=True)
    print('GP160 insert + paint, milliseconds: ' + ', '.join(str(round(t * 1000 / 256)) for t in ticks), flush=True)

    # Exercise the complete keyboard loop without extra delays between taps.
    (work / 'editor.lav').write_bytes(lavac.compile_source(lavac.gb_text((HERE.parent / 'lavaedit.c').read_bytes())))
    (work / 'edit.job').write_bytes(b'/LavaData/x.c\n')
    commands = (f'{T.BOOT}install {T.ROOT}/build/lava/LAVA160.bin\n'
                f'put LAVA editor.lav DFF9 {work}/editor.lav\n'
                f'put LAVA edit.job DFF9 {work}/edit.job\n'
                f'put LavaData x.c DFF9 {work}/x.c\n'
                f'{T.START}run 24\nkey confirm\nrun 4\nkey confirm\nrun 5\n')
    for x in [24, 40] * 4:
        commands += f'tap {x} 104 0.08\n'
    commands += (f'key cancel\nrun 2\ntap 12 136\nrun 10\nkey cancel\nrun 2\n'
                 f'export {work}/keyboard-files\n')
    (work / 'keyboard.log').write_text(T.probe(commands))
    assert (work / 'keyboard-files/LavaData/x.c').read_bytes() == b'qwqwqwqw' + (work / 'x.c').read_bytes()
    print('eight native keyboard taps at 480 ms intervals: no lost characters: pass', flush=True)



def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    buffer_test(work)
    native_tests(work)


if __name__ == '__main__':
    main()
