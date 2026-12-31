#pragma once
#include "core.hpp"
#include <bcrypt.h>

namespace ez {
void randomBytes(void* data, ULONG n);
template<class T> T randomBlock() {
    T result{};
    randomBytes(result.data(), static_cast<ULONG>(result.size()));
    return result;
}
class Sha256 {
    BCRYPT_HASH_HANDLE handle = nullptr;
public:
    Sha256();
    ~Sha256();
    Sha256(const Sha256&) = delete;
    void add(const void* p, ULONG n);
    Hash finish();
};
Hash sha256(const void* p, ULONG n);

// One key per archive, one independent CBC chain per file. The last call pads
// on encryption or checks and removes the padding on decryption.
class Aes {
    BCRYPT_KEY_HANDLE key = nullptr;
public:
    explicit Aes(Hash secret);
    ~Aes();
    Aes(const Aes&) = delete;
    ULONG run(bool encrypt, Id& iv, unsigned char* src, ULONG count,
              unsigned char* dest, ULONG capacity, bool final);
};
}
