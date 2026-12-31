"""隐藏运行主窗口、专属解压器、Windows tar 提取的 Restore.exe 和兼容版本。

导入使用 WM_COPYDATA，覆盖与拖放共用的清单处理逻辑。此测试不模拟外壳拖放。
手动路径测试直接填写两个编辑框，不模拟系统文件选择器。
运行 python -B tests/gui_smoke.py <主程序>
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import ctypes as ct
from ctypes import wintypes as w
import os
from pathlib import Path
import subprocess
import tempfile
import time
import zipfile

from integration import MiB, check, extract_compact_tool, folder, pack, scratch, sha256


LIST, OUT, START, CANCEL, ZIP = 101, 102, 103, 104, 105
DATA_FILE = 112
WM_SETTEXT, WM_GETTEXT, WM_CLOSE, WM_COPYDATA = 0xC, 0xD, 0x10, 0x4A
BM_CLICK, LVM_GETITEMCOUNT = 0xF5, 0x1004
WINDOW_CLASS = "ExtremeZipWindow"


class CopyData(ct.Structure):
    _fields_ = [("dwData", ct.c_size_t), ("cbData", w.DWORD), ("lpData", ct.c_void_p)]


user = ct.WinDLL("user32", use_last_error=True)
callback = ct.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)


def api(name, result, *args):
    fn = getattr(user, name)
    fn.restype = result
    fn.argtypes = list(args)
    return fn


enum_windows = api("EnumWindows", w.BOOL, callback, w.LPARAM)
owner = api("GetWindowThreadProcessId", w.DWORD, w.HWND, ct.POINTER(w.DWORD))
get_class = api("GetClassNameW", ct.c_int, w.HWND, w.LPWSTR, ct.c_int)
item = api("GetDlgItem", w.HWND, w.HWND, ct.c_int)
enabled = api("IsWindowEnabled", w.BOOL, w.HWND)
visible = api("IsWindowVisible", w.BOOL, w.HWND)
send = api("SendMessageTimeoutW", ct.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM,
           w.UINT, w.UINT, ct.POINTER(ct.c_size_t))
post = api("PostMessageW", w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM)


def pid(hwnd: int) -> int:
    value = w.DWORD()
    owner(hwnd, ct.byref(value))
    return value.value


class Window:
    def __init__(self, process: subprocess.Popen):
        self.process = process
        self.hwnd = None

    def refresh(self) -> None:
        check(self.process.poll() is None, f"Early exit {self.process.returncode}")
        windows = {}

        @callback
        def visit(hwnd, _):
            if pid(hwnd) == self.process.pid:
                name = ct.create_unicode_buffer(128)
                get_class(hwnd, name, len(name))
                windows[name.value] = hwnd
            return True

        if not enum_windows(visit, 0):
            raise ct.WinError(ct.get_last_error())
        if "#32770" in windows:
            dialog = windows["#32770"]
            # The standard MessageBox text control has ID 65535.
            label = item(dialog, 65535)
            message = self.text(label or dialog)
            raise AssertionError(f"Unexpected dialog in tested process: {message}")
        self.hwnd = windows.get(WINDOW_CLASS)

    def wait(self, condition, label: str, timeout: float = 30) -> None:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.refresh()
            if self.hwnd and condition():
                return
            time.sleep(0.02)
        raise TimeoutError(label)

    def own(self, hwnd: int) -> int:
        check(self.process.poll() is None and hwnd and pid(hwnd) == self.process.pid,
              "Window missing or not owned by the test process")
        return hwnd

    def control(self, number: int) -> int:
        return self.own(item(self.own(self.hwnd), number))

    def message(self, hwnd: int, code: int, wp=0, lp=0) -> int:
        result = ct.c_size_t()
        ct.set_last_error(0)
        # SMTO_BLOCK | SMTO_ABORTIFHUNG, maximum five seconds per operation.
        if not send(self.own(hwnd), code, wp, lp, 3, 5000, ct.byref(result)):
            raise OSError(f"Message {code:#x} failed, WinError {ct.get_last_error()}")
        return result.value

    def text(self, hwnd: int) -> str:
        buf = ct.create_unicode_buffer(32768)
        self.message(hwnd, WM_GETTEXT, len(buf), ct.addressof(buf))
        return buf.value

    def set_path(self, control_id: int, target: Path) -> None:
        edit = self.control(control_id)
        buf = ct.create_unicode_buffer(str(target))
        self.message(edit, WM_SETTEXT, 0, ct.addressof(buf))
        check(Path(self.text(edit)) == target, f"Control {control_id} rejected the path")

    def set_output(self, target: Path) -> None:
        self.set_path(OUT, target)

    def add(self, source: Path) -> None:
        path = ct.create_unicode_buffer(str(source))
        data = CopyData(42, ct.sizeof(path), ct.addressof(path))
        self.message(self.hwnd, WM_COPYDATA, 0, ct.addressof(data))
        self.wait(lambda: self.message(self.control(LIST), LVM_GETITEMCOUNT) == 1,
                  "Expected a single imported item")

    def click(self, number: int) -> None:
        button = self.control(number)
        check(enabled(button), f"Button {number} is disabled")
        self.message(button, BM_CLICK)

    def idle(self) -> bool:
        return bool(enabled(self.control(START))) and not enabled(self.control(CANCEL))


@contextmanager
def launch(exe: Path, required: int):
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = subprocess.SW_HIDE
    process = subprocess.Popen([str(exe)], startupinfo=startup, cwd=exe.parent)
    try:
        gui = Window(process)
        gui.wait(lambda: all(item(gui.hwnd, i) for i in (required, START, CANCEL)),
                 "Timed out opening the GUI")
        check(not visible(gui.own(gui.hwnd)), "SW_HIDE was not honored")
        yield gui
        check(post(gui.own(gui.hwnd), WM_CLOSE, 0, 0), "Could not close the window")
        check(process.wait(timeout=10) == 0, "Unexpected GUI exit code")
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=10)


def roundtrip(app: Path, root: Path) -> None:
    plain = root / "图形界面 测试.txt"
    plain.write_bytes(b"0123456789abcdef" * (MiB // 16))
    expected = sha256(plain)
    pair = folder(root, "打包")
    restored = folder(root, "还原")
    exe = pair / "专属解压器.exe"
    archive = pair / plain.with_suffix(".zip").name
    with launch(app, LIST) as gui:
        gui.add(plain)
        gui.set_output(pair)
        gui.click(START)
        gui.wait(lambda: gui.idle() and archive.is_file() and exe.is_file(),
                 "GUI did not finish packing")
    check(len(list(pair.iterdir())) == 2 and sha256(plain) == expected,
          "Unexpected output or changed source")
    with zipfile.ZipFile(archive) as z:
        check(z.namelist() == ["pair.bin"] and z.testzip() is None, "Invalid ZIP")
    print(f"PASS GUI import via WM_COPYDATA and pack: "
          f"ZIP {archive.stat().st_size} B, EXE {exe.stat().st_size} B", flush=True)
    with launch(exe, ZIP) as gui:
        gui.wait(lambda: Path(gui.text(gui.control(ZIP))) == archive and gui.idle(),
                 "The reader did not find the matching ZIP automatically")
        gui.set_output(restored)
        gui.click(START)
        recovered = restored / plain.name
        gui.wait(lambda: gui.idle() and recovered.is_file(), "GUI did not finish restoring")
    check(list(restored.iterdir()) == [recovered] and sha256(recovered) == expected,
          "Restored file or contents differ")
    print(f"PASS standalone reader GUI, automatic pairing, SHA-256 {expected}", flush=True)
    compat = folder(root, "兼容模式")
    with launch(app, LIST) as gui:
        gui.click(111)  # Flip
        gui.set_path(DATA_FILE, exe)
        gui.set_path(ZIP, archive)
        gui.set_output(compat)
        gui.click(START)
        gui.wait(lambda: gui.idle() and (compat / plain.name).is_file(), "GUI --recover")
    check(sha256(compat / plain.name) == expected, "Compatibility restore mismatch")
    print("PASS compatibility view, explicit EXE and ZIP, SHA-256 verified", flush=True)


def portable_roundtrip(archive: Path, exe: Path, extract_to: Path, dest: Path,
                       timeout: float = 60) -> None:
    """Use only the extracted GUI. Caller compares the resulting files to the source."""
    check(not any(extract_to.iterdir()) and not any(dest.iterdir()),
          "Expected empty extraction and restore directories")
    with zipfile.ZipFile(archive) as z, exe.open("rb") as package:
        check(z.namelist() == ["pair.bin", "Restore.exe"], "Unexpected bundled ZIP")
        package.seek(-8, 2)
        size = int.from_bytes(package.read(8), "little")
        check(0 < size == z.getinfo("Restore.exe").file_size <= 4 * MiB and
              0 < z.getinfo("pair.bin").file_size <= 64 * MiB, "Invalid ZIP sizes")
        z.extractall(extract_to)
        tool = extract_to / "Restore.exe"
        # Only launch the reader from this test's newly generated, matching pair.
        package.seek(0)
        with tool.open("rb") as reader:
            for block in iter(lambda: reader.read(MiB), b""):
                check(package.read(len(block)) == block, "Unexpected reader template")
            check(reader.tell() == size, "Incomplete extracted tool")
    recover_auto(tool, archive, exe, dest, timeout)


def recover_auto(tool: Path, archive: Path, exe: Path, dest: Path,
                 timeout: float = 60, capture=None) -> None:
    """Run a verified reader, checking that the UI found both original files."""
    check(not any(dest.iterdir()), "Expected an empty restore directory")
    with launch(tool, DATA_FILE) as gui:
        def paired() -> bool:
            for ident, expected in ((DATA_FILE, exe), (ZIP, archive)):
                text = gui.text(gui.control(ident))
                if not text or not Path(text).is_file() or not Path(text).samefile(expected):
                    return False
            return gui.idle()

        gui.wait(paired, "Restore.exe did not discover both matching paths", timeout)
        gui.set_output(dest)
        gui.click(START)
        gui.wait(lambda: gui.idle() and any(dest.iterdir()),
                 "Restore.exe did not finish automatic recovery", timeout)
        if capture:
            capture(gui.hwnd)


def compact(app: Path, root: Path) -> None:
    plain = root / "紧凑模式图形还原.bin"
    plain.write_bytes(bytes(range(256)) * (MiB // 256) + b"END")
    expected = sha256(plain)
    archive, exe = pack(app, folder(root, "紧凑模式接收"), [plain], compact=True)
    tool = extract_compact_tool(archive, exe)
    dest = folder(root, "紧凑模式还原")
    recover_auto(tool, archive, exe, dest)
    recovered = dest / plain.name
    check(list(dest.iterdir()) == [recovered] and sha256(recovered) == expected,
          "Automatic compact GUI restore mismatch")
    print(f"PASS compact ZIP {archive.stat().st_size} B, Windows tar, Restore.exe "
          f"GUI automatic EXE + ZIP, SHA-256 {expected}", flush=True)


def portable(app: Path, root: Path) -> None:
    plain = root / "随包工具 样本.bin"
    plain.write_bytes(os.urandom(MiB + 3))
    expected = sha256(plain)
    inbox = folder(root, "两文件交付")
    archive, exe = pack(app, inbox, [plain], portable=True)
    tools = folder(inbox, "解压到此处")
    dest = folder(root, "自动定位")
    portable_roundtrip(archive, exe, tools, dest)
    recovered = dest / plain.name
    check(list(dest.iterdir()) == [recovered] and sha256(recovered) == expected,
          "Automatic portable GUI restore mismatch")
    print(f"PASS extracted Restore.exe GUI, automatic EXE + ZIP, SHA-256 {expected}",
          flush=True)

    # Rename both inputs and put them outside the automatic search directories.
    elsewhere = folder(root, "手动选择的文件")
    exe = exe.rename(elsewhere / "改名 数据.exe")
    archive = archive.rename(elsewhere / "改名 清单.zip")
    manual = folder(root, "指定两份文件")
    with launch(tools / "Restore.exe", DATA_FILE) as gui:
        gui.wait(gui.idle, "Portable reader is not ready")
        gui.set_path(DATA_FILE, exe)
        gui.set_path(ZIP, archive)
        gui.set_output(manual)
        gui.click(START)
        gui.wait(lambda: gui.idle() and (manual / plain.name).is_file(),
                 "Restore.exe did not finish manual recovery")
    recovered = manual / plain.name
    check(list(manual.iterdir()) == [recovered] and sha256(recovered) == expected,
          "Manual portable GUI restore mismatch")
    print("PASS extracted Restore.exe GUI, explicit renamed EXE + ZIP, SHA-256 verified",
          flush=True)


def cancel(app: Path, root: Path) -> None:
    source = root / "取消测试.bin"
    with source.open("wb") as f:
        f.truncate(128 * MiB)
    expected = sha256(source)
    dest = folder(root, "取消输出")
    with launch(app, LIST) as gui:
        gui.add(source)
        gui.set_output(dest)
        gui.click(START)
        # v1.3 first measures frames without writing any files. Also test
        # cancellation during the subsequent write pass in native_checks.
        check(not enabled(gui.control(START)), "Job did not enter busy state")
        gui.click(CANCEL)
        gui.wait(gui.idle, "Cancellation did not finish")
    check(not any(dest.iterdir()) and sha256(source) == expected,
          "Cancellation left files or changed the source")
    print("PASS GUI cancel 128 MiB, "
          "no output remaining, source SHA-256 unchanged", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    args = parser.parse_args()
    application = args.app.resolve(strict=True)
    with scratch(tempfile.gettempdir()) as directory:
        roundtrip(application, directory)
        portable(application, directory)
        compact(application, directory)
        cancel(application, directory)
