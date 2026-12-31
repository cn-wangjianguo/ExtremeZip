"""运行 Windows x64 主程序与解压器，依赖 Python 3.10+ 标准库和系统自带的 tar.exe。"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import traceback
from typing import BinaryIO
import zipfile
import zlib


MiB = 1024 * 1024
GiB = 1024 * MiB


class LaunchLimit(Exception):
    """Windows refused direct launch, but the bundled Restore.exe succeeded."""


@contextmanager
def scratch(base: str):
    root = Path(tempfile.mkdtemp(prefix="ez-test-", dir=base))
    try:
        yield root
    finally:
        # Windows may briefly retain the image mapping after process exit.
        deadline = time.monotonic() + 100
        delay = 0.2
        while True:
            try:
                shutil.rmtree(root)
                break
            except OSError as error:
                if not (isinstance(error, PermissionError) or
                        error.winerror in (32, 33, 145)) or time.monotonic() >= deadline:
                    raise
                if delay == 0.2:
                    print("  Waiting for Windows to release test files...", flush=True)
                time.sleep(delay)
                delay = min(delay * 2, 2)


def check(ok: bool, why: str) -> None:
    if not ok:
        raise AssertionError(why)


def run(*args: Path | str, reject: bool = False, cwd: Path | None = None,
        stdin: BinaryIO | None = None) -> None:
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = subprocess.SW_HIDE
    # Pass normal absolute paths to the application even when Python uses
    # extended-length paths internally to create and clean up the fixtures.
    cmd = []
    for arg in map(str, args):
        if arg.startswith("\\\\?\\UNC\\"):
            arg = "\\\\" + arg[8:]
        cmd.append(arg.removeprefix("\\\\?\\"))
    p = subprocess.run(cmd, cwd=cwd, stdin=stdin, capture_output=True, startupinfo=startup,
                       creationflags=subprocess.CREATE_NO_WINDOW, timeout=1800)
    # An access violation or a loader failure is not a successful rejection.
    ok = 0 < p.returncode < 0x80000000 if reject else p.returncode == 0
    if not ok:
        message = (p.stdout + p.stderr).decode("utf-8", errors="replace")
        raise AssertionError(f"{cmd!r} exit={p.returncode} (0x{p.returncode:X}), "
                             f"expected {'rejection' if reject else 'success'}\n{message}")


def folder(root: Path, name: str) -> Path:
    directory = root / name
    directory.mkdir(parents=True)
    return directory


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(MiB), b""):
            h.update(block)
    return h.hexdigest()


def snapshot(paths: list[Path]) -> dict[str, str]:
    """Compare exact Unicode names, empty directories, and per-file SHA-256."""
    result = {}
    for top in paths:
        def add(path: Path) -> None:
            rel = path.relative_to(top.parent).as_posix()
            result[rel] = "<dir>" if path.is_dir() else sha256(path)
        add(top)
        if top.is_dir():
            for child in top.rglob("*"):
                add(child)
    return result


def legacy_portable_fixture(archive: Path, exe: Path) -> None:
    """Build a test-only 1.1 input from the raw reader prefix and raw index.

    Preserve coverage of the old two-member STORE format containing Restore.exe,
    including the historical zero attributes.
    """
    with zipfile.ZipFile(archive) as z:
        data = z.read("pair.bin")
    with exe.open("rb") as f:
        f.seek(-64, os.SEEK_END)
        footer = f.read(64)
        check(footer[:8]==b"EZPAIR01", "Need an ordinary uncompressed pair")
        f.seek(0)
        stub = f.read(int.from_bytes(footer[-8:],"little"))
    with zipfile.ZipFile(archive,"w") as z:
        for name, content in (("pair.bin",data),("Restore.exe",stub)):
            info = zipfile.ZipInfo(name)
            info.create_system = 0
            z.writestr(info,content)
            info.external_attr = 0


def launcher_info(archive: Path, exe: Path) -> tuple[bytes, str]:
    """Read a 1.4 or 1.5 ticket and reader digest without running the script."""
    check(0 < archive.stat().st_size <= 1000, "Launcher ZIP exceeds 1,000 bytes")
    with zipfile.ZipFile(archive) as z:
        check(len(z.infolist()) == 1, "Expected just the launcher script")
        member = z.infolist()[0]
        check(member.compress_type == zipfile.ZIP_DEFLATED and 0 < member.file_size <= 2048,
              "Unexpected launcher compression method or size")
        check(len(member.extra) == 100 and struct.unpack_from("<HH", member.extra) == (0x5A45, 96),
              "Expected a 96-byte pairing record in the central directory")
        record = member.extra[4:]
        check(record[:8] in (b"EZTKT014", b"EZTKT015"), "Incorrect launcher ticket version")
        check(member.filename == f"Restore-{record[8:12].hex()}.cmd", "Incorrect launcher name")
        script = z.read(member)  # zipfile verifies the CRC.
    with exe.open("rb") as f:
        f.seek(-64, os.SEEK_END)
        footer = f.read(64)
    check(footer[:8] == b"EZPAIR0" + record[7:8] and record[8:24] == footer[8:24],
          "Expected matching launcher version and pair ID")
    check(4 <= int.from_bytes(record[56:64], "little") <= 64 * MiB - 88,
          "Invalid index body length")
    hashes = re.findall(rb"\$h='([0-9a-fA-F]{64})'", script)
    check(len(hashes) == 1, "Expected one reader SHA-256 in the script")
    return record, hashes[0].decode("ascii").lower()


def compact_reader_hash(archive: Path, exe: Path) -> str:
    """Find the expected reader SHA-256 in a compact or launcher ZIP."""
    with zipfile.ZipFile(archive) as z:
        if z.namelist() == ["pair.bin", "README.txt"]:
            record = z.read("pair.bin")
            check(len(record) == 128 and record[:8] == b"EZTKT012", "Invalid 1.2 ticket")
            return record[64:96].hex()
    return launcher_info(archive, exe)[1]


def pack(app: Path, out: Path, paths: list[Path], *,
         portable: bool = False, compact: bool = False, script: bool = False) -> tuple[Path, Path]:
    check(sum((portable, compact, script)) <= 1, "Choose a single format")
    mode = "--pack-script" if script else "--pack-compact" if compact else "--pack"
    run(app, mode, out, *paths)
    entries = list(out.iterdir())
    archives = list(out.glob("*.zip"))
    exe = out / "专属解压器.exe"
    check(len(entries) == 2 and len(archives) == 1 and exe.is_file(),
          f"Unexpected output files: {entries}")
    archive = archives[0]
    check(archive.stat().st_size <= 1000, "ZIP exceeds 1,000 bytes")
    if script or (not compact and exe.stat().st_size >= 4 * GiB):
        launcher_info(archive, exe)
        return archive, exe
    if portable:
        legacy_portable_fixture(archive,exe)
    expected = ["pair.bin"]
    if compact:
        expected.append("README.txt")
        with exe.open("rb") as f:
            f.seek(-64, os.SEEK_END)
            check(f.read(8) == b"EZPAIR02", "Expected forced 1.2 format")
    elif portable:
        expected.append("Restore.exe")
    with zipfile.ZipFile(archive) as z:
        check(z.namelist() == expected, f"Expected {expected}, got {z.namelist()}")
        check(all(i.compress_type == zipfile.ZIP_STORED for i in z.infolist()),
              "Unexpected ZIP compression method")
        check(0 < z.getinfo("pair.bin").file_size <= 64 * MiB and z.testzip() is None,
              "ZIP metadata missing or CRC invalid")
        if compact:
            guide = z.read("README.txt").decode("utf-8-sig")
            check("tar" in guide.lower() and "-kxf" in guide and "restore.exe" in guide.lower(),
                  "Compact ZIP lacks extraction instructions")
            pair = z.read("pair.bin")
            check(len(pair) == 128, "Unexpected compact manifest length")
            check(exe.name in guide and pair[64:96].hex() in guide.lower(),
                  "Guide missing the actual EXE name or reader SHA-256")
    return archive, exe


def extract_compact_tool(archive: Path, exe: Path) -> Path:
    """Extract one named member with inbox Windows tar. Never launch before verifying."""
    inbox = archive.parent
    check(set(inbox.iterdir()) == {exe, archive}, "Expected a two-file delivery")
    tool = inbox / "Restore.exe"
    expected_hash = compact_reader_hash(archive, exe)
    with exe.open("rb") as package:
        package.seek(-8, os.SEEK_END)
        size, = struct.unpack("<Q", package.read(8))
        check(1024 <= size <= 4 * MiB, "Invalid reader length")
        package.seek(0)
        template = hashlib.sha256()
        remaining = size
        while remaining:
            block = package.read(min(remaining, MiB))
            check(bool(block), "Truncated EXE template")
            template.update(block)
            remaining -= len(block)
    check(template.hexdigest() == expected_hash, "Reader hash does not match compact ZIP")
    with zipfile.ZipFile(exe) as sfx:
        check(sfx.namelist() == [tool.name] and len(sfx.comment) == 64,
              "Unexpected list of helper files or footer length")
        member = sfx.getinfo(tool.name)
        check(member.file_size == size and member.compress_type == zipfile.ZIP_STORED
              and sfx.testzip() is None, "Invalid stored reader or CRC")
    tar = Path(os.environ["SystemRoot"]) / "System32" / "tar.exe"
    check(tar.is_file(), f"Windows tar not found at {tar}")
    # Some Windows tar builds convert non-ANSI arguments to question marks.
    # Open the Unicode path here and pass a seekable file handle for ZIP64.
    with exe.open("rb") as package:
        run(tar, "-kxf", "-", tool.name, cwd=inbox, stdin=package)
    check(set(inbox.iterdir()) == {exe, archive, tool}, "Unexpected extracted files")
    check(tool.is_file() and not tool.is_symlink() and tool.stat().st_size == size,
          "Unexpected extracted reader size or type")
    digest = sha256(tool)
    check(digest == template.hexdigest(), "Restore.exe does not match the reader prefix")
    print(f"  Two files received. Windows tar extracted Restore.exe = {size:,} B, "
          f"prefix SHA-256 verified = {digest}", flush=True)
    return tool


def extract_tool(archive: Path, exe: Path) -> Path:
    """Simulate the recipient using only the pair and a standard ZIP extractor."""
    inbox = archive.parent
    check(set(inbox.iterdir()) == {exe, archive}, "Expected a two-file delivery")
    tools = folder(inbox, "解压后的工具")
    with exe.open("rb") as package, zipfile.ZipFile(archive) as z:
        package.seek(-8, os.SEEK_END)
        stub_size, = struct.unpack("<Q", package.read(8))
        check(0 < stub_size == z.getinfo("Restore.exe").file_size <= 4 * MiB,
              "Bundled reader has the wrong length")
        for name in ("pair.bin", "Restore.exe"):
            z.extract(name, tools)
        tool = tools / "Restore.exe"
        package.seek(0)
        with tool.open("rb") as f:
            for block in iter(lambda: f.read(MiB), b""):
                check(package.read(len(block)) == block,
                      "Bundled reader differs from EXE template")
            check(f.tell() == stub_size, "Incomplete reader after ZIP extraction")
    print(f"  Recipient got only ZIP + EXE. Extracted Restore.exe = {stub_size:,} B, "
          f"matches template, SHA-256 = {sha256(tool)}", flush=True)
    return tool


def bundled_recovery(archive: Path, exe: Path, expected: dict[str, str],
                     *, auto: bool = False, compact: bool = False) -> Path:
    tool = extract_compact_tool(archive, exe) if compact else extract_tool(archive, exe)
    with scratch(str(archive.parent)) as out:
        run(tool, "--recover", exe, "-" if auto else archive, out, cwd=tool.parent)
        actual = snapshot(list(out.iterdir()))
        check(actual == expected, f"Bundled recovery mismatch: {actual!r} vs {expected!r}")
    summary = (f"SHA-256 = {next(iter(actual.values()))}" if len(actual) == 1
               else f"names, directories and SHA-256 verified for {len(actual)} entries")
    print(f"  OFFLINE BUNDLED RESTORE PASS, {summary}", flush=True)
    return tool


def roundtrip(app: Path, root: Path, paths: list[Path], *, auto: bool = False,
              large: bool = False) -> None:
    expected = snapshot(paths)
    source_size = sum(p.stat().st_size for p in paths if p.is_file())
    source_size += sum(p.stat().st_size for d in paths if d.is_dir()
                       for p in d.rglob("*") if p.is_file())
    archive, exe = pack(app, folder(root, "打包 目录"), paths)
    print(f"  bytes: input={source_size:,}, zip={archive.stat().st_size:,}, "
          f"exe={exe.stat().st_size:,}", flush=True)
    check(snapshot(paths) == expected, "Packing changed source names or contents")
    compact = exe.stat().st_size >= 4 * GiB
    limited = False
    # Release any directly restored data before the second recovery so even a
    # machine that supports direct launch needs space for only three copies.
    with scratch(str(root)) as out:
        try:
            run(exe, "--restore", "-" if auto else archive, out, cwd=exe.parent)
        except OSError as error:
            if not compact or error.winerror != 193:
                raise
            check(not list(out.iterdir()), "Direct launch failure left output behind")
            limited = True
            print(f"  DIRECT LAUNCH LIMIT: {error}", flush=True)
        else:
            actual = snapshot(list(out.iterdir()))
            check(actual == expected, f"Restore mismatch: {actual!r} vs {expected!r}")
            if large:
                print(f"  direct launch OK, SHA-256 = {next(iter(actual.values()))}",
                      flush=True)
    if compact:
        tool = bundled_recovery(archive, exe, expected, compact=True)
        # Repeat via the actual extracted tool's Win32 controls. Do not retain
        # the previous output, so the disk requirement stays below three copies.
        from gui_smoke import recover_auto
        with scratch(str(root)) as dest:
            recover_auto(tool, archive, exe, dest, timeout=1800)
            actual = snapshot(list(dest.iterdir()))
            check(actual == expected, "Bundled GUI recovery SHA-256 mismatch")
            print(f"  BUNDLED GUI PASS, auto-detected EXE and ZIP, "
                  f"SHA-256 = {next(iter(actual.values()))}", flush=True)
        if limited:
            raise LaunchLimit("Direct launch WinError 193, tar-extracted Restore.exe CLI + GUI passed")


def make_png() -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data)))

    header = struct.pack(">IIBBBBB", 64, 48, 8, 2, 0, 0, 0)
    rows = b"".join(b"\0" + b"".join(bytes((x * 4, y * 5, 160)) for x in range(64))
                    for y in range(48))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) +
            chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def make_avi() -> bytes:
    """One second of original 64x48 moving stripes, BGR24, AVI 1.0."""
    def chunk(tag: bytes, data: bytes) -> bytes:
        return tag + struct.pack("<I", len(data)) + data + b"\0" * (len(data) % 2)

    w, h, fps = 64, 48, 10
    size = w * h * 3
    avih = struct.pack("<14I", 1_000_000 // fps, size * fps, 0, 16, fps, 0, 1,
                       size, w, h, 0, 0, 0, 0)
    strh = struct.pack("<4s4sIHH8I4h", b"vids", b"DIB ", 0, 0, 0, 0, 1, fps, 0,
                       fps, size, 0xffffffff, 0, 0, 0, w, h)
    strf = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0, size, 0, 0, 0, 0)
    stream = chunk(b"LIST", b"strl" + chunk(b"strh", strh) + chunk(b"strf", strf))
    head = chunk(b"LIST", b"hdrl" + chunk(b"avih", avih) + stream)
    movie, index = bytearray(b"movi"), bytearray()
    for i in range(fps):
        row = b"".join(bytes(((4 * x + i * 25) % 256, x * 4, 235)) for x in range(w))
        index.extend(struct.pack("<4sIII", b"00db", 16, len(movie), size))
        movie.extend(chunk(b"00db", row * h))
    return chunk(b"RIFF", b"AVI " + head + chunk(b"LIST", movie) + chunk(b"idx1", index))


def single(app: Path, root: Path, name: str, data: bytes) -> None:
    file = root / name
    file.write_bytes(data)
    roundtrip(app, root, [file])


def boundaries(app: Path, root: Path) -> None:
    files = []
    for size in (1, 15, 16, 17, MiB - 1, MiB, MiB + 1, 2 * MiB):
        p = root / f"size-{size}.dat"
        p.write_bytes(os.urandom(size))
        files.append(p)
    roundtrip(app, root, files)


def mixed(app: Path, root: Path) -> None:
    tree = folder(root, "素材集")
    leaf = folder(tree, "第一层/第二层/第三层")
    folder(leaf, "空目录")
    (leaf / "散列.bin").write_bytes(os.urandom(MiB + 17))
    (tree / "同名.txt").write_text("不同内容", encoding="utf-8")
    other = root / "同名.txt"
    other.write_bytes(b"two")
    empty = root / "empty.dat"
    empty.touch()
    roundtrip(app, root, [other, tree, empty], auto=True)


def long_path(app: Path, root: Path) -> None:
    # Python's own file creation/cleanup must also work if LongPathsEnabled is off.
    deep = root
    for n in range(7):
        deep /= str(n) + "中文长路径" * 10
    deep.mkdir(parents=True)
    sample = deep / "深处的文件.txt"
    sample.write_bytes(b"long path")
    check(len(str(sample)) > 320, "Long path fixture too short")
    roundtrip(app, folder(root, "单一文件"), [sample])
    roundtrip(app, folder(root, "完整目录"), [root / deep.relative_to(root).parts[0]])


def reject_restore(exe: Path, archive: str | Path, out: Path) -> None:
    run(exe, "--restore", archive, out, reject=True)
    check(not list(out.iterdir()), f"Failed restore left files in {out}")


def pairing(app: Path, root: Path) -> None:
    source = root / "秘密.bin"
    source.write_bytes(os.urandom(4096))
    expected = snapshot([source])
    a, exe = pack(app, folder(root, "a"), [source])
    b, _ = pack(app, folder(root, "b"), [source])
    check(a.read_bytes() != b.read_bytes(), "Repeated input yielded identical metadata")
    renamed = a.rename(root / "已改名.zip")
    reject_restore(exe, "-", folder(root, "无 ZIP"))
    reject_restore(exe, b, folder(root, "错误配对"))
    shutil.copyfile(b, a)
    reject_restore(exe, "-", folder(root, "只有其他 ZIP"))
    renamed.rename(exe.parent / "匹配但已改名.zip")
    good = folder(root, "自动匹配")
    run(exe, "--restore", "-", good)
    check(snapshot(list(good.iterdir())) == expected, "Auto-selected wrong ZIP")


def flip(path: Path, offset: int) -> None:
    with path.open("r+b") as f:
        f.seek(offset)
        initial = f.read(1)
        check(len(initial) == 1, "Test byte offset outside file")
        f.seek(offset)
        f.write(bytes([initial[0] ^ 1]))


def damage(app: Path, root: Path) -> None:
    source = root / "数据.bin"
    source.write_bytes(os.urandom(3 * MiB))
    archive, exe = pack(app, folder(root, "输出"), [source])
    damaged = root / "损坏.zip"
    shutil.copyfile(archive, damaged)
    with zipfile.ZipFile(damaged) as z:
        info = z.getinfo("pair.bin")
        start = info.header_offset + 30 + len(info.filename) + len(info.extra)
    flip(damaged, start + info.compress_size // 2)
    # Keep a separate image so that a lingering mapping after the first run
    # cannot prevent opening the second file for writing.
    bad_exe = root / "损坏.exe"
    shutil.copyfile(exe, bad_exe)
    flip(bad_exe, bad_exe.stat().st_size - MiB)
    reject_restore(exe, damaged, folder(root, "ZIP 损坏"))
    reject_restore(bad_exe, archive, folder(root, "EXE 数据损坏"))


def collision(app: Path, root: Path) -> None:
    source = root / "已存在.txt"
    source.write_bytes(b"new content")
    archive, exe = pack(app, folder(root, "output"), [source])
    out = folder(root, "target")
    old = out / source.name
    old.write_bytes(b"do not overwrite")
    before = snapshot([old])
    run(exe, "--restore", archive, out, reject=True)
    check(snapshot(list(out.iterdir())) == before, "Existing destination changed")


def recover(app: Path, root: Path) -> None:
    source = root / "兼容测试.dat"
    source.write_bytes(os.urandom(1025))
    expected = snapshot([source])
    archive, exe = pack(app, folder(root, "output"), [source])
    out = folder(root, "target")
    run(app, "--recover", exe, archive, out)
    check(snapshot(list(out.iterdir())) == expected, "--recover SHA-256 mismatch")


def portable(app: Path, root: Path) -> None:
    source = root / "随包还原示例.bin"
    source.write_bytes(os.urandom(MiB + 13))
    expected = snapshot([source])
    archive, exe = pack(app, folder(root, "仅收到两个文件"), [source], portable=True)
    wrong, _ = pack(app, folder(root, "另一组"), [source], portable=True)
    print(f"  bytes: input={source.stat().st_size:,}, zip={archive.stat().st_size:,}, "
          f"exe={exe.stat().st_size:,}", flush=True)
    check(snapshot([source]) == expected, "Portable packaging changed source")
    tool = bundled_recovery(archive, exe, expected, auto=True)
    # Forced portable mode on a small package must preserve direct launch.
    direct = folder(root, "直接启动")
    run(exe, "--restore", archive, direct)
    check(snapshot(list(direct.iterdir())) == expected, "Small direct launch failed")

    def reject(ticket: Path | str, name: str) -> None:
        out = folder(root, name)
        run(tool, "--recover", exe, ticket, out, cwd=tool.parent, reject=True)
        check(not list(out.iterdir()), f"Failure left partial data in {out}")
        print(f"  Rejected {name}, no output", flush=True)

    moved = archive.rename(root / "暂时移走.zip")
    reject("-", "缺少原始 ZIP")
    reject(wrong, "错配 ZIP")
    with zipfile.ZipFile(moved) as z:
        info = z.getinfo("Restore.exe")
        offset = info.header_offset + 30 + len(info.filename) + len(info.extra)
    damaged = root / "损坏.zip"
    shutil.copyfile(moved, damaged)
    flip(damaged, offset + info.file_size // 2)
    with zipfile.ZipFile(damaged) as z:
        check(z.testzip() == "Restore.exe", "Expected CRC damage in helper entry")
    # Only run the verified, previously extracted tool, never the mutated one.
    reject(damaged, "ZIP 中的工具已损坏")
    # Even if the CRC has been regenerated, the two copies of the reader
    # must agree. Never run the modified executable.
    archive_bytes = bytearray(damaged.read_bytes())
    crc = zlib.crc32(archive_bytes[offset:offset+info.file_size])
    central = archive_bytes.rfind(b"PK\x01\x02")
    check(central > offset, "Missing central directory")
    struct.pack_into("<I",archive_bytes,info.header_offset+14,crc)
    struct.pack_into("<I",archive_bytes,central+16,crc)
    crc_ok = root / "CRC正常但工具已改变.zip"
    crc_ok.write_bytes(archive_bytes)
    with zipfile.ZipFile(crc_ok) as z:
        check(z.testzip() is None, "Recomputed ZIP failed CRC check")
    reject(crc_ok, "工具已改变且CRC已重算")


def compact(app: Path, root: Path) -> None:
    source = root / "紧凑格式 测试.bin"
    source.write_bytes(os.urandom(MiB + 37))
    expected = snapshot([source])
    archive, exe = pack(app, folder(root, "两文件交付"), [source], compact=True)
    print(f"  bytes: input={source.stat().st_size:,}, zip={archive.stat().st_size:,}, "
          f"exe={exe.stat().st_size:,}", flush=True)
    check(snapshot([source]) == expected, "Compact packaging changed source")
    tool = bundled_recovery(archive, exe, expected, auto=True, compact=True)
    direct = folder(root, "直接还原")
    run(exe, "--restore", "-", direct)
    check(snapshot(list(direct.iterdir())) == expected, "Small compact direct restore failed")
    wrong, _ = pack(app, folder(root, "同源错配"), [source], compact=True)

    def reject(package: Path, ticket: Path | str, label: str) -> None:
        out = folder(root, label)
        # Always use the previously verified tool, never a modified executable.
        run(tool, "--recover", package, ticket, out, cwd=tool.parent, reject=True)
        check(not list(out.iterdir()), f"Partial output after {label}")
        print(f"  Rejected {label}, no output", flush=True)

    moved = archive.rename(root / "原始.zip")
    reject(exe, "-", "缺少小 ZIP")
    reject(exe, wrong, "小 ZIP 错配")
    damaged = root / "小 ZIP 已修改.zip"
    shutil.copyfile(moved, damaged)
    with zipfile.ZipFile(damaged) as ticket:
        pair = ticket.getinfo("pair.bin")
    flip(damaged, pair.header_offset + 30 + len(pair.filename) + len(pair.extra) + 32)
    reject(exe, damaged, "配对信息损坏")
    # Keep the ZIP structure and both CRCs valid while editing a byte in
    # the guide's digest. The pairing check must detect the changed guide.
    with zipfile.ZipFile(moved) as ticket:
        info = ticket.getinfo("README.txt")
        text = ticket.read(info)
        digest = ticket.read("pair.bin")[64:96].hex().encode()
    edited = bytearray(moved.read_bytes())
    start = info.header_offset + 30 + len(info.filename) + len(info.extra)
    pos = start + text.lower().index(digest)
    edited[pos] = ord("0") if edited[pos] != ord("0") else ord("1")
    central = edited.rfind(b"PK\x01\x02")
    check(central > pos, "Missing guide directory record")
    crc = zlib.crc32(edited[start:start + info.file_size])
    struct.pack_into("<I", edited, info.header_offset + 14, crc)
    struct.pack_into("<I", edited, central + 16, crc)
    edited_ticket = root / "说明已更改.zip"
    edited_ticket.write_bytes(edited)
    with zipfile.ZipFile(edited_ticket) as ticket:
        check(ticket.testzip() is None, "Edited ticket failed CRC check")
    reject(exe, edited_ticket, "说明已更改且CRC已重算")
    damaged_exe = root / "损坏副本.exe"
    shutil.copyfile(exe, damaged_exe)
    flip(damaged_exe, tool.stat().st_size + 1)
    reject(damaged_exe, moved, "专属 EXE 数据损坏")
    shutil.copyfile(exe, damaged_exe)
    with zipfile.ZipFile(exe) as sfx:
        entry = sfx.getinfo("Restore.exe")
    # The central directory can have a different ZIP64 extra field size than
    # the local header. Read lengths directly from the latter.
    with exe.open("rb") as f:
        f.seek(entry.header_offset + 26)
        name_len, extra_len = struct.unpack("<HH", f.read(4))
    flip(damaged_exe, entry.header_offset + 30 + name_len + extra_len + 17)
    reject(damaged_exe, moved, "专属 EXE 内的工具损坏")


def launcher_ticket(app: Path, root: Path) -> None:
    """Exercise 1.4 ticket parsing, pairing and manual recovery on a small fixture."""
    source = root / "还原样本 & 中文.bin"
    source.write_bytes(os.urandom(MiB + 37))
    expected = snapshot([source])
    archive, exe = pack(app, folder(root, "启动包"), [source], script=True)
    record, _ = launcher_info(archive, exe)
    check(record[-32:].hex() == sha256(exe), "EXE SHA-256 differs from launcher ticket")
    print(f"  Launcher ZIP={archive.stat().st_size:,} B, EXE={exe.stat().st_size:,} B", flush=True)
    tool = bundled_recovery(archive, exe, expected, auto=True, compact=True)
    wrong, _ = pack(app, folder(root, "同源错配"), [source], script=True)

    # The ZIP member CRC does not cover the central-directory extra field.
    # Corrupt one byte of the key and require the reader to reject the pair.
    damaged = root / "配对信息损坏.zip"
    shutil.copyfile(archive, damaged)
    flip(damaged, archive.read_bytes().index(record) + 24)
    with zipfile.ZipFile(damaged) as z:
        check(z.testzip() is None, "Unexpected script CRC change")
    for ticket, label in ((wrong, "配对错误"), (damaged, "配对字段损坏")):
        out = folder(root, label)
        run(tool, "--recover", exe, ticket, out, cwd=tool.parent, reject=True)
        check(not list(out.iterdir()), f"Partial output after {label}")
    check(snapshot([source]) == expected, "Launcher test changed source")


def compact_tree(app: Path, root: Path) -> None:
    tree = folder(root, "目录结构")
    leaf = folder(tree, "第三方资料/原图")
    folder(leaf, "空目录")
    for i in range(32):
        (leaf / f"文件{i:03d} 中文样本与原始资料.bin").write_bytes(os.urandom(17 * i))
    expected = snapshot([tree])
    names = sum(len(name.encode("utf-8")) for name in expected)
    check(names > 1024, "Expected more than one KiB in path names alone")
    archive, exe = pack(app, folder(root, "接收目录"), [tree], compact=True)
    check(snapshot([tree]) == expected, "Compact tree source changed")
    print(f"  UTF-8 paths={names:,} B, compact ZIP={archive.stat().st_size:,} B", flush=True)
    bundled_recovery(archive, exe, expected, compact=True)


def big_file(app: Path, root: Path, size: int) -> None:
    required = 3 * size + 512 * MiB
    free = shutil.disk_usage(root).free
    check(free >= required, f"Temporary disk needs {required:,} bytes but has {free:,}")
    source = root / "大文件.bin"
    with source.open("wb") as f:
        remaining = size
        while remaining:
            n = min(MiB, remaining)
            f.write(os.urandom(n))
            remaining -= n
    check(source.stat().st_size == size, "Large input incomplete")
    roundtrip(app, root, [source], large=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="LIMIT 表示 ≥4 GiB 的 EXE 无法直接启动（错误 193），系统 tar 提取的工具已通过命令行和 GUI 还原。"
               "存在 FAIL 时退出码为 1，仅有 PASS 或 LIMIT 时为 0。")
    parser.add_argument("app", type=Path)
    parser.add_argument("--large", action="store_true", help="额外运行 1 GiB+、4 GiB+ 真实文件往返")
    parser.add_argument("--temp-dir", type=Path, default=Path(tempfile.gettempdir()),
                        help="测试用临时目录的父目录，默认使用系统临时目录")
    opt = parser.parse_args()
    app = opt.app.resolve(strict=True)
    if os.name != "nt" or not app.is_file():
        parser.error("Please specify a Windows executable on Windows.")
    base = str(opt.temp_dir.resolve(strict=True))
    if not base.startswith("\\\\?\\"):
        base = "\\\\?\\UNC\\" + base[2:] if base.startswith("\\\\") else "\\\\?\\" + base
    cases = [
        ("empty file", lambda a, r: single(a, r, "zero.dat", b"")),
        ("ordinary text", lambda a, r: single(a, r, "readme.txt", b"Hello!\r\n" * 1024)),
        ("Unicode", lambda a, r: single(a, r, "中文 空格 🐋.txt", "极限无损".encode())),
        ("255 CJK characters", lambda a, r: single(a, r, "测" * 255, b"maximum basename")),
        ("stream and block boundaries", boundaries),
        ("PNG", lambda a, r: single(a, r, "图像.png", make_png())),
        ("AVI", lambda a, r: single(a, r, "视频.avi", make_avi())),
        ("empty folder", lambda a, r: roundtrip(a, r, [folder(r, "空文件夹")])),
        ("multiple inputs and nested folders", mixed),
        ("long paths", long_path),
        ("pairing, missing and renamed ZIP", pairing),
        ("damaged ZIP and EXE", damage),
        ("overwrite protection", collision),
        ("alternate recovery", recover),
        ("v1.1 portable ZIP fixture restore without main application", portable),
        ("v1.2 compact ZIP, Windows tar, pairing and damage", compact),
        ("v1.2 compact ZIP with long multi-file manifest", compact_tree),
        ("v1.4 launcher ZIP, Windows tar, pairing and extra-field damage", launcher_ticket),
    ]
    if opt.large:
        for gib in (1, 4):
            size = gib * GiB + MiB + 37
            cases.append((f"{gib} GiB + 1 MiB + 37 B", lambda a, r, n=size: big_file(a, r, n)))
    failed = limited = 0
    print(f"Windows {sys.getwindowsversion().build}, Python {sys.version.split()[0]}, "
          f"app SHA-256 = {sha256(app)}", flush=True)
    for name, test in cases:
        started = time.monotonic()
        print(f"RUN  {name}", flush=True)
        try:
            with scratch(base) as tmp:
                test(app, tmp)
        except LaunchLimit as result:
            limited += 1
            print(f"LIMIT {name} ({time.monotonic() - started:.2f}s) {result}", flush=True)
        except Exception:
            failed += 1
            traceback.print_exc()
            print(f"FAIL {name}", flush=True)
        else:
            print(f"PASS {name} ({time.monotonic() - started:.2f}s)", flush=True)
    print(f"{len(cases)} cases: {len(cases) - failed - limited} PASS, "
          f"{limited} LIMIT, {failed} FAIL.", flush=True)
    return int(failed != 0)


if __name__ == "__main__":
    raise SystemExit(main())
