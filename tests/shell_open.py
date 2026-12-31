"""Open a test-generated EXE with the Windows Shell's default verb and no arguments."""
from __future__ import annotations

import ctypes as ct
from ctypes import wintypes as w
from pathlib import Path

import gui_smoke as gui
from integration import check


class OpenInfo(ct.Structure):
    _fields_ = [
        ("cbSize", w.DWORD), ("fMask", w.ULONG), ("hwnd", w.HWND),
        ("lpVerb", w.LPCWSTR), ("lpFile", w.LPCWSTR), ("lpParameters", w.LPCWSTR),
        ("lpDirectory", w.LPCWSTR), ("nShow", ct.c_int), ("hInstApp", w.HANDLE),
        ("lpIDList", w.LPVOID), ("lpClass", w.LPCWSTR), ("hkeyClass", w.HKEY),
        ("dwHotKey", w.DWORD), ("hIcon", w.HANDLE), ("hProcess", w.HANDLE)
    ]


def bind(fn, result, *args):
    fn.restype, fn.argtypes = result, args
    return fn


kernel = ct.WinDLL("kernel32", use_last_error=True)
shell = ct.WinDLL("shell32", use_last_error=True)
ole = ct.WinDLL("ole32", use_last_error=True)
execute = bind(shell.ShellExecuteExW, w.BOOL, ct.POINTER(OpenInfo))
close = bind(kernel.CloseHandle, w.BOOL, w.HANDLE)
pid_of = bind(kernel.GetProcessId, w.DWORD, w.HANDLE)
wait_for = bind(kernel.WaitForSingleObject, w.DWORD, w.HANDLE, w.DWORD)
get_exit = bind(kernel.GetExitCodeProcess, w.BOOL, w.HANDLE, ct.POINTER(w.DWORD))
query_name = bind(kernel.QueryFullProcessImageNameW, w.BOOL, w.HANDLE, w.DWORD,
                  w.LPWSTR, ct.POINTER(w.DWORD))
init = bind(ole.CoInitializeEx, ct.c_long, w.LPVOID, w.DWORD)
uninit = bind(ole.CoUninitialize, None)


class Opened:
    """Minimal process interface shared with gui_smoke.Window."""

    def __init__(self, handle, exe: Path):
        self.handle, self.pid = handle, pid_of(handle)
        self.returncode = None
        name = ct.create_unicode_buffer(32768)
        n = w.DWORD(len(name))
        check(self.pid and query_name(handle, 0, name, ct.byref(n))
              and Path(name.value).samefile(exe), "Shell opened an unexpected application")

    def poll(self):
        value = w.DWORD()
        if not get_exit(self.handle, ct.byref(value)):
            raise ct.WinError(ct.get_last_error())
        self.returncode = None if value.value == 259 else value.value
        return self.returncode


def open_and_restore(exe: Path, ticket: Path, dest: Path, name: str, capture=None) -> None:
    """Restore through the original process's controls. Caller verifies the output SHA-256."""
    check(not any(dest.iterdir()), "Destination must be empty")
    check(set(exe.parent.iterdir()) == {exe, ticket}, "Expected exactly the delivered pair")
    check(init(None, 2 | 4) >= 0, "COM initialization failed")
    info = OpenInfo()
    window = None
    try:
        info.cbSize = ct.sizeof(info)
        # NOCLOSEPROCESS | NOASYNC | FLAG_NO_UI. No verb, parameters or helper.
        info.fMask = 0x40 | 0x100 | 0x400
        info.lpFile, info.lpDirectory = str(exe), str(exe.parent)
        info.nShow = 0  # SW_HIDE for unattended GUI testing.
        if not execute(ct.byref(info)):
            raise ct.WinError(ct.get_last_error())
        check(info.hProcess, "Shell returned no process handle")
        process = Opened(info.hProcess, exe)
        window = gui.Window(process)
        window.wait(lambda: all(gui.item(window.hwnd, i) for i in
                                (gui.ZIP, gui.START, gui.CANCEL, gui.OUT)) and
                    window.idle() and Path(window.text(window.control(gui.ZIP))) == ticket,
                    "Original EXE did not automatically match ZIP", 180)
        print("  ShellExecuteExW(default, no arguments): original process path and "
              "automatic ZIP pairing verified", flush=True)
        window.set_output(dest)
        window.click(gui.START)
        window.wait(lambda: window.idle() and (dest / name).is_file(),
                    "Direct GUI restore did not finish", 1800)
        if capture:
            capture(window.hwnd)
        check(gui.post(window.own(window.hwnd), gui.WM_CLOSE, 0, 0), "WM_CLOSE failed")
        check(wait_for(info.hProcess, 30000) == 0 and process.poll() == 0,
              "Unexpected direct GUI exit")
    finally:
        try:
            if (window and window.hwnd and gui.pid(window.hwnd) == window.process.pid
                    and window.process.poll() is None):
                gui.post(window.hwnd, gui.WM_CLOSE, 0, 0)
                wait_for(info.hProcess, 10000)
        finally:
            if info.hProcess:
                close(info.hProcess)
            uninit()
    check(set(exe.parent.iterdir()) == {exe, ticket}, "Direct restore left extra files")
