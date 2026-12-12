# Extract files from the "SPIS\x1aLH5" archive appended to GGV Sim_*.exe / installer executables.
# Layout (reverse-engineered):
#   group:  u32 group_len | "SPIS\x1aLH5" | u32 total_orig | 9 bytes (unknown) | records...
#   record: u16 namelen | u32 dos_time | u16 attr | u32 orig | u32 csize? | u32 crc? | u32 ? | u8 ? | name | lh5 stream (byte aligned)
import struct, sys, os, time
from lh5 import decode_stream

def dos_time(v):
    d, t = v >> 16, v & 0xFFFF
    return f'{1980 + (d >> 9):04d}-{(d >> 5) & 15:02d}-{d & 31:02d} {t >> 11:02d}:{(t >> 5) & 63:02d}'

def extract(blob, outdir, only_list=False):
    o = 0
    while o + 12 <= len(blob) and blob[o+4:o+12] == b'SPIS\x1aLH5':
        glen, = struct.unpack_from('<I', blob, o)
        g = blob[o+4:o+4+glen]
        total, = struct.unpack_from('<I', g, 8)
        print(f'group @{o:#x} len={glen} total_orig={total}', flush=True)
        r = 0x15; done = 0
        while done < total and r < len(g):
            namelen, dt, attr, orig, csize, crc, unk = struct.unpack_from('<HIHIIII', g, r)
            name = g[r+25:r+25+namelen].decode('latin1')
            data_at = r + 25 + namelen
            print(f'  {name:40s} {orig:>10d} bytes  {dos_time(dt)}  csize?={csize} crc?={crc:#010x}', flush=True)
            t0 = time.time()
            out, used = decode_stream(g[data_at:], orig)
            path = os.path.join(outdir, name.replace('\\', '/'))
            os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
            open(path, 'wb').write(out)
            print(f'    -> {path} ({time.time()-t0:.1f}s, consumed {used} bytes)', flush=True)
            r = data_at + used; done += orig
        o += 4 + glen

if __name__ == '__main__':
    extract(open(sys.argv[1], 'rb').read(), sys.argv[2])
