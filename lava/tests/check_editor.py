"""Test editor operations against expected bytes, then exercise the GP160 input keyboard.

Run with python3 -I, using a new scratch directory. All inputs are our own fixtures.
"""
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import lavac
import lavarun
import nc1020_try as T

MEMORY_FULL = '程序内存不够'.encode('gb2312')  # the interpreter's and the compiler's message

SOURCE = HERE.parent / 'lavaedit.c'


def diagnostic_tests(work):
    root = work / 'diagnostics'
    for d in ('LAVA', 'src'):
        (root / d).mkdir(parents=True)
    code = lavac.compile_source(lavac.gb_text((HERE.parent / 'lavac.c').read_bytes()))
    lines = [b'#define NUMBER 1', b'/*'] + [b'comment' * 20] * 100
    lines += [b'*/', b'#ifdef ABSENT', b'ignored', b'#else', b'void main(){', b'unknown=NUMBER;', b'}', b'#endif']
    expected = lines.index(b'unknown=NUMBER;') + 1
    cases = [(end.join(lines), expected) for end in (b'\n', b'\r\n', b'\r')]
    cases += [(b'void main(){\n$\n}', 2),
              (b'\n#include "bad.h"\nvoid main(){}', 2)]
    (root / 'src/bad.h').write_bytes(b'unknown;')
    deep = b'(' * 40 + b'1' + b')' * 40
    (root / 'src/memory.h').write_bytes(b'void main(){int x;x=' + deep + b';}')
    long_source = b'void main(){int x;\n' + b'x=1;\n' * 320 + b'x=' + deep + b';\n}'
    cases += [(b'void main(){int x;\nx=' + deep + b';\n}', 2),
              (b'int x[' + deep + b'];\nvoid main(){}', 1),
              (b'#define DEEP ' + deep + b'\nvoid main(){int x;\nx=DEEP;\n}', 3),
              (b'// first\n#include "memory.h"', 2),
              (long_source, 322)]
    for raw, line in cases:
        (root / 'LAVA/edit.err').unlink(missing_ok=True)
        (root / 'src/x.c').write_bytes(raw)
        (root / 'LAVA/lavac.job').write_text('/src/x.c\n/src/x.lav\n')
        machine = lavarun.Machine(code, str(root), b'\n', quiet=True)
        assert not machine.run(most=10_000_000)
        assert machine.exit_code == 1, machine.printed
        assert (root / 'LAVA/edit.err').read_bytes() == f'/src/x.c\n{line}\n'.encode(), machine.printed
        if deep in raw or b'memory.h' in raw:
            assert MEMORY_FULL in machine.printed, machine.printed
    print('source lines, memory errors, comments, macros, headers and line endings: pass', flush=True)


def model_tests(work):
    source = lavac.gb_text(SOURCE.read_bytes())
    prefix = source[:source.rindex(b'void main()')]
    original = (b'void main(){\r\n  printf("large");\r\n}\r\n' * 2500)
    root = work / 'model'
    for d in ('LAVA', 'LavaData'):
        (root / d).mkdir(parents=True)
    path = root / 'LavaData/large.c'
    path.write_bytes(original)
    rng = random.Random(160)
    expected = original
    calls = ['strcpy(path,"/LavaData/large.c");if(open_text(0)==0)exit(1);detect_eol();']
    previous = expected
    # Keep the edits local often, but also split distant pieces and seek past 64 KiB.
    for k in range(65):
        at = rng.randrange(len(expected) + 1)
        # Keep these random byte operations away from the inside of a CRLF pair.
        if at and at < len(expected) and expected[at - 1:at + 1] == b'\r\n':
            at += 1
        remove = 0 if k % 3 else min(rng.randrange(1, 4), len(expected) - at)
        if expected[at + remove - 1:at + remove + 1] == b'\r\n':
            remove += 1
        text = f'edit{k}'.encode()
        previous = expected
        expected = expected[:at] + text + expected[at + remove:]
        calls.append(f'move_cursor({at});replace({at},{remove},"{text.decode()}",{len(text)});')
    calls += ['if(save_text()==0)exit(2);undo_edit();if(save_text()==0)exit(3);',
              'undo_edit();if(save_text()==0)exit(4);close_text();']
    driver = prefix + ('void main(){' + ''.join(calls) + '}').encode()
    code = lavac.compile_source(driver)
    machine = lavarun.Machine(code, str(root), b'', quiet=True)
    stopped = machine.run(most=100_000_000)
    assert not stopped, stopped
    assert path.read_bytes() == expected
    assert (root / 'LAVA/edit.bak').read_bytes() == previous
    assert (root / 'LAVA/edit.base').read_bytes() == original
    print('large file, disjoint edits, save, undo and redo: pass', flush=True)

    # GB2312 deletion and CRLF joining must each remove one complete character.
    original = 'a中文\r\n  b\r\n'.encode('gb2312')
    path.write_bytes(original)
    calls = ('strcpy(path,"/LavaData/large.c");open_text(0);detect_eol();'
             'move_cursor(5);backspace();undo_edit();'
             'if(cursor!=5)exit(5);backspace();'
             'move_cursor(5);backspace();'
             'if(line_number!=1)exit(6);'
             'move_cursor(size);newline();insert_code(88);save_text();close_text();')
    code = lavac.compile_source(prefix + ('void main(){' + calls + '}').encode())
    machine = lavarun.Machine(code, str(root), b'', quiet=True)
    assert not machine.run(most=10_000_000)
    assert machine.exit_code == 0, machine.exit_code
    assert path.read_bytes() == 'a中  b\r\n\r\nX'.encode('gb2312')
    print('GB2312 character deletion, CRLF, cursor and undo: pass', flush=True)

    # Preserve the GP160 text header and reject an edit before exhausting piece storage.
    header = b'\0' + bytes(range(1, 24))
    path.write_bytes(header + b'abc\r\n')
    calls = ('strcpy(path,"/LavaData/large.c");open_text(0);detect_eol();'
             'move_cursor(3);newline();insert_code(88);save_text();'
             'piece_count=PIECES;for(hint=0;hint<PIECES;hint++)'
             '{pieces[hint].start=hint;pieces[hint].length=1;pieces[hint].file=hint%2;}'
             'size=PIECES;if(replace(1,0,"q",1))exit(7);'
             'if(size!=PIECES || piece_count!=PIECES)exit(8);close_text();')
    machine = lavarun.Machine(lavac.compile_source(prefix + ('void main(){' + calls + '}').encode()),
                             str(root), b'', quiet=True)
    assert not machine.run(most=10_000_000)
    assert machine.exit_code == 0
    assert path.read_bytes() == header + b'abc\r\nX\r\n'
    print('GP160 text header and piece-capacity refusal: pass', flush=True)


def native_tests(work):
    work = work / 'native'
    work.mkdir()
    raw = b'//old\nvoid main(){char fp;fp=fopen("/LavaData/ran.dat","w");fwrite("ok",1,2,fp);fclose(fp);}'
    (work / 'text.c').write_bytes(raw)
    (work / 'edit.job').write_text('/LavaData/text.c\n')
    code = lavac.compile_source(lavac.gb_text(SOURCE.read_bytes()))
    (work / 'lavaedit.lav').write_bytes(code)
    compiler = lavac.compile_source(lavac.gb_text((HERE.parent / 'lavac.c').read_bytes()))
    (work / 'lavac.lav').write_bytes(compiler)
    commands = (f'{T.BOOT}install {T.ROOT}/build/lava/LAVA160.bin\n'
                f'put LAVA lavaedit.lav DFF9 {work}/lavaedit.lav\n'
                f'put LAVA lavac.lav DFF9 {work}/lavac.lav\n'
                f'put LAVA edit.job DFF9 {work}/edit.job\n'
                f'put LavaData text.c DFF9 {work}/text.c\n'
                f'{T.START}run 24\nkey confirm\nrun 8\n'
                f'dump {work}/opened.ram\nsnap\n')
    # Enter typing mode, type with the GP160 keyboard, then Esc returns to the whole screen.
    commands += f'tap 12 18\nrun 3\nkey confirm\nrun 8\ndump {work}/keyboard.ram\ntap 24 104\n'
    # Sample through insertion, source redraw, and re-entry into GetWord.
    # The lower keyboard pixels must remain unchanged throughout the character cycle.
    for k in range(20):
        commands += f'run 0.1\ndump {work}/typing{k}.ram\n'
    commands += ('tap 24 104\nrun 3\ntap 24 104\nrun 3\nkey cancel\nrun 3\nsnap\n'
                 'tap 12 136\nrun 18\nsnap\nkey confirm\nrun 4\ntap 24 104\nrun 3\n'
                 'key cancel\nrun 3\ntap 12 136\nrun 18\nsnap\n'
                 'tap 80 136\nrun 40\nkey confirm\nrun 20\nkey cancel\nrun 2\n')
    commands += f'cpu\ndump {work}/end.ram\nsheet {work}/editor.png\nexport {work}/files\n'
    log = T.probe(commands)
    (work / 'probe.log').write_text(log)
    result = (work / 'files/LavaData/text.c').read_bytes()
    keyboard = slice(0x1060 + 80 * 20, 0x1060 + 144 * 20)
    opened = (work / 'keyboard.ram').read_bytes()
    assert opened[0x0806] == 1, 'input keyboard has not opened'
    before = opened[keyboard]
    for k in range(20):
        assert (work / f'typing{k}.ram').read_bytes()[keyboard] == before, k
    assert result != raw, result
    assert result[:2] == raw[:2] and result[6:] == raw[2:], result
    assert len(set(result[2:6])) == 1, result
    assert (work / 'files/LAVA/edit.bak').read_bytes() == raw[:2] + result[2:5] + raw[2:]
    assert (work / 'files/LAVA/text.lav').read_bytes() == lavac.compile_source(result)  # named after text.c
    assert (work / 'files/LavaData/ran.dat').read_bytes() == b'ok'
    print('editor compile-and-run through the real interpreter: pass', flush=True)
    print(f'GP160 keyboard insertion, save and backup: pass ({result[2:3]!r})', flush=True)
    print('keyboard stays visible through insertion and editor redraw: pass', flush=True)

    # A failed child must return to the original source line in the editor.
    for label, statement in (
        ('error', b'unknown=1;'),
        ('memory', b'int x;x=' + b'(' * 40 + b'1' + b')' * 40 + b';'),
    ):
        raw = b'// first line\n#include "one.h"\n#include "two.h"\nvoid main(){\n' + statement + b'\n}\n'
        (work / 'bad.c').write_bytes(raw)
        (work / 'one.h').write_bytes(b'char first;')
        (work / 'two.h').write_bytes(b'char second;')
        (work / 'edit.job').write_text('/LavaData/bad.c\n')
        commands = (f'{T.BOOT}install {T.ROOT}/build/lava/LAVA160.bin\n'
                    f'put LAVA lavaedit.lav DFF9 {work}/lavaedit.lav\n'
                    f'put LAVA lavac.lav DFF9 {work}/lavac.lav\n'
                    f'put LAVA edit.job DFF9 {work}/edit.job\n'
                    f'put LavaData bad.c DFF9 {work}/bad.c\n'
                    f'put LavaData one.h DFF9 {work}/one.h\n'
                    f'put LavaData two.h DFF9 {work}/two.h\n'
                    f'{T.START}run 24\nkey confirm\nrun 8\n'
                    f'tap 80 136\nrun 35\nsnap\nkey confirm\nrun 15\nsnap\n'
                    f'dump {work}/{label}.ram\nsheet {work}/{label}.png\nkey cancel\nrun 3\n'
                    f'export {work}/{label}-files\n')
        (work / f'{label}.log').write_text(T.probe(commands))
        assert (work / f'{label}-files/LAVA/edit.err').read_bytes() == b'/LavaData/bad.c\n5\n'
        symbols = lavac.Compiler(lavac.preprocess(lavac.gb_text(SOURCE.read_bytes())), lavac.function_table('gp160'))
        symbols.compile()
        ram = (work / f'{label}.ram').read_bytes()
        for name, value in ((b'line_number', 5), (b'cursor', raw.index(statement))):
            at = symbols.globals[name].v
            assert at < 0x4000
            assert int.from_bytes(ram[at:at + 4], 'little') == value, (name, ram[at:at + 4])
        print(f'{label}: compiler error returns to source line 5 through Exec: pass', flush=True)

    commands = (f'{T.BOOT}install {T.ROOT}/build/lava/LAVA160.bin\n'
                f'put LAVA lavac.lav DFF9 {work}/lavac.lav\n'
                f'put LAVA lavaedit.lav DFF9 {work}/lavaedit.lav\n'
                f'put LavaData text.c DFF9 {work}/text.c\n'
                f'{T.START}run 24\nkey confirm\nrun 3\nkey down\nkey confirm\nrun 3\n'
                f'tap 120 168\nrun 18\ndump {work}/chosen.ram\ndumpramb {work}/chosen.ramb\n'
                f'key cancel\nrun 15\nkey cancel\nrun 3\nexport {work}/chosen-files\n')
    (work / 'chosen.log').write_text(T.probe(commands))
    ram = (work / 'chosen.ram').read_bytes()
    at = symbols.globals[b'path'].v
    if 0x4000 <= at < 0x6000:
        ram = (work / 'chosen.ramb').read_bytes()
        at -= 0x4000
    assert ram[at:at + 64].split(b'\0', 1)[0] == b'/LavaData/text.c'
    assert (work / 'chosen-files/LAVA/edit.base').read_bytes() == (work / 'text.c').read_bytes()
    print('compiler chooser opens editor and restores the chooser afterwards: pass', flush=True)

    commands = (f'{T.BOOT}install {T.ROOT}/build/lava/LAVA160.bin\n'
                f'put LAVA lavaedit.lav DFF9 {work}/lavaedit.lav\n'
                f'{T.START}run 24\nkey confirm\nrun 4\nkey cancel\nrun 3\n'
                f'key confirm\nrun 4\nkey confirm\nrun 5\ntap 12 136\nrun 4\n'
                f'key confirm\nrun 4\ntap 24 104\nrun 4\nkey cancel\nrun 3\n'
                f'key cancel\nrun 3\nkey cancel\nrun 3\nkey cancel\nrun 3\n'
                f'tap 120 168\nrun 3\nexport {work}/new-files\n')
    (work / 'new.log').write_text(T.probe(commands))
    assert (work / 'new-files/LavaData/new.c').read_bytes() == b''
    assert (work / 'new-files/LAVA/edit.add').read_bytes() == b''  # Discarded input stays in RAM.
    print('new empty source, dirty-exit cancellation and discard: pass', flush=True)

    # From the list: a.c chosen, deleted (PgDn, then Enter to confirm); the list opens again on
    # the same place, now b.c, which Enter twice opens.
    (work / 'a.c').write_bytes(b'int a;\r\n')
    (work / 'b.c').write_bytes(b'int b;\r\n')
    commands = (f'{T.BOOT}install {T.ROOT}/build/lava/LAVA160.bin\n'
                f'put LAVA lavaedit.lav DFF9 {work}/lavaedit.lav\n'
                f'put LavaData a.c DFF9 {work}/a.c\nput LavaData b.c DFF9 {work}/b.c\n'
                f'{T.START}run 24\nkey confirm\nrun 4\nkey down\nrun 1\nkey confirm\nrun 2\n'
                f'tap 120 168\nrun 2\nkey confirm\nrun 3\npng {work}/deleted.png\n'
                f'key confirm\nrun 2\nkey confirm\nrun 5\nkey cancel\nrun 3\nkey cancel\nrun 3\n'
                f'export {work}/deleted-files\n')
    (work / 'deleted.log').write_text(T.probe(commands))
    files = work / 'deleted-files'
    assert not (files / 'LavaData/a.c').exists(), 'a.c is still there'
    assert (files / 'LAVA/edit.base').read_bytes() == b'int b;\r\n', 'b.c was not opened next'
    print('the file list deletes a source after asking, and opens again where it was: pass', flush=True)


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    diagnostic_tests(work)
    model_tests(work)
    native_tests(work)


if __name__ == '__main__':
    main()
