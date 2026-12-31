#pragma once
#include "pair.hpp"
#include <memory>
#include <zstd.h>

namespace ez {
// A compressor is reused across files. The consumer receives full 1 MiB
// chunks followed by one last chunk, possibly empty, for CBC padding.
using Consume = std::function<void(uint8_t*,DWORD,bool)>;
struct Measurement {
    U64 length;
    Hash digest;
};
class Compressor {
    std::unique_ptr<ZSTD_CCtx,decltype(&ZSTD_freeCCtx)> ctx{ZSTD_createCCtx(),ZSTD_freeCCtx};
    Bytes input, output;
    int workers=-1, currentLevel=0;
public:
    Compressor(int level, int threads);
    void configure(int level,int threads);
    Measurement stream(const Entry& e, bool compress, Job& job, U64 base,
                       U64 total, const std::wstring& label, const Consume& sink = {});
};
class Decompressor {
    std::unique_ptr<ZSTD_DCtx,decltype(&ZSTD_freeDCtx)> ctx{ZSTD_createDCtx(),ZSTD_freeDCtx};
    Bytes output;
    U64 remaining = 0;
    bool ended = false;
public:
    Decompressor();
    void begin(U64 size);
    void push(const uint8_t* data, DWORD n, bool last, File& out, Job& job,
              const std::wstring& label, U64& done, U64 target);
};
}
