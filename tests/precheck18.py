"""Exercise the trusted build's Reader.exe --open without invoking any ZIP script.

Only the explicitly supplied main program and reader run. Locks, inputs and
outputs live in a fresh temporary directory. Window operations are PID-scoped.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack, contextmanager
import ctypes as ct
from ctypes import wintypes as w
from pathlib import Path
import subprocess
import tempfile
import time

import gui_smoke as g
from integration import check, folder, launcher_info, pack, scratch, sha256
from shell_open import bind, close, kernel


create_file = bind(kernel.CreateFileW, w.HANDLE, w.LPCWSTR, w.DWORD, w.DWORD,
                   w.LPVOID, w.DWORD, w.DWORD, w.HANDLE)


@contextmanager
def exclusive(path: Path):
    # GENERIC_READ, no sharing, OPEN_EXISTING. Do not modify the source.
    deadline = time.monotonic() + 3
    while True:
        handle = create_file(str(path), 0x80000000, 0, None, 3, 0, None)
        if handle != w.HANDLE(-1).value:
            break
        error = ct.get_last_error()
        if error != 32 or time.monotonic() >= deadline:
            raise ct.WinError(error)
        time.sleep(.05)
    try:
        yield
    finally:
        check(close(handle), "Failed to release test file")


@contextmanager
def opened(reader: Path, exe: Path, ticket: Path, close_timeout=5):
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = subprocess.SW_HIDE
    child = subprocess.Popen([reader, "--open", exe, ticket], startupinfo=startup,
                             cwd=exe.parent)
    try:
        win = g.Window(child)
        win.wait(lambda: all(g.item(win.hwnd, i) for i in (g.START, g.CANCEL, g.DATA_FILE, g.ZIP)),
                 "No reader window", 15)
        yield win
        check(g.post(win.own(win.hwnd), g.WM_CLOSE, 0, 0), "WM_CLOSE failed")
        check(child.wait(timeout=close_timeout) == 0, "Reader failed to exit cleanly")
    finally:
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=10)


def expect_state(win, state, exe, ticket):
    def matches():
        if state not in win.text(win.hwnd):
            return False
        if state == "正在核对":
            return not g.enabled(win.control(g.START))
        return win.idle()

    win.wait(matches, f"Expected reader state {state}", 10)
    for control, expected in ((g.DATA_FILE, exe), (g.ZIP, ticket)):
        check(Path(win.text(win.control(control))) == expected, "Unexpected path in reader")
    if state == "配对失败":
        check("重新核对" in win.text(win.control(g.START)), "Missing retry button")
        check(g.enabled(win.control(g.ZIP)) and g.enabled(win.control(g.DATA_FILE)),
              "Cannot correct the pairing")


def test(app: Path, reader: Path):
    print(f"App SHA-256={sha256(app)}, reader SHA-256={sha256(reader)}", flush=True)
    with scratch(tempfile.gettempdir()) as root:
        source = root / "中文样本.txt"
        source.write_bytes("检查配对、重试和手动还原。\r\n".encode() * 8192)
        digest = sha256(source)
        ticket, exe = pack(app, folder(root, "原件 A"), [source], script=True)
        wrong, other = pack(app, folder(root, "原件 B"), [source], script=True)
        first, identity = launcher_info(ticket, exe)
        second, other_identity = launcher_info(wrong, other)
        check(identity == other_identity == sha256(reader), "Supply the reader from the same build")
        check(first[8:24] != second[8:24], "Pair IDs should differ")
        original = {path: sha256(path) for path in (ticket, exe, wrong, other)}
        dest = folder(root, "手动确认还原")

        def unchanged():
            for path in (exe, other):
                check(set(path.parent.iterdir()) == {path, path.parent / ticket.name},
                      "Unexpected automatic restoration or extra delivery file")
            check(not any(dest.iterdir()), "Output appeared without a start click")

        for target in (ticket, exe):
            with ExitStack() as windows:
                with exclusive(target):
                    win = windows.enter_context(opened(reader, exe, ticket))
                    expect_state(win, "正在核对", exe, ticket)
                    start = time.monotonic()
                    time.sleep(1)
                    expect_state(win, "正在核对", exe, ticket)
                expect_state(win, "已就绪", exe, ticket)
                unchanged()
            print(f"PASS short {target.suffix} sharing conflict, responsive GUI and automatic "
                  f"recovery in {time.monotonic()-start:.2f}s including 1s hold and exit", flush=True)

        with exclusive(exe), opened(reader, exe, ticket, close_timeout=2) as win:
            expect_state(win, "正在核对", exe, ticket)
            time.sleep(.15)
            start = time.monotonic()
        unchanged()
        print(f"PASS WM_CLOSE while EXE remains locked, {time.monotonic()-start:.2f}s", flush=True)

        # A late completion from a previous check must never make a retry
        # appear ready or block the GUI while the new check waits for this ZIP.
        with ExitStack() as windows:
            with exclusive(ticket):
                win = windows.enter_context(opened(reader, exe, ticket))
                check(not g.item(win.hwnd, g.LIST), "Reader created a hidden packing list")
                for _ in range(3):
                    expect_state(win, "正在核对", exe, ticket)
                    win.click(g.CANCEL)
                    expect_state(win, "核对已取消", exe, ticket)
                    unchanged()
                    win.click(g.START)
                expect_state(win, "正在核对", exe, ticket)
            expect_state(win, "已就绪", exe, ticket)
            unchanged()
        print("PASS three cancel/retry cycles under lock, ready after unlock, no automatic output", flush=True)

        with exclusive(ticket), opened(reader, exe, ticket) as win:
            expect_state(win, "正在核对", exe, ticket)
            start = time.monotonic()
            expect_state(win, "配对失败", exe, ticket)
            elapsed = time.monotonic()-start
            check(elapsed < 10, "Sharing conflict exceeded retry budget")
            unchanged()
        print(f"PASS persistent ZIP lock reached non-modal retry state in {elapsed:.2f}s", flush=True)

        with opened(reader, exe, wrong) as win:
            expect_state(win, "配对失败", exe, wrong)
            unchanged()
            win.set_output(dest)
            win.set_path(g.ZIP, ticket)
            win.click(g.START)
            expect_state(win, "已就绪", exe, ticket)
            unchanged()
            win.set_output(dest)
            win.click(g.START)
            win.wait(lambda: win.idle() and (dest / source.name).is_file(),
                     "Corrected pair did not restore", 30)
        check(list(dest.iterdir()) == [dest / source.name]
              and sha256(dest / source.name) == sha256(source) == digest, "SHA-256 mismatch")
        check(all(sha256(path) == value for path, value in original.items()), "Inputs changed")
        print(f"PASS wrong pair, corrected ZIP, retry without restoring, explicit restore "
              f"SHA-256={digest}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("reader", type=Path)
    args = parser.parse_args()
    test(args.app.resolve(strict=True), args.reader.resolve(strict=True))
