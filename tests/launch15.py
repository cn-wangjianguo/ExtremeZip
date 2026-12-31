"""Stream a single 1.5 frame, independently verify the layout, and open it via Explorer.

--large uses default GUI packing. Each 16 MiB contains 13 MiB of fresh data
followed by three copies of the most recent MiB. The encoded frame itself
must cross 4 GiB, regardless of the overhead of the EXE and its reader.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import struct
import tempfile
import time
import zipfile

from integration import MiB, GiB, check, folder, pack, scratch, sha256
from large13 import pack_gui
from launch14 import exercise


def generate(source, groups):
    digest = hashlib.sha256()
    with source.open("xb") as f:
        def write(data):
            check(f.write(data) == len(data), "Short write")
            digest.update(data)
        for _ in range(groups):
            for _ in range(13):
                block = os.urandom(MiB)
                write(block)
            for _ in range(3):
                write(block)
        write(os.urandom(37))
    check(source.stat().st_size == groups * 16 * MiB + 37, "Wrong input length")
    return digest.hexdigest()


def inspect_frame(src, ticket, exe, expected, large):
    with zipfile.ZipFile(ticket) as z:
        member, = z.infolist()
        script = z.read(member)
        record = member.extra[4:]
    check(record[:8] == b"EZTKT015" and len(record) == 96, "Expected 1.5 launcher ZIP")
    name = src.name.encode("utf8")
    length, = struct.unpack_from("<Q", record, 56)
    check(length == 9 + len(name) + 64, "Unexpected single-file manifest length")
    with zipfile.ZipFile(exe) as z:
        tool = z.getinfo("Restore.exe")
        check(z.testzip() is None, "Embedded reader CRC failed")
    with exe.open("rb") as f:
        f.seek(-64, os.SEEK_END)
        tag, pair, checksum, stub = struct.unpack("<8s16s32sQ", f.read(64))
        check(tag == b"EZPAIR05" and pair == record[8:24], "Wrong footer or ID")
        check(tool.file_size == stub and tool.header_offset + stub + 272 == exe.stat().st_size,
              "Invalid ZIP64 member offset")
        f.seek(tool.header_offset - length)
        body = f.read(length)
    check(hashlib.sha256(record[:64] + script + body).digest() == checksum, "Manifest hash")
    check(struct.unpack_from("<IBI", body) == (1, 2, len(name)) and body[9:9+len(name)] == name,
          "Not a single type-2 entry")
    size, frame = struct.unpack_from("<QQ", body, 9 + len(name))
    check(size == src.stat().st_size and body[-32:].hex() == expected, "Original size or SHA-256")
    check((4 * GiB if large else 0) < frame < size, "Expected a compressed frame in range")
    check(stub + (frame // 16 + 1) * 16 + length == tool.header_offset,
          "64-bit offset or padding mismatch")
    total = exe.stat().st_size + ticket.stat().st_size
    check(total < size and ticket.stat().st_size <= 1000, "No real savings or oversized ZIP")
    print(f"PASS EZPAIR05, type=2, source={size:,} B, Zstandard frame={frame:,} B, "
          f"ZIP64 offset={tool.header_offset:,}, original SHA-256={expected}", flush=True)
    print(f"Combined={total:,} B, net saved={size - total:,} B ({100*(size-total)/size:.5f}%)",
          flush=True)


def test(app, base, large=False, capture=None, pack_capture=None, workers=0):
    started = time.monotonic()
    print(f"App SHA-256={sha256(app)}", flush=True)
    with scratch(str(base)) as root:
        inbox = folder(root, "接收 资料 " + root.name)
        src = root / "混合片段.bin"
        if large:
            check(shutil.disk_usage(root).free > 16 * GiB, "Need 16 GiB free")
        digest = generate(src, 320 if large else 1)
        print(f"Original={src.stat().st_size:,} B, SHA-256={digest}", flush=True)
        if large:
            print("Default GUI pack, 320 groups of 13 random MiB + 3 duplicate MiB, 37 B tail",flush=True)
            ticket, exe = pack_gui(app, src, inbox, pack_capture)
        else:
            print("Small fixture via --pack-script", flush=True)
            ticket, exe = pack(app, inbox, [src], script=True)
        inspect_frame(src, ticket, exe, digest, large)
        exercise(root, src, ticket, exe, digest, capture, workers)
    print(f"PASS 1.5 format Explorer end-to-end, {time.monotonic()-started:.2f} s", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("--large", action="store_true")
    parser.add_argument("--temp-dir", type=Path, default=Path(tempfile.gettempdir()))
    parser.add_argument("--workers", type=int, default=0, help="CPU load workers during startup (0 disables load)")
    args = parser.parse_args()
    if args.workers < 0:
        parser.error("Use a nonnegative worker count")
    test(args.app.resolve(strict=True), args.temp_dir.resolve(strict=True), args.large, workers=args.workers)
