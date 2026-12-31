#include "zip.hpp"

#include <algorithm>
#include <array>
#include <cstddef>
#include <stdexcept>
#include <string_view>
#include <windows.h>

namespace ez {
namespace {
constexpr std::string_view pairName = "pair.bin";
constexpr std::string_view toolName = "Restore.exe";
constexpr std::string_view guideName = "README.txt";
constexpr std::size_t pairLocal = 30 + pairName.size();
constexpr std::size_t overhead = pairLocal + 46 + pairName.size() + 22;
constexpr std::size_t extraHeaders(std::string_view name) {
    return 30 + 46 + 2 * name.size();
}
constexpr std::size_t toolOverhead = extraHeaders(toolName);
constexpr std::size_t compactOverhead = overhead + extraHeaders(guideName);
constexpr std::size_t compactLimit = 1000;
constexpr std::size_t maxData = 64u * 1024u * 1024u;
static_assert(pairLocal == 38 && overhead == 114 && toolOverhead == 98 && compactOverhead == 210);

void checkGuide(std::string_view guide) {
    if (guide.size() <= 3 || guide.size() > compactLimit ||
        guide.substr(0, 3) != "\xEF\xBB\xBF" || guide.find('\0') != std::string_view::npos ||
        !MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, guide.data(), int(guide.size()), nullptr, 0))
        throw std::runtime_error("README.txt 必须是带 BOM 的 UTF-8 文本。");
}

void put16(Bytes& out, uint16_t n) {
    out.push_back(static_cast<uint8_t>(n));
    out.push_back(static_cast<uint8_t>(n >> 8));
}

void put32(Bytes& out, uint32_t n) {
    put16(out, static_cast<uint16_t>(n));
    put16(out, static_cast<uint16_t>(n >> 16));
}

constexpr std::array<uint32_t, 256> makeCrcTable() {
    std::array<uint32_t, 256> table{};
    for (uint32_t i = 0; i < table.size(); ++i) {
        uint32_t value = i;
        for (int bit = 0; bit < 8; ++bit) {
            value = (value >> 1) ^ ((value & 1u) ? 0xedb88320u : 0u);
        }
        table[i] = value;
    }
    return table;
}

uint32_t crc32(const uint8_t* data, std::size_t size) {
    static constexpr auto table = makeCrcTable();
    uint32_t crc = 0xffffffffu;
    for (std::size_t i = 0; i < size; ++i) {
        crc = (crc >> 8) ^ table[(crc ^ data[i]) & 255u];
    }
    return ~crc;
}

struct Entry {
    std::string_view name;
    uint32_t size, crc, offset;
};

void record(Bytes& zip, const Entry& e, bool central) {
    put32(zip, central ? 0x02014b50 : 0x04034b50);
    if (central) put16(zip, 20); // 写入版本 2.0，DOS
    put16(zip, 20);              // 解压所需版本 2.0
    put16(zip, 0);               // 通用标志
    put16(zip, 0);               // STORE
    put16(zip, 0);               // DOS 时间 00:00:00
    put16(zip, 0x0021);          // DOS 日期 1980-01-01
    put32(zip, e.crc);
    put32(zip, e.size);
    put32(zip, e.size);
    put16(zip, static_cast<uint16_t>(e.name.size()));
    put16(zip, 0);               // 无扩展字段
    if (central) {
        put16(zip, 0);           // 无注释
        put16(zip, 0);           // 分卷编号
        put16(zip, 0);           // 内部属性
        put32(zip, 0);           // 外部属性
        put32(zip, e.offset);
    }
    zip.insert(zip.end(), e.name.begin(), e.name.end());
}

// 本地记录与中央目录共用同一个条目定义，生成的头部不含文件内容。
Bytes headers(const uint8_t* pair, std::size_t n, std::string_view name,
              const uint8_t* second, std::size_t m) {
    const Entry a{pairName, static_cast<uint32_t>(n), crc32(pair, n), 0};
    const Entry b{name, static_cast<uint32_t>(m), crc32(second, m),
                  static_cast<uint32_t>(pairLocal + n)};
    Bytes zip;
    zip.reserve(overhead + toolOverhead);
    record(zip, a, false);
    if (m) record(zip, b, false);
    const auto endLocal = zip.size();
    const auto centralOffset = static_cast<uint32_t>(endLocal + n + m);
    record(zip, a, true);
    if (m) record(zip, b, true);
    const auto centralSize = static_cast<uint32_t>(zip.size() - endLocal);
    put32(zip, 0x06054b50);
    put16(zip, 0);
    put16(zip, 0);
    put16(zip, m ? 2 : 1);
    put16(zip, m ? 2 : 1);
    put32(zip, centralSize);
    put32(zip, centralOffset);
    put16(zip, 0);
    return zip;
}

Bytes encodeZip(const Bytes& data, std::string_view name, const void* src, std::size_t m) {
    const auto* second = static_cast<const uint8_t*>(src);
    const auto head = headers(data.data(), data.size(), name, second, m);
    Bytes zip;
    zip.reserve(head.size() + data.size() + m);
    auto it = head.begin() + pairLocal;
    zip.insert(zip.end(), head.begin(), it);
    zip.insert(zip.end(), data.begin(), data.end());
    if (m) {
        const auto local = 30 + name.size();
        zip.insert(zip.end(), it, it + local);
        it += local;
        zip.insert(zip.end(), second, second + m);
    }
    zip.insert(zip.end(), it, head.end());
    return zip;
}

[[noreturn]] void malformed() {
    throw std::runtime_error("配对 ZIP 的结构或 CRC 校验失败，文件可能已损坏或被重新打包。");
}
} // namespace

std::size_t zipLength(std::size_t dataSize, std::size_t toolSize) {
    if (dataSize > maxData) throw std::runtime_error("配对元数据超过 64 MiB。");
    if (toolSize > maxToolSize) throw std::runtime_error("还原工具超过 4 MiB。");
    return overhead + dataSize + (toolSize ? toolOverhead + toolSize : 0);
}

Bytes wrapZip(const Bytes& data, const void* tool, std::size_t toolSize) {
    if (!tool && toolSize) throw std::runtime_error("缺少还原工具。");
    zipLength(data.size(), toolSize);
    return encodeZip(data, toolName, tool, toolSize);
}

std::size_t compactLength(std::size_t dataSize, std::size_t guideSize) {
    constexpr auto budget = compactLimit - compactOverhead;
    if (dataSize > budget || guideSize > budget - dataSize)
        throw std::runtime_error("配对 ZIP 超过 1,000 字节。");
    return compactOverhead + dataSize + guideSize;
}

Bytes wrapCompact(const Bytes& data, const std::string& guide) {
    compactLength(data.size(), guide.size());
    checkGuide(guide);
    return encodeZip(data, guideName, guide.data(), guide.size());
}

Bytes unwrapZip(const Bytes& archive, Bytes* tool, std::string* guide) {
    if (archive.size() < overhead || archive.size() > zipLength(maxData, maxToolSize)) {
        throw std::runtime_error("ZIP 长度异常，请选择生成时的配对 ZIP 文件。");
    }
    // 只读取首项 STORE 长度并核对边界。从实际总长推导第二项，不信任外部偏移。
    const std::size_t n = uint32_t(archive[18]) | (uint32_t(archive[19]) << 8) |
                          (uint32_t(archive[20]) << 16) | (uint32_t(archive[21]) << 24);
    if (n > maxData || n > archive.size() - overhead) malformed();
    const auto extra = archive.size() - overhead - n;
    const auto* first = archive.data() + pairLocal;
    // 仅允许已知的固定文件名，后续还会逐字节比对完整头部和目录。
    const bool compact = extra > extraHeaders(guideName) &&
        std::equal(guideName.begin(), guideName.end(), first + n + 30);
    const auto name = compact ? guideName : toolName;
    if (extra && extra <= extraHeaders(name)) malformed();
    const auto m = extra ? extra - extraHeaders(name) : 0;
    if (compact) compactLength(n, m);
    else zipLength(n, m);
    const auto local = 30 + name.size();
    const auto* second = m ? first + n + local : nullptr;
    const auto head = headers(first, n, name, second, m);
    auto it = head.begin() + pairLocal;
    if (!std::equal(head.begin(), it, archive.begin())) malformed();
    if (m) {
        if (!std::equal(it, it + local, first + n)) malformed();
        it += local;
    }
    if (!std::equal(it, head.end(), m ? second + m : first + n)) malformed();
    std::string_view text;
    if (compact) {
        text = std::string_view(reinterpret_cast<const char*>(second), m);
        checkGuide(text);
    }
    Bytes pair(first, first + n);
    if (guide) *guide = text;
    if (tool) {
        if (m && !compact) *tool = Bytes(second, second + m);
        else tool->clear();
    }
    return pair;
}
} // namespace ez
