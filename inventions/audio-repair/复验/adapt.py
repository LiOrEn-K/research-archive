"""R9. Reversible four-frame refinement. Run: python adapt.py assign.dll

Input states have order (L recent, L older, R recent, R older). XG[i][c]
is a signed integer product, not the source sample or a floating-point gain.
Both directions use the same ordinary-edit context and residuals.
"""
import ctypes as ct
from operator import index
from pathlib import Path
import four
from core import DEPTHS, S, digit, word

_I = ct.c_int64
_P = ct.POINTER(_I)
_U8 = ct.c_uint8
_LIMIT = 1 << 63
_M = 1 + 256*4*6**2


def _vec(seq, n, low, high):
    a = tuple(map(index, seq))
    if len(a) != n or not all(low <= x < high for x in a):
        raise ValueError('integer vector length or range')
    return a


def _aux(origin, c):
    return tuple(word(4*(origin+i)+2*c+1) % S for i in range(4))


def _context(origin, XG, entries, mode):
    origin = index(origin)
    if origin < 0 or mode not in ('word', 'pcm'):
        raise ValueError('origin or mode')
    products = tuple(_vec(pair, 2, -_LIMIT, _LIMIT) for pair in XG)
    if len(products) != 4:
        raise ValueError('XG must contain four stereo frames')
    state = {}
    for bits in DEPTHS:
        half = 1 << (39-bits)
        state[bits] = _vec(entries[bits], 4, -half, half)
    return origin, products, state, mode


class Opt:
    def __init__(self, dll_path):
        self.lib = ct.CDLL(str(Path(dll_path).resolve()))
        self.lib.assign4.argtypes = [ct.c_int]*4 + [_P]*5 + [ct.POINTER(_U8), _P, _P]
        self.lib.assign4.restype = ct.c_int
        if four.CERT is None:
            four.load_cert(Path(__file__).with_name('pairs.bin'))

    def matching(self, k, g, h, src_low, dst_low, B, xg, entry, mode='pcm',
                 certificate=False):
        """Return all 256 forward destinations. No actual row enters the solver.

        k is the number of fixed low bits. All vectors refer to one channel.
        With certificate=True, also return the two integer dual vectors.
        """
        k, g, h = map(index, (k, g, h))
        if (k not in (12, 16, 20) or not 0 <= g < 256 or not 0 <= h < 256
                or mode not in ('pcm', 'word')):
            raise ValueError('layer, group or mode')
        m = 1 << k
        src = (_I*4)(*_vec(src_low, 4, 0, m))
        dst = (_I*4)(*_vec(dst_low, 4, 0, m))
        b = (_I*4)(*_vec(B, 4, 0, S))
        products = (_I*4)(*_vec(xg, 4, -_LIMIT, _LIMIT))
        start = (_I*2)(*_vec(entry, 2, -8*m, 8*m))
        perm, u, v = (_U8*256)(), (_I*256)(), (_I*256)()
        status = self.lib.assign4(k, g, h, int(mode == 'pcm'), src, dst, b,
                                  products, start, perm, u, v)
        if status:
            raise ArithmeticError(('assign4', status, k, g, h))
        if certificate:
            return bytes(perm), tuple(u), tuple(v)
        return bytes(perm)

    def _channel(self, a, r, t, c, context, reverse):
        origin, products, states, mode = context
        xg = tuple(pair[c] for pair in products)
        B = _aux(origin, c)
        out = [0]*4
        sign = -1 if reverse else 1
        for k in range(0, 24, 4):
            d = [(v >> k) & 15 for v in a]
            known = four.group(d)
            other = 16*((known//16 + sign*(r-t)) % 16) + (known%16 + sign*t) % 16
            g, h = (other, known) if reverse else (known, other)
            if k < 12:
                perm = four.table(g, h) if g <= h else four.inv(four.table(h, g))
            else:
                low = tuple(v % (1 << k) for v in a)
                src, dst = (out, low) if reverse else (low, out)
                entry = states[36-k][2*c:2*c+2]
                perm = self.matching(k, g, h, src, dst, B, xg, entry, mode)
            # Invert the same forward permutation. Re-optimizing h -> g
            # could choose another minimizer and break round trips.
            row = 16*d[2] + d[3]
            p = four.V[other][perm.index(row) if reverse else perm[row]]
            for l in range(4):
                delta = sign*(p[l]-d[l])
                if abs(delta) > 6:
                    raise ArithmeticError('digit bound')
                r -= delta
                t -= l*delta
                out[l] |= p[l] << k
            if r % 16 or t % 16:
                raise ArithmeticError('residues')
            r //= 16
            t //= 16
        return tuple(out)

    def transfer(self, a, r, t, origin, c, XG, entries, mode='pcm', reverse=False):
        """Single-channel forward or inverse. Reverse reads four transformed A words.

        r and t are the original residual moments, indexed from the first
        of the four frames. XG and entries are stereo as for plan().
        """
        c = index(c)
        if c not in (0, 1):
            raise ValueError('channel')
        context = _context(origin, XG, entries, mode)
        return self._channel(_vec(a, 4, 0, S), index(r), index(t), c, context, reverse)

    def plan(self, origin, old16, plain16, XG, entries, mode='pcm'):
        """Return nonzero XOR masks keyed by 2*i+c, with i relative to origin.

        origin is the absolute first frame of the tail. old16 and plain16
        are terminal states. entries[bits] is the ordinary state just BEFORE
        the four frames for output depth bits, not the state before the edit.
        """
        context = _context(origin, XG, entries, mode)
        masks = {}
        for c, (r, t) in enumerate(four.residuals(old16, plain16)):
            a = tuple(digit(context[0], i, c) for i in range(4))
            b = self._channel(a, r, t, c, context, False)
            for i, (x, y) in enumerate(zip(a, b)):
                if x != y:
                    masks[2*i+c] = x ^ y
        return masks

    def inverse(self, origin, old16, plain16, XG, entries, plan, mode='pcm'):
        """Decode the mask into transformed A words, then recover (L[4], R[4])."""
        context = _context(origin, XG, entries, mode)
        mask = [0]*8
        for key, value in plan.items():
            key, value = index(key), index(value)
            if not 0 <= key < 8 or not 0 <= value < S:
                raise ValueError('mask')
            mask[key] = value
        result = []
        for c, (r, t) in enumerate(four.residuals(old16, plain16)):
            b = tuple(digit(context[0], i, c) ^ mask[2*i+c] for i in range(4))
            result.append(self._channel(b, r, t, c, context, True))
        return tuple(result)


def _require(ok, tag):
    if not ok:
        raise ArithmeticError(tag)


def _check_table(opt, k, g, h, mode):
    """Recompute admissibility, codes, costs and dual constraints in Python."""
    m = 1 << k
    q = 16*m
    src, dst = (m-1, 0, m//3, 7), (0, m-1, 17, m//2)
    B = _aux(107, 1)
    XG = (-_LIMIT, -151717, q//2, _LIMIT-1)
    entry = (-q//2, q//2-1)
    perm, u, v = opt.matching(k, g, h, src, dst, B, XG, entry, mode, True)
    _require(set(perm) == set(range(256)), 'permutation')

    def render(d, low):
        e, f = entry
        codes = []
        for a, l, b, x in zip(d, low, B, XG):
            raw = x + a*m + l - b % q + 2*e - f
            y = (raw+q//2)//q
            e, f = raw-y*q, e
            codes.append(y)
        return codes

    A = [render(d, src) for d in four.V[g]]
    C = [render(d, dst) for d in four.V[h]]
    total = digit_sse = word_sse = edges = 0
    for i, a in enumerate(four.V[g]):
        for j, b in enumerate(four.V[h]):
            delta = [x-y for x, y in zip(a, b)]
            if max(map(abs, delta)) > 6:
                _require(perm[i] != j, 'forbidden edge')
                continue
            edges += 1
            d = sum(z*z for z in delta)
            s = sum((x-y)**2 for x, y in zip(A[i], C[j]))
            cost = d + (_M*s if mode == 'pcm' else 0)
            _require(cost >= u[i]+v[j], 'dual inequality')
            if perm[i] == j:
                _require(cost == u[i]+v[j], 'tightness')
                total += cost
                digit_sse += d
                word_sse += sum((x-y+m*z)**2 for x, y, z in zip(src, dst, delta))
    fixed = 256*sum((x-y)**2 for x, y in zip(src, dst))
    _require(word_sse == fixed+m*m*digit_sse, 'word SSE identity')
    _require(total == sum(u)+sum(v), 'duality gap')
    return edges


def selftest(dll_path):
    """Standard library only. Also check a splice against the Python renderer."""
    from core import G0, render
    opt = Opt(dll_path)
    x = [(-32768, 32767), (0, -1), (12000, -12345), (9, 0), (44, 71),
         (-3, -7), (-187, 91), (32767, -32768), (2, 4), (1, 0), (0, 0)]
    orig = [G0]*len(x)
    gain = [G0, G0, 0, G0-1, 12, 15*S//16, G0, 971, G0, G0, G0]
    begin, stop = 103, 8
    start = stop-4
    origin = begin+start
    XG = [[s*g for s in pair] for pair, g in zip(x[start:stop], gain[start:stop])]
    entries, old, plain = {}, {}, {}
    for bits in DEPTHS:
        entries[bits] = render(x[:start], gain[:start], bits, begin)[1]
        old[bits] = render(x[:stop], orig[:stop], bits, begin)[1]
        plain[bits] = render(x[:stop], gain[:stop], bits, begin)[1]
    args = origin, old[16], plain[16], XG, entries
    original = tuple(tuple(digit(origin, i, c) for i in range(4)) for c in range(2))
    fixed = four.plan4(4, origin, old[16], plain[16])
    edges = 0
    for mode in ('pcm', 'word'):
        for k, g, h in ((12, 0, 255), (16, 195, 195), (20, 246, 29)):
            edges += _check_table(opt, k, g, h, mode)
        p = opt.plan(*args, mode)
        _require(opt.plan(*args, mode) == p, 'determinism')
        _require(opt.inverse(*args, p, mode) == original, 'round trip')
        _require(not opt.plan(origin, plain[16], plain[16], XG, entries, mode), 'identity')
        for key in range(8):
            _require((p.get(key, 0)^fixed.get(key, 0)) % 4096 == 0, 'fixed low bits')
        full = {2*start+i: v for i, v in p.items()}
        for bits in DEPTHS:
            tail = slice(2*stop, None)
            _, state = render(x[start:stop], gain[start:stop], bits, origin, p, entries[bits])
            _require(state == old[bits], 'terminal state')
            y0, s0 = render(x, orig, bits, begin)
            y, s = render(x, gain, bits, begin, full)
            _require(s == s0 and y[tail] == y0[tail], 'suffix')
    print('R9 self-test passed: 6 dual certificates,', edges,
          'admissible edges, both modes, 3 output depths')


if __name__ == '__main__':
    import sys
    selftest(sys.argv[1])

