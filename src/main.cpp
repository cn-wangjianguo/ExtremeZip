#include "io.hpp"
#include "pair.hpp"
#include <objbase.h>
#include <commctrl.h>
#include <shellapi.h>
#include <memory>
#include <string_view>

namespace {
#if defined(EZ_READER)
constexpr bool reader = true;
#else
constexpr bool reader = false;
int parsePackOptions(int argc, wchar_t** argv, ez::Job& job) {
    int i=2;
    bool levelSeen=false, threadsSeen=false;
    while (i<argc) {
        const std::wstring_view arg(argv[i]);
        if (arg==L"--") { ++i; break; }
        if (arg.substr(0,2)!=L"--") break;
        if (!job.compact && arg==L"--explain" && !job.explain) { job.explain=true; ++i; continue; }
        const bool level=arg==L"--level";
        if (job.compact || (!level && arg!=L"--threads")) ez::fail(L"当前打包方式不支持该选项。");
        auto& seen=level ? levelSeen : threadsSeen;
        if (seen || ++i>=argc) ez::fail(L"请检查压缩选项是否重复或缺少数值。");
        seen=true;
        const std::wstring_view text(argv[i++]);
        if (level && text==L"auto") { job.level=0; continue; }
        const wchar_t* error=level ? L"--level 取值为 auto 或 1 到 19。" : L"--threads 取值为 0 到 16，0 表示自动。";
        if (text.empty()) ez::fail(error);
        int value=0;
        for (auto c : text) {
            if (c<L'0' || c>L'9') ez::fail(error);
            value=value*10+(c-L'0');
            if (value>(level ? 19 : 16)) ez::fail(error);
        }
        if (level && !value) ez::fail(error);
        (level ? job.level : job.threads)=value;
    }
    if (argc-i<2) ez::fail(L"请指定输出目录和至少一个输入项。");
    return i;
}
#endif
int launch(HINSTANCE instance,int show,int argc,wchar_t** argv) {
    using namespace ez;
    if (argc==1) return gui(instance,show,reader);
    Job job;
    Result result;
    auto zip = [](const Path& p){ return p==L"-" ? Path{} : p; };
    std::wstring op = argv[1];
#ifdef EZ_READER
    if (argc==4 && op==L"--open" && isBareReader()) {
        const Path package=absolutePath(argv[2]), ticket=absolutePath(argv[3]);
        return gui(instance,show,true,package,ticket);
    }
    if (argc==4 && op==L"--restore") result = restore(self(),zip(argv[2]),argv[3],job);
    else if (argc==5 && op==L"--recover") result = restore(argv[2],zip(argv[3]),argv[4],job);
#else
    // Explorer "Open with" or a drop onto the trusted application icon.
    // This only pre-fills the GUI. No file association or automatic restore.
    if ((argc==2 || argc==3) && op.rfind(L"--",0)!=0) {
        Path package,ticket;
        for (int i=1; i<argc; ++i) {
            const Path p = absolutePath(argv[i]);
            auto ext=p.extension().native();
            if (!_wcsicmp(ext.c_str(),L".zip") && ticket.empty()) ticket=p;
            else if (!_wcsicmp(ext.c_str(),L".exe") && package.empty()) package=p;
            else fail(L"请选择一个配对 ZIP，或同时选择同组 ZIP 和专属 EXE。");
        }
        if (ticket.empty()) fail(L"请用主程序打开配对 ZIP。");
        return gui(instance,show,false,package,ticket);
    }
    if (argc>=4 && (op==L"--pack" || op==L"--pack-portable" || op==L"--pack-compact" ||
                    op==L"--pack-script" || op==L"--pack-no-script")) {
        // The old portable switch also uses the compact, sub-1 KB ZIP now.
        job.compact = op==L"--pack-compact" || op==L"--pack-portable";
        job.forceLauncher = op==L"--pack-script";
        job.noScript = op==L"--pack-no-script";
        const int dir=parsePackOptions(argc,argv,job);
        result = pack({argv+dir+1,argv+argc},argv[dir],job);
    }
    else if (argc==5 && op==L"--recover") result = restore(argv[2],zip(argv[3]),argv[4],job);
#endif
    else fail(L"参数错误，请参阅 README。");
    logEvent(op + L" 完成，文件数 " + std::to_wstring(result.files));
    if (op.rfind(L"--pack",0)==0) {
        std::string warn = result.noScript ?
            "无脚本配对。请保留两份原件，用可信的 ExtremeZip 打开 ZIP 进行兼容还原。\r\n" :
            result.launcher ?
            "请保留两份原件。仅在来源可信、系统允许时用资源管理器打开 ZIP 内的脚本。也可用可信的 ExtremeZip 打开 ZIP 进行兼容还原。\r\n" :
            job.compact || result.package >= portableThreshold ?
            "紧凑模式。请保留两个文件，按小 ZIP 内的 README.txt 提取还原工具。\r\n" :
            "请保留两个文件，确认来源可信后可打开专属 EXE 还原。\r\n";
        DWORD wrote{};
        WriteFile(GetStdHandle(STD_ERROR_HANDLE),warn.data(),DWORD(warn.size()),&wrote,nullptr);
    }
    return 0;
}
}
int WINAPI wWinMain(HINSTANCE instance,HINSTANCE,PWSTR,int show) {
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOOPENFILEERRORBOX);
    SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32);
    auto hr = CoInitializeEx(nullptr,COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE);
    constexpr DWORD classes = ICC_STANDARD_CLASSES | (reader ? 0 : ICC_LISTVIEW_CLASSES);
    INITCOMMONCONTROLSEX init{sizeof(init),classes};
    InitCommonControlsEx(&init);
    int argc = 0, rc = 1;
    auto argv = CommandLineToArgvW(GetCommandLineW(),&argc);
    try {
        if (!argv) ez::winError(L"参数读取失败");
        rc = launch(instance,show,argc,argv);
    } catch (const std::exception& e) {
        std::wstring msg;
        try { msg = ez::wide(e.what()); } catch (...) { msg = L"发生异常，请检查文件和目录。"; }
        ez::logEvent(msg);
        if (argc<=1) MessageBoxW(nullptr,msg.c_str(),L"极限无损压缩",MB_ICONERROR);
        else {
            DWORD wrote{};
            WriteFile(GetStdHandle(STD_ERROR_HANDLE),e.what(),DWORD(strlen(e.what())),&wrote,nullptr);
        }
    }
    if (argv) LocalFree(argv);
    if (SUCCEEDED(hr)) CoUninitialize();
    return rc;
}
