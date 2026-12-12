"""Compare the typing shortcut with general edits, including native pixels and input timing.

Use python3 -I and a new scratch directory. Only project fixtures run.
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import lavac
import lavarun
import nc1020_try as T

SOURCE = HERE.parent / 'lavaedit.c'
PREFIX = lavac.gb_text(SOURCE.read_bytes()).rsplit(b'void main()', 1)[0]


def model_tests(work):
    actions = []
    for k in range(1200):
        if k % 37 == 0:
            actions.append('newline();paint();')
        if k % 83 == 0:
            actions += ['undo_edit();paint();', 'undo_edit();paint();']
        if k % 79 == 0:
            actions += ['move_cursor(backward(cursor));paint();', 'move_cursor(forward(cursor));paint();']
        if k % 71 == 0:
            actions.append('mark_text();move_cursor(backward(cursor));paint();')
        c = 0xD0D6 if k % 11 == 0 else 9 if k % 41 == 0 else 65 + k % 26
        actions.append(f'TYPE({c});Getms();')
    checkpoints = []
    for fast in (False, True):
        root = work / ('fast' if fast else 'general')
        (root / 'LAVA').mkdir(parents=True)
        (root / 'LavaData').mkdir()
        (root / 'LavaData/x.c').write_bytes(b'  original\r\nnext\r\n' + b'// padding\r\n' * 200)
        calls = ''.join(actions)
        if fast:
            calls = calls.replace('TYPE(', 'type_code(')
        else:
            calls = calls.replace('TYPE(', 'message[0]=0;insert_code(').replace(');Getms();', ');paint();Getms();')
        body = ('void main(){strcpy(path,"/LavaData/x.c");open_text(0);detect_eol();input_mode=1;'
                'move_cursor(5);paint();' + calls + 'save_text();close_text();}')
        c = lavac.Compiler(lavac.preprocess(PREFIX + body.encode()), lavac.function_table('gp160'))
        code = c.compile()
        assert c.add[0] <= 0x4D84, hex(c.add[0])  # Do not increase globals over the feature build.
        m = lavarun.Machine(code, str(root), b'', quiet=True)
        states = []

        def read(name, size=4):
            return m.load(c.globals[name.encode()].v, size)

        def checkpoint():
            count = read('piece_count', 2)
            base = (root / 'LAVA/edit.base').read_bytes()
            add = (root / 'LAVA/edit.add').read_bytes() + bytes(
                m.mem[c.globals[b'pending'].v:c.globals[b'pending'].v + read('pending_count', 2)])
            text = []
            at = c.globals[b'pieces'].v
            for k in range(count):
                start, length = m.load(at + k * 9, 4), m.load(at + k * 9 + 4, 4)
                data = add if m.load(at + k * 9 + 8, 1) else base
                text.append(data[start:start + length])
            states.append((b''.join(text), read('cursor'), read('line_number'), read('undo_cursor'),
                           read('undo_line'), read('selecting', 2)))
            return 0

        m.fn_Getms = checkpoint
        assert not m.run(most=12_000_000), m.printed
        assert m.exit_code == 0
        checkpoints.append(states)
    assert checkpoints[0] == checkpoints[1], next(
        (k for k, (a, b) in enumerate(zip(*checkpoints)) if a != b), 'length')
    print('1200 typing edits equal the general path: GB2312, tabs, wrapping, movement, selection, undo and flushes: pass', flush=True)


def native_tests(work):
    out = work / 'native'
    out.mkdir()
    original = b'void main()\r\n{\r\n    printf("Hello, world\\n");\r\n    getchar();\r\n}\r\n'
    (out / 'x.c').write_bytes(original + b'// padding\r\n' * 200)
    # The first key sets up an insertion range. The second must use the shortcut.
    body = ('void main(){long sum;int k;char fp;WholeScreen(1);SetScreen(1);'
            'strcpy(path,"/LavaData/x.c");open_text(0);detect_eol();input_mode=1;move_cursor(5);paint();'
            'type_code(88);if(fast_insert(89)==0)exit(2);')
    actions = ['type_code(90);', 'type_code(0xD0D6);', 'type_code(81);', 'undo_edit();paint();',
               'undo_edit();paint();', 'type_code(9);', 'type_code(82);',
               'mark_text();move_cursor(backward(cursor));paint();type_code(83);']
    actions += ['type_code(65);'] * 32
    for k, action in enumerate(actions):
        body += action + 'sum=Crc16(0x6ec0,1280);screen_valid=0;memset(render_valid,0,ROWS);paint();'
        body += f'if(sum!=Crc16(0x6ec0,1280))exit({k + 10});'
    body += 'save_text();close_text();fp=fopen("/LavaData/done.dat","w");putc(1,fp);fclose(fp);}'
    (out / 'typing.lav').write_bytes(lavac.compile_source(PREFIX + body.encode()))
    start = (f'{T.BOOT}install {T.ROOT}/build/lava/LAVA160.bin\n'
             f'put LAVA typing.lav DFF9 {out}/typing.lav\nput LavaData x.c DFF9 {out}/x.c\n')
    log = T.probe(start + f'{T.START}run 24\nkey confirm\nrun 100\nexport {out}/frames\n')
    (out / 'frames.log').write_text(log)
    assert (out / 'frames/LavaData/done.dat').read_bytes() == b'\x01'
    print('native shortcut pixels equal full redraws through Chinese text, tabs, wrap and undo: pass', flush=True)

    (out / 'editor.lav').write_bytes(lavac.compile_source(lavac.gb_text(SOURCE.read_bytes())))
    (out / 'edit.job').write_bytes(b'/LavaData/x.c\n')
    commands = (f'{T.BOOT}install {T.ROOT}/build/lava/LAVA160.bin\n'
                f'put LAVA editor.lav DFF9 {out}/editor.lav\nput LAVA edit.job DFF9 {out}/edit.job\n'
                f'put LavaData x.c DFF9 {out}/x.c\n{T.START}run 24\nkey confirm\nrun 4\n'
                'key confirm\nrun 5\ntap 24 104\n')
    for x in [40, 24] * 4:
        commands += f'pen 1 {x} 104\nrun 0.08\npen 0 {x} 104\nrun 0.12\n'
    commands += (f'key cancel\nrun 2\ntap 12 136\nrun 10\nkey cancel\nrun 2\n'
                 f'export {out}/keys\n')
    (out / 'keys.log').write_text(T.probe(commands))
    assert (out / 'keys/LavaData/x.c').read_bytes() == b'qwqwqwqwq' + (out / 'x.c').read_bytes()
    print('eight native keyboard taps at 200 ms intervals after the initial key: no losses: pass', flush=True)


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    model_tests(work)
    native_tests(work)


if __name__ == '__main__':
    main()
