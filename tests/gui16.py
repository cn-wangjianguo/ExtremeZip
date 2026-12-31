"""Exercise v1.7 smart defaults and compare manual Win32 settings with the CLI."""
import argparse
from pathlib import Path
import struct
import tempfile
import zipfile
from benchmark16 import generate
import gui_smoke as g
from integration import check, folder, run, scratch, sha256

LEVEL, THREADS, FLIP = 115, 116, 111
CB_GETCOUNT, CB_GETCURSEL, CB_SETCURSEL, CB_GETITEMDATA = 0x146, 0x147, 0x14e, 0x150


def frame(ticket):
    check(ticket.stat().st_size <= 1000, "ZIP budget exceeded")
    with zipfile.ZipFile(ticket) as z:
        record = z.read("pair.bin")
    count, kind, n = struct.unpack_from("<IBI", record, 56)
    check((count, kind) == (1, 2), "Expected compressed entry")
    return struct.unpack_from("<Q", record, 65 + n + 8)[0]


def test(app, capture=None, capture_smart=None):
    with scratch(tempfile.gettempdir()) as tmp:
        src = tmp / "传感器记录.log"
        generate(src, 24)
        digest = sha256(src)
        inbox, reference = folder(tmp, "窗口"), folder(tmp, "命令行")
        smart = folder(tmp, "智能")
        with g.launch(app, g.LIST) as win:
            level, workers = win.control(LEVEL), win.control(THREADS)
            for ctrl, values in ((level, [0,1,3,6,9,15,19]), (workers, [0,1,2,4,8,16])):
                check(win.message(ctrl, CB_GETCOUNT) == len(values), "Unexpected option count")
                check(win.message(ctrl, CB_GETCURSEL) == 0, "Unexpected defaults")
                check([win.message(ctrl, CB_GETITEMDATA, i) for i in range(len(values))] == values,
                      "Incorrect control values")
            win.add(src)
            win.set_output(smart)
            win.click(g.START)
            win.wait(win.idle, "GUI smart pack timed out", 120)
            if capture_smart:
                capture_smart(win.hwnd)
            choices = ((level, 4), (workers, 3))
            for ctrl, index in choices:
                check(win.message(ctrl, CB_SETCURSEL, index) == index, "Cannot select option")
            win.click(FLIP)
            check(not g.enabled(level) and not g.enabled(workers), "Enabled in recovery view")
            win.click(FLIP)
            check(all(win.message(ctrl, CB_GETCURSEL) == index for ctrl, index in choices),
                  "Lost settings after switching modes")
            win.set_output(inbox)
            win.click(g.START)
            check(not g.enabled(level) and not g.enabled(workers), "Settings mutable during a job")
            win.wait(win.idle, "GUI pack timed out", 120)
            check(g.enabled(level) and g.enabled(workers), "Settings not re-enabled")
            if capture:
                capture(win.hwnd)
        print("PASS defaults smart/auto, both menus, switch modes, busy lock and re-enable")
        smart_zip, smart_exe = smart/src.with_suffix(".zip").name, smart/"专属解压器.exe"
        check(set(smart.iterdir()) == {smart_zip, smart_exe}, "Wrong smart delivery contents")
        smart_size = frame(smart_zip)
        check(0 < smart_size < src.stat().st_size, "Smart mode did not compress the log")
        smart_restored = folder(tmp, "智能还原")
        run(app, "--recover", smart_exe, smart_zip, smart_restored)
        check(sha256(smart_restored/src.name) == digest, "Different smart recovery")
        print(f"PASS GUI smart/auto frame={smart_size:,} B, ZIP={smart_zip.stat().st_size} B, "
              f"EXE={smart_exe.stat().st_size:,} B, restored SHA-256={digest}")
        run(app, "--pack", "--level", "9", "--threads", "4", reference, src)
        ticket, exe = inbox/src.with_suffix(".zip").name, inbox/"专属解压器.exe"
        check(set(inbox.iterdir()) == {ticket, exe}, "Wrong delivery contents")
        expected = frame(reference/ticket.name)
        check(frame(ticket) == expected and exe.stat().st_size == (reference/exe.name).stat().st_size,
              "GUI selected options differ from CLI")
        restored = folder(tmp, "还原")
        run(app, "--recover", exe, ticket, restored)
        check(sha256(restored/src.name) == digest, "Different recovered file")
        print(f"PASS GUI L9/T4 equals CLI frame={expected:,} B, ZIP={ticket.stat().st_size} B, "
              f"EXE={exe.stat().st_size:,} B, restored SHA-256={digest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    test(parser.parse_args().app.resolve(strict=True))
