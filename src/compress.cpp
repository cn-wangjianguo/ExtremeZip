#include "stream.hpp"
#include <algorithm>

namespace ez {
namespace {
size_t checked(size_t code) {
    if (ZSTD_isError(code))
        fail(L"Zstandard 压缩失败。 " + wide(ZSTD_getErrorName(code)));
    return code;
}
// Prefer one worker per available physical core. Sharing a core with a
// second compression job can increase contention and memory usage.
int automaticWorkers() {
    SYSTEM_INFO sys{};
    GetSystemInfo(&sys);
    int count=std::clamp(int(sys.dwNumberOfProcessors),1,8);
    DWORD size=0;
    DWORD_PTR mask=0,systemMask=0;
    if (GetLogicalProcessorInformation(nullptr,&size) || GetLastError()!=ERROR_INSUFFICIENT_BUFFER ||
        !size || !GetProcessAffinityMask(GetCurrentProcess(),&mask,&systemMask)) return count;
    std::vector<SYSTEM_LOGICAL_PROCESSOR_INFORMATION> info(size/sizeof(SYSTEM_LOGICAL_PROCESSOR_INFORMATION));
    if (!GetLogicalProcessorInformation(info.data(),&size)) return count;
    int cores=0;
    for (const auto& p : info) {
        if (p.Relationship==RelationProcessorCore && (mask&p.ProcessorMask)) ++cores;
    }
    return cores ? std::min(cores,count) : count;
}
}
int compressionThreads(int level,int threads) {
    if (level<1 || level>19 || threads<0 || threads>16) fail(L"压缩等级或线程数超出范围。");
    int count=threads ? threads : automaticWorkers();
    // Leave room for Windows and the input, output and trial-frame buffers.
    // This is a conservative scheduling estimate, not a process memory limit.
    MEMORYSTATUSEX mem{};
    mem.dwLength=sizeof(mem);
    if (GlobalMemoryStatusEx(&mem)) {
        const U64 perWorkerMiB=level<=8 ? 32 : level<=12 ? 96 : level<=16 ? 144 : 208;
        U64 budget=std::min(mem.ullAvailPhys,mem.ullAvailPageFile)/3;
        count=std::min(count,int(std::clamp<U64>(budget/(perWorkerMiB<<20),1,16)));
    }
    return count;
}
Compressor::Compressor(int level,int threads) : input(bufferSize), output(bufferSize) {
    if (!ctx) fail(L"无法分配压缩内存。");
    configure(level,threads);
}
void Compressor::configure(int level,int threads) {
    if (!level) return; // hash or store only
    const int requested=threads==1 ? 0 : threads;
    if (currentLevel==level && workers==requested) return;
    checked(ZSTD_CCtx_reset(ctx.get(),ZSTD_reset_session_and_parameters));
    workers=requested;
    currentLevel=level;
    checked(ZSTD_CCtx_setParameter(ctx.get(), ZSTD_c_compressionLevel, level));
    checked(ZSTD_CCtx_setParameter(ctx.get(), ZSTD_c_checksumFlag, 1));
    if (workers) {
        checked(ZSTD_CCtx_setParameter(ctx.get(), ZSTD_c_nbWorkers, workers));
        // Each job shares a history with the previous job in the same frame.
        const int jobMiB=level<=8 ? 4 : level<=16 ? 8 : 16;
        checked(ZSTD_CCtx_setParameter(ctx.get(), ZSTD_c_jobSize, jobMiB<<20));
        checked(ZSTD_CCtx_setParameter(ctx.get(), ZSTD_c_overlapLog, level<=2 ? 6 : level<=8 ? 8 : 9));
    }
}
Measurement Compressor::stream(const Entry& e, bool compress, Job& job, U64 base,
                               U64 total, const std::wstring& label, const Consume& sink) {
    File file(e.source);
    if (file.size()!=e.size) fail(L"源文件大小已变化，请重试。\n"+e.path.native());
    if (compress) {
        checked(ZSTD_CCtx_reset(ctx.get(),ZSTD_reset_session_only));
        // Tiny inputs use the synchronous path with no per-file dispatch.
        if (workers) checked(ZSTD_CCtx_setParameter(ctx.get(),ZSTD_c_nbWorkers,
                                                  e.size<=4*bufferSize ? 0 : workers));
        checked(ZSTD_CCtx_setPledgedSrcSize(ctx.get(),e.size));
    }
    Sha256 hash;
    U64 left = e.size, written = 0;
    ZSTD_outBuffer dst{output.data(),output.size(),0};
    do {
        job.report(label,base+e.size-left,total);
        DWORD n = DWORD(std::min<U64>(bufferSize,left));
        file.read(input.data(),n);
        hash.add(input.data(),n);
        left -= n;
        if (!compress) {
            if (sink) sink(input.data(),n,!left);
            written += n;
            continue;
        }
        ZSTD_inBuffer src{input.data(),n,0};
        // Only a zero return from ZSTD_e_end finishes a complete frame.
        for (;;) {
            job.check();
            const size_t pending = checked(ZSTD_compressStream2(ctx.get(),&dst,&src,
                                                left ? ZSTD_e_continue : ZSTD_e_end));
            const bool last = !left && !pending;
            if (dst.pos==dst.size || last) {
                if (sink) sink(output.data(),DWORD(dst.pos),last);
                written += dst.pos;
                dst.pos = 0;
            }
            if (last || (left && src.pos==src.size)) break;
        }
        if (src.pos!=src.size) fail(L"Zstandard 未读取完整的数据块。");
    } while (left);
    return {written,hash.finish()};
}
}
