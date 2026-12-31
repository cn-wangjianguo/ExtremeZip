#include "stream.hpp"

namespace ez {
Decompressor::Decompressor() : output(bufferSize) {
    if (!ctx || ZSTD_isError(ZSTD_DCtx_setParameter(ctx.get(),ZSTD_d_windowLogMax,23)))
        fail(L"无法初始化 Zstandard 还原器。");
}
void Decompressor::begin(U64 size) {
    if (ZSTD_isError(ZSTD_DCtx_reset(ctx.get(),ZSTD_reset_session_only)))
        fail(L"无法重置 Zstandard 还原器。");
    remaining = size;
    ended = false;
}
void Decompressor::push(const uint8_t* data, DWORD n, bool last, File& out, Job& job,
                        const std::wstring& label, U64& done, U64 target) {
    // An exact multiple of the I/O buffer can be followed by a final
    // all-padding AES block. Accept a zero-byte final feed in this case.
    if (ended && n) fail(L"压缩帧后存在多余数据。");
    ZSTD_inBuffer src{data,n,0};
    while (!ended) {
        job.report(label,done,target);
        ZSTD_outBuffer dst{output.data(),output.size(),0};
        const size_t old = src.pos;
        size_t ret = ZSTD_decompressStream(ctx.get(),&dst,&src);
        if (ZSTD_isError(ret)) fail(L"Zstandard 数据损坏，无法完整还原。");
        if (dst.pos>remaining) fail(L"解压结果超过清单中的原始长度。");
        if (dst.pos) {
            out.write(output.data(),DWORD(dst.pos));
            remaining -= dst.pos;
            done += dst.pos;
        }
        ended = ret==0;
        if (ended && src.pos<src.size) fail(L"压缩帧后存在多余数据。");
        if (src.pos==src.size && dst.pos<dst.size) break;
        if (!ended && old==src.pos && !dst.pos) fail(L"无法继续读取压缩数据。");
    }
    if (last && (!ended || remaining)) fail(L"压缩帧被截断或还原长度不符。");
}
}
