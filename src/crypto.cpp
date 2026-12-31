#include "crypto.hpp"

namespace ez {
namespace {
void checked(NTSTATUS result) {
    if (!BCRYPT_SUCCESS(result)) throw std::runtime_error("Windows CNG 数据处理失败，文件可能已损坏");
}
struct Provider {
    BCRYPT_ALG_HANDLE h = nullptr;
    explicit Provider(LPCWSTR name) { checked(BCryptOpenAlgorithmProvider(&h, name, nullptr, 0)); }
    ~Provider() { BCryptCloseAlgorithmProvider(h, 0); }
};
}
void randomBytes(void* data, ULONG n) {
    checked(BCryptGenRandom(nullptr, static_cast<PUCHAR>(data), n, BCRYPT_USE_SYSTEM_PREFERRED_RNG));
}
Sha256::Sha256() {
    static Provider algorithm(BCRYPT_SHA256_ALGORITHM);
    checked(BCryptCreateHash(algorithm.h, &handle, nullptr, 0, nullptr, 0, 0));
}
Sha256::~Sha256() { BCryptDestroyHash(handle); }
void Sha256::add(const void* p, ULONG n) {
    if (n) checked(BCryptHashData(handle, static_cast<PUCHAR>(const_cast<void*>(p)), n, 0));
}
Hash Sha256::finish() {
    Hash result{};
    checked(BCryptFinishHash(handle, result.data(), static_cast<ULONG>(result.size()), 0));
    return result;
}
Hash sha256(const void* p, ULONG n) {
    Sha256 hash;
    hash.add(p, n);
    return hash.finish();
}
Aes::Aes(Hash secret) {
    static Provider algorithm(BCRYPT_AES_ALGORITHM);
    NTSTATUS status = BCryptGenerateSymmetricKey(algorithm.h, &key, nullptr, 0,
                                               secret.data(), static_cast<ULONG>(secret.size()), 0);
    SecureZeroMemory(secret.data(), secret.size());
    checked(status);
    status = BCryptSetProperty(key, BCRYPT_CHAINING_MODE,
        reinterpret_cast<PUCHAR>(const_cast<wchar_t*>(BCRYPT_CHAIN_MODE_CBC)), sizeof(BCRYPT_CHAIN_MODE_CBC), 0);
    if (!BCRYPT_SUCCESS(status)) { BCryptDestroyKey(key); checked(status); }
}
Aes::~Aes() { BCryptDestroyKey(key); }
ULONG Aes::run(bool encrypt, Id& iv, unsigned char* src, ULONG count,
               unsigned char* dest, ULONG capacity, bool final) {
    ULONG wrote = 0;
    checked((encrypt ? BCryptEncrypt : BCryptDecrypt)(key, src, count, nullptr, iv.data(),
        static_cast<ULONG>(iv.size()), dest, capacity, &wrote, final ? BCRYPT_BLOCK_PADDING : 0));
    return wrote;
}
}
