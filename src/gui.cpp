#include "ui.hpp"
#include <shobjidl.h>
#include <wrl/client.h>
#include <windowsx.h>

namespace ez::ui {
Str controlText(HWND ctrl) {
    Str s(GetWindowTextLengthW(ctrl)+1,L'\0');
    s.resize(GetWindowTextW(ctrl,s.data(),int(s.size())));
    return s;
}
std::vector<Path> choose(HWND parent,Mode mode) {
    using Microsoft::WRL::ComPtr;
    auto checked = [](HRESULT hr) { if (FAILED(hr)) winError(L"打开文件选择器失败",DWORD(hr)); };
    ComPtr<IFileOpenDialog> dlg;
    checked(CoCreateInstance(CLSID_FileOpenDialog,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&dlg)));
    DWORD opt = FOS_FORCEFILESYSTEM | FOS_PATHMUSTEXIST | FOS_FILEMUSTEXIST | FOS_NOCHANGEDIR | FOS_DONTADDTORECENT;
    if (mode==Mode::Files) opt |= FOS_ALLOWMULTISELECT;
    if (mode==Mode::Directory) opt |= FOS_PICKFOLDERS;
    checked(dlg->SetOptions(opt));
    if (mode==Mode::Zip || mode==Mode::Exe) {
        COMDLG_FILTERSPEC spec = mode==Mode::Zip ? COMDLG_FILTERSPEC{L"配对 ZIP 文件",L"*.zip"}
                                                : COMDLG_FILTERSPEC{L"专属解压器",L"*.exe"};
        checked(dlg->SetFileTypes(1,&spec));
        dlg->SetTitle(mode==Mode::Zip ? L"选择生成时的 ZIP" : L"选择作为数据文件读取的专属解压器");
    }
    HRESULT hr = dlg->Show(parent);
    if (hr == HRESULT_FROM_WIN32(ERROR_CANCELLED)) return {};
    checked(hr);
    ComPtr<IShellItemArray> items;
    checked(dlg->GetResults(&items));
    DWORD n = 0;
    checked(items->GetCount(&n));
    std::vector<Path> out;
    for (DWORD i=0; i<n; ++i) {
        ComPtr<IShellItem> obj;
        checked(items->GetItemAt(i,&obj));
        PWSTR name = nullptr;
        checked(obj->GetDisplayName(SIGDN_FILESYSPATH,&name));
        out.emplace_back(name);
        CoTaskMemFree(name);
    }
    return out;
}
void Window::showError(const Str& s) const {
    MessageBoxW(hwnd,s.c_str(),unpack ? L"还原提示" : L"压缩提示",MB_OK|MB_ICONWARNING);
}
void Window::record(Str line) {
    // Known-folder lookup and log writes can block. Keep the companion's
    // entries ordered on a separate worker and drain it at window teardown.
    if (!job.pinnedReader) { logEvent(line); return; }
    if (!logger.joinable()) {
        try {
            logger = std::thread([this] {
                const auto hr = CoInitializeEx(nullptr,COINIT_MULTITHREADED);
                for (;;) {
                    std::unique_lock<std::mutex> lock(logMutex);
                    logWake.wait(lock,[this]{ return logClosing || !logQueue.empty(); });
                    if (logQueue.empty()) break;
                    auto entry = std::move(logQueue.front());
                    logQueue.pop_front();
                    lock.unlock();
                    logEvent(entry);
                }
                if (SUCCEEDED(hr)) CoUninitialize();
            });
        } catch (const std::system_error&) { logEvent(line); return; }
    }
    {
        std::lock_guard<std::mutex> lock(logMutex);
        logQueue.push_back(std::move(line));
    }
    logWake.notify_one();
}
Window::~Window() {
    job.stop = true;
    if (worker.joinable()) worker.join();
    if (logger.joinable()) {
        {
            std::lock_guard<std::mutex> lock(logMutex);
            logClosing = true;
        }
        logWake.notify_one();
        logger.join();
    }
    for (auto h : {regular,captionFont,strong,heading,number}) if (h) DeleteObject(h);
    if (rows) ImageList_Destroy(rows);
    if (logo) DestroyIcon(logo);
}
void Window::init() {
    auto make = [&](int id, LPCWSTR type, LPCWSTR title, DWORD flags) {
        auto ctrl = CreateWindowExW(0,type,title,WS_CHILD|WS_TABSTOP|flags,0,0,0,0,hwnd,
            reinterpret_cast<HMENU>(INT_PTR(id)),instance,nullptr);
        if (!ctrl) winError(L"创建控件失败");
        return ctrl;
    };
    auto button = [&](int id,LPCWSTR label) { make(id,WC_BUTTONW,label,BS_OWNERDRAW|BS_NOTIFY); };
    auto edit = [&](int id,LPCWSTR hint, DWORD flags = 0) {
        auto h = make(id,WC_EDITW,L"",ES_AUTOHSCROLL|flags);
        SendMessageW(h,EM_SETCUEBANNER,TRUE,LPARAM(hint));
        SendMessageW(h,EM_SETLIMITTEXT,32760,0);
    };
    if (!reader) {
        button(Flip,L"兼容还原");
        button(AddFiles,L"添加文件");
        button(AddDir,L"添加文件夹");
        button(Remove,L"移除选中");
        button(Clear,L"清空");
        auto list = make(List,WC_LISTVIEWW,L"",LVS_REPORT|LVS_SHOWSELALWAYS|LVS_SHAREIMAGELISTS);
        ListView_SetExtendedListViewStyle(list,LVS_EX_DOUBLEBUFFER|LVS_EX_FULLROWSELECT|LVS_EX_LABELTIP);
        int index = 0;
        for (auto label : {L"文件名",L"所在位置",L"大小"}) {
            LVCOLUMNW column{};
            column.mask = LVCF_TEXT|LVCF_WIDTH|LVCF_FMT;
            column.pszText = const_cast<LPWSTR>(label);
            column.fmt = index==2 ? LVCFMT_RIGHT : LVCFMT_LEFT;
            column.cx = 100;
            ListView_InsertColumn(list,index,&column);
            ++index;
        }
        ListView_SetTextColor(list,ink);
        auto choice = [&](int id, LPCWSTR label, int value, bool selected=false) {
            auto combo = item(id);
            auto row = SendMessageW(combo,CB_ADDSTRING,0,LPARAM(label));
            if (row<0 || SendMessageW(combo,CB_SETITEMDATA,WPARAM(row),value)==CB_ERR)
                fail(L"无法加载压缩选项。");
            if (selected) SendMessageW(combo,CB_SETCURSEL,WPARAM(row),0);
        };
        const DWORD flags = CBS_DROPDOWNLIST|CBS_HASSTRINGS|WS_VSCROLL;
        make(Level,WC_COMBOBOXW,L"",flags);
        choice(Level,L"智能  ·  按文件",0,true);
        choice(Level,L"极速  ·  1 级",1);
        choice(Level,L"均衡  ·  3 级",3);
        choice(Level,L"标准  ·  6 级",6);
        choice(Level,L"高压缩  ·  9 级",9);
        choice(Level,L"精细  ·  15 级",15);
        choice(Level,L"极限  ·  19 级",19);
        make(Threads,WC_COMBOBOXW,L"",flags);
        choice(Threads,L"自动",0,true);
        for (int n : {1,2,4,8,16})
            choice(Threads,(std::to_wstring(n)+L" 线程").c_str(),n);
        make(NoScript,WC_BUTTONW,L"无脚本",BS_AUTOCHECKBOX);
    }
    edit(DataFile,L"选择接收到的专属解压器.exe，只读取文件内容",fixedPackage() ? ES_READONLY : 0);
    button(PickExe,L"选择 EXE");
    edit(Ticket,L"在同一目录自动查找，也可以手动选择");
    button(PickZip,L"选择 ZIP");
    edit(Folder,L"选择已有目录，或在这里粘贴路径");
    button(PickDir,L"浏览…");
    button(Cancel,L"取消");
    button(Start,L"开始压缩");
    fonts();
    DragAcceptFiles(hwnd,TRUE);
    if (reader) {
        unpack = true;
        if (fixedPackage()) {
            set(DataFile,display(self()).native());
            set(Folder,display(self().parent_path()).native());
        }
        if (portable && !initialExe.empty() && !initialZip.empty()) {
            set(DataFile,display(initialExe).native());
            set(Ticket,display(initialZip).native());
            set(Folder,display(initialExe.parent_path()).native());
            job.pinnedReader = needsCheck = true;
            note=L"正在核对原件，请稍候。不会自动还原。";
            busy=true; // Only enable Start after precheck.
        } else PostMessageW(hwnd,AutoPair,0,0);
    } else if (!initialExe.empty() || !initialZip.empty()) {
        // File arguments only populate the main application's recovery view.
        // Neither a reader precheck nor restoration is started here.
        unpack = true;
        PostMessageW(hwnd,AutoPair,0,0);
    }
    layout();
    refresh();
}
void Window::reset() {
    cancelled = false;
    error.clear();
    note.clear();
    current = {};
    result.reset();
    elapsed = 0;
    InvalidateRect(hwnd,nullptr,FALSE);
}
void Window::changeMode() {
    if (reader || busy) return;
    reset();
    (unpack ? restoredTo : packedTo) = get(Folder);
    unpack = !unpack;
    set(Folder,(unpack ? restoredTo : packedTo).native());
    layout();
    refresh();
}
void Window::refresh() {
    if (!reader) set(Flip,unpack ? L"返回压缩" : L"兼容还原");
    set(Start,needsCheck ? L"重新核对" : unpack ? L"开始还原" : L"开始压缩");
    for (int i=List; i<=PickZip; ++i) {
        auto control = item(i);
        if (!control) continue;
        bool enable = !busy;
        if (i==Cancel) enable = busy && !job.stop;
        if (i==Clear || i==Remove) enable = !busy && !inputs.empty();
        if (i==Start) enable = !busy && (unpack || !inputs.empty());
        EnableWindow(control,enable);
    }
    if (!reader) {
        EnableWindow(item(Level),!busy && !unpack);
        EnableWindow(item(Threads),!busy && !unpack);
        EnableWindow(item(NoScript),!busy && !unpack);
    }
    InvalidateRect(hwnd,nullptr,FALSE);
}
void Window::add(const std::vector<Path>& paths) {
    if (paths.empty() || busy || unpack) return;
    reset();
    auto list = item(List);
    std::set<Path,PathLess> known(inputs.begin(),inputs.end());
    SendMessageW(list,WM_SETREDRAW,FALSE,0);
    Str problem;
    for (const auto& raw : paths) {
        try {
            auto p = absolutePath(raw);
            if (!known.insert(p).second) continue;
            bool dir = (attributes(p)&FILE_ATTRIBUTE_DIRECTORY)!=0;
            auto size = dir ? Str(L"文件夹") : sizeText(File(p).size());
            auto name = p.filename().native();
            auto parent = display(p.parent_path()).native();
            LVITEMW entry{};
            entry.mask = LVIF_TEXT;
            entry.iItem = int(inputs.size());
            entry.pszText = name.data();
            int row = ListView_InsertItem(list,&entry);
            ListView_SetItemText(list,row,1,parent.data());
            ListView_SetItemText(list,row,2,size.data());
            if (inputs.empty() && get(Folder).empty()) set(Folder,parent);
            inputs.push_back(p);
        } catch (const std::exception& e) { if (problem.empty()) problem = wide(e.what()); }
    }
    SendMessageW(list,WM_SETREDRAW,TRUE,0);
    InvalidateRect(list,nullptr,TRUE);
    refresh();
    if (!problem.empty()) showError(problem);
}
void Window::remove(bool all) {
    auto list = item(List);
    for (int i=int(inputs.size())-1; i>=0; --i) {
        if (!all && !(ListView_GetItemState(list,i,LVIS_SELECTED)&LVIS_SELECTED)) continue;
        ListView_DeleteItem(list,i);
        inputs.erase(inputs.begin()+i);
    }
    reset();
    refresh();
}
void Window::autoPair() {
    reset();
    set(Ticket,L"");
    Path exe = get(DataFile);
    if (exe.empty() && portable) {
        exe = display(findPackageBesideTool(self()));
        if (exe.empty()) {
            note = L"请选择原来的专属 EXE，也可以同时拖入 EXE 和 ZIP。";
            return;
        }
        set(DataFile,exe.native());
    }
    if (exe.empty()) return;
    if (get(Folder).empty()) set(Folder,exe.parent_path().native());
    auto z = findZip(exe);
    if (!z.empty()) { set(Ticket,display(z).native()); note = L"已找到配对 ZIP，开始后将校验全部数据。"; }
    else note = L"未找到匹配的 ZIP，请手动选择。";
}
void Window::selectPair(Path exe,Path zip) {
    reset();
    // An explicit second selection can complete a manual pair across folders.
    // Replacing either member of a complete pair invalidates the other path.
    if (exe.empty() && get(Ticket).empty()) exe = get(DataFile);
    if (zip.empty() && get(DataFile).empty()) zip = get(Ticket);
    set(DataFile,display(exe).native());
    set(Ticket,display(zip).native());
    if (exe.empty()) {
        exe = findPackageForZip(zip);
        if (exe.empty()) {
            note = L"未找到唯一匹配的 EXE，请手动选择同组专属 EXE。";
            return;
        }
        set(DataFile,display(exe).native());
    } else if (zip.empty()) {
        zip = findZip(exe);
        if (zip.empty()) {
            note = L"未找到匹配的 ZIP，请手动选择同组原件。";
            return;
        }
        set(Ticket,display(zip).native());
    }
    note = L"请确认两份原件，选择空目录后点击「开始还原」。";
}
void Window::drop(const std::vector<Path>& paths) {
    if (busy) return;
    if (!unpack) { add(paths); return; }
    if (!reader) {
        Path exe,zip;
        for (const auto& file : paths) {
            const auto ext = file.extension();
            if (exe.empty() && !_wcsicmp(ext.c_str(),L".exe")) exe=file;
            else if (zip.empty() && !_wcsicmp(ext.c_str(),L".zip")) zip=file;
            else {
                reset();
                note = L"请拖入一份配对 ZIP、一份专属 EXE 或同组的两份原件。";
                return;
            }
        }
        if (!exe.empty() || !zip.empty()) selectPair(exe,zip);
        return;
    }
    for (auto& p : paths) {
        if (!fixedPackage() && _wcsicmp(p.extension().c_str(),L".exe")==0) {
            set(DataFile,p.native());
            autoPair();
        }
    }
    for (auto& p : paths) if (!_wcsicmp(p.extension().c_str(),L".zip")) {
        reset();
        set(Ticket,p.native());
    }
}
void Window::command(int id) {
    if (id==Cancel && busy) { job.stop = true; refresh(); return; }
    if (busy) return;
    if (id==Flip) changeMode();
    else if (id==Start) run();
    else if (!reader && (id==Remove || id==Clear)) remove(id==Clear);
    else if (!reader && (id==AddFiles || id==AddDir)) add(choose(hwnd,id==AddDir ? Mode::Directory : Mode::Files));
    else if (id==PickDir || id==PickZip || id==PickExe) {
        auto files = choose(hwnd,id==PickDir ? Mode::Directory : id==PickZip ? Mode::Zip : Mode::Exe);
        if (!files.empty()) {
            if (!reader && id!=PickDir) {
                if (id==PickZip) selectPair({},files.front());
                else selectPair(files.front(),{});
                return;
            }
            reset();
            set(id==PickDir ? Folder : id==PickExe ? DataFile : Ticket,files.front().native());
            if (id==PickExe) autoPair();
        }
    }
}
int Window::choiceValue(int id) const {
    auto combo = item(id);
    auto index = SendMessageW(combo,CB_GETCURSEL,0,0);
    return index==CB_ERR ? CB_ERR : int(SendMessageW(combo,CB_GETITEMDATA,WPARAM(index),0));
}
void Window::run() {
    Path out = get(Folder), exe = get(DataFile), zip = get(Ticket);
    if (!needsCheck && out.empty()) fail(L"请选择输出目录。");
    if (unpack && exe.empty()) fail(L"请先选择专属解压器。");
    if (needsCheck && zip.empty()) fail(L"请选择配对 ZIP 文件。");
    if (!unpack && inputs.empty()) fail(L"请先添加文件或文件夹。");
    if (!unpack) {
        job.level = choiceValue(Level);
        job.threads = choiceValue(Threads);
        job.noScript = noScript();
        if (job.level==CB_ERR || job.threads==CB_ERR) fail(L"请选择压缩等级和线程数。");
    }
    reset();
    shared = {};
    error.clear();
    cancelled = false;
    pending.reset();
    job.stop = false;
    workerDone = false;
    job.progress = [this](Str step,U64 n,U64 total) {
        std::lock_guard<std::mutex> lock(mutex);
        shared = {std::move(step),n,total};
    };
    busy = true;
    checking = needsCheck;
    if (checking) {
        SetWindowTextW(hwnd,L"正在核对 · 随包还原工具");
        current.step=L"核对配对编号和还原工具…";
        note=L"检查配对信息，不会自动还原。";
    }
    began = Clock::now();
    refresh();
    SetTimer(hwnd,1,100,nullptr);
    try {
        worker = std::thread([this,exe,zip,out]{
            try {
                if (checking) precheck(exe,zip,job);
                else
#ifndef EZ_READER
                if (!unpack) pending = pack(inputs,out,job);
                else
#endif
                pending = restore(exe,zip,out,job);
            } catch (const Cancelled&) { cancelled = true; }
              catch (const std::exception& e) {
                try { error = wide(e.what()); } catch (...) { error = L"处理失败，请检查路径。"; }
              } catch (...) { error = L"发生未知错误。"; }
            workerDone = true;
            PostMessageW(hwnd,Finished,0,0);
        });
    } catch (...) {
        busy = false;
        checking = false;
        KillTimer(hwnd,1);
        refresh();
        throw;
    }
}
void Window::tick() {
    if (!busy) return;
    elapsed = std::chrono::duration<double>(Clock::now()-began).count();
    {
        std::lock_guard<std::mutex> lock(mutex);
        current = shared;
    }
    RECT dirty{0,px(height-247),px(width),px(height)};
    InvalidateRect(hwnd,&dirty,FALSE);
}
void Window::finish() {
    // Timer and posted notification may both arrive, even across retries.
    // Only join a worker which has finished the current operation.
    if (!busy || !workerDone || !worker.joinable()) return;
    worker.join();
    KillTimer(hwnd,1);
    tick();
    busy = false;
    result = std::move(pending);
    if (checking) {
        checking = false;
        if (job.stop) cancelled = true;
        needsCheck = cancelled || !error.empty();
        current = {};
        const auto state=cancelled ? L"核对已取消" : needsCheck ? L"配对失败" : L"已就绪";
        if (cancelled) note=L"已取消核对。可更换原件后重新核对。";
        else if (needsCheck) {
            note=error.substr(0,error.find_first_of(L"\r\n"));
            if (note.size()>32) note.resize(32);
        } else note=L"配对信息已核对。请选择还原目录，再点「开始还原」。";
        const auto ms=U64(elapsed*1000);
        elapsed=0;
        refresh();
        SetWindowTextW(hwnd,(Str(state)+L" · 随包还原工具").c_str());
        record(Str(L"随包预检 · ")+state+L" · "+std::to_wstring(ms)+L" ms"+
               (error.empty() ? L"" : L" · "+error));
        if (closing) DestroyWindow(hwnd);
        return;
    }
    if (cancelled) { current = {}; note = L"已取消，未完成的文件已清理。"; }
    else if (!error.empty()) { current = {}; note = L"操作未完成，请查看提示。"; }
    else if (result) {
        current.done = current.total;
        if (unpack) note = L"所有文件均已回读，SHA-256 校验通过。";
        else if (result->noScript)
            note = L"无脚本配对。请用可信主程序的「兼容还原」读取两份原件。";
        else if (result->launcher)
            note = L"仅运行可信脚本。若受阻，请用可信主程序的「兼容还原」。";
        else if (result->package >= portableThreshold)
            note = L"请保留两份文件，按 ZIP 中的 README.txt 提取还原工具。";
        else note = L"将 ZIP 和 EXE 放在同一目录，确认来源可信后打开专属 EXE。";
    }
    refresh();
    record(!error.empty() ? error : cancelled ? L"用户取消" : unpack ? L"还原并校验成功" : L"生成配对文件成功");
    if (closing) DestroyWindow(hwnd);
    else if (!error.empty()) showError(error);
}
LRESULT Window::message(UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_CREATE: init(); return 0;
    case WM_ERASEBKGND: return 1;
    case WM_PAINT: {
        PAINTSTRUCT ps{};
        HDC target = BeginPaint(hwnd,&ps);
        RECT r{};
        GetClientRect(hwnd,&r);
        auto dc = CreateCompatibleDC(target);
        auto image = CreateCompatibleBitmap(target,r.right,r.bottom);
        auto old = SelectObject(dc,image);
        paint(dc);
        BitBlt(target,0,0,r.right,r.bottom,dc,0,0,SRCCOPY);
        SelectObject(dc,old);
        DeleteObject(image);
        DeleteDC(dc);
        EndPaint(hwnd,&ps);
        return 0;
    }
    case WM_PRINTCLIENT: paint(reinterpret_cast<HDC>(wp)); return 0;
    case WM_DRAWITEM: paintButton(*reinterpret_cast<DRAWITEMSTRUCT*>(lp)); return TRUE;
    case WM_CTLCOLOREDIT:
    case WM_CTLCOLORSTATIC:
        SetTextColor(reinterpret_cast<HDC>(wp),ink);
        if (!reader && reinterpret_cast<HWND>(lp)==item(NoScript)) {
            SetBkColor(reinterpret_cast<HDC>(wp),fog);
            SetDCBrushColor(reinterpret_cast<HDC>(wp),fog);
            return LRESULT(GetStockObject(DC_BRUSH));
        }
        SetBkColor(reinterpret_cast<HDC>(wp),paper);
        return LRESULT(GetStockObject(WHITE_BRUSH));
    case WM_GETMINMAXINFO: {
        auto info = reinterpret_cast<MINMAXINFO*>(lp);
        info->ptMinTrackSize = {px(722),px(reader ? 558 : packMinHeight)};
        return 0;
    }
    case WM_DPICHANGED: {
        dpi = LOWORD(wp);
        fonts();
        auto r = reinterpret_cast<RECT*>(lp);
        SetWindowPos(hwnd,nullptr,r->left,r->top,r->right-r->left,r->bottom-r->top,SWP_NOZORDER|SWP_NOACTIVATE);
        layout();
        return 0;
    }
    case WM_SIZE: if (wp!=SIZE_MINIMIZED && item(Start)) layout(); return 0;
    case WM_TIMER:
        // Also recover if PostMessage failed because the queue was full.
        if (wp==1 && workerDone) finish();
        else tick();
        return 0;
    case WM_COMMAND:
        if (HIWORD(wp)==BN_CLICKED && LOWORD(wp)>=Start && LOWORD(wp)<=PickZip) command(LOWORD(wp));
        if (HIWORD(wp)==BN_CLICKED && LOWORD(wp)==NoScript && !busy && !unpack) reset();
        if (HIWORD(wp)==CBN_SELCHANGE && (LOWORD(wp)==Level || LOWORD(wp)==Threads) &&
            !busy && !unpack) reset();
        if (HIWORD(wp)==EN_CHANGE && !busy && result) reset();
        if (HIWORD(wp)==EN_CHANGE && job.pinnedReader && !busy &&
            (LOWORD(wp)==DataFile || LOWORD(wp)==Ticket)) {
            needsCheck=true;
            reset();
            note=L"原件路径已更改，请重新核对。";
            SetWindowTextW(hwnd,L"等待核对 · 随包还原工具");
            set(Start,L"重新核对");
        }
        return 0;
    case WM_NOTIFY: {
        auto info = reinterpret_cast<NMHDR*>(lp);
        if (info->idFrom == List && info->code==LVN_KEYDOWN && !busy &&
            reinterpret_cast<NMLVKEYDOWN*>(lp)->wVKey==VK_DELETE) remove(false);
        if (info->idFrom==List && info->code==LVN_GETEMPTYMARKUP) {
            auto mark = reinterpret_cast<NMLVEMPTYMARKUP*>(lp);
            mark->dwFlags = EMF_CENTERED;
            wcscpy_s(mark->szMarkup,L"尚未添加文件");
            return TRUE;
        }
        break;
    }
    case WM_DROPFILES: {
        HDROP h = reinterpret_cast<HDROP>(wp);
        std::vector<Path> files;
        UINT n = DragQueryFileW(h,0xffffffff,nullptr,0);
        for (UINT i=0; i<n; ++i) {
            Str s(DragQueryFileW(h,i,nullptr,0)+1,L'\0');
            s.resize(DragQueryFileW(h,i,s.data(),UINT(s.size())));
            files.emplace_back(s);
        }
        DragFinish(h);
        drop(files);
        return 0;
    }
    case WM_COPYDATA: {
        auto* data = reinterpret_cast<COPYDATASTRUCT*>(lp);
        if (!busy && !unpack && data && data->dwData==42 && data->lpData &&
            data->cbData>=4 && data->cbData<=65536 && data->cbData%2==0) {
            auto s = static_cast<LPCWSTR>(data->lpData);
            if (s[data->cbData/2-1]==0 && wcslen(s)==data->cbData/2-1 && Path(s).is_absolute()) {
                drop({Path(s)});
                return TRUE;
            }
        }
        return FALSE;
    }
    case AutoPair:
        if (!busy) {
            if (reader) autoPair();
            else if (unpack && get(Ticket).empty() && get(DataFile).empty())
                selectPair(initialExe,initialZip);
        }
        return 0;
    case Finished: finish(); return 0;
    case WM_CLOSE:
        if (busy) { closing = true; job.stop = true; refresh(); }
        else DestroyWindow(hwnd);
        return 0;
    case WM_DESTROY: PostQuitMessage(0); return 0;
    }
    return DefWindowProcW(hwnd,msg,wp,lp);
}
LRESULT CALLBACK procedure(HWND h,UINT msg,WPARAM wp,LPARAM lp) {
    auto* w = reinterpret_cast<Window*>(GetWindowLongPtrW(h,GWLP_USERDATA));
    if (msg==WM_NCCREATE) {
        w = static_cast<Window*>(reinterpret_cast<CREATESTRUCTW*>(lp)->lpCreateParams);
        w->hwnd = h;
        SetWindowLongPtrW(h,GWLP_USERDATA,LONG_PTR(w));
    }
    if (!w) return DefWindowProcW(h,msg,wp,lp);
    try { return w->message(msg,wp,lp); }
    catch (const std::exception& e) {
        try { w->showError(wide(e.what())); } catch (...) { w->showError(L"界面处理失败。"); }
        return msg==WM_CREATE ? -1 : 0;
    }
}
}
namespace ez {
int gui(HINSTANCE inst,int show,bool reader,const Path& package,const Path& ticket) {
    using namespace ui;
    Window state;
    state.reader = reader;
    state.initialExe=package;
    state.initialZip=ticket;
    // Only a reader launched with both paths uses the pinned precheck.
    state.portable = reader && ((!package.empty() && !ticket.empty()) || isBareReader());
    state.instance = inst;
    state.dpi = int(GetDpiForSystem());
    WNDCLASSEXW wc{};
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = procedure;
    wc.hInstance = inst;
    wc.hIcon = LoadIconW(inst,MAKEINTRESOURCEW(100));
    wc.hCursor = LoadCursorW(nullptr,IDC_ARROW);
    wc.lpszClassName = L"ExtremeZipWindow";
    if (!RegisterClassExW(&wc)) winError(L"窗口注册失败");
    RECT area{};
    SystemParametersInfoW(SPI_GETWORKAREA,0,&area,0);
    int avail = area.bottom-area.top;
    int minH = reader ? 558 : packMinHeight;
    state.dpi = std::min(state.dpi,MulDiv(avail-6,96,minH));
    int w = std::min(int(area.right-area.left),state.px(840));
    int h = std::min(avail,state.px(state.portable ? 605 : reader ? 558 : 754));
    auto window = CreateWindowExW(WS_EX_CONTROLPARENT,wc.lpszClassName,
        state.portable ? L"随包还原工具 · 极限无损压缩" :
        reader ? L"专属解压器 · 极限无损压缩" : L"极限无损压缩 · ExtremeZip v1.9.1 Beta",WS_OVERLAPPEDWINDOW|WS_CLIPCHILDREN,
        (area.left+area.right-w)/2,(area.top+area.bottom-h)/2,w,h,nullptr,nullptr,inst,&state);
    if (!window) winError(L"窗口创建失败");
    if (state.needsCheck) state.run();
    ShowWindow(window,show);
    MSG msg{};
    while (GetMessageW(&msg,nullptr,0,0)>0) {
        if (msg.message==WM_KEYDOWN && msg.wParam==VK_ESCAPE && state.busy) { state.command(Cancel); continue; }
        if (!IsDialogMessageW(window,&msg)) { TranslateMessage(&msg); DispatchMessageW(&msg); }
    }
    return int(msg.wParam);
}
}
