#pragma once
#include "stream.hpp"

namespace ez {
// Only the raw/compressed flag and actual lengths enter the archive. Planning
// data is transient. A zero level means the trial needs the source hash only.
struct Plan {
    const char* type="binary";
    const wchar_t* label=L"二进制";
    const char* reason="manual";
    int level=0, threads=1, batch=1;
    DWORD sample=0;
};
class Planner {
    std::unique_ptr<ZSTD_CCtx,decltype(&ZSTD_freeCCtx)> ctx{nullptr,ZSTD_freeCCtx};
    Bytes bytes, output;
public:
    Plan choose(const Entry&,const Job&,int batch=1,bool preferDirect=false);
};
std::wstring describePlan(const Plan&,bool compressed);
void explainPlan(const Entry&,const Plan&);
}
