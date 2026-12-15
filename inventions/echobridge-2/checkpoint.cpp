// Exact single-span deletion baseline for one raw DEFLATE stream (not gzip).
// g++ -std=c++17 -O3 -static checkpoint.cpp -o checkpoint.exe -lz
// checkpoint.exe raw_file output_size crc32_hex gap_size [stride [phase]]
// Cuts are zero-based, including both endpoints. tries counts tested cuts;
// pruned counts remaining cuts made impossible by an irrevocable prefix.
#include <array>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <memory>
#include <stdexcept>
#include <string_view>
#include <vector>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <shellapi.h>
#endif
#include <zlib.h>

using Index = std::uint64_t;
using Buffer = std::vector<Bytef>;
namespace fs = std::filesystem;

static void require(bool ok, const char* why) {
    if (!ok) throw std::runtime_error(why);
}

static Index number(std::string_view text, int base = 10) {
    if (base == 16 && (text.substr(0, 2) == "0x" || text.substr(0, 2) == "0X"))
        text.remove_prefix(2);
    Index n = 0;
    auto r = std::from_chars(text.data(), text.data() + text.size(), n, base);
    require(r.ec == std::errc{} && r.ptr == text.data() + text.size(), "invalid number");
    return n;
}

static fs::path input_path(const char* fallback) {
#ifdef _WIN32
    (void)fallback;
    int count = 0;
    auto args = CommandLineToArgvW(GetCommandLineW(), &count);
    require(args && count > 1, "expected an input path");
    fs::path result(args[1]);
    LocalFree(args);
    return result;
#else
    return fs::path(fallback);
#endif
}

// The uninterrupted prefix and at most one snapshot are live. Retain their
// state/window allocations rather than charging a heap round-trip per cut.
struct Arena {
    struct Slot { void* p = nullptr; size_t size = 0; bool used = false; };
    std::array<Slot, 6> slots{};
    ~Arena() { for (auto& s : slots) std::free(s.p); }
    static voidpf allocate(voidpf opaque, uInt n, uInt width) {
        auto& a = *static_cast<Arena*>(opaque);
        if (!width || size_t(n) > SIZE_MAX / width) return nullptr;
        const size_t size = size_t(n) * width;
        for (auto& s : a.slots) {
            if (!s.used && s.p && s.size == size) { s.used = true; return s.p; }
        }
        for (auto& s : a.slots) {
            if (!s.p) { s = {std::malloc(size), size, true}; return s.p; }
        }
        return nullptr;
    }
    static void release(voidpf opaque, voidpf p) {
        auto& a = *static_cast<Arena*>(opaque);
        for (auto& s : a.slots) if (s.p == p) { s.used = false; return; }
    }
};

struct Stream {
    z_stream z{};
    explicit Stream(Arena& a) {
        z.opaque = &a; z.zalloc = Arena::allocate; z.zfree = Arena::release;
        require(inflateInit2(&z, -MAX_WBITS) == Z_OK, "inflateInit2 failed");
    }
    explicit Stream(z_stream& src) {
        require(inflateCopy(&z, &src) == Z_OK, "inflateCopy failed");
    }
    Stream(const Stream&) = delete;
    Stream& operator=(const Stream&) = delete;
    ~Stream() { inflateEnd(&z); }
};

struct Result {
    std::vector<Index> hits;
    Index eligible = 0, tries = 0, clones = 0;
};

static Result search(Buffer& input, Index n, Index crc, Index gap, Index stride, Index phase) {
    Result result;
    const Index length = input.size() - gap;
    if (phase > length) return result;
    result.eligible = (length - phase) / stride + 1;
    Arena arena;
    Stream prefix(arena);
    z_stream& base = prefix.z;
    // A spare byte distinguishes exact output from overflow. Snapshots only
    // write beyond the prefix; the next prefix increment reuses this space.
    std::unique_ptr<Bytef[]> dst(new Bytef[size_t(n) + 1]);
    base.next_out = dst.get(); base.avail_out = uInt(n + 1);
    uLong running = crc32(0L, Z_NULL, 0);
    for (Index cut = phase; cut <= length; cut += stride) {
        if (base.total_in < cut) {
            const uLong produced = base.total_out;
            base.next_in = input.data() + base.total_in;
            base.avail_in = uInt(cut - base.total_in);
            int rc = inflate(&base, Z_NO_FLUSH);
            // Every later candidate retains these same prefix bytes.
            if (rc == Z_DATA_ERROR || rc == Z_NEED_DICT || base.total_out > n) break;
            require(rc == Z_OK || rc == Z_STREAM_END, "prefix inflate failed");
            running = crc32(running, dst.get() + produced, uInt(base.total_out - produced));
            if (rc == Z_STREAM_END) {
                if (base.total_in == length) {
                    ++result.tries;
                    if (base.total_out == n && running == crc) result.hits.push_back(cut);
                }
                break;
            }
            require(base.avail_in == 0 && base.total_in == cut, "partial prefix input");
        }
        ++result.tries;
        Stream branch(base);
        ++result.clones;
        auto& trial = branch.z;
        trial.next_in = input.data() + cut + gap;
        trial.avail_in = uInt(length - cut);
        int rc = inflate(&trial, Z_FINISH);
        if (rc == Z_BUF_ERROR || rc == Z_DATA_ERROR || rc == Z_NEED_DICT) continue;
        require(rc == Z_STREAM_END, "snapshot inflate failed");
        if (trial.total_in != length || trial.avail_in != 0 || trial.total_out != n) continue;
        if (crc32(running, dst.get() + base.total_out, uInt(n - base.total_out)) == crc)
            result.hits.push_back(cut);
    }
    return result;
}

int main(int argc, char** argv) {
    try {
        require(argc >= 5 && argc <= 7,
                "usage: checkpoint raw_file output_size crc32_hex gap_size [stride [phase]]");
        const Index n = number(argv[2]), crc = number(argv[3], 16), gap = number(argv[4]);
        const Index stride = argc > 5 ? number(argv[5]) : 1;
        const Index phase = argc > 6 ? number(argv[6]) : 0;
        constexpr Index max_io = std::numeric_limits<uInt>::max();
        require(n < max_io && crc <= UINT32_MAX && gap && stride && stride <= max_io &&
                phase < stride, "size, CRC, gap, stride or phase out of range");
        std::ifstream file(input_path(argv[1]), std::ios::binary | std::ios::ate);
        require(file.good(), "cannot open input");
        auto size = file.tellg();
        require(size >= 0 && Index(size) <= max_io && gap <= Index(size), "invalid file length or gap");
        Buffer data(static_cast<size_t>(size));
        file.seekg(0);
        require(bool(file.read(reinterpret_cast<char*>(data.data()), size)), "incomplete file read");
        file.close();
        using Clock = std::chrono::steady_clock;
        auto start = Clock::now();
        auto r = search(data, n, crc, gap, stride, phase);
        double ms = std::chrono::duration<double, std::milli>(Clock::now() - start).count();
        std::cout << "{\"ms\":" << std::setprecision(12) << ms << ",\"tries\":" << r.tries
                  << ",\"eligible\":" << r.eligible << ",\"pruned\":" << r.eligible - r.tries
                  << ",\"clones\":" << r.clones << ",\"hits\":[";
        for (size_t i = 0; i < r.hits.size(); ++i)
            std::cout << (i ? "," : "") << r.hits[i];
        std::cout << "]}\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "inconclusive: " << e.what() << '\n';
        return 2;
    }
}
