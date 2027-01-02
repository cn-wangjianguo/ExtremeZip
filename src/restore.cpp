#include "pair.hpp"
#include "stream.hpp"
#include <algorithm>

namespace ez {
namespace {
void checkReader(const Footer& f,const Index& idx) {
    File me(self());
    if (!f.launcher() || me.size()!=f.stub || !idx.toolHash)
        fail(L"还原工具与数据文件不匹配。");
    Bytes data(size_t(f.stub));
    me.read(data.data(),DWORD(data.size()));
    if (sha256(data.data(),DWORD(data.size()))!=*idx.toolHash)
        fail(L"还原工具校验失败。请重新获取两份原件。");
}

// Retry only opening/reading the original pair. Never restart a write,
// retry a bad digest or relax sharing modes. Check cancellation every 40 ms.
template<class F> auto readPair(Job& job,F&& read) {
    DWORD delay=80;
    const auto start=GetTickCount64();
    for (;;) {
        job.check();
        try { return read(); }
        catch (const WindowsError& e) {
            if (e.code!=ERROR_SHARING_VIOLATION && e.code!=ERROR_LOCK_VIOLATION) throw;
            if (GetTickCount64()-start>=4000)
                fail(L"文件仍被占用，请关闭占用程序后重试。");
        }
        job.report(L"原件暂时被占用，正在重试…",0,0);
        for (DWORD n=0;n<delay && GetTickCount64()-start<4000;n+=40) {
            job.check();
            Sleep(40);
        }
        delay=std::min<DWORD>(delay*2,400);
    }
}

Hash verify(File& file, Bytes& buf, U64& done, U64 target, Job& job, const std::wstring& what) {
    Sha256 hash;
    U64 left = file.size();
    file.seek(0);
    do {
        job.report(what,done,target);
        auto n = DWORD(std::min<U64>(left,buf.size()));
        file.read(buf.data(),n);
        hash.add(buf.data(),n);
        done += n;
        left -= n;
    } while (left);
    return hash.finish();
}
}
void precheck(const Path& package,const Path& ticket,Job& job) {
    const auto exe=absolutePath(package),zip=absolutePath(ticket);
    readPair(job,[&] {
        job.report(L"核对配对编号和还原工具…",0,0);
        File in(exe);
        const auto f=readFooter(in);
        if (!f.launcher()) fail(L"请选择脚本 ZIP 和同一次生成的专属 EXE。");
        U64 length=0;
        const auto idx=readIndex(zip,in,f,in.size(),length,&job);
        job.check();
        checkReader(f,idx);
        job.check();
    });
}

Result restore(const Path& exePath, const Path& zipPath, const Path& output, Job& job) {
    Root root(output);
    auto exe = absolutePath(exePath);
    job.report(L"核对配对信息",0,0);
    auto zip = zipPath.empty() ? findZip(exe,&job) : absolutePath(zipPath);
    if (zip.empty()) fail(L"同目录未找到有效的配对 ZIP。请选择原始 ZIP 文件。");
    // Keep this same read handle for the full hash and restoration. Precheck
    // only makes the GUI ready; it never authorizes a later pair by itself.
    auto in=readPair(job,[&]{return File(exe);});
    const auto ticket=readPair(job,[&]{return File(zip);});
    const auto zone=readPair(job,[&]{
        return std::max(in.downloadZone(exe),ticket.downloadZone(zip));
    });
    auto f = readFooter(in);
    U64 size = in.size(), zipSize = 0;
    Index idx = readPair(job,[&]{
        return readIndex(zip,in,f,size,zipSize,&job);
    });
    if (job.pinnedReader) checkReader(f,idx);
    U64 largest = 0;
    std::vector<Path> tops;
    for (const auto& e : idx.entries) {
        job.check();
        if (!e.path.has_parent_path()) {
            if (existsAt(root.path/e.path))
                fail(L"目标中已存在同名文件或文件夹，未覆盖。请另选空目录。\n" + e.path.native());
            tops.push_back(e.path);
        }
        largest = std::max(largest,e.size);
    }
    checkSpace(root.path,idx.bytes,largest);
    U64 done = 0, target = size + idx.bytes*2;
    Bytes enc(bufferSize), plain(bufferSize+16);
    if (idx.toolHash && !f.compact()) {
        // Verify the ZIP's optional helper against the EXE's prefix, as data.
        // The helper is never loaded or launched by the parser.
        in.seek(0);
        Sha256 prefix;
        for (auto left = f.stub; left;) {
            job.check();
            auto n = DWORD(std::min<U64>(left,enc.size()));
            in.read(enc.data(),n);
            prefix.add(enc.data(),n);
            left -= n;
        }
        if (prefix.finish()!=*idx.toolHash) fail(L"ZIP 内还原工具的 SHA-256 与专属解压器不符。");
    }
    if (verify(in,enc,done,target,job,L"校验解压器 SHA-256")!=idx.packageHash)
        fail(L"专属解压器 SHA-256 校验失败。文件已损坏或被修改。");
    in.seek(f.stub);
    Aes aes(idx.key);
    Decompressor decoder;
    size_t compressedFiles = 0;
    Stage stage(root.path);
    for (const auto& e : idx.entries) {
        job.check();
        if (e.dir) { stage.mkdir(e.path); continue; }
        File out = stage.makeFile(e.path,zone);
        Id iv = e.iv;
        auto left = e.stored();
        U64 content = 0;
        auto label = (e.compressed ? L"正在还原 · Zstandard · " : L"正在还原 · ") + e.path.filename().native();
        if (e.compressed) {
            decoder.begin(e.size);
            ++compressedFiles;
        }
        while (left) {
            job.report(label,done,target);
            auto n = DWORD(std::min<U64>(left,bufferSize));
            in.read(enc.data(),n);
            left -= n;
            auto wrote = aes.run(false,iv,enc.data(),n,plain.data(),ULONG(plain.size()),!left);
            content += wrote;
            if (content>e.contentSize() || (!left && content!=e.contentSize()))
                fail(L"封装数据长度与清单不一致。");
            if (e.compressed) decoder.push(plain.data(),wrote,!left,out,job,label,done,target);
            else {
                out.write(plain.data(),wrote);
                done += wrote;
            }
        }
        if (out.size()!=e.size) fail(L"还原长度校验失败。");
        out.flush();
        out.close();
        File saved(stage.at(e.path));
        if (verify(saved,plain,done,target,job,L"回读校验 · " + e.path.filename().native())!=e.hash)
            fail(L"还原文件 SHA-256 不一致，已停止。\n" + e.path.native());
    }
    job.report(L"全部校验通过，正在保存",target,target);
    stage.commit(tops);
    return {exe,zip,idx.bytes,size,zipSize,idx.files,compressedFiles};
}
}
