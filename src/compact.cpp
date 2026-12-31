#include "compact.hpp"
#include "launcher.hpp"
#include <algorithm>
#include <cstring>

namespace ez {
namespace {
constexpr char ticketTag[] = "EZTKT012";
constexpr char indexTag[] = "EZINDEX1";
static_assert(sizeof(ticketTag)==9 && sizeof(indexTag)==9 && ticketSize==96+digestBytes);
}
std::string recoveryGuide(const Path& exeName,const Hash& readerHash) {
    // The EXE name is generated internally and never derived from user input.
    std::string hex;
    for (auto v: readerHash) {
        constexpr char digits[] = "0123456789abcdef";
        hex += digits[v>>4];
        hex += digits[v&15];
    }
    return std::string("\xEF\xBB\xBF") +
        "将两个原件放在同一空文件夹。任选一种方式提取还原工具：\r\n\r\n"
        "1. 显示文件扩展名，给大 EXE 文件名末尾加 .zip。打开它，将 Restore.exe 拖到原目录，再去掉刚加的 .zip。\r\n\r\n"
        "2. 或在文件夹地址栏输入 powershell，回车，粘贴以下命令：\r\n\r\n"
        "& \"$env:SystemRoot\\System32\\tar.exe\" -kxf \".\\" + utf8(exeName.native()) + "\" Restore.exe\r\n\r\n"
        "确认来源可信后，双击 Restore.exe，选空目录还原。保留原 ZIP 和 EXE。\r\n"
        "Restore.exe SHA-256\r\n" + hex + "\r\n";
}
Bytes startTicket(const Index& idx,const Hash& readerHash) {
    Bytes ticket(96);
    std::memcpy(ticket.data(),ticketTag,8);
    std::memcpy(ticket.data()+8,idx.id.data(),16);
    std::memcpy(ticket.data()+24,idx.key.data(),32);
    U64 body = idx.meta - indexHeader - digestBytes;
    std::memcpy(ticket.data()+56,&body,8);
    std::memcpy(ticket.data()+64,readerHash.data(),32);
    return ticket;
}
Hash compactHash(const Bytes& ticket, const std::string& guide,
                 const uint8_t* body, size_t bodyLength,bool launcher) {
    Sha256 sha;
    sha.add(ticket.data(),launcher ? 64 : 96);
    sha.add(guide.data(),ULONG(guide.size()));
    sha.add(body,ULONG(bodyLength));
    return sha.finish();
}
Bytes expandIndex(File& exe,const Footer& f,const Bytes& ticket,
                  const std::string& guide,U64& payloadEnd,Hash& readerHash) {
    if (ticket.size()!=(f.launcher()?launchRecord:ticketSize) || guide.empty() ||
        std::memcmp(ticket.data(),f.launcher()?launchTag(f):ticketTag,8))
        fail(L"请使用本次生成的紧凑 ZIP，保留其中的说明和配对信息。");
    if (std::memcmp(ticket.data()+8,f.id.data(),16))
        fail(L"配对编号不一致。请选择同一组 ZIP 和专属 EXE。");
    U64 body{};
    std::memcpy(&body,ticket.data()+56,8);
    if (!f.launcher()) std::memcpy(readerHash.data(),ticket.data()+64,32);
    const U64 end = exe.size();
    const auto tail = toolArchiveLength(f.stub);
    if (body<4 || body>maxIndex-indexHeader-digestBytes || end<f.stub+tail+body)
        fail(L"超大文件的清单长度或工具位置无效。");
    payloadEnd = end-tail-body;
    Bytes index(indexHeader+body+digestBytes);
    std::memcpy(index.data(),indexTag,8);
    std::memcpy(index.data()+8,ticket.data()+8,indexHeader-8);
    exe.seek(payloadEnd);
    exe.read(index.data()+indexHeader,DWORD(body));
    if (compactHash(ticket,guide,index.data()+indexHeader,body,f.launcher())!=f.indexHash)
        fail(L"清单或配对 ZIP 已损坏，校验失败。");
    std::memcpy(index.data()+indexHeader+body,ticket.data()+ticket.size()-digestBytes,digestBytes);
    // Compare canonical ZIP64 records and reader bytes as ordinary data.
    // This also checks the offsets even when the file is larger than 4 GiB.
    Bytes actual(tail), reader(f.stub);
    exe.read(actual.data(),DWORD(tail));
    exe.seek(0);
    exe.read(reader.data(),DWORD(reader.size()));
    auto actualHash=sha256(reader.data(),ULONG(reader.size()));
    if (f.launcher()) readerHash=actualHash;
    if (actualHash!=readerHash ||
        actual!=makeToolArchive(end-tail,reader.data(),reader.size(),&f))
        fail(L"专属 EXE 内的还原工具或 ZIP64 目录损坏。");
    return index;
}
}
