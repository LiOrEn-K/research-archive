// Stereo Q24 gain, second-order error feedback. Windows x64, MinGW-w64:
// g++ -std=c++17 -O3 -shared -static oracle.cpp -o oracle.dll
#include <chrono>
#include <stdint.h>

#ifdef _WIN32
#define API extern "C" __declspec(dllexport)
#else
#define API extern "C"
#endif

namespace {
// SplitMix64 finalizer after one increment. Unsigned arithmetic wraps mod 2^64.
uint64_t hash64(uint64_t k) {
    uint64_t z = k + 0x9e3779b97f4a7c15ULL;
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return z ^ (z >> 31);
}

int64_t noise(uint64_t k, uint64_t mask,uint32_t flip) {
    return int64_t((hash64(k)^flip) & mask) - int64_t(hash64(k + 1) & mask);
}
}

// tape: optional per-channel XOR mask, uint32_t[2*n], nullptr is unchanged dither.
// Caller supplies disjoint buffers x[2*n], g[n], st[4], out[2*n].
// x, out: L,R per frame. st: L(t-1), L(t-2), R(t-1), R(t-2) errors.
// Return 0 on success, 1 for invalid arguments, 2 for invalid input state,
// 3 on signed output overflow. Discard out on any error. st changes only on success.
template<class Sample>
static int inner_render(const Sample *x, const int32_t *g, int n, int bits, int origin,
               const uint32_t *tape, int64_t *st, int32_t *out) {
    if (n < 0 || origin < 0 || (bits != 16 && bits != 20 && bits != 24) ||
        !st || (n && (!x || !g || !out))) return 1;
    const int shift = 40 - bits;
    const int64_t q = 1LL << shift;
    const int64_t limit = 1LL << (bits - 1);
    for (int j = 0; j < 4; ++j)
        if (st[j] < -q/2 || st[j] >= q/2) return 2;
    int64_t recent[2] = {st[0], st[2]}, older[2] = {st[1], st[3]};

    for (int64_t i = 0; i < n; ++i) {
        const int64_t gain = g[i];
        for (int c = 0; c < 2; ++c) {
            const int64_t j = 2*i + c;
            const uint64_t k = uint64_t(4*(origin+i) + 2*c);
            const int64_t d = noise(k, uint64_t(q-1), tape ? tape[j] : 0u);
            const int64_t u = x[j]*gain + 2*recent[c] - older[c] + d;
            // |x*gain| <= 2^46, |2e1-e2+d| < 5q/2. A multiple of q
            // makes the shift operand positive, so it rounds down even for u<0.
            constexpr int64_t bias = 1LL << 47;
            const int64_t y = ((u + q/2 + bias) >> shift) - (bias >> shift);
            if (y < -limit || y >= limit) return 3;
            out[j] = int32_t(y);
            older[c] = recent[c];
            recent[c] = u - q*y;
        }
    }
    st[0] = recent[0]; st[1] = older[0];
    st[2] = recent[1]; st[3] = older[1];
    return 0;
}

API int render(const int16_t *x,const int32_t *g,int n,int bits,int origin,const uint32_t *tape,int64_t *st,int32_t *out){
    return inner_render(x,g,n,bits,origin,tape,st,out);
}
// Signed PCM24 in int32 containers; Q16 gain.
API int render24(const int32_t *x,const int32_t *g,int n,int bits,int origin,const uint32_t *tape,int64_t *st,int32_t *out){
    return inner_render(x,g,n,bits,origin,tape,st,out);
}
// One unmeasured warm-up. Time independent renders of a nonempty block,
// including state reset and output writes. st is read-only. out holds the last run.
API int bench_render(const int16_t *x, const int32_t *g, int n, int bits, int origin,
                     const uint32_t *tape, const int64_t *st, int32_t *out, int repeats,
                     double *ns_per_block) {
    if (!ns_per_block || !st || n <= 0 || repeats <= 0) return 1;
    using Clock = std::chrono::steady_clock;
    auto *volatile call = &render; // Keep every call even when results repeat.
    const auto run = [&]() {
        int64_t current[4] = {st[0], st[1], st[2], st[3]};
        return call(x, g, n, bits, origin, tape, current, out);
    };
    if (int rc = run()) return rc;
    const auto start = Clock::now();
    for (int r = 0; r < repeats; ++r)
        if (int rc = run()) return rc;
    const auto elapsed = Clock::now() - start;
    *ns_per_block = std::chrono::duration<double, std::nano>(elapsed).count() / repeats;
    return 0;
}
