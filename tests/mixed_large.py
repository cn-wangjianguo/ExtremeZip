"""Verify 1.5 keeps Zstandard and raw entries together, then run trusted recovery."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import struct
import tempfile
import zipfile

from integration import (GiB, MiB, big_file, check, folder, launcher_info, pack,
                         run, scratch, sha256, snapshot)


def padded(length):
    return length + 16 - length % 16


def verify_layout(ticket, exe, direct, repeat, noise, expected):
    """Read the two keyless records and account for every byte of the package."""
    record, _ = launcher_info(ticket, exe)
    check(record[:8] == b"EZTKT015", "Expected a 1.5 ticket")
    check(record[-32:].hex() == sha256(exe), "Incorrect EXE digest")
    with zipfile.ZipFile(ticket) as z:
        script = z.read(z.infolist()[0])
    with zipfile.ZipFile(exe) as z:
        tool = z.getinfo("Restore.exe")
    body_size, = struct.unpack_from("<Q", record, 56)
    # Each file has 61 bytes of fixed fields, plus its UTF-8 name.
    # Only the compressed file includes an additional 64-bit frame length.
    check(body_size == 4 + 8 + sum(61 + len(p.name.encode("utf-8")) for p in (repeat, noise)),
          "Incorrect mixed manifest size")
    with exe.open("rb") as f:
        f.seek(-64, os.SEEK_END)
        tag, pair, digest, stub = struct.unpack("<8s16s32sQ", f.read(64))
        check(tag == b"EZPAIR05" and pair == record[8:24], "Incorrect 1.5 footer")
        check(stub == tool.file_size and 1024 <= stub <= 4 * MiB, "Incorrect reader length")
        check(tool.header_offset + stub + 272 == exe.stat().st_size, "ZIP64 size mismatch")
        f.seek(tool.header_offset - body_size)
        body = f.read(body_size)
    check(hashlib.sha256(record[:64] + script + body).digest() == digest,
          "Incorrect script and manifest digest")
    count, = struct.unpack_from("<I", body)
    check(count == 2, "Expected exactly two entries")
    pos = 4
    sizes = {}
    for src, method in ((repeat, 2), (noise, 0)):
        kind, n = struct.unpack_from("<BI", body, pos)
        pos += 5
        check(kind == method and body[pos:pos + n] == src.name.encode("utf-8"),
              f"Unexpected storage method or filename for {src.name}")
        pos += n
        size, = struct.unpack_from("<Q", body, pos)
        pos += 8
        check(size == src.stat().st_size, "Incorrect original length")
        encoded = size
        if kind == 2:
            encoded, = struct.unpack_from("<Q", body, pos)
            pos += 8
            check(0 < encoded < size, "Missing compression gain")
            check(stub + padded(encoded) + 64 == direct.stat().st_size,
                  "Mixed frame differs in padded size from single-file output")
        pos += 16  # IV
        check(body[pos:pos + 32].hex() == expected[src.name], "Incorrect plaintext SHA-256")
        pos += 32
        sizes[src.name] = encoded
        print(f"  {src.name}: type={kind}, original={size:,} B, encoded={encoded:,} B",
              flush=True)
    check(pos == len(body), "Trailing manifest data")
    payload = sum(padded(n) for n in sizes.values())
    check(stub + payload + body_size == tool.header_offset, "Stored payload length mismatch")
    original = sum(p.stat().st_size for p in (repeat, noise))
    combined = exe.stat().st_size + ticket.stat().st_size
    check(combined < original, "No actual space saved including ZIP and EXE")
    print(f"  EZPAIR05: ZIP={ticket.stat().st_size:,} B, EXE={exe.stat().st_size:,} B, "
          f"combined={combined:,} B, net saved={original - combined:,} B", flush=True)


def test(app, reader, base, mixed_only=False, small=False):
    print(f"App SHA-256={sha256(app)}", flush=True)
    print(f"Recovery application SHA-256={sha256(reader)}", flush=True)
    if not mixed_only and not small:
        with scratch(str(base)) as tmp:
            big_file(app, tmp, GiB + MiB + 37)
            print("PASS direct 1 GiB + 1 MiB + 37 B", flush=True)
    with scratch(str(base)) as tmp:
        if not small:
            check(shutil.disk_usage(tmp).free > 14*GiB, "Need at least 14 GiB free space")
        repeat_blocks, noise_blocks = (8, 2) if small else (64, 4097)
        repeat = tmp/"可压缩数据.bin"
        block = os.urandom(MiB)
        with repeat.open("xb") as f:
            for _ in range(repeat_blocks):
                f.write(block)
        _, direct = pack(app, folder(tmp,"单独试压"), [repeat])
        check(direct.stat().st_size < 3*MiB, "Repeated input did not compress")
        print(f"{repeat_blocks} MiB repeated sample as its own EXE: {direct.stat().st_size:,} B",
              flush=True)
        noise = tmp/"随机.bin"
        with noise.open("xb") as f:
            for _ in range(noise_blocks):
                f.write(os.urandom(MiB))
        expected = snapshot([repeat,noise])
        print(f"Mixed input size={repeat.stat().st_size+noise.stat().st_size:,} B",flush=True)
        print("Forced --pack-script" if small else "Automatic --pack", flush=True)
        ticket,exe = pack(app, folder(tmp,"接收"), [repeat,noise], script=small)
        if not small:
            check(exe.stat().st_size > 4 * GiB, "Expected EXE above 4 GiB after compression")
        verify_layout(ticket, exe, direct, repeat, noise, expected)
        recovery = folder(tmp,"还原")
        run(reader,"--recover",exe,"-",recovery)
        check(snapshot(list(recovery.iterdir()))==expected,"Mixed recovery mismatch")
        check(snapshot([repeat,noise])==expected,"Sources changed")
        check(set(ticket.parent.iterdir()) == {exe, ticket}, "Delivery directory changed")
        print(f"PASS mixed compressed launcher, recovered SHA-256 values match: {expected}",
              flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app",type=Path)
    parser.add_argument("--reader",type=Path,help="Trusted 1.5 reader (defaults to app)")
    parser.add_argument("--mixed-only", action="store_true", help="Skip the direct 1 GiB test")
    parser.add_argument("--small", action="store_true",
                        help="Only run a small mixed pair using --pack-script")
    parser.add_argument("--temp-dir",type=Path,default=Path(tempfile.gettempdir()))
    args=parser.parse_args()
    test(args.app.resolve(strict=True),(args.reader or args.app).resolve(strict=True),
         args.temp_dir.resolve(strict=True), args.mixed_only, args.small)
