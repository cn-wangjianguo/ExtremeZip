#pragma once

#include "zip.hpp"

namespace ez {
// ZIP64 self-extracting archive. Counts the 64-byte EOCD comment in the tail.
std::size_t toolArchiveLength(std::size_t readerSize);
Bytes makeToolArchive(std::uint64_t prefix, const void* reader,
                      std::size_t readerSize, const void* comment64);
}
