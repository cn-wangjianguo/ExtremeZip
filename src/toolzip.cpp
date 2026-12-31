#include "toolzip.hpp"
#include <array>
#include <limits>
#include <stdexcept>
#include <string_view>

namespace ez {
namespace {
constexpr std::string_view name = "Restore.exe";
constexpr std::size_t commentSize = 64;
constexpr std::size_t localSize = 30 + name.size();
constexpr std::size_t extraSize = 12; // ZIP64 field header and local header offset
constexpr std::size_t centralSize = 46 + name.size() + extraSize;
constexpr std::size_t overhead = localSize + centralSize + 56 + 20 + 22 + commentSize;
static_assert(overhead == 272);

constexpr std::array<std::uint32_t,256> crcTable() {
    std::array<std::uint32_t,256> table{};
    for (std::uint32_t i = 0; i < table.size(); ++i) {
        std::uint32_t v = i;
        for (int j = 0; j < 8; ++j) v = (v >> 1) ^ ((v & 1u) ? 0xedb88320u : 0u);
        table[i] = v;
    }
    return table;
}

std::uint32_t crc32(const std::uint8_t* src, std::size_t n) {
    static constexpr auto table = crcTable();
    std::uint32_t crc = 0xffffffffu;
    for (std::size_t i = 0; i < n; ++i)
        crc = (crc >> 8) ^ table[(crc ^ src[i]) & 255u];
    return ~crc;
}
}

std::size_t toolArchiveLength(std::size_t readerSize) {
    if (!readerSize || readerSize > maxToolSize)
        throw std::runtime_error("随包还原工具的长度无效。");
    return readerSize + overhead;
}

Bytes makeToolArchive(std::uint64_t prefix, const void* reader,
                      std::size_t readerSize, const void* comment64) {
    const auto length = toolArchiveLength(readerSize);
    if (!reader || !comment64 || prefix > std::numeric_limits<std::uint64_t>::max() - length)
        throw std::runtime_error("ZIP64 还原工具归档参数无效。");
    const auto* src = static_cast<const std::uint8_t*>(reader);
    const auto* tail = static_cast<const std::uint8_t*>(comment64);
    const auto crc = crc32(src,readerSize);
    Bytes out;
    out.reserve(length);
    auto u16 = [&](std::uint16_t v) {
        out.push_back(static_cast<std::uint8_t>(v));
        out.push_back(static_cast<std::uint8_t>(v >> 8));
    };
    auto u32 = [&](std::uint32_t v) {
        u16(static_cast<std::uint16_t>(v));
        u16(static_cast<std::uint16_t>(v >> 16));
    };
    auto u64 = [&](std::uint64_t v) {
        u32(static_cast<std::uint32_t>(v));
        u32(static_cast<std::uint32_t>(v >> 32));
    };
    auto fields = [&] {
        u16(45); u16(0); u16(0);             // version 4.5, no flags, STORE
        u16(0); u16(0x0021); u32(crc);       // 1980-01-01, CRC-32
        u32(static_cast<std::uint32_t>(readerSize));
        u32(static_cast<std::uint32_t>(readerSize));
        u16(static_cast<std::uint16_t>(name.size()));
    };

    // The local record is small regardless of the size of the preceding data.
    u32(0x04034b50); fields(); u16(0);
    out.insert(out.end(),name.begin(),name.end());
    out.insert(out.end(),src,src+readerSize);

    // Both offsets are absolute file positions. ZIP64 avoids any dependency
    // of the record lengths on which side of 4 GiB either offset falls.
    const auto centralOffset = prefix + out.size();
    u32(0x02014b50); u16(45); fields();
    u16(extraSize); u16(0); u16(0); u16(0); u32(0); u32(0xffffffffu);
    out.insert(out.end(),name.begin(),name.end());
    u16(1); u16(8); u64(prefix);

    const auto endOffset = prefix + out.size();
    u32(0x06064b50); u64(44); u16(45); u16(45);
    u32(0); u32(0); u64(1); u64(1); u64(centralSize); u64(centralOffset);
    u32(0x07064b50); u32(0); u64(endOffset); u32(1);
    u32(0x06054b50); u16(0); u16(0); u16(1); u16(1);
    u32(centralSize); u32(0xffffffffu); u16(commentSize);
    out.insert(out.end(),tail,tail+commentSize);
    if (out.size()!=length) throw std::logic_error("ZIP64 还原工具归档长度异常。");
    return out;
}
}
