"""Exercise the default 1.3 encoder and read untrusted pairs only via --recover."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import struct
import tempfile
import zipfile

from adversarial import store
from integration import MiB, check, folder, pack, run, scratch, sha256, snapshot


def ordinary_pair(app: Path, dest: Path, src: Path) -> tuple[Path, Path, bytes, int]:
    ticket, exe = pack(app, dest, [src])
    check(ticket.stat().st_size <= 1000, "ZIP budget exceeded")
    with zipfile.ZipFile(ticket) as z:
        data = z.read("pair.bin")
    with exe.open("rb") as f:
        f.seek(-64, os.SEEK_END)
        magic, ident, index_hash, stub = struct.unpack("<8s16s32sQ", f.read(64))
    check(magic == b"EZPAIR03" and data[:8] == b"EZINDEX1", "Expected 1.3 inline index")
    check(data[8:24] == ident and hashlib.sha256(data[:-32]).digest() == index_hash and
          sha256(exe) == data[-32:].hex(), "Bad package digest or pair ID")
    check(ticket.read_bytes() == store(data), "Unexpected ZIP encoding")
    return ticket, exe, data, stub


def roundtrip(app: Path, exe: Path, dest: Path, expected: dict[str, str]) -> None:
    run(app, "--recover", exe, "-", dest)
    check(snapshot(list(dest.iterdir())) == expected, "Automatic restore differs from source")


def compressed_frame(app: Path, root: Path) -> None:
    # Random bytes in the middle keep the frame larger than one I/O buffer.
    # Repeated data on each side requires the decoder to drain many buffers.
    src = root / "A压缩测试.bin"
    with src.open("xb") as f:
        for i in range(12):
            for _ in range(16):
                f.write(os.urandom(65536) if i in (3, 4) else bytes([65+i]) * 65536)
        f.write(b"tail!" * 7)
    before = snapshot([src])
    ticket, exe, meta, stub = ordinary_pair(app, folder(root, "原包"), src)
    count, kind, length = struct.unpack_from("<IBI", meta, 56)
    fields = 65 + length
    check((count, kind) == (1, 2) and meta[65:fields] == src.name.encode("utf-8") and
          fields + 64 + 32 == len(meta), "Expected one Zstandard file record")
    size, frame = struct.unpack_from("<QQ", meta, fields)
    check(size == src.stat().st_size and meta[-64:-32].hex() == before[src.name],
          "Incorrect original size or SHA-256")
    check(MiB < frame < size // 3, "Expected a real multi-buffer compressed frame")
    check(exe.stat().st_size == stub + (frame // 16 + 1) * 16 + 64,
          "Encrypted frame or padding size mismatch")
    total = exe.stat().st_size + ticket.stat().st_size
    check(total < size // 2, "The two output files did not shrink enough")
    roundtrip(app, exe, folder(root, "还原"), before)
    print(f"PASS Zstandard input={size:,} frame={frame:,} ZIP={ticket.stat().st_size:,} "
          f"EXE={exe.stat().st_size:,} combined={total:,} saved={1-total/size:.2%} "
          f"SHA-256={before[src.name]}", flush=True)

    other, _, other_meta, _ = ordinary_pair(app, folder(root, "另一组"), src)
    check(other_meta[8:24] != meta[8:24], "Pair ID reused")
    dest = folder(root, "拒绝还原")

    def reject(label: str, package: Path, archive: Path) -> None:
        run(app, "--recover", package, archive, dest, reject=True)
        check(not list(dest.iterdir()), f"{label}: output or staging files leaked")
        print(f"PASS rejected {label}, destination empty", flush=True)

    reject("other pair made from identical input", exe, other)
    reject("missing ZIP", exe, root / "不存在.zip")
    test_exe, test_zip = root / "candidate.exe", root / "candidate.zip"

    def rebuild(body: bytearray, flip: int | None = None) -> None:
        # Only change a private copy. Never invoke candidate.exe as a process.
        shutil.copyfile(exe, test_exe)
        with test_exe.open("r+b") as f:
            if flip is not None:
                f.seek(stub + flip)
                b = f.read(1)
                f.seek(stub + flip)
                f.write(bytes([b[0] ^ 1]))
            f.seek(-40, os.SEEK_END)
            f.write(hashlib.sha256(body).digest())
        test_zip.write_bytes(store(body + bytes.fromhex(sha256(test_exe))))
        with zipfile.ZipFile(test_zip) as z:
            check(z.testzip() is None, "Rebuilt CRC mismatch")

    # Change one ASCII letter so successful recovery proves the outer SHA-256
    # and CRC recomputation works before trying malformed compressed records.
    valid = bytearray(meta[:-32])
    valid[65] = ord("B")
    rebuild(valid)
    control = folder(root, "重建对照")
    run(app, "--recover", test_exe, test_zip, control)
    check(snapshot(list(control.iterdir())) == {"B" + src.name[1:]: before[src.name]},
          "Rebuilt compressed pair should have passed")
    print("PASS rebuilt compressed pair with a changed filename", flush=True)
    for label, offset, value in (
        ("short original length", fields, size - 1),
        ("long original length", fields, size + 1),
        ("zero compressed length", fields + 8, 0),
        ("invalid compressed length", fields + 8, (1 << 64) - 1),
        ("truncated compressed length", fields + 8, frame - 16),
        # The low-bit change does not affect the AES padded length.
        ("wrong compressed length in the same padded block", fields + 8, frame ^ 1),
    ):
        body = valid.copy()
        struct.pack_into("<Q", body, offset, value)
        rebuild(body)
        reject(label, test_exe, test_zip)
    for label, offset in (("damaged encrypted frame header", 0),
                          ("damaged frame after 1 MiB", MiB + 17)):
        rebuild(valid, offset)
        reject(label, test_exe, test_zip)
    body = valid.copy()
    body[-1] ^= 1
    rebuild(body)
    reject("incorrect uncompressed SHA-256", test_exe, test_zip)
    check(snapshot([src]) == before, "Original source changed")


def mixed(app: Path, root: Path) -> None:
    tree = folder(root, "素材")
    folder(tree, "空目录")
    noisy, plain = tree / "随机.dat", tree / "重复.txt"
    noisy.write_bytes(os.urandom(MiB + 17))
    with plain.open("xb") as f:
        for _ in range(32):
            f.write(b"ABCD" * 16384)
    before = snapshot([tree])
    _, exe, meta, _ = ordinary_pair(app, folder(root, "混合包"), tree)
    pos = 60
    kinds = {}
    for _ in range(struct.unpack_from("<I", meta, 56)[0]):
        kind, length = struct.unpack_from("<BI", meta, pos)
        pos += 5
        name = Path(meta[pos:pos+length].decode("utf-8")).name
        kinds[name] = kind
        pos += length + 56 + (8 if kind == 2 else 0)
    methods = {tree.name: 1, "空目录": 1, plain.name: 2, noisy.name: 0}
    check(pos == len(meta)-32 and kinds == methods,
          f"Unexpected storage methods {kinds!r}")
    roundtrip(app, exe, folder(root, "混合还原"), before)
    check(snapshot([tree]) == before, "Mixed input tree changed")
    print("PASS mixed directory with Zstandard, raw data and empty folder", flush=True)


def boundaries(app: Path, root: Path) -> None:
    tree = folder(root, "长清单")
    leaf = folder(tree, "中文/多层目录")
    folder(leaf, "空目录")
    sizes = [0, 1, 15, 16, 17]
    sizes += [block + shift for block in (128 * 1024, MiB, 2 * MiB)
              for shift in (-1, 0, 1)]
    for n in sizes:
        src = leaf / ("边界" * 15 + f"-{n}.bin")
        with src.open("xb") as f:
            piece = bytes([n % 251]) * 65536
            remaining = n
            while remaining:
                remaining -= f.write(piece[:remaining])
    (leaf / "不可压缩.bin").write_bytes(os.urandom(MiB + 31))
    before = snapshot([tree])
    names = sum(len(path.encode("utf-8")) for path in before)
    check(names > 1000, "Insufficient filename data")
    ticket, exe = pack(app, folder(root, "多文件包"), [tree])
    check(ticket.stat().st_size <= 1000, "Long index leaked into the ZIP")
    with zipfile.ZipFile(ticket) as z:
        short = z.read("pair.bin")
    check(len(short) == 96 and short[:8] == b"EZTKT013" and
          short[-32:].hex() == sha256(exe), "Invalid short ticket")
    body_size, = struct.unpack_from("<Q", short, 56)
    check(names < body_size < 64 * 1024, "Unexpected external index size")
    with exe.open("rb") as stream:
        stream.seek(-64-body_size, os.SEEK_END)
        body = stream.read(body_size)
        footer = stream.read(64)
    index = b"EZINDEX1" + short[8:56] + body
    check(footer[:8] == b"EZPAIR03" and footer[8:24] == short[8:24] and
          footer[24:56] == hashlib.sha256(index).digest(), "External index mismatch")
    check(ticket.stat().st_size + exe.stat().st_size < sum(sizes) // 2,
          "Long-index package lost compression")
    roundtrip(app, exe, folder(root, "多文件还原"), before)
    rejected = folder(root, "长清单拒绝")
    bad = root / "修改清单长度.zip"
    for wrong in (body_size - 1, body_size + 1, (1 << 64)-1):
        ticket_data = bytearray(short)
        struct.pack_into("<Q", ticket_data, 56, wrong)
        bad.write_bytes(store(ticket_data))
        run(app, "--recover", exe, bad, rejected, reject=True)
        check(not list(rejected.iterdir()), "External index rejection leaked output")
    print("PASS rejected three incorrect external index lengths", flush=True)
    check(snapshot([tree]) == before, "Boundary input tree changed")
    print(f"PASS AES, 128 KiB, 1 MiB and 2 MiB boundaries, {len(before)} entries, "
          f"UTF-8 paths={names:,} ZIP={ticket.stat().st_size} bytes", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    args = parser.parse_args()
    app = args.app.resolve(strict=True)
    for case in (compressed_frame, mixed, boundaries):
        with scratch(tempfile.gettempdir()) as tmp:
            case(app, tmp)
