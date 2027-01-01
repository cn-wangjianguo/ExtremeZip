#include "pair.hpp"
#include "compact.hpp"
#include "launcher.hpp"
#include <cstring>

namespace ez {
namespace {
using Magic = std::array<unsigned char,8>;
constexpr Magic magic{'E','Z','I','N','D','E','X','1'};
constexpr Magic refMagic{'E','Z','T','K','T','0','1','3'};
// An unusually long, mostly CJK basename can take 765 UTF-8 bytes.
// For these paths the high bit selects UTF-16LE, without a trailing NUL.
constexpr uint32_t utf16Flag = 0x80000000u;
std::string encodeName(const Path& path, bool& utf16) {
    auto s = utf8(path.native());
    size_t wideBytes = path.native().size() * sizeof(wchar_t);
    utf16 = s.size()>757 && wideBytes<s.size();
    if (utf16) s.assign(reinterpret_cast<const char*>(path.c_str()),wideBytes);
    return s;
}
template<class T> void put(Bytes& b, const T& value) {
    const auto* p = reinterpret_cast<const uint8_t*>(&value);
    b.insert(b.end(),p,p+sizeof(T));
}
struct Parser {
    const Bytes& b;
    size_t pos = 0;
    const uint8_t* take(size_t n) {
        if (n > b.size()-pos) fail(L"文件清单被截断。");
        pos += n;
        return b.data()+pos-n;
    }
    template<class T> T get() {
        T value{};
        std::memcpy(&value,take(sizeof(T)),sizeof(T));
        return value;
    }
};
Bytes load(const Path& p, U64& n, Bytes& tool, std::string& guide,const Footer& footer) {
    File f(p);
    n = f.size();
    if (n < zipLength(92) || n > (footer.launcher() ? maxTicketZip : zipLength(maxIndex,maxToolSize))) fail(L"ZIP 长度不符合配对格式。");
    Bytes archive(static_cast<size_t>(n));
    f.read(archive.data(), DWORD(n));
    if (footer.launcher()) return readLaunchZip(archive,guide,footer);
    return unwrapZip(archive,&tool,&guide);
}
// Long 1.3 manifests stay in the data file without their key. Reconstruct
// exactly the same index byte sequence as for the inline format, then hash it.
Bytes expandDirect(File& exe, const Footer& footer, const Bytes& ticket, U64& end) {
    Parser r{ticket};
    if (ticket.size()!=directTicketSize || r.get<Magic>()!=refMagic || r.get<Id>()!=footer.id)
        fail(L"专属解压器与配对 ZIP 不匹配。");
    auto key = r.get<Hash>();
    const U64 size = r.get<U64>();
    if (size<4 || size>maxIndex-indexHeader-digestBytes || size+footer.stub>end)
        fail(L"文件清单长度无效。");
    end -= size;
    Bytes b;
    b.reserve(indexHeader+size+digestBytes);
    put(b,magic);
    put(b,footer.id);
    put(b,key);
    b.resize(indexHeader+size);
    exe.seek(end);
    exe.read(b.data()+indexHeader,DWORD(size));
    put(b,r.get<Hash>());
    return b;
}
}
Bytes directTicket(const Index& idx) {
    Bytes ticket;
    put(ticket,refMagic);
    put(ticket,idx.id);
    put(ticket,idx.key);
    put(ticket,U64(idx.meta-indexHeader-digestBytes));
    return ticket;
}
void Index::add(Entry entry) {
    checkPath(entry.path);
    if (entry.size > (1ULL<<60) || bytes > (1ULL<<60)-entry.size || (entry.dir && entry.size))
        fail(L"文件大小无效或总量过大。");
    bool utf16{};
    meta += 61 + encodeName(entry.path,utf16).size() + (entry.compressed ? 8 : 0);
    if (meta > maxIndex || entries.size() >= maxNodes) fail(L"文件太多。每次最多 100,000 项，清单最多 64 MiB。");
    bytes += entry.size;
    stored += entry.stored();
    if (!entry.dir) ++files;
    entries.push_back(std::move(entry));
}
Bytes encode(const Index& idx) {
    Bytes b;
    b.reserve(idx.meta);
    put(b,magic);
    put(b,idx.id);
    put(b,idx.key);
    put(b,uint32_t(idx.entries.size()));
    for (const auto& e : idx.entries) {
        bool utf16{};
        auto name = encodeName(e.path,utf16);
        put(b,uint8_t(e.compressed ? 2 : e.dir ? 1 : 0));
        put(b,uint32_t(name.size()) | (utf16 ? utf16Flag : 0));
        b.insert(b.end(),name.begin(),name.end());
        put(b,e.size);
        if (e.compressed) put(b,e.compressed);
        put(b,e.iv);
        put(b,e.hash);
    }
    return b;
}
Footer readFooter(File& exe) {
    Footer f, expected;
    auto n = exe.size();
    if (n < sizeof(f)) fail(L"解压器已截断。");
    exe.seek(n-sizeof(f));
    exe.read(&f,sizeof(f));
    if (memcmp(f.magic,expected.magic,7) || (f.magic[7]!='1' && !f.compact() && !f.direct13()) ||
        f.stub < 1024 || f.stub > n-sizeof(f) || ((f.compact() || f.direct13()) && f.stub>maxToolSize))
        fail(L"无效的专属解压器，文件可能已损坏或下载不完整。");
    return f;
}
Index readIndex(const Path& p, File& package, const Footer& f, U64 exeSize, U64& zipSize,const Job* job) {
    if (job) job->check();
    Bytes tool;
    std::string guide;
    auto b = load(p,zipSize,tool,guide,f);
    U64 payloadEnd = exeSize-sizeof(f);
    Index idx;
    if (f.compact()) {
        Hash readerHash{};
        b = expandIndex(package,f,b,guide,payloadEnd,readerHash);
        idx.toolHash = readerHash;
    } else if (!guide.empty()) fail(L"ZIP 版本与专属解压器不匹配。");
    if (f.direct13()) {
        if (zipSize>maxTicketZip || !tool.empty()) fail(L"1.3 配对 ZIP 格式无效。");
        if (b.size()==directTicketSize) b=expandDirect(package,f,b,payloadEnd);
    }
    if (b.size()<92) fail(L"清单长度异常。");
    Parser r{b};
    if (!tool.empty()) {
        if (tool.size()!=f.stub) fail(L"随包还原工具与专属解压器的程序长度不一致。");
        idx.toolHash = sha256(tool.data(),ULONG(tool.size()));
    }
    if (r.get<Magic>() != magic) fail(L"ZIP 版本或格式不正确。");
    idx.id = r.get<Id>();
    if (idx.id != f.id) fail(L"ZIP 与解压器配对编号不匹配。请使用同一次生成的两个文件。");
    if (!f.compact() && sha256(b.data(), ULONG(b.size()-32)) != f.indexHash)
        fail(L"ZIP 清单校验失败，配对文件可能已损坏。");
    idx.key = r.get<Hash>();
    auto count = r.get<uint32_t>();
    if (!count || count > maxNodes) fail(L"文件清单条目数量无效。");
    std::set<Path,PathLess> seen, dirs;
    bool compressed = false;
    while (count--) {
        if (job) job->check();
        Entry e;
        auto type = r.get<uint8_t>();
        if (type>1 && !(type==2 && (f.direct13() || f.compressedLauncher())))
            fail(L"不支持此条目类型。");
        e.dir = type==1;
        auto field = r.get<uint32_t>();
        auto len = field & ~utf16Flag;
        if (!len || len > 128000) fail(L"文件名长度异常。");
        if (field & utf16Flag) {
            if (len%2 || len>64000) fail(L"UTF-16 路径长度异常。");
            std::wstring name(len/2,0);
            std::memcpy(name.data(),r.take(len),len);
            utf8(name);
            e.path = name;
        } else e.path = wide(std::string(reinterpret_cast<const char*>(r.take(len)),len));
        checkPath(e.path);
        if (!seen.insert(e.path).second) fail(L"文件清单含同名项目。");
        auto parent = e.path.parent_path();
        if (!parent.empty() && !dirs.count(parent)) fail(L"文件清单含无效父目录。");
        if (e.dir) dirs.insert(e.path);
        e.size = r.get<U64>();
        if (type==2) {
            compressed = true;
            e.compressed = r.get<U64>();
            if (!e.compressed || e.compressed>=e.size || e.compressed>payloadEnd-f.stub)
                fail(L"清单中的压缩长度无效。");
        }
        e.iv = r.get<Id>();
        e.hash = r.get<Hash>();
        idx.add(std::move(e));
    }
    if (f.compressedLauncher() && !compressed) fail(L"1.5 配对清单缺少压缩条目。");
    idx.packageHash = r.get<Hash>();
    if (r.pos != b.size() || idx.stored != payloadEnd - f.stub)
        fail(L"解压器数据长度与清单不符。");
    return idx;
}
Path findZip(const Path& exe, const Job* job) {
    auto path = absolutePath(exe);
    File in(path);
    auto f = readFooter(in);
    auto n = in.size();
    auto dir = path.parent_path();
    for (const auto& name : children(dir,job,L"*.zip")) {
        if (job) job->check();
        try {
            // Read only the fixed prefix of unrelated archives.
            auto z = dir/name;
            File t(z);
            if (t.size()<zipLength(92) || t.size()>zipLength(maxIndex,maxToolSize)) continue;
            t.seek(f.launcher() ? t.size()-launchIdFromEnd : 38+8);
            Id id{};
            t.read(id.data(),ULONG(id.size()));
            if (f.id != id) continue;
            U64 size{};
            readIndex(z,in,f,n,size,job);
            return z;
        } catch (const Cancelled&) { throw; }
          catch (const std::runtime_error&) { /* Ignore unrelated / unreadable ZIPs. */ }
    }
    return {};
}

Path findPackageForZip(const Path& ticket) {
    // Discovery is a hint. Never start any neighboring file or use its name
    // alone to pair. restore() reopens and verifies both originals on Start.
    try {
        const auto zip=absolutePath(ticket);
        File hint(zip);
        auto length=hint.size();
        if (length<zipLength(92) || length>zipLength(maxIndex,maxToolSize)) return {};
        Id regular{},launcher{};
        hint.seek(38+8); // pair.bin local header + format tag
        hint.read(regular.data(),DWORD(regular.size()));
        hint.seek(length-launchIdFromEnd);
        hint.read(launcher.data(),DWORD(launcher.size()));
        const auto dir=zip.parent_path();
        Path match;
        for (const auto& name: children(dir,nullptr,L"专属解压器*.exe")) {
            try {
                auto path=dir/name;
                File package(path);
                const auto footer=readFooter(package);
                if (footer.id!=(footer.launcher() ? launcher : regular)) continue;
                U64 zipSize{};
                readIndex(zip,package,footer,package.size(),zipSize);
                if (!match.empty()) return {}; // several valid copies: let the user choose
                match=path;
            } catch (const std::runtime_error&) { /* Not a readable pair. */ }
        }
        return match;
    } catch (const std::runtime_error&) { return {}; }
}

bool isBareReader() {
    // Both variants use the exact same compiled program. Only a packaged
    // reader has a payload ending in a valid footer. Never execute that data.
    File input(self());
    if (input.size()>maxToolSize) return false;
    try { readFooter(input); return false; }
    catch (const std::runtime_error&) { return true; }
}

Path findPackageBesideTool(const Path& tool) {
    const Path dir = absolutePath(tool).parent_path();
    // The compact workflow extracts Restore.exe directly beside the pair.
    // Multiple candidates require an explicit choice in the GUI.
    try {
        Path only;
        const auto names = children(dir,nullptr,L"专属解压器*.exe");
        for (const auto& name : names) {
            try {
                File input(dir/name);
                if (!readFooter(input).compact()) continue;
                if (!only.empty()) return {};
                only = dir/name;
            } catch (const std::runtime_error&) {}
        }
        if (!only.empty()) return only;
    } catch (const std::runtime_error&) {}
    Id wanted{};
    try {
        // The extracted pair.bin is a discovery hint only. The original ZIP
        // still supplies the key and index through the normal verification path.
        File hint(dir/L"pair.bin");
        if (hint.size()<92 || hint.size()>maxIndex) return {};
        Magic signature{};
        hint.read(signature.data(),DWORD(signature.size()));
        if (signature!=magic && std::memcmp(signature.data(),"EZTKT012",8)!=0) return {};
        hint.read(wanted.data(),DWORD(wanted.size()));
    } catch (const std::runtime_error&) { return {}; }
    // Explorer's Extract All normally creates one subdirectory. Do not recurse,
    // inspect unrelated executables or launch any candidate by its filename.
    for (const Path& folder : {dir,dir.parent_path()}) {
        try {
            if (folder.empty() || !(attributes(folder)&FILE_ATTRIBUTE_DIRECTORY)) continue;
            auto names = children(folder,nullptr,L"专属解压器*.exe");
            for (const auto& name : names) {
                try {
                    Path path = folder/name;
                    File file(path);
                    if (readFooter(file).id==wanted) return path;
                } catch (const std::runtime_error&) {}
            }
        } catch (const std::runtime_error&) {}
    }
    return {};
}
}
