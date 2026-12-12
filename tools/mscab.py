# Minimal Microsoft Cabinet (MSCF) extractor supporting stored and MSZIP folders.
import struct, zlib, sys, os

def extract(blob, base, outdir):
    sig, _, cb, _, coff_files, _, vmin, vmaj, nfolders, nfiles, flags, setid, icab = struct.unpack_from('<4sIIIIIBBHHHHH', blob, base)
    assert sig == b'MSCF', sig
    p = base + 36
    if flags & 4:
        cbres_h, cbres_f, cbres_d = struct.unpack_from('<HBB', blob, p); p += 4 + cbres_h
    else:
        cbres_f = cbres_d = 0
    folders = []
    for _ in range(nfolders):
        start, ndata, ctype = struct.unpack_from('<IHH', blob, p); p += 8 + cbres_f
        folders.append((start, ndata, ctype))
    files = []
    p = base + coff_files
    for _ in range(nfiles):
        size, off, ifold, date, time, attr = struct.unpack_from('<IIHHHH', blob, p); p += 16
        e = blob.index(b'\0', p); name = blob[p:e].decode('latin1'); p = e + 1
        files.append((name, size, off, ifold))
    data = []
    for start, ndata, ctype in folders:
        q = base + start; out = bytearray(); window = b''
        for _ in range(ndata):
            csum, cbdata, cbunc = struct.unpack_from('<IHH', blob, q); q += 8 + cbres_d
            chunk = blob[q:q+cbdata]; q += cbdata
            if ctype & 0xF == 0:
                out += chunk
            elif ctype & 0xF == 1:
                assert chunk[:2] == b'CK'
                dec = zlib.decompressobj(-15, zdict=window) if window else zlib.decompressobj(-15)
                u = dec.decompress(chunk[2:]); out += u; window = (window + u)[-32768:]
            else:
                raise NotImplementedError(f'compression {ctype:#x}')
        data.append(bytes(out))
    os.makedirs(outdir, exist_ok=True)
    for name, size, off, ifold in files:
        path = os.path.join(outdir, name.replace('\\', '/').lstrip('/'))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, 'wb').write(data[ifold][off:off+size])
        print(f'{name:28s} {size:>9d}')

if __name__ == '__main__':
    blob = open(sys.argv[1], 'rb').read()
    extract(blob, blob.index(b'MSCF\0\0\0\0'), sys.argv[2])
