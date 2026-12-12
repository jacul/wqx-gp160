"""The GP160's alarm and a 行程 reminder going off while a LAVA program runs.

Each is set through the GP160's own apps: the 闹钟 (时间 > 闹钟) for 12:00 on every day, a 一次行程
reminded at 11:00. The clock is put just before then (the probe's clock command) and alarm.c left
running across it, asking for keys often (the system sees to an alarm only then: a program that
doesn't ask hears it late). The system must handle it (it then points the clock chip's alarm at
midnight) and ring (its calls 1A 92 for the 闹钟 and 1B 92 for a reminder, the status bar's bell),
nothing covers the program's screen, and the program must run on with every byte of its 14000
bytes of globals as they were, checked through three times and more while the alarm comes and goes.
Usage: python3 -I lava/tests/check_alarm.py NEW_SCRATCH_DIR
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import lavac
import nc1020_try as T

# 时间, its 闹钟, the seven days' boxes, 确定, then back to the main menu.
DAYS = [(55, 99), (108, 99), (5, 117), (55, 117), (108, 117), (5, 134), (55, 134)]
ALARM = ('tap 64 86\nrun 3\ntap 127 44\nrun 3\n' + ''.join(f'tap {x} {y}\nrun 1\n' for x, y in DAYS) +
         'tap 130 134\nrun 2\nkey cancel\nrun 2\nkey cancel\nrun 2\n')
# 行程, 新增, 一次行程, past the date and the time to the reminder, 11 and 00 on its grids, past
# the note (saved), then back to the main menu.
REMINDER = ('tap 75 40\nrun 3\ntap 54 122\nrun 3\ntap 48 94\nrun 2\n' + 'key confirm\nrun 2\n' * 3 +
            'tap 29 108\nrun 1\ntap 81 89\nrun 1\n' + 'key confirm\nrun 2\n' * 2 + 'key cancel\nrun 2\n' * 2)
CASES = [('the 闹钟', ALARM, '8C', '11 59 57', 'BRK 1A 92'), ('a 行程 reminder', REMINDER, '8B', '10 59 57', 'BRK 1B 92')]


def numbers(line):
    """peek 2000 4: 500s checked and wrong bytes."""
    b = [int(v, 16) for v in line.split(':')[1].split()]
    return b[0] | b[1] << 8, b[2] | b[3] << 8


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    code = lavac.compile_source(lavac.gb_text((HERE / 'alarm.c').read_bytes()), 'gp160', str(HERE))
    (work / 'alarm.lav').write_bytes(code)
    for n, (what, setting, hour, before, ring) in enumerate(CASES):
        # (08:00 first: set in the afternoon, the system would keep the alarm on midnight, its
        # next event, as the 闹钟 and the reminder were already past)
        said = T.probe(f'{T.BOOT}clock 8 0 0\nrun 1\n{setting}clock\ninstall {T.ROOT}/build/lava/LAVA160.bin\n'
                       f'put LAVA alarm.lav DFF9 {work}/alarm.lav\n{T.START}run 24\nkey confirm\nrun 2\n'
                       f'png {work}/before{n}.png\nclock {before}\ncalls 1\nmaxlog 1000000\nrun 15\ncalls 0\n'
                       f'png {work}/after{n}.png\nclock\nrun 60\npeek 2000 4\n')
        (work / f'probe{n}.log').write_text(said)
        lines = said.split('\n')
        clocks = [line.split()[6:9] for line in lines if line.startswith('clock ')]
        assert clocks[0] == ['80', '80', hour], f'{what}: set for {hour}: {clocks}'
        assert clocks[1] == ['80', '80', '80'], f'{what}: handled, the alarm now at midnight: {clocks}'
        rang = sum(1 for line in lines if line.startswith(ring))
        assert rang >= 2, f'{what}: rang: {rang} calls'
        same = [r[:144] for r in T.rows_of(str(work / f'before{n}.png'))[0][:144]] == \
               [r[:144] for r in T.rows_of(str(work / f'after{n}.png'))[0][:144]]
        assert same, f'{what}: the program\'s screen covered (before{n}.png, after{n}.png)'
        checked, wrong = numbers(next(line for line in lines if line.startswith('2000:')))
        assert checked == 100 and wrong == 0, f'{what}: 500s checked, wrong bytes: {checked}, {wrong}'
        print(f'{what} going off while a program runs: rang ({rang} calls), the screen left alone, '
              f'the program ran on with its 14000 bytes as they were: pass')


if __name__ == '__main__':
    main()
