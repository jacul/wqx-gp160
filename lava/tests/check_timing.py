"""Measure LAVA timing against the independent full-speed cycle clock.

Usage: python3 -I lava/tests/check_timing.py NEW_SCRATCH_DIR
Uses the headless probe. Physical NC1020 clock calibration requires a real device.
"""
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / 'tools'))
import lavac
import nc1020_try as T

HZ = 4915200
TICK = HZ // 256
WRITES = re.compile(r'W ([0-9A-F]{4})=([0-9A-F]{2}).* cycles=(\d+) div=(\d+)')
CASES = [(0, 0), (1, 0), (3, 255), (4, 0), (7, 250), (16, 255),
         (100, 250), (999, 250), (1000, 255), (2000, 250), (32767, 250)]


def main():
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=False)
    (work / 'boot.log').write_text(T.probe(f'{T.BOOT}save {work}/boot.state\n'))
    source = '''
void measure(int ms,int tag,int phase){while(Getms()!=phase){}
 *0x2400=tag;Delay(ms);*0x2401=tag;}
void main(){int i,k,last;*0x2407=165;getchar();
'''
    source += ''.join(f'measure({ms},{index},{phase});' for index, (ms, phase) in enumerate(CASES, 1))
    source += '''last=Getms();for(i=0;i<260;i++){
 while((k=Getms())==last){}*(0x2600+i)=k;last=k;}
 *0x2403=165;getchar();}'''

    def run(name, code, steps):
        path = work / f'{name}.lav'
        path.write_bytes(lavac.compile_source(code.encode()))
        log = T.probe(f'load {work}/boot.state\ninstall {T.ROOT}/build/lava/LAVA160.bin\n'
                      f'put LAVA timing.lav DFF9 {path}\n{T.START}run 24\nkey confirm\nrun 1\n'
                      f'timestamps 1\nmaxlog 10000\nwatch w 2400 2703\nkey confirm\n{steps}'
                      f'cpu\ndump {work}/{name}.ram\n')
        (work / f'{name}.log').write_text(log)
        ram = (work / f'{name}.ram').read_bytes()
        assert ram[0x2407] == 165 and ram[0x2403] == 165, (name, 'did not complete')
        assert 'halted=1' not in log, name
        writes = [(int(a, 16), int(v, 16), int(c), int(d)) for a, v, c, d in WRITES.findall(log)]
        return ram, writes, log

    ram, writes, _ = run('delay', source, 'run 60\n')
    for index, (ms, _) in enumerate(CASES, 1):
        start = next((c, d) for a, v, c, d in writes if a == 0x2400 and v == index)
        end = next((c, d) for a, v, c, d in writes if a == 0x2401 and v == index)
        ticks = ms * 256 // 1000
        elapsed = end[0] - start[0]
        # Legacy Delay rounds down to RTC ticks. The first tick may be almost due.
        # Allow one tick for bytecode/conversion overhead and interrupt scheduling.
        assert max(0, ticks - 1) * TICK <= elapsed <= (ticks + 1) * TICK, (ms, elapsed / HZ)
        assert start[1] == end[1] == 1, (ms, 'CPU did not return to full speed')
        print(f'Delay({ms}): {elapsed / HZ * 1000:.3f} ms; full speed restored', flush=True)
    samples = [(v, c) for a, v, c, _ in writes if 0x2600 <= a < 0x2704]
    assert len(samples) == 260
    for (value, before), (following, after) in zip(samples, samples[1:]):
        assert following == (value + 1) & 255
        assert abs(after - before - TICK) < TICK // 4, (value, after - before)
    assert ram[0x2600:0x2704] == bytes(v for v, _ in samples)
    print('Getms: 260 consecutive 256 Hz ticks, including wrap at 255: pass', flush=True)

    source = ('void main(){*0x2407=165;getchar();while(Getms()!=0){}'
              '*0x2400=1;Delay(3000);*0x2401=1;*0x2403=165;getchar();}')
    _, writes, _ = run('touch', source, 'run 1\npen 1 80 40\nrun 0.4\npen 0 80 40\nrun 4\n')
    start = next(c for a, _, c, _ in writes if a == 0x2400)
    end, divider = next((c, d) for a, _, c, d in writes if a == 0x2401)
    assert 767 * TICK <= end - start <= 769 * TICK, (end - start) / HZ
    assert divider == 1
    print('pen input during a three-second delay preserves elapsed time and full-speed return: pass')

    for milliseconds in (125, 500):
        _, writes, _ = run(f'preempt-{milliseconds}', source,
                        f'run 1\nstall {milliseconds / 1000}\nrun 4\n')
        start = next(c for a, _, c, _ in writes if a == 0x2400)
        end, divider = next((c, d) for a, _, c, d in writes if a == 0x2401)
        assert 767 * TICK <= end - start <= 769 * TICK, (milliseconds, (end - start) / HZ)
        assert divider == 1
    print('simulated 125 ms and 500 ms CPU preemption consumes elapsed delay ticks: pass')
    source = ('void main(){*0x2407=165;getchar();*0x2400=1;Delay(600);'
              '*0x2401=1;*0x2403=165;getchar();}')
    _, writes, log = run('expired', source, 'run 0.1\nstall 0.125\nrun 2\n')
    resumed = int(re.search(r'STALL cycles=(\d+)', log)[1])
    ended = next(c for a, _, c, _ in writes if a == 0x2401)
    started = next(c for a, _, c, _ in writes if a == 0x2400)
    assert resumed - started > 600 * HZ // 1000
    assert 0 <= ended - resumed < TICK, (ended - resumed) / HZ
    print('a delay whose deadline passed during preemption returns within one tick: pass')


if __name__ == '__main__':
    main()
