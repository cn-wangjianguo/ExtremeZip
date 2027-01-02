#pragma once
#include <windows.h>
#include <array>
#include <atomic>
#include <cstdint>
#include <filesystem>
#include <functional>
#include <stdexcept>
#include <string>
#include <vector>

namespace ez {
namespace fs = std::filesystem;
using Path = fs::path;
using U64 = std::uint64_t;
using Hash = std::array<unsigned char, 32>;
using Id = std::array<unsigned char, 16>;
constexpr DWORD bufferSize = 1u << 20;
constexpr size_t maxIndex = 64u << 20;
constexpr size_t maxNodes = 100000;
// This is an observed total file length limit on Win10, including the stub.
constexpr U64 portableThreshold = 1ULL << 32;
// 0 requests automatic selection, 1 forces synchronous compression.
int compressionThreads(int level,int threads);

struct Cancelled : std::runtime_error { Cancelled() : runtime_error("操作已取消") {} };
struct Job {
    std::atomic_bool stop{false};
    std::function<void(std::wstring, U64, U64)> progress;
    bool compact = false;
    bool forceLauncher = false;
    bool noScript = false; // Keep the direct data layout even above the PE launch limit.
    int level = 0; // zero selects per-file analysis
    int threads = 0;
    bool explain = false;
    bool pinnedReader = false; // Only the companion opened through --open.
    void check() const { if (stop) throw Cancelled(); }
    void report(const std::wstring& label, U64 done, U64 target) const {
        check();
        if (progress) progress(label, done, target);
    }
};
struct Result {
    Path exe, zip;
    U64 original = 0, package = 0, ticket = 0;
    size_t files = 0;
    size_t compressedFiles = 0;
    bool launcher = false;
    std::wstring strategy{};
    bool noScript = false;
};
Result pack(const std::vector<Path>& inputs, const Path& output, Job& job);
Result restore(const Path& exe, const Path& zip, const Path& output, Job& job);
void precheck(const Path& package, const Path& ticket, Job& job);
Path findZip(const Path& exe, const Job* job = nullptr);
Path findPackageForZip(const Path& zip);
Path findPackageBesideTool(const Path& tool);
bool isBareReader();
Path self();
std::wstring wide(const std::string& s);
std::string utf8(const std::wstring& s);
std::wstring sizeText(U64 bytes);
void logEvent(const std::wstring& text) noexcept;
int gui(HINSTANCE instance, int show, bool reader, const Path& package={}, const Path& ticket={});
}
