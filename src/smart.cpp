#include "smart.hpp"
#include <algorithm>
#include <cstring>
#include <string_view>

namespace ez {
namespace {
struct Kind {
    const char* name;
    const wchar_t* label;
    bool packed=false, text=false;
};
bool readable(const Bytes& data) {
    if (data.size()>=2 && ((data[0]==0xff && data[1]==0xfe) ||
                           (data[0]==0xfe && data[1]==0xff))) return true;
    const size_t n=std::min<size_t>(data.size(),4096);
    size_t nonAscii=0,bad=0;
    for (size_t i=0;i<n;++i) {
        const auto c=data[i];
        if (!c) return false;
        nonAscii+=c>=128;
        bad+=c==127 || (c<32 && c!=9 && c!=10 && c!=13 && c!=12);
    }
    if (bad*100>n) return false;
    if (!nonAscii) return true;
    // A sample can end inside a UTF-8 character.
    for (int trim=0;trim<=3 && trim<int(n);++trim) {
        if (MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,
                  reinterpret_cast<const char*>(data.data()),int(n)-trim,nullptr,0)>0) return true;
    }
    return false;
}
Kind identify(const Bytes& b) {
    const auto at=[&](size_t off,std::string_view pattern) {
        return off<=b.size() && pattern.size()<=b.size()-off &&
               std::memcmp(b.data()+off,pattern.data(),pattern.size())==0;
    };
    if (b.empty()) return {"empty",L"空文件"};
    if (at(0,"PK\003\004") || at(0,"PK\005\006") || at(0,"PK\007\010"))
        return {"zip",L"ZIP 容器",true};
    if (at(0,"\x89PNG\r\n\x1a\n")) return {"png",L"PNG",true};
    if (at(0,"\xff\xd8\xff")) return {"jpeg",L"JPEG",true};
    if (at(0,"GIF87a") || at(0,"GIF89a")) return {"gif",L"GIF",true};
    if (at(0,"RIFF") && at(8,"WEBP")) return {"webp",L"WebP",true};
    if (at(0,"RIFF") && at(8,"WAVE")) return {"wav",L"WAV"};
    if (at(0,"RIFF") && at(8,"AVI ")) return {"avi",L"AVI"};
    if (at(0,"BM")) return {"bmp",L"BMP"};
    if (at(0,"\x1f\x8b\x08")) return {"gzip",L"Gzip",true};
    if (at(0,"7z\xbc\xaf\x27\x1c")) return {"7z",L"7-Zip",true};
    if (at(0,"Rar!\x1a\x07")) return {"rar",L"RAR",true};
    if (at(0,"\x28\xb5\x2f\xfd")) return {"zstd",L"Zstandard",true};
    if (at(0,"\xfd" "7zXZ")) return {"xz",L"XZ",true};
    if (at(4,"ftyp")) return {"mp4",L"MP4 类容器",true};
    if (at(0,"\x1a\x45\xdf\xa3")) return {"matroska",L"MKV / WebM",true};
    if (at(0,"fLaC")) return {"flac",L"FLAC",true};
    if (at(0,"OggS")) return {"ogg",L"Ogg",true};
    if (at(0,"ID3")) return {"mp3",L"ID3 音频",true};
    if (at(0,"%PDF-")) return {"pdf",L"PDF"};
    if (at(0,"SQLite format 3")) return {"sqlite",L"SQLite"};
    if (at(0,"MZ")) return {"mz",L"MZ 程序"};
    if (readable(b)) return {"text",L"文本",false,true};
    return {"binary",L"二进制"};
}
}

Plan Planner::choose(const Entry& e,const Job& job,int batch,bool preferDirect) {
    job.check();
    Plan plan;
    plan.batch=batch;
    if (job.compact) { plan.reason="legacy"; return plan; }
    const bool smart=job.level==0;
    // Include both edges and nonuniform interior points. Keep the probe
    // bounded independently of the source size and number of files.
    const int count=!smart || e.size<128*1024 ? 1 : e.size<8*bufferSize ? 3 : 5;
    const DWORD span=count==1 ? DWORD(std::min<U64>(e.size,4096)) :
                     count==3 ? DWORD(std::clamp<U64>(e.size/48,4096,32*1024)) : 128u*1024;
    bytes.resize(size_t(span)*count);
    if (span) {
        File source(e.source);
        if (source.size()!=e.size) fail(L"分析期间源文件长度发生变化。");
        constexpr int positions[]={0,17,47,79,100};
        for (int i=0;i<count;++i) {
            job.check();
            const int percent=count==3 ? i*50 : positions[i];
            const U64 offset=(e.size-span)/100*percent + (e.size-span)%100*percent/100;
            source.seek(offset);
            source.read(bytes.data()+size_t(i)*span,span);
        }
    }
    plan.sample=DWORD(bytes.size());
    const Kind kind=identify(bytes);
    plan.type=kind.name;
    plan.label=kind.label;
    if (e.size<16) {plan.reason="tiny"; return plan;}
    int level=job.level;
    if (smart && count==1) {
        level=kind.text ? 6 : 3;
        plan.reason="small";
    } else if (smart) {
        if (!ctx) ctx.reset(ZSTD_createCCtx());
        if (!ctx) fail(L"无法分配智能试压上下文。");
        output.resize(ZSTD_compressBound(span));
        size_t bestSegment=span;
        auto probe=[&](int candidate) {
            size_t sum=0;
            for (int i=0;i<count;++i) {
                job.check();
                const size_t n=ZSTD_compressCCtx(ctx.get(),output.data(),output.size(),
                    bytes.data()+size_t(i)*span,span,candidate);
                if (ZSTD_isError(n)) fail(L"Zstandard 样本压缩失败。");
                bestSegment=std::min(bestSegment,n);
                sum+=n;
            }
            return sum;
        };
        const auto fast=probe(1);
        const auto normal=probe(3);
        const size_t total=bytes.size();
        if (kind.packed && bestSegment*100>=span*99 && !preferDirect) {
            plan.reason="packed-samples";
            return plan;
        }
        // Local probes can miss matches spanning 1 MiB or more. Keep the
        // wider level-3 window for opaque binary data, including sparse gains.
        level=3;
        plan.reason="wide-window";
        if ((kind.text && (!preferDirect || fast*100<total*97)) || (kind.packed && fast*100<total*97)) {
            level=fast<=normal+total/100 ? 1 : 3;
            plan.reason="fast";
        }
        size_t best=level==1 ? fast : normal;
        if (e.size>=bufferSize && best<total*98/100 && best>total/50) {
            // A more expensive level must save enough additional bytes to
            // justify its cost. Raise this threshold on big inputs.
            const int penalty=e.size>=256ULL*bufferSize ? 5 : 2;
            for (const int next : {6,9}) {
                if (next==9 && (e.size>=256ULL*bufferSize || !kind.text)) break;
                const size_t n=probe(next);
                if (n + total*(penalty+(next==9 ? 1 : 0))/100 < best) {
                    best=n;
                    level=next;
                    plan.reason="sample-gain";
                }
            }
        }
    }
    plan.level=level;
    if (batch==1 && e.size>4*bufferSize) {
        plan.threads=compressionThreads(level,job.threads);
        if (smart) {
            const U64 block=U64(level<=8 ? 4 : 8)*bufferSize;
            const U64 work=(e.size+block-1)/block;
            plan.threads=int(std::min<U64>(plan.threads,work));
        }
    }
    return plan;
}
std::wstring describePlan(const Plan& p,bool compressed) {
    std::wstring line=p.label;
    if (!compressed) return line+L" · 原样存储";
    return line+L" · "+std::to_wstring(p.level)+L" 级 · "+std::to_wstring(p.threads)+L" 线程";
}
void explainPlan(const Entry& e,const Plan& p) {
    std::string path;
    for (const char ch : utf8(e.path.native())) {
        if (ch=='\\' || ch=='"') path+='\\';
        path+=ch;
    }
    const auto line="EZPLAN {\"path\":\""+path+"\",\"type\":\""+p.type+
        "\",\"reason\":\""+p.reason+"\",\"level\":"+std::to_string(p.level)+
        ",\"threads\":"+std::to_string(p.threads)+",\"batch\":"+std::to_string(p.batch)+
        ",\"sample\":"+std::to_string(p.sample)+",\"action\":\""+(e.compressed?"zstd":"store")+
        "\",\"original\":"+std::to_string(e.size)+",\"stored\":"+std::to_string(e.contentSize())+"}\r\n";
    DWORD written=0;
    WriteFile(GetStdHandle(STD_ERROR_HANDLE),line.data(),DWORD(line.size()),&written,nullptr);
}
}
