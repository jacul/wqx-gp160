"""Check program RAM bounds on both machines, then compiler recursion on the GP160.

Usage: python3 -I lava/tests/check_frames.py NEW_SCRATCH_DIR
This uses the headless probe. It does not inspect the live simulator.
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import lavac
import lavarun
import lavasm
import lavdis
import nc1020_try as T

MEMORY_FULL = '程序内存不够'.encode('gb2312')  # the interpreter's and the compiler's message


def check_diagnostic_room(compiler, code):
    # Prove that each guarded descent still leaves room for the source diagnostic.
    names = {v.v: n for n, v in compiler.globals.items() if v.t == lavac.LVM_SUB}
    entries = sorted(names)
    sizes = {names[a]: int.from_bytes(code[a + 1:a + 3], 'little') for a in entries}
    calls = {}
    for i, a in enumerate(entries):
        end = entries[i + 1] if i + 1 < len(entries) else len(code)
        calls[names[a]] = {names[int.from_bytes(code[p + 1:p + 4], 'little')]
                           for p, _, _ in lavdis.instructions(code, a, end) if code[p] == 0x3D}
    guards = {n for n in calls if b'check_memory' in calls[n]}

    def descent(name, seen=()):
        if name in guards:
            return sizes[name] + sizes[b'check_memory']
        assert name not in seen, ('unguarded recursive call', seen, name)
        return sizes[name] + max((descent(n, seen + (name,)) for n in calls[name]), default=0)

    for guard in guards:
        most = max((descent(n) for n in calls[guard] if n != b'check_memory'), default=0)
        assert most + sizes[b'fail'] + sizes[b'compile_error'] <= 256, (guard, most)
    print('diagnostic frame reserve covers every guarded call path: pass', flush=True)


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    cases = []
    for name, base, size, count, fails in (
        ('exact', 0x66BB, 5, 0, False),
        ('whole', 0x2000, 0x46C0, 0, False),
        ('oneover', 0x66BB, 6, 0, True),
        ('headerfits', 0x66BC, 5, 0, True),
        ('headerover', 0x66BD, 5, 0, True),
        ('nomemory', 0x66C0, 5, 0, True),
        ('lowbase', 0x1FFF, 5, 0, True),
        ('highbase', 0x66C1, 5, 0, True),
        ('wrap', 0x6000, 0xA000, 0, True),
        ('shortframe', 0x2000, 4, 0, True),
        ('shortparam', 0x2000, 8, 1, True),
        ('param', 0x66B7, 9, 1, False),
        ('manyshort', 0x2000, 256, 63, True),
        ('manyparam', 0x65BF, 257, 63, False),
        ('badcount', 0x2000, 261, 64, True),
    ):
        pushes = 'push 7\n' * count if count <= 63 else ''
        data = lavasm.assemble(f'base {base}\n{pushes}call f\n'
                               'init $2400 255\nend\n'
                               f'f: func {size} {count}\nret\n')
        root = work / name
        root.mkdir()
        m = lavarun.Machine(data, str(root), b'', quiet=True)
        # No failed allocation may reach the keyboard's save buffer.
        m.mem[0x66C0:0x67C0] = b'\xA5' * 256
        stopped = m.run(most=1000)
        assert stopped == ('program memory full' if fails else None), (name, stopped)
        assert m.mem[0x66C0:0x67C0] == b'\xA5' * 256, name
        assert m.mem[0x2400] == (0 if fails else 255), name
        cases.append((name, data, fails, 4, ''))
    recursive = lavac.compile_source(b'void dive(){char pad[100];dive();}void main(){dive();}')
    root = work / 'recursive'
    root.mkdir()
    m = lavarun.Machine(recursive, str(root), b'', quiet=True)
    assert m.run(most=10000) == 'program memory full'
    cases.append(('recursive', recursive, True, 4, ''))
    print('PC machine: frame boundaries, parameters, wrap and recursive calls pass', flush=True)

    source = lavac.preprocess(lavac.gb_text((HERE.parent / 'lavac.c').read_bytes()))
    compiler = lavac.Compiler(source, lavac.function_table('gp160'))
    code = compiler.compile()
    check_diagnostic_room(compiler, code)
    entry = compiler.globals[b'expression'].v
    assert int.from_bytes(code[entry + 1:entry + 3], 'little') == 141
    assert compiler.add[0] <= 0x55FD  # its globals' end (SetPalette and GetCommandLine took 32 more, SetList 11)
    for kind in ('paren', 'call'):
        for depth in (27, 28, 33, 40):
            name = f'{kind}{depth}'
            root = work / name
            (root / 'LAVA').mkdir(parents=True)
            opening = '(' if kind == 'paren' else 'f('
            source = ('int f(int x){return x;}\nvoid main()\n{\n int x;\n x=' +
                      opening * depth + '1' + ')' * depth + ';\n}').encode()
            (root / 'LAVA/x.c').write_bytes(source)
            job = root / 'LAVA/lavac.job'
            job.write_text('/LAVA/x.c\n/LAVA/x.lav\n')
            want = lavac.compile_source(source)
            (root / 'expected.lav').write_bytes(want)
            m = lavarun.Machine(code, str(root), b'\n', quiet=True)
            fails = depth != 27
            assert m.run(most=10000000) is None, name
            assert m.exit_code == (1 if fails else 0), name
            if fails:
                assert MEMORY_FULL in m.printed, name
                assert b'/LAVA/x.c:5 ' in m.printed, name
                assert (root / 'LAVA/edit.err').read_bytes() == b'/LAVA/x.c\n5\n', name
            output = root / 'LAVA/x.lav'
            if fails:
                assert not output.exists(), name
            else:
                assert output.read_bytes() == want, name
            extra = (f'put LAVA lavac.job DFF9 {job}\n'
                     f'put LAVA x.c DFF9 {root}/LAVA/x.c\n')
            cases.append((name, code, fails, 30, extra))
    commands = f'{T.BOOT}save {work}/boot.state\n'
    for name, data, fails, seconds, extra in cases:
        program = work / f'{name}.lav'
        program.write_bytes(data)
        commands += (f'load {work}/boot.state\ninstall {T.ROOT}/build/lava/LAVA160.bin\n'
                     f'put LAVA test.lav DFF9 {program}\n{extra}{T.START}run 24\nkey confirm\n'
                     f'run {seconds}\ncpu\ndump {work}/{name}.ram\n')
        if fails:
            commands += f'key confirm\nrun 1\ndump {work}/{name}-back.ram\n'
        commands += f'export {work}/{name}-files\n'
    log = T.probe(commands)
    (work / 'probe.log').write_text(log)
    assert 'halted=1' not in log, log
    for name, data, fails, seconds, extra in cases:
        ram = (work / f'{name}.ram').read_bytes()
        if fails:
            if extra:
                # Compiler errors use the source diagnostic, not the VM's bytecode-only stop.
                assert MEMORY_FULL in ram[0x2C0:0x400].replace(b'\0', b''), name
                assert b'/LAVA/x.c:5 ' in ram[0x2C0:0x400].replace(b'\0', b''), name
                assert (work / f'{name}-files/LAVA/edit.err').read_bytes() == b'/LAVA/x.c\n5\n', name
            else:
                assert ram[0x2C0:0x2CC] == MEMORY_FULL, name
            back = (work / f'{name}-back.ram').read_bytes()
            assert back[0x2C0:0x2C5] == b'LAVA ', name
        elif not extra:
            assert ram[0x2400] == 255, name
        if extra:
            output = work / f'{name}-files/LAVA/x.lav'
            if fails:
                assert not output.exists(), name
            else:
                assert output.read_bytes() == (work / name / 'expected.lav').read_bytes(), name
    print('GP160: all boundary cases pass; errors wait for a key and return to the program list', flush=True)
    print('Compiler: 27 nested levels match PC bytes; 28, 33 and 40 report source line 5 on both machines', flush=True)


if __name__ == '__main__':
    main()
