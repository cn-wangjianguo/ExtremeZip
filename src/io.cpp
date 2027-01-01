#include "io.hpp"
#include "crypto.hpp"
#include <algorithm>
#include <cwctype>
#include <iomanip>
#include <sstream>
#include <string_view>

namespace ez {
std::string utf8(const std::wstring& s) {
    if (s.empty()) return {};
    int n = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, s.data(), int(s.size()), nullptr, 0, nullptr, nullptr);
    if (n <= 0) throw std::runtime_error("无效的 Unicode 路径");
    std::string out(n, 0);
    WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, s.data(), int(s.size()), out.data(), n, nullptr, nullptr);
    return out;
}
std::wstring wide(const std::string& s) {
    if (s.empty()) return {};
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), int(s.size()), nullptr, 0);
    if (n <= 0) throw std::runtime_error("无效的 UTF-8 名称或错误信息");
    std::wstring out(n, 0);
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), int(s.size()), out.data(), n);
    return out;
}
std::wstring sizeText(U64 n) {
    if (n < 1024) return std::to_wstring(n) + L" B";
    constexpr const wchar_t* units[] = {L"B", L"KiB", L"MiB", L"GiB", L"TiB", L"PiB"};
    double num = double(n);
    int i = 0;
    while (num >= 1024 && i < 5) { num /= 1024; ++i; }
    std::wostringstream out;
    out << std::fixed << std::setprecision(num < 10 ? 2 : 1) << num << L" " << units[i];
    return out.str();
}
[[noreturn]] void fail(const std::wstring& msg) { throw std::runtime_error(utf8(msg)); }
[[noreturn]] void winError(const std::wstring& op, DWORD code) {
    wchar_t msg[512]{};
    FormatMessageW(FORMAT_MESSAGE_FROM_SYSTEM | FORMAT_MESSAGE_IGNORE_INSERTS, nullptr, code,
                   0, msg, DWORD(std::size(msg)), nullptr);
    std::wstring detail = msg;
    if (code == ERROR_DISK_FULL || code == ERROR_HANDLE_DISK_FULL) detail = L"磁盘空间不足，请更换目录或释放空间。";
    if (code == ERROR_ALREADY_EXISTS || code == ERROR_FILE_EXISTS) detail = L"目标已存在，未覆盖。";
    if (code == ERROR_ACCESS_DENIED)
        detail = L"访问被拒绝。请检查能否读取原件，选择有写入权限的空目录。若系统阻止操作，请停止并联系管理员。";
    if (code == ERROR_ACCESS_DISABLED_BY_POLICY) detail = L"系统策略已阻止操作。请停止使用该文件并联系管理员。";
    if (code == ERROR_VIRUS_INFECTED || code == ERROR_VIRUS_DELETED)
        detail = L"安全软件已拦截或移除文件。请停止操作并查看保护记录。";
    throw WindowsError(code,op + L"\n" + detail + L" (Windows " + std::to_wstring(code) + L")");
}
Path display(const Path& p) {
    const auto& s = p.native();
    if (s.compare(0,8,L"\\\\?\\UNC\\") == 0) return L"\\\\" + s.substr(8);
    if (s.compare(0,4,L"\\\\?\\") == 0) return s.substr(4);
    return p;
}
Path absolutePath(const Path& p) {
    if (p.empty()) fail(L"请先选择路径。");
    auto s = display(p).native();
    std::replace(s.begin(), s.end(), L'/', L'\\');
    if (s.compare(0,4,L"\\\\.\\") == 0 || s.compare(0,4,L"\\\\?\\") == 0) fail(L"不支持设备路径。");
    std::wstring buf(32768, 0);
    DWORD n = GetFullPathNameW(s.c_str(), DWORD(buf.size()), buf.data(), nullptr);
    if (!n || n >= 32758) fail(L"路径无效或太长。");
    buf.resize(n);
    while (buf.size() > 3 && buf.back() == L'\\') buf.pop_back();
    if (buf.compare(0,2,L"\\\\") == 0) return L"\\\\?\\UNC\\" + buf.substr(2);
    if (buf.size() < 3 || buf[1] != L':' || buf[2] != L'\\' || !iswalpha(buf[0])) fail(L"请选择有效磁盘路径。");
    return L"\\\\?\\" + buf;
}
Path self() {
    std::wstring buf(32768, 0);
    DWORD n = GetModuleFileNameW(nullptr, buf.data(), DWORD(buf.size()));
    if (!n || n == buf.size()) winError(L"无法获取程序路径");
    buf.resize(n);
    return absolutePath(buf);
}
DWORD attributes(const Path& p) {
    auto a = GetFileAttributesW(p.c_str());
    if (a == INVALID_FILE_ATTRIBUTES) winError(L"无法访问 " + display(p).native());
    if (a & (FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_DEVICE))
        fail(L"为避免链接跳转，不处理重解析点或设备\n" + display(p).native());
    return a;
}
bool existsAt(const Path& p) {
    if (GetFileAttributesW(p.c_str()) != INVALID_FILE_ATTRIBUTES) return true;
    DWORD e = GetLastError();
    if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) return false;
    winError(L"无法检查目标 " + display(p).native(), e);
}
void checkSpace(const Path& root, U64 needed, U64 largest) {
    ULARGE_INTEGER avail{};
    auto dir = root.native();
    if (dir.back() != L'\\') dir += L'\\';
    if (!GetDiskFreeSpaceExW(dir.c_str(), &avail, nullptr, nullptr)) winError(L"读取磁盘剩余空间失败");
    if (avail.QuadPart < needed)
        fail(L"磁盘空间不足。至少需要 " + sizeText(needed) + L"，当前可用 " + sizeText(avail.QuadPart) + L"。");
    if (largest >= 0x100000000ULL) {
        wchar_t vol[32768]{}, type[64]{};
        if (GetVolumePathNameW(root.c_str(), vol, DWORD(std::size(vol))) &&
            GetVolumeInformationW(vol, nullptr, 0, nullptr, nullptr, nullptr, type, DWORD(std::size(type))) &&
            (_wcsicmp(type, L"FAT32")==0 || _wcsicmp(type, L"FAT")==0))
            fail(L"此文件系统无法存放 4 GiB 或更大的单个文件，请选择 NTFS 或 exFAT。");
    }
}
void checkPath(const Path& p) {
    const auto& raw = p.native();
    if (raw.empty() || raw.size() > 32000 || raw.front() == L'\\' || raw.back() == L'\\' ||
        raw.find_first_of(L"/:*?\"<>|") != std::wstring::npos || raw.find(L"\\\\") != std::wstring::npos ||
        std::any_of(raw.begin(), raw.end(), [](wchar_t c) { return c < 32; }))
        fail(L"拒绝不安全的相对路径。");
    for (const auto& part : p) {
        const auto& s = part.native();
        if (s.empty() || s.size() > 255 || s.back() == L'.' || s.back() == L' ')
            fail(L"路径含有不允许的文件名或目录穿越。");
        auto b = s.substr(0,s.find(L'.'));
        while (!b.empty() && b.back()==L' ') b.pop_back();
        for (auto& c : b) if (c >= L'a' && c <= L'z') c -= 32;
        if (b==L"CON" || b==L"PRN" || b==L"AUX" || b==L"NUL" || b==L"CONIN$" || b==L"CONOUT$" ||
            (b.size()==4 && (b.substr(0,3)==L"COM" || b.substr(0,3)==L"LPT") && wcschr(L"0123456789¹²³",b[3])))
            fail(L"拒绝使用 Windows 保留设备名。");
    }
}
std::vector<Path> children(const Path& dir, const Job* job, const wchar_t* mask) {
    WIN32_FIND_DATAW fd{};
    struct Finder {
        HANDLE h;
        ~Finder() { if (h != INVALID_HANDLE_VALUE) FindClose(h); }
    } f{FindFirstFileExW((dir/mask).c_str(), FindExInfoBasic, &fd, FindExSearchNameMatch, nullptr, 0)};
    std::vector<Path> names;
    if (f.h == INVALID_HANDLE_VALUE) {
        if (GetLastError()==ERROR_FILE_NOT_FOUND) return names;
        winError(L"无法列出目录 " + display(dir).native());
    }
    do {
        if (job) job->check();
        if (wcscmp(fd.cFileName,L".") && wcscmp(fd.cFileName,L"..")) names.emplace_back(fd.cFileName);
        if (names.size() > maxNodes) fail(L"单个目录的条目超过 100,000 个。");
    } while (FindNextFileW(f.h,&fd));
    if (GetLastError()!=ERROR_NO_MORE_FILES) winError(L"目录枚举失败");
    return names;
}
namespace {
void rejectLink(HANDLE h, bool directory) {
    FILE_ATTRIBUTE_TAG_INFO a{};
    if (!GetFileInformationByHandleEx(h, FileAttributeTagInfo, &a, sizeof(a))) winError(L"读取文件属性失败");
    if ((a.FileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) ||
        bool(a.FileAttributes & FILE_ATTRIBUTE_DIRECTORY) != directory)
        fail(L"路径类型异常或包含重解析点。");
}
Handle pin(const Path& dir) {
    Handle h(CreateFileW(dir.c_str(), FILE_READ_ATTRIBUTES, FILE_SHARE_READ | FILE_SHARE_WRITE,
        nullptr, OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_BACKUP_SEMANTICS, nullptr));
    if (h.value == INVALID_HANDLE_VALUE) winError(L"无法打开目录 " + display(dir).native());
    rejectLink(h.value, true);
    return h;
}
constexpr auto zoneSuffix = L":Zone.Identifier";
[[noreturn]] void invalidZone() {
    fail(L"原件的网络来源标记异常，已停止还原。请重新获取可信原件。");
}
unsigned parseZone(std::string text) {
    // Read only the zone, never copy or log URLs or unrelated fields.
    if (text.compare(0,3,"\xEF\xBB\xBF")==0) text.erase(0,3);
    if (text.compare(0,2,"\xFF\xFE")==0) {
        if (text.size()%2) invalidZone();
        size_t n = 0;
        for (size_t i=2;i<text.size();i+=2)
            text[n++] = text[i+1] ? '?' : text[i];
        text.resize(n);
    }
    // Explorer on Windows 11 can include the final string terminator in
    // Zone.Identifier. Accept exactly one, never embedded or repeated NULs.
    if (!text.empty() && text.back()=='\0') text.pop_back();
    if (text.find('\0')!=text.npos) invalidZone();
    for (char& c : text) if (c>='A' && c<='Z') c=char(c+'a'-'A');
    const auto trim=[](std::string_view s) {
        const auto i=s.find_first_not_of(" \t");
        return i==s.npos ? std::string_view{} : s.substr(i,s.find_last_not_of(" \t")-i+1);
    };
    bool section=false, found=false;
    unsigned zone=0;
    std::string_view lines(text);
    while (!lines.empty()) {
        const auto eol=lines.find_first_of("\r\n");
        const auto line=trim(lines.substr(0,eol));
        lines.remove_prefix(eol==lines.npos ? lines.size() : eol+1);
        if (line.empty()) continue;
        if (line.front()=='[') section=(line=="[zonetransfer]");
        const auto eq=line.find('=');
        if (!section || eq==line.npos || trim(line.substr(0,eq))!="zoneid") continue;
        const auto value=trim(line.substr(eq+1));
        if (value.size()!=1 || value[0]<'0' || value[0]>'4') invalidZone();
        zone=std::max(zone,unsigned(value[0]-'0'));
        found=true;
    }
    if (!found) invalidZone();
    return zone>=3 ? zone : 0;
}
void markDownload(const Path& path,unsigned zone) {
    if (zone!=3 && zone!=4) invalidZone();
    const auto text="[ZoneTransfer]\r\nZoneId="+std::to_string(zone)+"\r\n";
    const Path stream(path.native()+zoneSuffix);
    try {
        File mark(stream,true);
        mark.write(text.data(),DWORD(text.size()));
        mark.flush();
        mark.close();
        File saved(stream);
        std::string actual(text.size(),'\0');
        if (saved.size()!=text.size()) fail(L"目标文件的网络来源标记长度异常，已停止还原。");
        saved.read(actual.data(),DWORD(actual.size()));
        if (actual!=text) fail(L"目标文件的网络来源标记回读不一致，已停止还原。");
    } catch (const WindowsError& e) {
        winError(L"无法保留网络来源标记，已停止还原。请选择支持文件流的 NTFS 目录。",e.code);
    }
}
}
File::File(const Path& path, bool create)
    : h(CreateFileW(path.c_str(), create ? GENERIC_WRITE : GENERIC_READ, FILE_SHARE_READ, nullptr,
        create ? CREATE_NEW : OPEN_EXISTING, FILE_FLAG_SEQUENTIAL_SCAN | FILE_FLAG_OPEN_REPARSE_POINT, nullptr)) {
    if (h.value == INVALID_HANDLE_VALUE)
        winError((create ? L"无法创建 " : L"无法读取 ") + display(path).native());
    if (!create) rejectLink(h.value, false);
}
unsigned File::downloadZone(const Path& path) const {
    if (display(path).relative_path().native().find(L':')!=std::wstring::npos)
        fail(L"请选择原始配对文件，不能使用数据流路径。");
    try {
        File mark(Path(path.native()+zoneSuffix));
        const auto n=mark.size();
        if (!n || n>65536) invalidZone();
        std::string text(size_t(n),'\0');
        mark.read(text.data(),DWORD(text.size()));
        return parseZone(std::move(text));
    } catch (const WindowsError& e) {
        if (e.code==ERROR_FILE_NOT_FOUND) return 0;
        // FAT/exFAT can reject the stream syntax even for ordinary local files.
        DWORD flags=0;
        if ((e.code==ERROR_INVALID_NAME || e.code==ERROR_NOT_SUPPORTED || e.code==ERROR_INVALID_FUNCTION) &&
            GetVolumeInformationByHandleW(h.value,nullptr,0,nullptr,nullptr,&flags,nullptr,0) &&
            !(flags & FILE_NAMED_STREAMS)) return 0;
        winError(L"无法读取原件的网络来源标记，已停止还原。",e.code);
    }
}
U64 File::size() const {
    LARGE_INTEGER n{};
    if (!GetFileSizeEx(h.value, &n)) winError(L"获取文件长度失败");
    return U64(n.QuadPart);
}
void File::seek(U64 off) {
    LARGE_INTEGER pos{};
    pos.QuadPart = LONGLONG(off);
    if (!SetFilePointerEx(h.value, pos, nullptr, FILE_BEGIN)) winError(L"文件定位失败");
}
void File::read(void* data, DWORD n) {
    if (!n) return;
    DWORD count = 0;
    if (!ReadFile(h.value, data, n, &count, nullptr)) winError(L"读取文件失败");
    if (count != n) fail(L"文件意外截断，请检查数据是否完整。");
}
void File::write(const void* data, DWORD n) {
    if (!n) return;
    DWORD count = 0;
    if (!WriteFile(h.value, data, n, &count, nullptr)) winError(L"写入文件失败");
    if (count != n) fail(L"写入不完整，请检查磁盘空间。");
}
void File::flush() { if (!FlushFileBuffers(h.value)) winError(L"保存到磁盘失败"); }

Root::Root(const Path& p) : path(absolutePath(p)) {
    auto s = display(path).native();
    size_t start = 3;
    if (s.compare(0,2,L"\\\\")==0) {
        auto server = s.find(L'\\',2);
        if (server == std::wstring::npos) fail(L"请选择有效的共享目录。");
        auto share = s.find(L'\\',server+1);
        start = share==std::wstring::npos ? s.size() : share+1;
    }
    while (start < s.size()) {
        auto end = s.find(L'\\',start);
        if (end == std::wstring::npos) break;
        pins.push_back(pin(absolutePath(s.substr(0,end))));
        start = end+1;
    }
    pins.push_back(pin(path));
}
Stage::Stage(const Path& root) : base(root) {
    std::wostringstream s;
    s << L".ez-" << std::hex << std::setfill(L'0');
    for (auto c : randomBlock<Id>()) s << std::setw(2) << unsigned(c);
    temp = base/s.str();
    if (!CreateDirectoryW(temp.c_str(), nullptr)) winError(L"无法建立临时目录");
    try { pins.push_back(pin(temp)); }
    catch (...) { RemoveDirectoryW(temp.c_str()); throw; }
}
Path Stage::at(const Path& rel) const { return temp/rel; }
void Stage::mkdir(const Path& rel) {
    auto p = at(rel);
    if (!CreateDirectoryW(p.c_str(), nullptr)) winError(L"创建目录失败 " + display(p).native());
    created.push_back(p);
    pins.push_back(pin(p));
}
File Stage::makeFile(const Path& rel, unsigned zone) {
    auto p = at(rel);
    File f(p,true);
    created.push_back(p);
    // The empty base file is pinned against replacement and tracked for rollback.
    if (zone) markDownload(p,zone);
    return f;
}
Stage::~Stage() {
    pins.clear();
    if (!published) {
        for (auto i=created.rbegin(); i!=created.rend(); ++i) {
            if (!DeleteFileW(i->c_str())) RemoveDirectoryW(i->c_str());
        }
    }
    RemoveDirectoryW(temp.c_str());
}
void Stage::commit(const std::vector<Path>& roots) {
    for (auto& r : roots)
        if (existsAt(base/r)) fail(L"目标已存在，未覆盖。请选择空目录或移走同名项目。\n" + r.native());
    pins.resize(1);
    size_t done = 0;
    for (const auto& r : roots) {
        if (!MoveFileExW(at(r).c_str(),(base/r).c_str(),0)) {
            auto e = GetLastError();
            while (done) {
                const auto& prev = roots[--done];
                if (!MoveFileExW((base/prev).c_str(), at(prev).c_str(), 0))
                    logEvent(L"部分文件无法移回临时目录，请检查目标目录。");
            }
            winError(L"提交文件失败，请检查目标目录。",e);
        }
        ++done;
    }
    published = true;
}
}
