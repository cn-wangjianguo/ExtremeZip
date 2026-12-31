#include "ui.hpp"
#include <shlobj.h>
#include <iostream>
#include <cstring>

// These checks use the same C++ classes as the application. The fixture owns
// every supplied path. No real Explorer window or global drag operation is used.
namespace {
using namespace ez;
void expect(bool ok, const char* reason) { if (!ok) throw std::runtime_error(reason); }

void testDrop(const Path& src, const Path& src2) {
    INITCOMMONCONTROLSEX init{sizeof(init),ICC_LISTVIEW_CLASSES|ICC_STANDARD_CLASSES};
    InitCommonControlsEx(&init);
    ui::Window w;
    w.instance = GetModuleHandleW(nullptr);
    w.hwnd = CreateWindowW(WC_STATICW,L"",WS_OVERLAPPEDWINDOW,0,0,800,680,nullptr,nullptr,w.instance,nullptr);
    expect(w.hwnd!=nullptr,"No hidden test window");
    w.init();
    std::wstring files = src.native();
    files.push_back(0);
    files.append(src2.native());
    files.push_back(0);
    size_t len = (files.size()+1)*sizeof(wchar_t);
    auto data = GlobalAlloc(GHND,sizeof(DROPFILES)+len);
    expect(data!=nullptr,"GlobalAlloc failed");
    auto* header = static_cast<DROPFILES*>(GlobalLock(data));
    expect(header!=nullptr,"GlobalLock failed");
    header->pFiles = sizeof(DROPFILES);
    header->fWide = TRUE;
    std::memcpy(header+1,files.c_str(),len);
    GlobalUnlock(data);
    w.message(WM_DROPFILES,reinterpret_cast<WPARAM>(data),0);
    expect(w.inputs.size()==2 && w.inputs[0]==absolutePath(src) && w.inputs[1]==absolutePath(src2) &&
           ListView_GetItemCount(w.item(ui::List))==2,"WM_DROPFILES failed");
    DestroyWindow(w.hwnd);
    std::cout << "PASS native WM_DROPFILES with a file and a directory\n";
}
}
int wmain(int argc,wchar_t** argv) {
    try {
        if (argc!=6) return 2;
        testDrop(argv[1],argv[2]);
        Path root=absolutePath(argv[5]);
        bool detected=false;
        try { checkSpace(root,1ULL<<62,1); }
        catch (const std::runtime_error& e) { detected=wide(e.what()).find(L"磁盘空间不足")!=std::wstring::npos; }
        expect(detected,"Expected disk space preflight to reject impossible size");
        std::cout << "PASS insufficient space preflight with real free-space query\n";
        for (bool writing : {false,true}) {
            Job job;
            bool staged = false;
            job.progress = [&](const std::wstring& label,U64 n,U64 total) {
                if (label.find(writing ? L"压缩写入" : L"试压缩")==0 &&
                    n>(writing ? total/2 : 0)) {
                    staged=!children(root).empty();
                    job.stop=true;
                }
            };
            bool cancelled=false;
            try { pack({argv[1]},root,job); }
            catch (const Cancelled&) { cancelled=true; }
            expect(cancelled && staged==writing && children(root).empty(),"Packing cancel cleanup failed");
            std::cout << "PASS cancel during " << (writing ? "staged write" : "compression trial")
                      << ", destination empty\n";
        }
        {
            // Change only the synthetic file created here, once it has been measured.
            Stage scratch(root);
            const Path name=L"change-test.tmp";
            const auto owned=scratch.at(name);
            File f=scratch.makeFile(name);
            f.write("A",1);
            f.close();
            Job job;
            bool changed=false, rejected=false;
            job.progress = [&](const std::wstring& label,U64 n,U64) {
                if (!changed && label.find(L"试压缩")==0 && n==1) {
                    Handle h(CreateFileW(owned.c_str(),GENERIC_WRITE,0,nullptr,OPEN_EXISTING,
                                         FILE_FLAG_OPEN_REPARSE_POINT,nullptr));
                    DWORD done=0;
                    expect(WriteFile(h.value,"B",1,&done,nullptr) && done==1,"Fixture write failed");
                    changed=true;
                }
            };
            try { pack({owned,argv[1]},root,job); }
            catch (const std::runtime_error& e) {
                rejected=wide(e.what()).find(L"源文件在试压缩后发生变化")!=std::wstring::npos;
            }
            expect(changed && rejected && children(root).size()==1,"Changed source was not rejected");
            std::cout << "PASS changed same-length source between passes, publication stopped\n";
        }
        for (bool reread : {false,true}) {
            Job job;
            job.progress = [&](const std::wstring& label,U64,U64) {
                if (label.find(reread ? L"回读校验" : L"正在还原")==0) job.stop=true;
            };
            bool cancelled=false;
            try { restore(argv[3],argv[4],root,job); }
            catch (const Cancelled&) { cancelled=true; }
            expect(cancelled && children(root).empty(),"Cancel left files or did not run");
            std::cout << "PASS cancellation during " << (reread ? "readback" : "restore") << ", destination empty\n";
        }
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
