#pragma once
#include "io.hpp"
#include "crypto.hpp"
#include "zip.hpp"
#include <optional>

namespace ez {
struct Entry {
    Path path, source;
    bool dir = false;
    U64 size = 0;
    // Unpadded length of one Zstd frame. Zero denotes original file bytes.
    U64 compressed = 0;
    U64 contentSize() const { return compressed ? compressed : size; }
    Id iv{};
    Hash hash{};
    U64 stored() const { return dir ? 0 : contentSize() + 16 - contentSize() % 16; }
};
struct Index {
    Id id{};
    Hash key{}, packageHash{};
    std::optional<Hash> toolHash;
    std::vector<Entry> entries;
    U64 bytes = 0, stored = 0, meta = 60 + 32;
    size_t files = 0;
    void add(Entry entry);
};
struct Footer {
    char magic[8] = {'E','Z','P','A','I','R','0','1'};
    Id id{};
    Hash indexHash{};
    U64 stub = 0;
    bool compressedLauncher() const { return magic[7]=='5'; }
    bool launcher() const { return magic[7]=='4' || compressedLauncher(); }
    bool compact() const { return magic[7]=='2' || launcher(); }
    bool direct13() const { return magic[7]=='3'; }
};
static_assert(sizeof(Footer)==64);
Bytes encode(const Index& idx);
constexpr size_t maxTicketZip = 1000;
constexpr size_t directTicketSize = 64 + 32;
Bytes directTicket(const Index& idx);
Footer readFooter(File& exe);
Index readIndex(const Path& zip, File& package, const Footer& footer, U64 exeSize, U64& zipSize,
                const Job* job=nullptr);
}
