"""v1.9.1 compatibility tests. Only launch the trusted app, never a received EXE or CMD."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import ctypes as ct
from ctypes import wintypes as w
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

import gui_smoke as gui
from download_zone import mark_fixture, minimal, read_zone
from integration import check, folder, pack, run, scratch, sha256, snapshot


NO_SCRIPT, BM_GETCHECK = 117, 0x00F0
INTERNET = minimal(3) + b"\0"  # Explorer can append a string terminator.


def sample(root: Path) -> Path:
    src = root / "受限环境 & 数据.txt"
    src.write_bytes(("中文 sample 0123456789\r\n" * 65536).encode("utf8"))
    return src


def inspect_pair(inbox: Path, *, split: bool = False) -> tuple[Path, Path]:
    ticket, = inbox.glob("*.zip")
    package = inbox / "专属解压器.exe"
    check(set(inbox.iterdir()) == {ticket, package}, "Expected exactly two outputs")
    check(0 < ticket.stat().st_size <= 1000, "ZIP size budget exceeded")
    with zipfile.ZipFile(ticket) as z:
        check(z.namelist() == ["pair.bin"] and z.testzip() is None, "Expected metadata only")
        record = z.read("pair.bin")
    with package.open("rb") as data:
        data.seek(-64, 2)
        footer = data.read(64)
    check(footer[:8] == b"EZPAIR03" and record[8:24] == footer[8:24], "Direct pairing failed")
    check(record[-32:].hex() == sha256(package), "Invalid package digest")
    if split:
        check(len(record) == 96 and record.startswith(b"EZTKT013"), "Expected external index")
    else:
        check(record.startswith(b"EZINDEX1") and record[60] == 2, "Expected Zstandard entry")
    return ticket, package


@contextmanager
def locked(path: Path):
    """Deny sharing on this disposable fixture until the rejection completes."""
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
    create.restype = w.HANDLE
    handle = create(str(path), 0x80000000, 0, None, 3, 0, None)
    if handle == w.HANDLE(-1).value:
        raise ct.WinError(ct.get_last_error())
    try:
        yield
    finally:
        kernel.CloseHandle(w.HANDLE(handle))


def cli(app: Path, root: Path) -> None:
    src = sample(root)
    expected = sha256(src)
    inbox, out = folder(root, "接收"), folder(root, "还原")
    run(app, "--pack-no-script", "--level", "3", "--threads", "2", inbox, src)
    ticket, exe = inspect_pair(inbox)
    other, _ = pack(app, folder(root, "同一文件不同配对"), [src])
    for path in (ticket, exe):
        mark_fixture(path, INTERNET)
    before = snapshot([inbox])
    run(app, "--recover", exe, other, out, reject=True)
    check(not list(out.iterdir()), "Mismatched ZIP left output")
    with locked(ticket):
        run(app, "--recover", exe, ticket, out, reject=True)
    check(not list(out.iterdir()), "In-use ZIP left output")
    run(app, "--recover", exe, ticket, out)
    saved = out / src.name
    check(sha256(saved) == expected == sha256(src), "Wrong source or restored SHA-256")
    check(read_zone(saved) == minimal(3), "Lost Internet zone")
    check(snapshot([inbox]) == before and all(read_zone(p) == INTERNET for p in (exe, ticket)),
          "Changed the received pair")
    print("PASS no-script compression, mismatch, exclusive lock, retry, SHA-256 and zone")

    tree = folder(root, "目录")
    folder(tree, "空目录")
    for i in range(30):
        (tree / f"记录 {i}.txt").write_bytes(b"test" * 4096)
    before = snapshot([tree])
    inbox, out = folder(root, "批量接收"), folder(root, "批量还原")
    run(app, "--pack-no-script", inbox, tree)
    ticket, exe = inspect_pair(inbox, split=True)
    run(app, "--recover", exe, "-", out)
    check(snapshot(list(out.iterdir())) == before == snapshot([tree]), "Tree differs")
    print(f"PASS external index, ZIP={ticket.stat().st_size} B, tree SHA-256 verified")


@contextmanager
def open_view(app: Path, *paths: Path):
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = subprocess.SW_HIDE
    process = subprocess.Popen([app, *paths], cwd=app.parent, startupinfo=startup)
    try:
        win = gui.Window(process)
        # The ZIP edit exists before the rest of the controls during WM_CREATE.
        required = (gui.ZIP, gui.DATA_FILE, gui.OUT, gui.START, gui.CANCEL)
        win.wait(lambda: all(gui.item(win.hwnd, i) for i in required) and
                 "开始还原" in win.text(win.control(gui.START)), "Compatibility view missing")
        check(not gui.visible(win.own(win.hwnd)), "SW_HIDE was not honored")
        yield win
        check(gui.post(win.own(win.hwnd), gui.WM_CLOSE, 0, 0), "Failed to close test app")
        check(process.wait(timeout=10) == 0, "Unexpected app exit")
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=10)


def confirm(app: Path, src: Path, ticket: Path, exe: Path, out: Path, *,
            explicit: bool = False, ambiguous: bool = False) -> None:
    before = snapshot([ticket.parent])
    with open_view(app, ticket, *([exe] if explicit else [])) as win:
        win.wait(lambda: Path(win.text(win.control(gui.ZIP))) == ticket, "Wrong ZIP selected")
        if ambiguous:
            check(not win.text(win.control(gui.DATA_FILE)), "Picked an ambiguous package")
            win.set_path(gui.DATA_FILE, exe)
        win.wait(lambda: Path(win.text(win.control(gui.DATA_FILE))) == exe, "Wrong EXE selected")
        win.set_output(out)
        win.wait(win.idle, "Restore action unavailable")
        check(not list(out.iterdir()) and before == snapshot([ticket.parent]),
              "Output appeared before explicit confirmation")
        win.click(gui.START)
        saved = out / src.name
        win.wait(lambda: win.idle() and saved.is_file(), "Restore did not finish")
    check(sha256(saved) == sha256(src) and read_zone(saved) == minimal(3),
          "GUI restore failed content or zone check")
    check(before == snapshot([ticket.parent]) and all(read_zone(p) == INTERNET for p in (ticket, exe)),
          "GUI changed the pair")


def desktop(app: Path, root: Path) -> None:
    src = sample(root)
    inbox = folder(root, "无脚本配对")
    with gui.launch(app, gui.LIST) as win:
        win.add(src)
        win.set_output(inbox)
        option = win.control(NO_SCRIPT)
        check(win.message(option, BM_GETCHECK) == 0, "No-script option should be opt-in")
        win.click(NO_SCRIPT)
        check(win.message(option, BM_GETCHECK) == 1, "No-script option did not toggle")
        win.click(gui.START)
        win.wait(win.idle, "GUI pack timed out")
    ticket, exe = inspect_pair(inbox)
    _, unrelated = pack(app, folder(root, "其他配对"), [src])
    shutil.copyfile(unrelated, inbox / "专属解压器 (1).exe")
    for path in (ticket, exe):
        mark_fixture(path, INTERNET)
    confirm(app, src, ticket, exe, folder(root, "唯一匹配"))
    duplicate = inbox / "专属解压器 (2).exe"
    shutil.copyfile(exe, duplicate)
    mark_fixture(duplicate, INTERNET)
    confirm(app, src, ticket, duplicate, folder(root, "手选副本"), ambiguous=True)
    print("PASS GUI checkbox, ZIP-only launch, unique ID and ambiguous manual selection")

    ticket, exe = pack(app, folder(root, "脚本配对"), [src], script=True)
    for path in (ticket, exe):
        mark_fixture(path, INTERNET)
    confirm(app, src, ticket, exe, folder(root, "脚本配对自动查找"))
    exe = exe.rename(exe.with_name("重命名 & 数据.exe"))
    confirm(app, src, ticket, exe, folder(root, "显式两路径"), explicit=True)
    print("PASS script-format ZIP restored as data, automatic pairing and explicit paths")


def large(app: Path, root: Path) -> None:
    from integration import GiB
    from launch15 import generate
    check(shutil.disk_usage(root).free > 19 * GiB, "Need 19 GiB of free NTFS space")
    src = root / "Large-5GiB.bin"
    expected = generate(src, 320)
    inbox = folder(root, "pair")
    run(app, "--pack-no-script", inbox, src)
    ticket, exe = inspect_pair(inbox)
    print("Input", src.stat().st_size, "EXE", exe.stat().st_size, "ZIP", ticket.stat().st_size,
          flush=True)
    check(4 * GiB < exe.stat().st_size < src.stat().st_size, "Wrong compressed size")
    for path in (exe, ticket):
        mark_fixture(path, INTERNET)
    output = folder(root, "output")
    saved = output / src.name
    with open_view(app, ticket) as win:
        win.wait(lambda: Path(win.text(win.control(gui.DATA_FILE))) == exe, "No package", 180)
        win.set_output(output)
        win.wait(win.idle, "Start unavailable")
        check(not any(output.iterdir()), "Unexpected automatic output")
        win.click(gui.START)
        win.wait(lambda: win.idle() and saved.is_file(), "Restore failed", 1800)
    check(read_zone(saved) == minimal(3) and all(read_zone(p) == INTERNET for p in (exe, ticket)),
          "Lost or changed mark")
    check(sha256(saved) == expected == sha256(src), "SHA-256 mismatch")
    print("PASS 5 GiB no-script marked data restore, SHA-256", expected, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--cli", action="store_true")
    mode.add_argument("--gui", action="store_true")
    mode.add_argument("--large", action="store_true", help="Run only the 5 GiB NTFS round trip")
    args = parser.parse_args()
    application = args.app.resolve(strict=True)
    with scratch(tempfile.gettempdir()) as temp:
        root = temp.resolve(strict=True)
        if args.large:
            large(application, root)
        else:
            if not args.gui:
                cli(application, folder(root, "CLI"))
            if not args.cli:
                desktop(application, folder(root, "GUI"))
