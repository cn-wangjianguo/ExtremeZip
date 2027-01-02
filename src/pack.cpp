#include "pair.hpp"
#include "compact.hpp"
#include "stream.hpp"
#include "smart.hpp"
#include "launcher.hpp"
#include <algorithm>
#include <future>

namespace ez {
namespace {
void collect(Index& idx, const std::vector<Path>& inputs, Job& job) {
    std::set<Path,PathLess> seen;
    struct Item { Path src, name; };
    std::vector<Item> pending;
    for (const auto& input : inputs) {
        auto p = absolutePath(input);
        pending.push_back({p, p.filename()});
    }
    std::reverse(pending.begin(),pending.end());
    while (!pending.empty()) {
        auto i = std::move(pending.back());
        pending.pop_back();
        job.report(L"扫描文件 · " + std::to_wstring(idx.entries.size()) + L" 项",0,0);
        checkPath(i.name);
        if (!seen.insert(i.name).second) fail(L"输入项目同名或重复，请分别打包。\n" + i.name.native());
        Entry e;
        e.path = i.name;
        e.source = i.src;
        e.dir = (attributes(i.src) & FILE_ATTRIBUTE_DIRECTORY) != 0;
        if (!e.dir) {
            e.size = File(i.src).size();
            e.iv = randomBlock<Id>();
        }
        idx.add(std::move(e));
        if (idx.entries.back().dir) {
            auto names = children(i.src,&job);
            if (names.size()+pending.size()+idx.entries.size()>maxNodes) fail(L"文件和目录超过 100,000 项。");
            for (auto it=names.rbegin(); it!=names.rend(); ++it)
                pending.push_back({i.src / *it,i.name / *it});
        }
    }
}
std::pair<Path,Path> names(const Path& root, const std::vector<Path>& inputs, const Entry& first) {
    auto stem = inputs.size()==1 ? (first.dir ? first.path : first.path.stem()).native() : L"文件合集";
    if (stem.size()>235 || stem.empty()) stem = L"极限无损压缩";
    for (int i=1; i<10000; ++i) {
        std::wstring suffix = i==1 ? L"" : L" (" + std::to_wstring(i) + L")";
        Path exe = L"专属解压器" + suffix + L".exe";
        Path zip = stem + suffix + L".zip";
        checkPath(zip);
        if (!existsAt(root/exe) && !existsAt(root/zip)) return {exe,zip};
    }
    fail(L"同名输出过多，请更换目录。");
}
struct Stub {
    const void* ptr;
    DWORD n;
    Stub() {
        auto r = FindResourceW(nullptr, MAKEINTRESOURCEW(201), RT_RCDATA);
        if (!r) fail(L"缺少专属解压器模板。");
        n = SizeofResource(nullptr,r);
        ptr = LockResource(LoadResource(nullptr,r));
        if (!ptr || n < 1024) fail(L"专属解压器模板已损坏。");
    }
};
// A bounded cache of Zstd output, never a copy of the input file. A frame
// that does not fit is measured normally and recompressed on the write pass.
constexpr size_t cacheLimit=64u*bufferSize;
struct Trial {
    Measurement result{};
    Bytes frame;
    void measure(Compressor& codec,const Entry& e,Job& job,U64 done,U64 total,
                 const std::wstring& label,size_t budget,const Plan& plan) {
        auto save=[&](uint8_t* p,DWORD n,bool) {
            if (!budget) return;
            if (n>budget-frame.size()) {
                Bytes{}.swap(frame);
                budget=0;
                return;
            }
            frame.insert(frame.end(),p,p+n);
        };
        codec.configure(plan.level,plan.threads);
        result=codec.stream(e,plan.level!=0,job,done,total,label,plan.level ? Consume(save) : Consume{});
    }
};

// Partition a batch of small files across synchronous contexts. Only the
// coordinator updates progress, file order, indexes and the cache budget.
void measureBatch(std::vector<Trial>& batch,const Entry* first,Plan* plans,int threads,
                  Job& job,size_t budget) {
    std::atomic_size_t next{0};
    std::atomic_bool aborted{false};
    const auto count=std::min<size_t>(threads,batch.size());
    auto run=[&] {
        try {
            Compressor serial(1,1);
            Planner planner;
            Job local;
            local.progress=[&](const auto&,U64,U64){job.check();};
            while (!aborted.load()) {
                job.check();
                auto i=next.fetch_add(1);
                if (i>=batch.size()) break;
                const auto& e=first[i];
                if (e.dir) continue;
                plans[i]=planner.choose(e,job,int(count));
                batch[i].measure(serial,e,local,0,e.size,L"",std::min<U64>(budget,e.size),plans[i]);
            }
        } catch (...) {
            aborted=true;
            throw;
        }
    };
    std::vector<std::future<void>> pool;
    for (size_t i=1;i<count;++i) pool.push_back(std::async(std::launch::async,run));
    run();
    for (auto& worker : pool) worker.get();
}
}
Result pack(const std::vector<Path>& inputs, const Path& output, Job& job) {
    if (inputs.empty()) fail(L"请先添加文件或文件夹。");
    if (job.noScript && (job.forceLauncher || job.compact)) fail(L"打包模式冲突。");
    Root root(output);
    Index idx;
    idx.id = randomBlock<Id>();
    idx.key = randomBlock<Hash>();
    collect(idx,inputs,job);
    Stub stub;
    // Measure complete frames without spilling a second (possibly enormous)
    // temporary file. The write pass rechecks the source hash and exact length.
    const int threads=compressionThreads(job.level ? job.level : 9,job.threads);
    Compressor codec(1,1);
    Planner planner;
    std::vector<Plan> plans(idx.entries.size());
    std::vector<Bytes> frames(idx.entries.size());
    size_t budget=cacheLimit;
    const auto rawMeta = idx.meta, rawStored = idx.stored;
    const auto total = idx.bytes * (job.compact ? 1 : 2);
    U64 done = 0;
    size_t compressedFiles = 0;
    if (!job.compact) {
        auto retain=[&](size_t i,Trial& trial) {
            auto& e=idx.entries[i];
            if (e.dir) return;
            const auto raw=e.stored();
            e.hash=trial.result.digest;
            done+=e.size;
            if (trial.result.length>=e.size || idx.meta>maxIndex-8) return;
            e.compressed=trial.result.length;
            if (e.stored()>=raw) { e.compressed=0; return; }
            idx.stored-=raw-e.stored();
            idx.meta+=8;
            ++compressedFiles;
            if (trial.frame.size()==e.compressed && trial.frame.capacity()<=budget) {
                budget-=trial.frame.capacity();
                frames[i]=std::move(trial.frame);
            }
        };
        const std::wstring trialLabel=job.level ? L"试压缩 · Zstandard "+std::to_wstring(job.level)+
                              L" 级 · 最多 "+std::to_wstring(threads)+L" 线程 · " : L"试压缩 · 智能 · ";
        for (size_t i=0;i<idx.entries.size();) {
            job.check();
            const auto& e=idx.entries[i];
            if (e.dir) { ++i; continue; }
            size_t stop=i, files=0;
            U64 size=0;
            if (threads>1) {
                while (stop<idx.entries.size() && stop-i<512) {
                    const auto& candidate=idx.entries[stop];
                    if (candidate.size>4*bufferSize || size+candidate.size>16*bufferSize) break;
                    size+=candidate.size;
                    if (!candidate.dir) ++files;
                    ++stop;
                }
            }
            if (files>=2 && (size>=bufferSize || files>=16)) {
                job.report(trialLabel+std::to_wstring(files)+L" 个文件",done,total);
                std::vector<Trial> batch(stop-i);
                measureBatch(batch,&e,plans.data()+i,std::min(threads,int(files)),job,budget);
                for (size_t j=0;j<batch.size();++j) retain(i+j,batch[j]);
                i=stop;
            } else {
                Trial trial;
                auto& plan=plans[i];
                // When direct launch is at stake, avoid skipping a large
                // container just because a few samples looked incompressible.
                const bool preferDirect=!job.forceLauncher && e.size>4*bufferSize &&
                    stub.n+idx.stored+sizeof(Footer)+idx.meta>=portableThreshold;
                plan=planner.choose(e,job,1,preferDirect);
                auto label=L"试压缩 · "+describePlan(plan,plan.level!=0)+L" · "+e.path.filename().native();
                trial.measure(codec,e,job,done,total,label,budget,plan);
                retain(i++,trial);
            }
        }
    }
    auto external = [&] { return zipLength(idx.meta)>maxTicketZip; };
    auto directSize = [&] {
        return stub.n + idx.stored + sizeof(Footer) +
            (external() ? idx.meta-indexHeader-digestBytes : 0);
    };
    // Only the direct format benefits from keeping a small index inline.
    // Launcher formats always store the manifest body in the EXE.
    const U64 rawInline = stub.n + rawStored + sizeof(Footer);
    if (!job.forceLauncher && compressedFiles && rawInline<portableThreshold &&
        zipLength(rawMeta)<=maxTicketZip && external() && directSize()>=rawInline) {
        for (auto& e : idx.entries) e.compressed=0;
        idx.meta=rawMeta;
        idx.stored=rawStored;
        compressedFiles=0;
    }
    // A trusted copy of ExtremeZip can stream the direct format as data at
    // any size. No helper, script or embedded executable is added to the ZIP.
    const bool script=job.forceLauncher ||
        (!job.noScript && !job.compact && directSize()>=portableThreshold);
    const bool compact = job.compact || script;
    const bool split = !compact && external();
    U64 exeSize = directSize();
    auto [exeName,zipName] = names(root.path,inputs,idx.entries.front());
    Hash readerHash{};
    std::string guide;
    Bytes launchZip, launchTicket;
    Footer f;
    f.id = idx.id;
    f.stub = stub.n;
    if (compact) {
        // Preserve the trial's per-file choices, lengths and padding. A 05
        // manifest contains at least one type-2 entry. Raw 04 and explicit
        // legacy 02 pairs stay readable by their existing tools.
        f.magic[7]=script ? (compressedFiles ? '5' : '4') : '2';
        exeSize = stub.n + idx.stored + idx.meta-indexHeader-digestBytes + toolArchiveLength(stub.n);
        readerHash = sha256(stub.ptr,stub.n);
        if (script) {
            launchZip=buildLaunchZip(idx,exeName,f,readerHash);
            if (launchZip.size()>maxTicketZip) fail(L"脚本 ZIP 超过 1,000 字节。");
            launchTicket=readLaunchZip(launchZip,guide,f);
        } else guide = recoveryGuide(exeName,readerHash);
    }
    const auto zipSize = script ? launchZip.size() : compact ? compactLength(ticketSize,guide.size()) :
                                  zipLength(split ? directTicketSize : idx.meta);
    if (zipSize>maxTicketZip) fail(L"配对 ZIP 超过 1,000 字节。");
    checkSpace(root.path,exeSize + zipSize,exeSize);
    job.check();
    Stage stage(root.path);
    File exe = stage.makeFile(exeName);
    Sha256 whole;
    auto append = [&](const void* data, DWORD n) {
        exe.write(data,n);
        whole.add(data,n);
    };
    append(stub.ptr,stub.n);
    Aes aes(idx.key);
    Bytes out(bufferSize+16);
    for (size_t i=0;i<idx.entries.size();++i) {
        auto& e=idx.entries[i];
        job.check();
        if (e.dir) continue;
        Id iv = e.iv;
        auto label = (e.compressed ? L"压缩写入 · Zstandard · " : L"原样封装 · ")
                     + e.path.filename().native();
        auto writeBlock=[&](uint8_t* block,DWORD n,bool last){
            auto wrote = aes.run(true,iv,block,n,out.data(),ULONG(out.size()),last);
            append(out.data(),wrote);
        };
        Measurement actual{};
        auto& frame=frames[i];
        if (e.compressed && !frame.empty()) {
            // Re-read and verify the source even when the first frame fits.
            actual=codec.stream(e,false,job,done,total,label);
            actual.length=frame.size();
            for (size_t pos=0;pos<frame.size();) {
                job.check();
                DWORD n=DWORD(std::min<size_t>(bufferSize,frame.size()-pos));
                writeBlock(frame.data()+pos,n,pos+n==frame.size());
                pos+=n;
            }
            Bytes{}.swap(frame);
        } else {
            // Reuse the measured configuration, even if available memory changed.
            if (e.compressed) codec.configure(plans[i].level,plans[i].threads);
            actual=codec.stream(e,!!e.compressed,job,done,total,label,writeBlock);
        }
        if (actual.length!=e.contentSize() || (!job.compact && actual.digest!=e.hash))
            fail(L"源文件在试压缩后发生变化，请重新打包。\n"+e.path.native());
        e.hash = actual.digest;
        done += e.size;
    }
    job.report(L"生成配对 ZIP",done,total);
    auto meta = encode(idx);
    if (meta.size()+digestBytes!=idx.meta) fail(L"清单长度异常。");
    if (compact) {
        auto shortMeta = script ? std::move(launchTicket) : startTicket(idx,readerHash);
        const auto* body = meta.data()+indexHeader;
        const size_t bodySize = meta.size()-indexHeader;
        f.indexHash = compactHash(shortMeta,guide,body,bodySize,script);
        append(body,DWORD(bodySize));
        job.check();
        const auto tail = makeToolArchive(stub.n+idx.stored+bodySize,stub.ptr,stub.n,&f);
        append(tail.data(),DWORD(tail.size()));
        meta = std::move(shortMeta);
    } else {
        if (compressedFiles || split || job.noScript) f.magic[7]='3';
        f.indexHash = sha256(meta.data(),ULONG(meta.size()));
        if (split) {
            append(meta.data()+indexHeader,DWORD(meta.size()-indexHeader));
            meta = directTicket(idx);
        }
        append(&f,sizeof(f));
    }
    auto digest = whole.finish();
    if (script) sealLaunchZip(launchZip,digest);
    else meta.insert(meta.end(),digest.begin(),digest.end());
    Bytes ticket = script ? std::move(launchZip) : compact ? wrapCompact(meta,guide) : wrapZip(meta);
    auto zip = stage.makeFile(zipName);
    zip.write(ticket.data(),DWORD(ticket.size()));
    exe.flush();
    zip.flush();
    if (exe.size()!=exeSize || zip.size()!=zipSize) fail(L"输出文件长度异常。");
    exe.close();
    zip.close();
    job.check();
    std::wstring summary;
    if (idx.files==1 && !job.compact) {
        for (size_t i=0;i<idx.entries.size();++i) {
            if (idx.entries[i].dir) continue;
            summary=describePlan(plans[i],idx.entries[i].compressed!=0);
            break;
        }
    } else {
        summary=L"压缩 "+std::to_wstring(compressedFiles)+L" 个 · 原样 "+
                std::to_wstring(idx.files-compressedFiles)+L" 个";
    }
    stage.commit({exeName,zipName});
    if (job.explain)
        for (size_t i=0;i<idx.entries.size();++i)
            if (!idx.entries[i].dir) explainPlan(idx.entries[i],plans[i]);
    return {root.path/exeName, root.path/zipName,idx.bytes,exeSize,ticket.size(),idx.files,
            compressedFiles,script,std::move(summary),job.noScript};
}
}
