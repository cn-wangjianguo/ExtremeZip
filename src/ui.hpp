#pragma once
#include "io.hpp"
#include <commctrl.h>
#include <shellapi.h>
#include <algorithm>
#include <chrono>
#include <condition_variable>
#include <deque>
#include <mutex>
#include <thread>
#include <optional>
#include <sstream>
#include <iomanip>

namespace ez::ui {
enum Control { List=101, Folder, Start, Cancel, Ticket, AddFiles, AddDir, Remove, Clear,
               PickDir, Flip, DataFile, PickExe, PickZip, Level=115, Threads=116, NoScript=117 };
constexpr int packMinHeight = 664;
enum { Finished=WM_APP+1, AutoPair=WM_APP+3 };
using Clock = std::chrono::steady_clock;
using Str = std::wstring;
constexpr COLORREF ink = RGB(23,38,66), muted = RGB(82,100,129), accent = RGB(37,91,229),
    green = RGB(3,121,107), amber = RGB(152,82,8), paper = RGB(255,255,255), border = RGB(213,222,237),
    fog = RGB(244,247,252), soft = RGB(236,243,255), dim = RGB(144,157,179);
enum class Mode { Files, Directory, Exe, Zip };
std::vector<Path> choose(HWND parent,Mode mode);
Str controlText(HWND ctrl);
struct State {
    Str step;
    U64 done = 0, total = 0;
};
struct Window {
    HWND hwnd = nullptr;
    HINSTANCE instance{};
    bool reader = false, portable = false, unpack = false, busy = false, closing = false, cancelled = false;
    bool checking = false, needsCheck = false;
    bool fixedPackage() const { return reader && !portable; }
    int dpi = 96, width = 820, height = 672;
    HFONT regular{}, captionFont{}, strong{}, heading{}, number{};
    HICON logo{};
    HIMAGELIST rows{};
    std::vector<Path> inputs;
    Path packedTo, restoredTo, initialExe, initialZip;
    std::wstring note, error;
    State current, shared;
    Clock::time_point began;
    double elapsed = 0;
    std::optional<Result> result, pending;
    Job job;
    std::mutex mutex;
    std::thread worker;
    std::atomic_bool workerDone{false};
    std::thread logger;
    std::mutex logMutex;
    std::condition_variable logWake;
    std::deque<Str> logQueue;
    bool logClosing = false;
    void record(Str line);
    int px(int unit) const { return MulDiv(unit,dpi,96); }
    int logical(int pixel) const { return MulDiv(pixel,96,dpi); }
    HWND item(int id) const { return GetDlgItem(hwnd,id); }
    int choiceValue(int id) const;
    bool noScript() const {
        return !reader && SendMessageW(item(NoScript),BM_GETCHECK,0,0)==BST_CHECKED;
    }
    COLORREF color() const { return unpack ? green : accent; }
    void set(int id,const Str& s) { SetWindowTextW(item(id),s.c_str()); }
    Str get(int id) const { return controlText(item(id)); }
    void showError(const Str& message) const;
    ~Window();
    void fonts();
    void init();
    void layout();
    void refresh();
    void paint(HDC dc);
    void paintButton(const DRAWITEMSTRUCT& d);
    void changeMode();
    void add(const std::vector<Path>& paths);
    void drop(const std::vector<Path>& paths);
    void autoPair();
    void selectPair(Path exe,Path zip);
    void remove(bool all);
    void command(int id);
    void run();
    void finish();
    void tick();
    void reset();
    LRESULT message(UINT msg,WPARAM wp,LPARAM lp);
};
}
