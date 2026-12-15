// R10.1 forward-only query, off=13, flags=3. Compile this file alone:
// g++ -std=c++17 -O3 -static -shared lazy.cpp -o lazy.dll
// The DLL also exports the original safe4 for full certificates and inverses.
#include "cascade.cpp"

namespace lazy {
using namespace cascade;
constexpr int off = 13;
constexpr int mask = 0x333 << off;
constexpr int side = 16;
using Grid = int[side][side];

// One depth of cascade::phase. Forbidden edges stay at F.
template<int K>
inline int add(int cost, const Vector& x, const Vector& d, Loss limit) {
    constexpr int m = (1 << (16 + 4*K)) - 1;
    if (cost >= F) return F;
    for (int l = 0; l < 4; ++l)
        if (std::abs((x.a[l] & m) - (d.a[l] & m)) > 2*m/5) return F;
    const Loss cur = loss(x.y[K], d.y[K]);
    return (cur.ss > limit.ss || cur.pk > limit.pk || cur.count > limit.count)
           ? F : cost + cur.ss;
}
// Once the low 20 bits are fixed, the carry into the last nibble of
// guard::anchor is fixed. Changing rank bits 8..11 adds dz and dw at bit
// 21 to the last two words. The first two change by dz+2*dw and
// -2*dz-3*dw modulo 2^24. Thus the top-nibble source group g is fixed;
// so is the target group h. Read both from a seed with high rank zero.
inline int top_group(const int* a) {
    const int x = a[0] >> 20, y = a[1] >> 20;
    const int z = a[2] >> 20, w = a[3] >> 20;
    return 16*((x - z - 2*w) & 15) + ((y + 2*z + 3*w) & 15);
}

// Specialization of cascade::compute at k=2; all expressions after
// reducing the products have magnitude below 8*2^24. The shifted
// numerator is nonnegative even for a negative C++ remainder.
inline void top_codes(Vector& x, const int* bias, const I* entry) {
    constexpr int q = 1 << 24;
    int e = int(entry[4]), f = int(entry[5]);
    for (int l = 0; l < 4; ++l) {
        const int v = bias[l] + 2*e - f + x.a[l];
        const int t = (v + q/2 + 4*q)/q - 4;
        x.y[2][l] = t;
        f = e;
        e = v - q*t;
    }
}

void expand(Tape& tape, int r, int t, int s0, int s1, int x2, int x3,
            const I* B, const I* xg, const I* entry, const uint8_t* table) {
    constexpr int full = guard::MASK;
    constexpr int low = (1 << 20) - 1;
    int bias[4];
    for (int l = 0; l < 4; ++l)
        bias[l] = int(xg[l] % (1 << 24) - (B[l] & full));
    int g[256], h[256];
    for (int i = 0; i < 256; ++i) {
        auto& x = tape.x[i];
        auto& d = tape.d[i];
        const int z = x2 | (((i >> 2) & 3) << 13) | (((i >> 6) & 3) << 17);
        const int w = x3 | ((i & 3) << 13) | (((i >> 4) & 3) << 17);
        x.a[0] = (s0 - s1 + z + 2*w) & full;
        x.a[1] = (s1 - 2*z - 3*w) & full;
        x.a[2] = z;
        x.a[3] = w;
        std::fill_n(d.a, 4, 0);
        guard::anchor(x.a, d.a, r, t, table);
        compute(x, B, xg, entry);
        compute(d, B, xg, entry);
        g[i] = top_group(x.a);
        h[i] = top_group(d.a);
        tape.dest[i] = i;
    }
    for (int j = 256; j < M; ++j) {
        const int i = j & 255;
        auto& x = tape.x[j];
        auto& d = tape.d[j];
        x = tape.x[i];
        d = tape.d[i];
        x.a[2] |= ((j >> 10) & 3) << 21;
        x.a[3] |= ((j >> 8) & 3) << 21;
        const int z = x.a[2], w = x.a[3];
        x.a[0] = (s0 - s1 + z + 2*w) & full;
        x.a[1] = (s1 - 2*z - 3*w) & full;
        const int code = table[(256*g[i] + h[i])*256 + 16*(z >> 20) + (w >> 20)];
        const int v = code >> 4, b = code & 15;
        d.a[0] = (d.a[0] & low) | ((((h[i] >> 4) + v + 2*b) & 15) << 20);
        d.a[1] = (d.a[1] & low) | (((h[i] - 2*v - 3*b) & 15) << 20);
        d.a[2] = (d.a[2] & low) | (v << 20);
        d.a[3] = (d.a[3] & low) | (b << 20);
        top_codes(x, bias, entry);
        top_codes(d, bias, entry);
        tape.dest[j] = j;
    }
}

// Groups in the first phase start with dest[i] = i. For fixed low two
// rank digits, changing the third changes words only at bit 21 and above.
// The guards and code losses on the low 16 and low 20 bits are therefore
// constant across these 16 groups, for every one of their 256 edges.
void prepare(const Tape& tape, Grid (&prefix)[side]) {
    for (int b = 0; b < side; ++b) {
        const int base = b * side;
        for (int i = 0; i < side; ++i) {
            const Vector& x = tape.x[base+i];
            const Vector& ref = tape.d[base+i];
            const Loss lo = loss(x.y[0], ref.y[0]);
            const Loss mid = loss(x.y[1], ref.y[1]);
            for (int j = 0; j < side; ++j) {
                const Vector& d = tape.d[base+j];
                prefix[b][i][j] = add<1>(add<0>(0, x, d, lo), x, d, mid);
            }
        }
    }
}

// The row being queried is not an input to a group. The columns are the
// previous destinations in the original order. Limits use the fixed anchor.
template<int H>
bool group(Tape& tape, int base, const Grid* prefix) {
    constexpr int step = 1 << (4*H);
    int old[side], perm[side];
    Grid cost;
    for (int i = 0; i < side; ++i) old[i] = tape.dest[base + step*i];
    for (int i = 0; i < side; ++i) {
        const Vector& x = tape.x[base + step*i];
        const Vector& ref = tape.d[base + step*i];
        const Loss hi = loss(x.y[2], ref.y[2]);
        const Loss lo = loss(x.y[0], ref.y[0]);
        const Loss mid = loss(x.y[1], ref.y[1]);
        for (int j = 0; j < side; ++j) {
            const Vector& d = tape.d[old[j]];
            int z;
            if constexpr (H == 0) {
                z = add<2>((*prefix)[i][j], x, d, hi);
            } else if constexpr (H == 1) {
                z = add<0>(add<2>(add<1>(0, x, d, mid), x, d, hi), x, d, lo);
            } else {
                z = add<1>(add<0>(add<2>(0, x, d, hi), x, d, lo), x, d, mid);
            }
            if (i == j && z >= F) return false;
            cost[i][j] = z >= F ? F : z*17 + int(i != j);
        }
    }
    // Frozen tie policy, complete matching, and all dual inequalities.
    if (!cascade::assign(cost, perm)) return false;
    for (int i = 0; i < side; ++i)
        tape.dest[base + step*i] = old[perm[i]];
    return true;
}

// Write a rank as [high | middle | low] in base 16. The last group needs
// all high digits with the requested low byte. These come from 16 middle
// groups sharing the low digit. Together they read all 256 first groups.
// Disjoint groups within one phase never read one another's outputs.
bool query(Tape& tape, int rank) {
    Grid prefix[side];
    prepare(tape, prefix);
    for (int base = 0; base < M; base += side)
        if (!group<0>(tape, base, &prefix[(base >> 4) & 15])) return false;
    for (int high = 0; high < side; ++high)
        if (!group<1>(tape, (high << 8) | (rank & 15), nullptr)) return false;
    return group<2>(tape, rank & 255, nullptr);
}
} // namespace lazy

API int lazy4(int r, int t, int s0, int s1, int x2, int x3, int rank,
              const int64_t* B, const int64_t* xg, const int64_t* entry,
              const uint8_t* table, int* out) {
    using namespace cascade;
    for (int a : {r, t, s0, s1, x2, x3})
        if (a < 0 || a > guard::MASK) return 1;
    if (((x2|x3) & lazy::mask) || rank < 0 || rank >= M ||
        !B || !xg || !entry || !table || !out) return 1;
    for (int i = 0; i < 6; ++i) {
        const int h = 1 << (15 + 4*(i/2));
        if (entry[i] < -h || entry[i] >= h) return 1;
    }
    std::unique_ptr<Tape> tape(new(std::nothrow) Tape);
    if (!tape) return 2;
    lazy::expand(*tape, r, t, s0, s1, x2, x3, B, xg, entry, table);
    if (!lazy::query(*tape, rank)) return 3;
    // This checks the partially evaluated permutation, not a certificate
    // for the full block. Only the requested output is returned.
    bool seen[M] = {};
    for (int j : tape->dest) {
        if (j < 0 || j >= M || seen[j]) return 4;
        seen[j] = true;
    }
    std::copy_n(tape->d[tape->dest[rank]].a, 4, out);
    return 0;
}
