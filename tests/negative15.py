"""Check compressed launcher packages as data through a trusted v1.5 --recover.

Never invoke a ZIP member, the packaged EXE, or a recovered file.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import struct
import tempfile
import zipfile

from integration import MiB, check, folder, run, scratch, sha256, snapshot


def test(app: Path, root: Path) -> None:
    source = root / "A压缩样本.bin"
    with source.open("xb") as f:
        for _ in range(4):
            f.write(b"x" * MiB)
        for _ in range(2):
            f.write(os.urandom(MiB))
        f.write(b"tail" * 17)
    expected = snapshot([source])
    inbox = folder(root, "原件")
    run(app, "--pack-script", inbox, source)
    exe = inbox / "专属解压器.exe"
    ticket = inbox / source.with_suffix(".zip").name
    check(set(inbox.iterdir()) == {ticket, exe}, "Unexpected output count")
    check(ticket.stat().st_size <= 1000, "Launcher ZIP too large")
    with zipfile.ZipFile(ticket) as z:
        member, = z.infolist()
        check(member.compress_type == zipfile.ZIP_DEFLATED and
              member.extra[:4] == struct.pack("<HH", 0x5A45, 96), "Unexpected ZIP member")
        script = z.read(member)
        record = member.extra[4:]
    archive = ticket.read_bytes()
    check(len(record) == 96 and archive[-118:-22] == record and
          record[:8] == b"EZTKT015" and record[-32:].hex() == sha256(exe), "Bad ticket")
    count_bytes, = struct.unpack_from("<Q", record, 56)
    check(4 < count_bytes < 1024, "Unexpected manifest size")
    with exe.open("rb") as f:
        f.seek(-64, 2)
        magic, ident, index_hash, stub = struct.unpack("<8s16s32sQ", f.read(64))
        check(magic == b"EZPAIR05" and ident == record[8:24], "Unexpected format or ID")
        position = exe.stat().st_size - (stub + 272) - count_bytes
        f.seek(position)
        manifest = f.read(count_bytes)
    check(index_hash == hashlib.sha256(record[:64] + script + manifest).digest(),
          "Manifest checksum mismatch")
    count, kind, namesize = struct.unpack_from("<IBI", manifest)
    fields = 9 + namesize
    check((count, kind) == (1, 2) and manifest[9:fields] == source.name.encode("utf8")
          and fields + 64 == len(manifest), "Expected a single compressed file")
    size, frame = struct.unpack_from("<QQ", manifest, fields)
    check(size == source.stat().st_size and MiB < frame < size // 2 and
          position == stub + (frame // 16 + 1) * 16, "Wrong Zstandard payload length")
    check(manifest[-32:].hex() == expected[source.name], "Bad plaintext digest")
    restored = folder(root, "还原")
    run(app, "--recover", exe, "-", restored)
    check(snapshot(list(restored.iterdir())) == expected, "Wrong restored content")
    print(f"PASS EZPAIR05 source={size:,} frame={frame:,} ZIP={len(archive)} "
          f"EXE={exe.stat().st_size:,} SHA-256={expected[source.name]}", flush=True)

    test_exe, test_zip = root / "candidate.exe", root / "candidate.zip"
    rejected = folder(root, "拒绝还原")

    def rebuild(body, *, footer_tag=b"EZPAIR05", ticket_tag=b"EZTKT015", damage=None):
        # Keep the CRC-protected ZIP member intact. Refresh both surrounding
        # digests so malformed records reach the manifest parser and decoder.
        header = ticket_tag + record[8:64]
        checksum = hashlib.sha256(header + script + body).digest()
        shutil.copyfile(exe, test_exe)
        with test_exe.open("r+b") as f:
            if damage is not None:
                f.seek(stub + damage)
                byte = f.read(1)[0]
                f.seek(stub + damage)
                f.write(bytes([byte ^ 1]))
            f.seek(position)
            f.write(body)
            f.seek(-64, 2)
            f.write(struct.pack("<8s16s32sQ", footer_tag, ident, checksum, stub))
        rebuilt = header + bytes.fromhex(sha256(test_exe))
        test_zip.write_bytes(archive[:-118] + rebuilt + archive[-22:])
        with zipfile.ZipFile(test_zip) as z:
            check(z.read(member.filename) == script and z.infolist()[0].extra[4:] == rebuilt,
                  "Rebuilt ticket is malformed")

    def reject(label):
        run(app, "--recover", test_exe, test_zip, rejected, reject=True)
        check(not list(rejected.iterdir()), "Files left by " + label)
        print("PASS rejected " + label + ", destination empty", flush=True)

    valid = bytearray(manifest)
    valid[9] = ord("B")
    rebuild(valid)
    control = folder(root, "合法重建")
    run(app, "--recover", test_exe, test_zip, control)
    check(snapshot(list(control.iterdir())) == {"B" + source.name[1:]: expected[source.name]},
          "Rebuilt positive control failed")
    print("PASS rebuilt 1.5 pair with a different filename", flush=True)
    for footer_tag, ticket_tag in ((b"EZPAIR04", b"EZTKT015"), (b"EZPAIR05", b"EZTKT014"),
                                   (b"EZPAIR04", b"EZTKT014")):
        rebuild(valid, footer_tag=footer_tag, ticket_tag=ticket_tag)
        reject(f"type 2 entry with {footer_tag.decode()} and {ticket_tag.decode()}")
    for label, delta, value in (
        ("short original length", 0, size - 1),
        ("long original length", 0, size + 1),
        ("empty frame", 8, 0),
        ("out-of-bounds frame", 8, (1 << 64) - 1),
        ("frame missing a block", 8, frame - 16),
        ("wrong frame length within same padded block", 8, frame ^ 1),
    ):
        body = valid.copy()
        struct.pack_into("<Q", body, fields + delta, value)
        rebuild(body)
        reject(label)
    for offset in (0, MiB + 17):
        rebuild(valid, damage=offset)
        reject(f"damaged frame at byte {offset:,}")
    body = valid.copy()
    body[-1] ^= 1
    rebuild(body)
    reject("incorrect original SHA-256")
    check(snapshot([source]) == expected, "Source changed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    args = parser.parse_args()
    with scratch(tempfile.gettempdir()) as tmp:
        test(args.app.resolve(strict=True), tmp)
