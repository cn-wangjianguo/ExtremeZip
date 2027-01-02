#include "ui.hpp"
#include <cmath>

namespace ez::ui {
namespace {
void box(HDC dc, RECT r, COLORREF fill, COLORREF edge, int radius) {
    HBRUSH b = CreateSolidBrush(fill);
    HPEN p = CreatePen(PS_SOLID,1,edge);
    auto oldb = SelectObject(dc,b);
    auto oldp = SelectObject(dc,p);
    RoundRect(dc,r.left,r.top,r.right,r.bottom,radius,radius);
    SelectObject(dc,oldb);
    SelectObject(dc,oldp);
    DeleteObject(b);
    DeleteObject(p);
}
void textAt(HDC dc,HFONT font,COLORREF c,RECT r,const Str& s,UINT align = DT_LEFT) {
    auto old = SelectObject(dc,font);
    SetTextColor(dc,c);
    SetBkMode(dc,TRANSPARENT);
    DrawTextW(dc,s.c_str(),int(s.size()),&r,align|DT_SINGLELINE|DT_VCENTER|DT_NOPREFIX|DT_END_ELLIPSIS);
    SelectObject(dc,old);
}
Str duration(double t) {
    auto s = int(std::min(3599999.,std::max(0.,t)));
    wchar_t buf[32]{};
    if (s>=3600) swprintf_s(buf,L"%d:%02d:%02d",s/3600,s/60%60,s%60);
    else swprintf_s(buf,L"%02d:%02d",s/60,s%60);
    return buf;
}
Str ratio(U64 ticket,U64 n) {
    if (!n) return L"不适用";
    double r = 100.*double(ticket)/double(n);
    if (r<0.000001) return L"<0.000001%";
    std::wostringstream ss;
    ss << std::fixed << std::setprecision(r<0.01 ? 6 : r<1 ? 4 : 2) << r << L"%";
    return ss.str();
}
}
void Window::fonts() {
    auto font = [&](HFONT& h,int size,int weight,LPCWSTR face) {
        if (h) DeleteObject(h);
        h = CreateFontW(-px(size),0,0,0,weight,0,0,0,DEFAULT_CHARSET,OUT_TT_PRECIS,CLIP_DEFAULT_PRECIS,
                        CLEARTYPE_QUALITY,DEFAULT_PITCH,face);
    };
    font(regular,14,FW_NORMAL,L"Microsoft YaHei UI");
    font(captionFont,13,FW_NORMAL,L"Microsoft YaHei UI");
    font(strong,14,FW_BOLD,L"Microsoft YaHei UI");
    font(heading,23,FW_BOLD,L"Microsoft YaHei UI");
    font(number,17,FW_SEMIBOLD,L"Segoe UI");
    for (int i=List; i<=PickZip; ++i)
        if (auto control=item(i)) SendMessageW(control,WM_SETFONT,WPARAM(regular),FALSE);
    if (!reader) {
        SendMessageW(item(NoScript),WM_SETFONT,WPARAM(regular),FALSE);
        for (int id : {Level,Threads}) {
            SendMessageW(item(id),WM_SETFONT,WPARAM(regular),FALSE);
            SendMessageW(item(id),CB_SETITEMHEIGHT,WPARAM(-1),px(26));
        }
        auto images = ImageList_Create(1,px(28),ILC_COLOR32,1,1);
        ListView_SetImageList(item(List),images,LVSIL_SMALL);
        if (rows) ImageList_Destroy(rows);
        rows = images;
    }
    if (logo) DestroyIcon(logo);
    logo = static_cast<HICON>(LoadImageW(instance,MAKEINTRESOURCEW(100),IMAGE_ICON,px(46),px(46),LR_DEFAULTCOLOR));
}
void Window::layout() {
    RECT r{};
    GetClientRect(hwnd,&r);
    width=logical(r.right);
    height=logical(r.bottom);
    int w = width, h = height;
    auto put = [&](int id,int x,int y,int cx,int cy,bool show=true) {
        SetWindowPos(item(id),nullptr,px(x),px(y),px(cx),px(cy),
            SWP_NOZORDER|SWP_NOACTIVATE|(show ? SWP_SHOWWINDOW : SWP_HIDEWINDOW));
    };
    if (!reader) {
        put(Flip,w-144,25,116,34);
        put(AddFiles,w-282,107,104,38,!unpack);
        put(AddDir,w-166,107,120,38,!unpack);
        put(Remove,w-196,176,94,30,!unpack);
        put(Clear,w-98,176,70,30,!unpack);
        put(List,29,215,w-58,h-563,!unpack);
        // The combo height includes the expanded list. Its closed height is
        // set separately in fonts(), including after a monitor DPI change.
        put(Level,114,h-334,144,252,!unpack);
        put(Threads,330,h-334,106,220,!unpack);
        put(NoScript,458,h-334,80,32,!unpack);
        int available = px(w-62) - GetSystemMetricsForDpi(SM_CXVSCROLL,dpi);
        ListView_SetColumnWidth(item(List),0,available*35/100);
        ListView_SetColumnWidth(item(List),1,available*65/100-px(108));
        ListView_SetColumnWidth(item(List),2,px(106));
    }
    put(DataFile,144,114,w-(fixedPackage() ? 202 : 309),22,unpack);
    put(PickExe,w-140,106,96,36,unpack && !fixedPackage());
    put(Ticket,144,171,w-309,22,unpack);
    put(PickZip,w-140,163,96,36,unpack);
    put(Folder,144,h-278,w-293,22);
    put(PickDir,w-124,h-286,96,36);
    put(Cancel,w-274,h-53,94,38);
    put(Start,w-168,h-53,140,38);
    InvalidateRect(hwnd,nullptr,TRUE);
}
void Window::paintButton(const DRAWITEMSTRUCT& d) {
    auto r = d.rcItem;
    auto id = d.CtlID;
    bool primary = id==Start;
    bool link = id==Remove || id==Clear;
    bool active = (d.itemState&ODS_SELECTED)!=0;
    bool enabled = (d.itemState&ODS_DISABLED)==0;
    auto fill = link ? fog : primary ? (enabled ? color() : RGB(212,222,239)) : paper;
    if (active) fill = primary ? ink : soft;
    auto edge = primary || link ? fill : border;
    auto c = !enabled ? (primary ? RGB(90,108,139) : dim) : primary ? paper :
        (link || id==Flip || id==AddFiles ? color() : ink);
    HBRUSH back = CreateSolidBrush(id==AddFiles || id==AddDir ? soft :
        (id==Start || id==Cancel || id==Flip || (unpack && (id==PickExe || id==PickZip))) ? paper : fog);
    FillRect(d.hDC,&r,back);
    DeleteObject(back);
    box(d.hDC,r,fill,edge,px(12));
    textAt(d.hDC,primary ? strong : regular,c,r,controlText(d.hwndItem),DT_CENTER);
    if (d.itemState&ODS_FOCUS) { InflateRect(&r,-px(4),-px(4)); DrawFocusRect(d.hDC,&r); }
}
void Window::paint(HDC dc) {
    int w = width, h = height;
    auto rect = [&](int x,int y,int a,int b) { return RECT{px(x),px(y),px(x+a),px(y+b)}; };
    auto tile = [&](int x,int y,int a,int b,COLORREF fill,COLORREF edge,int round=14) {
        box(dc,rect(x,y,a,b),fill,edge,px(round));
    };
    auto txt = [&](HFONT f,COLORREF c,int x,int y,int a,int b,const Str& s,UINT align=DT_LEFT) {
        textAt(dc,f,c,rect(x,y,a,b),s,align);
    };
    tile(-2,-2,w+5,h+6,fog,fog,0);
    tile(-2,-2,w+5,80,paper,border,0);
    DrawIconEx(dc,px(26),px(16),logo,px(46),px(46),0,nullptr,DI_NORMAL);
    txt(heading,ink,84,10,w-250,34,portable ? L"随包还原工具" : reader ? L"专属解压器" : unpack ? L"兼容还原" : L"极限无损压缩");
    txt(captionFont,muted,85,43,w-252,23,portable ? L"读取原始 ZIP 和专属 EXE，无需启动大文件或安装主程序" :
        reader ? L"需要与本解压器配对的原始 ZIP 文件" :
        unpack ? L"直接读取配对数据，无需运行专属 EXE 或 ZIP 内脚本" : L"Zstandard 多线程压缩，发送时请同时保留 ZIP 和 EXE");
    if (reader) txt(strong,green,w-186,22,155,34,L"SHA-256 校验",DT_RIGHT);
    if (!unpack) {
        tile(28,93,w-56,66,soft,RGB(185,206,249),18);
        // Draw a tray and an upload arrow using DIPs.
        auto pen = CreatePen(PS_SOLID,px(2),accent);
        auto old = SelectObject(dc,pen);
        auto move = [&](int x,int y){ MoveToEx(dc,px(x),px(y),nullptr); };
        auto line = [&](int x,int y){ LineTo(dc,px(x),px(y)); };
        move(51,122); line(59,114); line(67,122);
        move(59,115); line(59,131);
        move(46,128); line(46,137); line(72,137); line(72,128);
        SelectObject(dc,old);
        DeleteObject(pen);
        txt(strong,ink,88,105,w-378,23,L"拖入文件或文件夹");
        txt(captionFont,muted,88,128,w-378,20,L"可一次添加多项，保留原有目录结构");
        txt(strong,ink,29,176,155,29,L"待压缩项目  " + std::to_wstring(inputs.size()));
        if (result && !result->strategy.empty())
            txt(strong,green,190,176,w-402,29,L"本次策略  ·  " + result->strategy,DT_RIGHT);
        tile(27,213,w-54,h-559,paper,border,9);
        txt(strong,ink,29,h-336,82,36,L"压缩等级");
        txt(strong,ink,276,h-336,52,36,L"线程数");
        const auto hint = noScript() ? L"使用主程序还原" :
            choiceValue(Level)!=0 ? (w>=760 ? L"高等级更耗时，也更占内存" : L"高等级更耗时") :
            choiceValue(Threads)!=0 ? L"所选线程数为上限" :
            w>=790 ? L"按内容试压，自动选级和线程数" : L"按内容自动选择";
        txt(captionFont,muted,540,h-336,w-569,36,hint,DT_RIGHT);
    } else {
        tile(28,92,w-56,h-395,paper,border);
        txt(strong,ink,44,106,85,36,L"专属 EXE");
        txt(strong,ink,44,163,85,36,L"配对 ZIP");
        tile(131,106,w-(fixedPackage() ? 176 : 283),36,paper,border,10);
        tile(131,163,w-283,36,paper,border,10);
        if (h>=540) {
            txt(captionFont,muted,44,211,w-86,24,portable ?
                L"选择收到的两个原始文件。不要选择解出的 Restore.exe 或 pair.bin。" :
                reader ? L"也可以拖入配对文件。遇到同名项目时会停止，还原后不会运行文件。" :
                L"可拖入 ZIP 自动查找同组专属 EXE。脚本受阻时，请在此读取原件。");
        }
        if (h>=628) {
            tile(44,250,w-88,57,RGB(235,248,245),RGB(210,236,232),12);
            txt(strong,green,62,255,w-128,24,L"还原前后都会验证完整性");
            txt(captionFont,muted,62,279,w-128,22,L"先验证配对编号和 EXE，再逐个回读并核对文件的 SHA-256。");
        }
    }
    txt(strong,ink,29,h-286,100,36,unpack ? L"还原到" : L"输出目录");
    tile(131,h-286,w-267,36,paper,border,10);
    Str step = busy ? (job.stop ? L"正在取消…" : current.step.empty() ? L"正在准备…" : current.step) :
        result ? (unpack ? L"还原完成" : L"压缩完成") + Str(L"  ·  ") + std::to_wstring(result->files) + L" 个文件" :
        cancelled ? L"已取消" : needsCheck ? (error.empty() ? L"等待核对" : L"配对失败，请检查原件") :
        !error.empty() ? L"处理失败" : unpack ? L"等待还原" : L"等待压缩";
    const bool fallback = result && !unpack && result->package >= portableThreshold;
    const auto statusColor = fallback ? amber : green;
    if (result && !unpack) {
        if (result->noScript)
            step += L"  ·  无脚本 ZIP  ·  兼容还原";
        else if (result->launcher && result->compressedFiles)
            step += w>=790 ? L"  ·  Zstandard 压缩  ·  ZIP 脚本还原" : L"  ·  ZIP 脚本还原";
        else if (result->launcher) step += L"  ·  原样存储  ·  ZIP 脚本还原";
        else if (fallback) step += L"  ·  EXE 仍达 4 GiB，已自动切换到紧凑模式";
        else if (result->compressedFiles)
            step += L"  ·  " + std::to_wstring(result->compressedFiles) + L" 个文件采用 Zstandard";
        const U64 total = result->ticket + result->package;
        if (total < result->original)
            step += L"  ·  实际节省 " + sizeText(result->original-total);
    }
    txt(strong,result ? statusColor : ink,29,h-236,w-162,26,step);
    double progress = result ? 1. : current.total ?
        std::min(1.,double(current.done)/double(current.total)) : 0.;
    int pct = result ? 100 : int(std::min(99.,progress*100));
    txt(strong,color(),w-109,h-236,80,26,std::to_wstring(pct)+L"%",DT_RIGHT);
    tile(28,h-204,w-56,8,RGB(222,229,242),RGB(222,229,242),8);
    if (progress>0) tile(28,h-204,std::max(6,int((w-56)*progress)),8,color(),color(),8);
    auto speed = elapsed>0.001 ? double(current.done)/elapsed : 0.;
    Str rate = speed>0 && speed<double(UINT64_MAX) ? sizeText(U64(speed))+L"/s" : L"—";
    Str remain = result ? L"00:00" : busy && speed>0 && current.total>current.done ?
        duration(std::ceil(double(current.total-current.done)/speed)) : L"—";
    int cell = (w-56)/3;
    txt(captionFont,muted,29,h-191,cell,26,L"处理速度   " + rate);
    txt(captionFont,muted,28+cell,h-191,cell,26,L"已用   " + duration(elapsed),DT_CENTER);
    txt(captionFont,muted,w-29-cell,h-191,cell,26,L"预计剩余   " + remain,DT_RIGHT);
    tile(28,h-152,w-56,78,paper,border,14);
    const wchar_t* labels[] = {L"原始大小",L"ZIP 大小",L"解压器大小",L"ZIP 表观压缩率",L"实际合计大小"};
    Str values[] = {L"—",L"—",L"—",L"—",L"—"};
    if (result) {
        auto& r = *result;
        values[0] = sizeText(r.original);
        values[1] = sizeText(r.ticket);
        values[2] = sizeText(r.package);
        values[3] = ratio(r.ticket,r.original);
        values[4] = sizeText(r.ticket+r.package);
    }
    int col = (w-56)/5;
    for (int i=0; i<5; ++i) {
        int x = 28+i*col;
        if (i) tile(x,h-133,1,40,border,border,0);
        txt(captionFont,muted,x,h-142,col,22,labels[i],DT_CENTER);
        txt(number,i==1 || i==3 ? color() : ink,x+2,h-119,col-4,31,values[i],DT_CENTER);
    }
    tile(-2,h-63,w+5,67,paper,border,0);
    Str hint = note.empty() ? (unpack ? L"不会覆盖已有文件，也不会运行还原出的文件。" :
        noScript() ? L"ZIP 不含脚本。请用可信主程序的「兼容还原」读取两份原件。" :
        L"表观压缩率 = ZIP 大小 ÷ 原始大小") : note;
    if (result && !unpack) {
        txt(captionFont,statusColor,29,h-55,w-323,20,hint);
        txt(captionFont,muted,29,h-33,w-323,20,
            result->zip.filename().native() + L"  +  " + result->exe.filename().native());
    } else {
        txt(captionFont,result ? statusColor : muted,29,h-54,w-323,40,hint);
    }
}
}
