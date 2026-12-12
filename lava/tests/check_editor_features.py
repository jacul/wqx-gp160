"""Check lightweight editor commands in the model and on the GP160 interpreter.

Use python3 -I and a new scratch directory. All fixtures belong to this project.
"""
from pathlib import Path
import sys
import random

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import lavac
import lavarun
import nc1020_try as T

SOURCE = HERE.parent / 'lavaedit.c'
PREFIX = lavac.gb_text(SOURCE.read_bytes()).rsplit(b'void main()', 1)[0]


def model_tests(work):
    def run(name, raw, calls, expected, words=(), keys=b'', target=None, save_final=True, fault=None):
        root = work / name
        (root / 'LAVA').mkdir(parents=True)
        (root / 'LavaData').mkdir()
        (root / 'LavaData/x.c').write_bytes(raw)
        if target is not None:
            (root / 'LavaData/y.c').write_bytes(target)
        body = ('void main(){strcpy(path,"/LavaData/x.c");if(open_text(0)==0)exit(1);detect_eol();'
                + calls + ('if(save_text()==0)exit(2);' if save_final else '') + 'close_text();}')
        m = lavarun.Machine(lavac.compile_source(PREFIX + body.encode()), str(root), keys, quiet=True)
        queue = iter(words)
        m.fn_GetWord = lambda mode: next(queue)
        if fault:
            read, write = m.fn_fread, m.fn_fwrite

            def faulty_read(at, size, count, h):
                if fault == 'read' and Path(m.files.open[h][0]).name == 'edit.replace':
                    return 0
                return read(at, size, count, h)

            def faulty_write(at, size, count, h):
                if fault == 'write' and Path(m.files.open[h][0]).name == 'edit.replace':
                    return 0
                return write(at, size, count, h)

            m.fn_fread, m.fn_fwrite = faulty_read, faulty_write
        assert not m.run(most=30_000_000), (name, m.printed)
        assert m.exit_code == 0, (name, m.exit_code)
        assert (root / 'LavaData/x.c').read_bytes() == expected, name
        return root

    raw = b'ab\r\n' * 23000
    root = run('large-clip', raw,
               'move_cursor(1);mark_text();move_cursor(88000);if(copy_selected()==0)exit(3);'
               'if(clip_count!=1 || add_size!=0)exit(4);move_cursor(size);paste_text();'
               'undo_edit();undo_edit();if(add_size!=0)exit(5);', raw + raw[1:88000])
    assert (root / 'LAVA/edit.add').read_bytes() == b''
    print('88 KB clipboard uses ranges, with no insertion-log growth: pass', flush=True)

    run('select-all', b'ab\r\ncd\r\n',
        'move_cursor(3);select_all();if(cursor!=0 || anchor!=size || line_number!=1)exit(3);'
        'insert_code(88);undo_edit();', b'ab\r\ncd\r\n')

    raw = b'ab\r\ncd\r\n'
    clip = b'bXY\r\n'
    run('borrowed-clip', raw,
        'move_cursor(2);replace(2,0,"XY",2);move_cursor(1);mark_text();move_cursor(6);'
        'copy_selected();if(clip_count!=3)exit(3);if(save_text()==0)exit(4);'
        'undo_edit();move_cursor(size);paste_text();', raw + clip)
    print('clipboard keeps base and inserted ranges across save, reopen and undo: pass', flush=True)

    raw = 'a中文\r\n\tend\r\n'.encode('gb2312')
    run('selected-edit', raw,
        'move_cursor(1);mark_text();move_cursor(5);insert_code(0xD0D6);undo_edit();'
        'move_cursor(0);mark_text();move_cursor(7);cut_selected();'
        'move_cursor(0);paste_text();move_cursor(1);mark_text();move_cursor(5);backspace();',
        b'a\r\n\tend\r\n')
    print('selected typing, cut, paste and deletion preserve GB2312 and CRLF units: pass', flush=True)

    run('search', b'abc abcabc',
        'strcpy(pattern,"abc");find_next(1);if(anchor!=0 || cursor!=3)exit(3);'
        'find_next(0);if(anchor!=4 || cursor!=7)exit(4);'
        'find_next(0);if(anchor!=7 || cursor!=10)exit(5);'
        'find_next(0);if(anchor!=0 || cursor!=3)exit(6);'
        'line_end();if(cursor!=size)exit(7);line_home();if(cursor!=0)exit(8);', b'abc abcabc')
    raw = b'x' * 1023 + b'needle\r\nend'
    run('search-boundary', raw, 'strcpy(pattern,"needle");if(find_from(0,size)!=1023)exit(3);', raw)
    run('search-gb-boundary', '中中'.encode('gb2312'),
        'pattern[0]=208;pattern[1]=214;pattern[2]=0;if(find_from(0,size)!=-1)exit(3);',
        '中中'.encode('gb2312'))
    run('search-crlf-boundary', b'a\r\nb',
        'pattern[0]=10;pattern[1]=0;if(find_from(0,size)!=-1)exit(3);', b'a\r\nb')

    rng = random.Random(160)
    units = [rng.choice([b'a', b'b', b'c', b'\r\n', '中'.encode('gb2312'), '文'.encode('gb2312')])
             for _ in range(1800)]
    raw = b''.join(units)
    bounds = [0]
    for unit in units:
        bounds.append(bounds[-1] + len(unit))
    valid = set(bounds)
    calls = ''
    for k in range(32):
        at = rng.randrange(len(units) - 5)
        pattern = b''.join(units[at:at + rng.randrange(1, 6)])
        start = bounds[rng.randrange(len(units))]
        expected = raw.find(pattern, start)
        while expected >= 0 and expected not in valid:
            expected = raw.find(pattern, expected + 1)
        calls += ''.join(f'pattern[{i}]={c};' for i, c in enumerate(pattern))
        calls += f'pattern[{len(pattern)}]=0;if(find_from({start},size)!={expected})exit({k + 10});'
    run('search-random', raw, calls, raw)
    print('find-next wraps, crosses cache boundaries, and selects complete matches: pass', flush=True)

    raw = b'foo x foo\r\n' * 200
    run('replace-all', raw,
        'strcpy(pattern,"foo");strcpy(replacement,"foobar");'
        'if(replace_all()!=400)exit(3);undo_edit();undo_edit();', raw.replace(b'foo', b'foobar'))
    run('replace-delete', b'foo' * 400,
        'strcpy(pattern,"foo");replacement[0]=0;if(replace_all()!=400)exit(3);'
        'undo_edit();undo_edit();', b'')
    run('replace-none', b'abc', 'strcpy(pattern,"z");strcpy(replacement,"q");'
        'if(replace_all()!=0 || revision!=0 || undo_valid)exit(3);', b'abc')
    for fault in ('read', 'write'):
        run('replace-fault-' + fault, b'foo ' * 100,
            'strcpy(pattern,"foo");strcpy(replacement,"longer");'
            'if(replace_all()!=-1 || revision!=0 || undo_valid)exit(3);', b'foo ' * 100, fault=fault)
    print('replace-all streams output and keeps whole-operation undo/redo: pass', flush=True)

    # The native input function has a deterministic text queue here; filesystem behavior stays real in the model.
    path = b'/LavaData/x.c'
    words = [8] * len(path) + list(b'/LavaData/y.c') + [13]
    root = run('save-as', b'original', 'insert_code(88);save_as();', b'original', words,
               keys=b'\r', target=b'old target', save_final=False)
    assert (root / 'LavaData/y.c').read_bytes() == b'Xoriginal'
    assert (root / 'LAVA/edit.bak').read_bytes() == b'old target'
    root = run('save-as-cancel', b'original', 'save_as();', b'original', words,
               keys=b'\x1b', target=b'old target', save_final=False)
    assert (root / 'LavaData/y.c').read_bytes() == b'old target'
    print('Save As preserves the original, confirms overwrite, backs up, and cancels: pass', flush=True)


def native_tests(work):
    out = work / 'native'
    out.mkdir()
    (out / 'x.c').write_bytes(b'abcdefgh\r\nnext\r\n')
    (out / 'edit.job').write_bytes(b'/LavaData/x.c\n')
    (out / 'editor.lav').write_bytes(lavac.compile_source(lavac.gb_text(SOURCE.read_bytes())))
    start = (f'{T.BOOT}install {T.ROOT}/build/lava/LAVA160.bin\n'
             f'put LAVA editor.lav DFF9 {out}/editor.lav\n'
             f'put LAVA edit.job DFF9 {out}/edit.job\n'
             f'put LavaData x.c DFF9 {out}/x.c\n{T.START}run 24\nkey confirm\nrun 4\n')
    # More -> Mark, tap column 4, More -> Copy, tap column 8, More -> Paste.
    commands = start + ('tap 112 136\nrun 2\ntap 20 20\nrun 1\ntap 24 18\nrun 1\n'
                        'tap 112 136\nrun 2\ntap 20 40\nrun 1\ntap 48 18\nrun 1\n'
                        'tap 112 136\nrun 2\ntap 20 60\nrun 2\n')
    # Drag columns 2..6, then Cut. Source becomes abghabcd. Paste at its end.
    commands += ('pen 1 12 18\nrun 0.5\npen 1 36 18\nrun 1\npen 0 36 18\nrun 1\n'
                 'tap 112 136\nrun 2\ntap 120 40\nrun 1\ntap 48 18\nrun 1\n'
                 'tap 112 136\nrun 2\ntap 20 60\nrun 2\ntap 12 136\nrun 12\n'
                 'key cancel\nrun 2\n')
    commands += f'export {out}/files\n'
    (out / 'probe.log').write_text(T.probe(commands))
    assert (out / 'files/LavaData/x.c').read_bytes() == b'abghabcdcdef\r\nnext\r\n'
    print('native More menu, mark, copy, drag-select, cut, paste and save: pass', flush=True)
    # The GP160 has a jog dial, not a physical left/right pair. Every menu cell must be reachable.
    commands = start + ('tap 112 136\nrun 2\nkey down\nrun 1\nkey confirm\nrun 2\n'
                        f'dump {out}/all.ram\nkey cancel\nrun 1\nkey cancel\nrun 2\n')
    (out / 'dial.log').write_text(T.probe(commands))
    symbols = lavac.Compiler(lavac.preprocess(lavac.gb_text(SOURCE.read_bytes())), lavac.function_table('gp160'))
    symbols.compile()
    ram = (out / 'all.ram').read_bytes()
    for name, value in [(b'selecting', 1), (b'anchor', len((out / 'x.c').read_bytes())), (b'cursor', 0)]:
        at = symbols.globals[name].v
        assert at < 0x4000
        size = 2 if name == b'selecting' else 4
        assert int.from_bytes(ram[at:at + size], 'little') == value, name
    print('native dial reaches the right column and Select All returns to the source beginning: pass', flush=True)


    raw = b'foo x foo\r\n' * 40
    (out / 'bulk.c').write_bytes(raw)
    body = (b'void main(){WholeScreen(1);SetScreen(1);strcpy(path,"/LavaData/x.c");'
            b'if(open_text(0)==0)exit(1);detect_eol();move_cursor(0);mark_text();move_cursor(3);copy_selected();'
            b'strcpy(pattern,"foo");strcpy(replacement,"longer");if(replace_all()!=80)exit(2);'
            b'undo_edit();undo_edit();move_cursor(size);paste_text();'
            b'if(save_text()==0)exit(3);close_text();}')
    (out / 'bulk.lav').write_bytes(lavac.compile_source(PREFIX + body))
    commands = (f'{T.BOOT}install {T.ROOT}/build/lava/LAVA160.bin\n'
                f'put LAVA bulk.lav DFF9 {out}/bulk.lav\nput LavaData x.c DFF9 {out}/bulk.c\n'
                f'{T.START}run 24\nkey confirm\nrun 240\nexport {out}/bulk-files\n')
    (out / 'bulk.log').write_text(T.probe(commands))
    assert (out / 'bulk-files/LavaData/x.c').read_bytes() == raw.replace(b'foo', b'longer') + b'foo'
    print('native streamed replace-all, whole-operation undo/redo and borrowed clipboard: pass', flush=True)



def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    model_tests(work)
    native_tests(work)


if __name__ == '__main__':
    main()
