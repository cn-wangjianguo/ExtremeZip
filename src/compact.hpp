#pragma once
#include "pair.hpp"
#include "toolzip.hpp"

namespace ez {
constexpr size_t ticketSize = 128;
constexpr size_t indexHeader = 8+16+32;
constexpr size_t digestBytes = 32;
std::string recoveryGuide(const Path& exeName,const Hash& readerHash);
// The compact ticket holds no executable code. The key stays solely in the
// ticket. The variable-length, keyless file records go in the EXE prefix.
Bytes startTicket(const Index& idx, const Hash& readerHash);
Hash compactHash(const Bytes& ticket, const std::string& guide,
                 const uint8_t* body, size_t bodyLength,bool launcher);
Bytes expandIndex(File& exe,const Footer& footer,const Bytes& ticket,
                  const std::string& guide,U64& payloadEnd,Hash& readerHash);
}
