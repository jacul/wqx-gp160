# Minimal pure-Python LHA -lh5- decoder (8 KB dictionary, static Huffman blocks).
NC, NT, NP_LH5 = 510, 19, 14
CBIT, TBIT, PBIT = 9, 5, 4

class Bits:
    def __init__(self, data):
        self.d = data; self.pos = 0; self.acc = 0; self.n = 0
    def _fill(self, need):
        while self.n < need:
            chunk = self.d[self.pos:self.pos+4]
            self.pos += 4
            if len(chunk) < 4:
                chunk = chunk + b'\0' * (4 - len(chunk))
            self.acc = (self.acc << 32) | int.from_bytes(chunk, 'big')
            self.n += 32
    def peek16(self):
        if self.n < 16: self._fill(16)
        return (self.acc >> (self.n - 16)) & 0xFFFF
    def skip(self, k):
        if self.n < k: self._fill(k)
        self.n -= k
        self.acc &= (1 << self.n) - 1
    def get(self, k):
        if k == 0: return 0
        if self.n < k: self._fill(k)
        self.n -= k
        v = self.acc >> self.n
        self.acc &= (1 << self.n) - 1
        return v

def make_table(lens):
    """16-bit lookup: index by next 16 bits -> (symbol, length). Canonical codes as LHA make_table."""
    count = [0] * 17
    for L in lens:
        if L: count[L] += 1
    start = [0] * 18
    for i in range(1, 17):
        start[i + 1] = start[i] + (count[i] << (16 - i))
    if start[17] > 65536:
        raise ValueError('over-subscribed huffman table')
    # incomplete tables (start[17] < 65536) occur in GGV's encoder output; unused codes stay unmapped
    tsym = [0] * 65536; tlen = [0] * 65536
    for sym, L in enumerate(lens):
        if not L: continue
        a = start[L]; b = a + (1 << (16 - L)); start[L] = b
        tsym[a:b] = [sym] * (b - a); tlen[a:b] = [L] * (b - a)
    return tsym, tlen

def read_pt_len(bits, nn, nbit, special):
    n = bits.get(nbit)
    if n == 0:
        c = bits.get(nbit)
        return [c] * 65536, [0] * 65536, [0] * nn
    lens = [0] * nn; i = 0
    while i < n:
        c = bits.peek16() >> 13
        if c == 7:
            mask = 1 << 12; w = bits.peek16()
            while mask & w:
                mask >>= 1; c += 1
        bits.skip(3 if c < 7 else c - 3)
        lens[i] = c; i += 1
        if i == special:
            for _ in range(bits.get(2)):
                lens[i] = 0; i += 1
    tsym, tlen = make_table(lens)
    return tsym, tlen, lens

def read_c_len(bits, ptsym, ptlen):
    n = bits.get(CBIT)
    if n == 0:
        c = bits.get(CBIT)
        return [c] * 65536, [0] * 65536
    lens = [0] * NC; i = 0
    while i < n:
        w = bits.peek16()
        c = ptsym[w]; bits.skip(ptlen[w])
        if c <= 2:
            if c == 0: k = 1
            elif c == 1: k = bits.get(4) + 3
            else: k = bits.get(CBIT) + 20
            for _ in range(k):
                lens[i] = 0; i += 1
        else:
            lens[i] = c - 2; i += 1
    return make_table(lens)

def decode(data, out_size, np_=NP_LH5):
    bits = Bits(data); out = bytearray(); blocksize = 0
    while len(out) < out_size:
        if blocksize == 0:
            blocksize = bits.get(16)
            ptsym, ptlen, _ = read_pt_len(bits, NT, TBIT, 3)
            csym, clen = read_c_len(bits, ptsym, ptlen)
            psym, plen, _ = read_pt_len(bits, np_, PBIT, -1)
        blocksize -= 1
        w = bits.peek16(); c = csym[w]; bits.skip(clen[w])
        if c < 256:
            out.append(c)
        else:
            length = c - 253
            w = bits.peek16(); p = psym[w]; bits.skip(plen[w])
            if p: p = (1 << (p - 1)) + bits.get(p - 1)
            s = len(out) - p - 1
            if s < 0: raise ValueError('bad distance')
            if length <= p + 1:
                out += out[s:s + length]
            else:
                for k in range(length): out.append(out[s + k])
    return bytes(out[:out_size])

def decode_stream(data, out_size, np_=NP_LH5):
    """Like decode(), but also returns the number of input bytes consumed (rounded up to a byte)."""
    bits = Bits(data); out = bytearray(); blocksize = 0
    while len(out) < out_size:
        if blocksize == 0:
            blocksize = bits.get(16)
            ptsym, ptlen, _ = read_pt_len(bits, NT, TBIT, 3)
            csym, clen = read_c_len(bits, ptsym, ptlen)
            psym, plen, _ = read_pt_len(bits, np_, PBIT, -1)
        blocksize -= 1
        w = bits.peek16(); c = csym[w]; bits.skip(clen[w])
        if c < 256:
            out.append(c)
        else:
            length = c - 253
            w = bits.peek16(); p = psym[w]; bits.skip(plen[w])
            if p: p = (1 << (p - 1)) + bits.get(p - 1)
            s = len(out) - p - 1
            if s < 0: raise ValueError('bad distance')
            if length <= p + 1:
                out += out[s:s + length]
            else:
                for k in range(length): out.append(out[s + k])
    used_bits = bits.pos * 8 - bits.n
    return bytes(out[:out_size]), (used_bits + 7) // 8
