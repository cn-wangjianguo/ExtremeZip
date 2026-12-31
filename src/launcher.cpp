#include "launcher.hpp"
#include "compact.hpp"
#include <zlib.h>
#include <cstring>
#include <string_view>

namespace ez {
namespace {
constexpr size_t limit=2048;
constexpr uint16_t field=0x5a45;
std::string hex(const uint8_t* data,size_t n) {
    const char* digits="0123456789abcdef";
    std::string out;
    for (size_t i=0;i<n;++i) {
        out+=digits[data[i]>>4];
        out+=digits[data[i]&15];
    }
    return out;
}
std::string filename(const Id& id) {
    return "Restore-"+hex(id.data(),4)+".cmd";
}

// No source path or user-selected name is interpolated into command text.
// The only filename used as code is a generated basename from a closed set.
// Check the fixed reader image before copying it and again under a read lock.
// The tool only opens the GUI. Restoration always needs the user's Start click.
enum class Script { Notified, Quiet, Compact };
std::string launcher(const Id& id,const Path& name,DWORD size,const Hash& hash,Script mode) {
    const auto file=name.native();
    const std::wstring base=L"专属解压器";
    if (file!=base+L".exe") {
        if (file.size()<base.size()+8 || file.size()>base.size()+11 ||
            file.substr(0,base.size()+2)!=base+L" (" || file.substr(file.size()-5)!=L").exe" ||
            file.substr(base.size()+2,file.size()-base.size()-7).find_first_not_of(L"0123456789")
                !=std::wstring::npos) fail(L"还原程序名称无效。");
    }
    const auto bytes=std::to_string(size);
    // ShellWindows is a live COM collection. Read the count once and ask for
    // the newest item first. Never materialize every Explorer dispatch object
    // before inspecting the first one. Ignore windows that have just closed.
    const std::string windows=mode==Script::Compact ?
        "try{foreach($w in (New-Object -ComObject Shell.Application).Windows()){"
        "try{$a=$w.Document.Folder;" :
        "try{$w=(New-Object -ComObject Shell.Application).Windows();"
        "for($i=$w.Count;$i;){try{$a=$w.Item(--$i).Document.Folder;";
    // Only retry acquiring the original read handle, never a failed hash,
    // temporary file write or launch. No delay on the normal path.
    const std::string open="$r=[IO.BinaryReader]::new([IO.File]::OpenRead($x))";
    const std::string notice=mode==Script::Notified ? "'Retry';" : "";
    return std::string("@\"%SystemRoot%\\System32\\chcp.com\" 65001\r\n")
        + "@\"%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe\" -NoProfile -Command \""
          "$ErrorActionPreference='Stop';"+windows+
            "$u=$a.Self.Path;if($u-like'?:\\*.zip'-and$a.ParseName('"+filename(id)+"')){"
              "$z=$u;break}}catch{}}}catch{}"
          "if(!$z){Add-Type -AssemblyName System.Windows.Forms;"
            "$d=New-Object Windows.Forms.OpenFileDialog;$d.Filter='ZIP|*.zip';"
            "if($d.ShowDialog()-ne 1){exit};$z=$d.FileName};"
          "$x=[IO.Path]::GetDirectoryName($z)+'\\"+utf8(file)+"';"
          "try{"+open+"}catch{"+notice+"Start-Sleep 1;"+open+"};"
          "$b=$r.ReadBytes("+bytes+");$r.Close();"
          "$h='"+hex(hash.data(),hash.size())+"';"
          "if((Get-FileHash -InputStream ([IO.MemoryStream]::new($b))).Hash -ne $h){throw 'SHA256'};"
          "$p=$env:TEMP+'\\ExtremeZip-'+[guid]::NewGuid()+'.exe';"
          "$f=[IO.File]::Open($p,'CreateNew');"
          "try{$f.Write($b,0,"+bytes+");$f.Close();"
            "$f=[IO.File]::OpenRead($p);"
            "if((Get-FileHash -InputStream $f).Hash -ne $h){throw 'SHA256'};"
            "& $p --open $x $z|Out-Null}"
          "finally{$f.Close();[IO.File]::Delete($p)}\"||pause\r\n";
}

Bytes deflateScript(const std::string& s) {
    if (s.size()>limit) fail(L"还原脚本过长。");
    Bytes b(limit+64);
    z_stream st{};
    if (deflateInit2(&st,9,Z_DEFLATED,-MAX_WBITS,8,Z_DEFAULT_STRATEGY)!=Z_OK)
        fail(L"无法初始化 ZIP 压缩器。");
    st.next_in=reinterpret_cast<Bytef*>(const_cast<char*>(s.data()));
    st.avail_in=uInt(s.size());
    st.next_out=b.data();
    st.avail_out=uInt(b.size());
    const int rc=deflate(&st,Z_FINISH);
    const auto size=st.total_out;
    deflateEnd(&st);
    if (rc!=Z_STREAM_END) fail(L"ZIP 压缩失败。");
    b.resize(size);
    return b;
}
[[noreturn]] void bad() { fail(L"启动 ZIP 损坏或已被修改，请重新获取两个原件。"); }

Bytes encode(const std::string& name,const std::string& script,const Bytes& compressed,
             const Bytes& record) {
    Bytes zip;
    auto word=[&](size_t v) {zip.push_back(uint8_t(v));zip.push_back(uint8_t(v>>8));};
    auto dword=[&](size_t v) {word(v);word(v>>16);};
    auto add=[&](const auto& b){zip.insert(zip.end(),b.begin(),b.end());};
    const auto crc=crc32(0,reinterpret_cast<const Bytef*>(script.data()),uInt(script.size()));
    auto fields=[&](bool central) {
        word(20); word(0); word(8); word(0); word(33);
        dword(crc); dword(compressed.size()); dword(script.size()); word(name.size());
        word(central ? 4+record.size() : 0);
    };
    dword(0x04034b50); fields(false); add(name); add(compressed);
    const size_t pos=zip.size();
    dword(0x02014b50); word(20); fields(true);
    word(0);word(0);word(0);dword(0);dword(0);add(name);
    word(field);word(record.size());add(record);
    const size_t length=zip.size()-pos;
    dword(0x06054b50);word(0);word(0);word(1);word(1);dword(length);dword(pos);word(0);
    return zip;
}
}
Bytes buildLaunchZip(const Index& idx,const Path& name,const Footer& f,const Hash& hash) {
    auto record=directTicket(idx);
    std::memcpy(record.data(),launchTag(f),8);
    record.resize(launchRecord);
    // ID, reader digest and numbered filenames change the compressed size.
    // All forms retain the visible picker, single open retry and both checks.
    for (auto mode : {Script::Notified,Script::Quiet,Script::Compact}) {
        auto script=launcher(idx.id,name,DWORD(f.stub),hash,mode);
        auto zip=encode(filename(idx.id),script,deflateScript(script),record);
        if (zip.size()<=maxTicketZip) return zip;
    }
    fail(L"脚本 ZIP 超过 1,000 字节。");
}
void sealLaunchZip(Bytes& zip,const Hash& digest) {
    if (zip.size()<endRecord+launchRecord) bad();
    std::memcpy(zip.data()+zip.size()-endRecord-digest.size(),digest.data(),digest.size());
}
Bytes readLaunchZip(const Bytes& zip,std::string& script,const Footer& f) {
    if (zip.size()>maxTicketZip || zip.size()<98+4+launchRecord) bad();
    const auto end=zip.end()-endRecord;
    Bytes record(end-launchRecord,end);
    if (std::memcmp(record.data(),launchTag(f),8)) bad();
    Id id{};
    std::memcpy(id.data(),record.data()+8,id.size());
    const auto name=filename(id);
    const auto offset=30+name.size();
    const auto overhead=98+2*name.size()+4+launchRecord;
    if (zip.size()<=overhead) bad();
    Bytes compressed(zip.begin()+offset,zip.begin()+offset+zip.size()-overhead);
    script.resize(limit);
    z_stream st{};
    if (inflateInit2(&st,-MAX_WBITS)!=Z_OK) bad();
    st.next_in=compressed.data();
    st.avail_in=uInt(compressed.size());
    st.next_out=reinterpret_cast<Bytef*>(script.data());
    st.avail_out=uInt(script.size());
    const int rc=inflate(&st,Z_FINISH);
    const auto n=st.total_out;
    const bool complete=rc==Z_STREAM_END && !st.avail_in;
    inflateEnd(&st);
    if (!complete || !n || n>limit) bad();
    script.resize(n);
    if (encode(name,script,compressed,record)!=zip) bad();
    return record;
}
}
