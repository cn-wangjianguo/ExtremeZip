#pragma once
#include "core.hpp"
#include <set>

namespace ez {
struct WindowsError : std::runtime_error {
    DWORD code;
    WindowsError(DWORD error,const std::wstring& message)
        : runtime_error(utf8(message)),code(error) {}
};
[[noreturn]] void fail(const std::wstring& msg);
[[noreturn]] void winError(const std::wstring& op, DWORD code = GetLastError());
Path absolutePath(const Path& p);
Path display(const Path& p);
DWORD attributes(const Path& p);
bool existsAt(const Path& p);
void checkSpace(const Path& root, U64 needed, U64 largest);
void checkPath(const Path& relative);
std::vector<Path> children(const Path& dir, const Job* job = nullptr, const wchar_t* mask = L"*");
struct PathLess {
    bool operator()(const Path& a, const Path& b) const {
        return CompareStringOrdinal(a.c_str(), -1, b.c_str(), -1, TRUE) == CSTR_LESS_THAN;
    }
};
class Handle {
public:
    explicit Handle(HANDLE h = INVALID_HANDLE_VALUE) : value(h) {}
    ~Handle() { close(); }
    Handle(const Handle&) = delete;
    Handle& operator=(const Handle&) = delete;
    Handle(Handle&& o) noexcept : value(o.value) { o.value = INVALID_HANDLE_VALUE; }
    void close() noexcept { if (value != INVALID_HANDLE_VALUE) CloseHandle(value); value = INVALID_HANDLE_VALUE; }
    HANDLE value;
};
class File {
    Handle h;
public:
    explicit File(const Path& path, bool create = false);
    unsigned downloadZone(const Path& path) const;
    U64 size() const;
    void seek(U64 off);
    void read(void* data, DWORD n);
    void write(const void* data, DWORD n);
    void flush();
    void close() { h.close(); }
};
class Root {
    std::vector<Handle> pins;
public:
    explicit Root(const Path& p);
    Path path;
};
// Every file is created exclusively under a fresh directory on the target volume.
// Publish entire top-level trees with same-volume moves, without replace semantics.
class Stage {
    Path base, temp;
    std::vector<Path> created;
    std::vector<Handle> pins;
    bool published = false;
public:
    explicit Stage(const Path& root);
    ~Stage();
    Path at(const Path& rel) const;
    void mkdir(const Path& rel);
    File makeFile(const Path& rel, unsigned zone = 0);
    void commit(const std::vector<Path>& roots);
};
}
