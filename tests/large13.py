"""Exercise 1.3 compression and 1.4 automatic fallback with inputs larger than 4 GiB.

Requires a Windows desktop, 64-bit Python 3.10+, and inbox Windows tar for fallback.
The GUI runs hidden. Validate the script ZIP as data and test the manual tar fallback.
This test never launches the ZIP script or forces a packaging format.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import os
from pathlib import Path
import platform
import shutil
import tempfile
import time
import zipfile

import gui_smoke as gui
from integration import GiB, MiB, check, extract_compact_tool, folder, launcher_info, scratch, sha256
from shell_open import open_and_restore


SIZE = 4 * GiB + MiB + 37
CASES = ("compressible", "random")


def timing(stage: str, start: float, size: int = SIZE) -> None:
    elapsed = time.monotonic() - start
    print(f"  {stage}: {elapsed:.2f} s, {size / MiB / elapsed:.1f} MiB/s "
          "(original bytes / wall time)", flush=True)


def make_input(path: Path, compressible: bool) -> str:
    """Write every byte, including the short, unaligned tail, in bounded blocks."""
    started = time.monotonic()
    digest = hashlib.sha256()
    with path.open("xb") as stream:
        remaining = SIZE
        while remaining:
            n = min(MiB, remaining)
            if compressible:
                data = (os.urandom((n + 15) // 16) * 16)[:n]
            else:
                data = os.urandom(n)
            check(stream.write(data) == n, "Short write creating test input")
            digest.update(data)
            remaining -= n
    check(path.stat().st_size == SIZE, "Wrong test input length")
    timing("Input generation and initial hash", started)
    print(f"  Source: {SIZE:,} B, SHA-256={digest.hexdigest()}", flush=True)
    return digest.hexdigest()


def pack_gui(app: Path, source: Path, inbox: Path, pack_capture=None) -> tuple[Path, Path]:
    ticket, exe = inbox / source.with_suffix(".zip").name, inbox / "专属解压器.exe"
    with gui.launch(app, gui.LIST) as window:
        window.add(source)
        window.set_output(inbox)
        started = time.monotonic()
        window.click(gui.START)
        window.wait(lambda: window.idle() and ticket.is_file() and exe.is_file(),
                    "Default GUI packing did not finish", 1800)
        timing("Default GUI packing", started, source.stat().st_size)
        if pack_capture:
            pack_capture(window.hwnd)
    check(set(inbox.iterdir()) == {ticket, exe}, "Expected only original ZIP and EXE")
    return ticket, exe


def check_pair(ticket: Path, exe: Path, direct: bool) -> None:
    zsize, esize = ticket.stat().st_size, exe.stat().st_size
    print(f"  Exactly two delivered files: ZIP={zsize:,} B, EXE={esize:,} B, "
          f"total={zsize + esize:,} B ({(zsize + esize) * 100 / SIZE:.4f}%)", flush=True)
    check(0 < zsize <= 1000, "Pairing ZIP exceeds 1,000 bytes")
    check((esize < 4 * GiB) == direct, "Unexpected EXE length for this sample")
    with exe.open("rb") as f:
        f.seek(-64, os.SEEK_END)
        footer = f.read(64)
    expected = b"EZPAIR03" if direct else b"EZPAIR04"
    check(footer[:8] == expected, f"Incorrect automatic format {footer[:8]!r}")
    if direct:
        with zipfile.ZipFile(ticket) as archive:
            check(archive.namelist() == ["pair.bin"] and archive.testzip() is None,
                  "Wrong ZIP contents or CRC error")
            record = archive.read("pair.bin")
    else:
        record, _ = launcher_info(ticket, exe)
    check(record[8:24] == footer[8:24], "Pair identifiers differ")
    expected_sha = record[-32:].hex()
    check(sha256(exe) == expected_sha, "EXE SHA-256 differs from pairing record")
    print(f"  {expected.decode()} verified, EXE SHA-256={expected_sha}", flush=True)


def run_case(app: Path, root: Path, case: str, capture=None, pack_capture=None) -> None:
    check(shutil.disk_usage(root).free > 13 * GiB, "Need at least 13 GiB free temporary space")
    direct = case == "compressible"
    source = root / ("重复随机片段.bin" if direct else "随机数据.bin")
    inbox = folder(root, "接收")
    dest = folder(root, "还原")
    print("  16 copies of a fresh 64 KiB random block per full MiB" if direct else
          "  Fresh random bytes throughout (os.urandom)", flush=True)
    original = make_input(source, direct)
    ticket, exe = pack_gui(app, source, inbox, pack_capture)
    check_pair(ticket, exe, direct)
    started = time.monotonic()
    if direct:
        open_and_restore(exe, ticket, dest, source.name, capture=capture)
        timing("Shell launch and direct GUI restore", started)
    else:
        tool = extract_compact_tool(ticket, exe)
        gui.recover_auto(tool, ticket, exe, dest, timeout=1800, capture=capture)
        timing("System tar extraction and fallback GUI restore", started)
        check(set(inbox.iterdir()) == {ticket, exe, tool}, "Unexpected extracted files")
        print("  1.4 manual tar fallback: extracted tool auto-detected EXE and ZIP", flush=True)
    recovered = dest / source.name
    check(list(dest.iterdir()) == [recovered] and recovered.stat().st_size == SIZE,
          "Restored filename, file count or length differs")
    restored = sha256(recovered)
    check(restored == original, "Restored SHA-256 mismatch")
    print(f"  Restored: {SIZE:,} B, SHA-256={restored}", flush=True)
    check(source.stat().st_size == SIZE and sha256(source) == original, "Source changed")
    print("  Source length and SHA-256 unchanged", flush=True)


def test(app: Path, base: Path, case: str = "both", capture=None, pack_capture=None) -> None:
    """Optional capture(hwnd) and pack_capture(hwnd) run once per completed GUI operation."""
    app, base = Path(app).resolve(strict=True), Path(base).resolve(strict=True)
    check(ctypes.sizeof(ctypes.c_void_p) == 8, "Use x64 Python")
    check(case in (*CASES, "both"), "Unknown case")
    print(f"Windows {platform.version()}, {platform.machine()}, Python {platform.python_version()}")
    print(f"App SHA-256={sha256(app)}", flush=True)
    for kind in CASES if case == "both" else (case,):
        print(f"RUN {kind}", flush=True)
        started = time.monotonic()
        with scratch(str(base)) as root:
            run_case(app, root, kind, capture, pack_capture)
        print(f"PASS {kind}, {time.monotonic() - started:.2f} s including verification and cleanup",
              flush=True)


def main(capture=None, pack_capture=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("--case", choices=(*CASES, "both"), default="both")
    parser.add_argument("--temp-dir", type=Path, default=Path(tempfile.gettempdir()))
    args = parser.parse_args()
    test(args.app, args.temp_dir, args.case, capture, pack_capture)


if __name__ == "__main__":
    main()
