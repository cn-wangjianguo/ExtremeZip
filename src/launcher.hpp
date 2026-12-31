#pragma once
#include "pair.hpp"

namespace ez {
// A single visible Restore-*.cmd member. Its central record holds a private
// 96-byte field (tag, ID, key, manifest length, SHA-256 of the completed EXE).
constexpr size_t launchRecord = 96;
constexpr size_t endRecord = 22;
constexpr size_t launchIdFromEnd = endRecord + launchRecord - 8;
inline const char* launchTag(const Footer& f) {
    return f.compressedLauncher() ? "EZTKT015" : "EZTKT014";
}
Bytes buildLaunchZip(const Index& idx, const Path& name, const Footer& f, const Hash& readerHash);
void sealLaunchZip(Bytes& zip,const Hash& digest);
Bytes readLaunchZip(const Bytes& zip,std::string& script,const Footer& f);
}
