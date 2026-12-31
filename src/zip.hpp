#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace ez {
using Bytes = std::vector<uint8_t>;

// 1.0 / 1.1 固定布局的 STORE ZIP。首项 pair.bin 最多 64 MiB，第二项 Restore.exe 可选。
constexpr std::size_t maxToolSize = 4u << 20;
std::size_t zipLength(std::size_t dataSize, std::size_t toolSize = 0);
Bytes wrapZip(const Bytes& data, const void* tool = nullptr, std::size_t toolSize = 0);
// 1.2 紧凑 ZIP 包含 pair.bin 和 README.txt。guide 包括 UTF-8 BOM。
std::size_t compactLength(std::size_t dataSize, std::size_t guideSize);
Bytes wrapCompact(const Bytes& data, const std::string& guide);
// 严格校验整个 ZIP 后返回 pair.bin，未出现的可选项会清空。
Bytes unwrapZip(const Bytes& archive, Bytes* tool = nullptr, std::string* guide = nullptr);
} // namespace ez
