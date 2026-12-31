#include "io.hpp"
#include <shlobj.h>

namespace ez {
void logEvent(const std::wstring& text) noexcept {
    try {
        PWSTR folder = nullptr;
        if (FAILED(SHGetKnownFolderPath(FOLDERID_LocalAppData,0,nullptr,&folder))) return;
        Path dir = Path(folder)/L"ExtremeZip";
        CoTaskMemFree(folder);
        if (!CreateDirectoryW(dir.c_str(),nullptr) && GetLastError()!=ERROR_ALREADY_EXISTS) return;
        attributes(dir);
        Handle f(CreateFileW((dir/L"events.log").c_str(),FILE_APPEND_DATA,FILE_SHARE_READ | FILE_SHARE_WRITE,
            nullptr,OPEN_ALWAYS,FILE_FLAG_OPEN_REPARSE_POINT,nullptr));
        if (f.value==INVALID_HANDLE_VALUE) return;
        FILE_ATTRIBUTE_TAG_INFO info{};
        if (!GetFileInformationByHandleEx(f.value,FileAttributeTagInfo,&info,sizeof(info)) ||
            (info.FileAttributes & FILE_ATTRIBUTE_REPARSE_POINT)) return;
        LARGE_INTEGER length{};
        if (!GetFileSizeEx(f.value,&length) || length.QuadPart>2*1024*1024) return;
        SYSTEMTIME t{};
        GetLocalTime(&t);
        wchar_t s[64]{};
        swprintf_s(s,L"[%04d-%02d-%02d %02d:%02d:%02d] ",t.wYear,t.wMonth,t.wDay,t.wHour,t.wMinute,t.wSecond);
        auto line = utf8(s+text+L"\r\n");
        DWORD wrote{};
        WriteFile(f.value,line.data(),DWORD(line.size()),&wrote,nullptr);
    } catch (...) {}
}
}
