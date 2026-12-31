"""Check the launcher budget for compressed 1.5 pairs via the trusted main program."""
import argparse
from pathlib import Path
import struct
import tempfile
import zipfile
import zlib
from integration import check, flip, folder, launcher_info, run, scratch, sha256


def modified_script(ticket, output):
    # Keep the script length, canonical ZIP fields and a correct CRC.
    # This fixture remains data, it is never opened as a command.
    with zipfile.ZipFile(ticket) as z:
        info, = z.infolist()
        plain = z.read(info)
    edited = plain.replace(b"'Stop'", b"'stop'", 1)
    check(edited != plain, "Script fixture out of date")
    def deflated(value):
        codec = zlib.compressobj(level=9, wbits=-15)
        return codec.compress(value) + codec.flush()
    raw = deflated(edited)
    if ticket.stat().st_size - info.compress_size + len(raw) > 1000:
        # A one-letter edit can occasionally add a byte at the size ceiling.
        # Keep the test about binding the script to the pair, not its size.
        edited = b"rem ".ljust(len(plain), b" ")
        raw = deflated(edited)
    data = bytearray(ticket.read_bytes())
    start = 30 + len(info.filename)
    data[start:start+info.compress_size] = raw
    central = start + len(raw)
    crc = zlib.crc32(edited)
    for p in (14, central+16):
        struct.pack_into("<III", data, p, crc, len(raw), len(edited))
    struct.pack_into("<I", data, len(data)-6, central)
    check(len(data) <= 1000, "Fixture exceeds the format budget")
    output.write_bytes(data)
    with zipfile.ZipFile(output) as z:
        check(z.testzip() is None and z.read(info.filename) == edited, "Bad fixture or CRC")


def test(app):
    print("App SHA-256=" + sha256(app), flush=True)
    with scratch(tempfile.gettempdir()) as root:
        inbox = folder(root, "重复打包")
        src = root / "样本.txt"
        src.write_text("同一份内容。" * 4096, encoding="utf-8")
        ids, lengths = set(), []
        for i in range(1, 25):
            suffix = "" if i == 1 else f" ({i})"
            run(app, "--pack-script", inbox, src)
            ticket = inbox / f"样本{suffix}.zip"
            exe = inbox / f"专属解压器{suffix}.exe"
            record, _ = launcher_info(ticket, exe)
            check(record[:8] == b"EZTKT015", "Expected a compressed launcher pair")
            check(record[-32:].hex() == sha256(exe), "Whole-file digest mismatch")
            ids.add(record[8:24])
            lengths.append(ticket.stat().st_size)
        check(len(ids) == 24 and len(list(inbox.iterdir())) == 48, "Wrong pair count")
        print(f"PASS 24 distinct IDs, exactly 48 files, ZIP min={min(lengths)} B max={max(lengths)} B")
        out = folder(root, "还原")
        run(app, "--recover", exe, "-", out)
        check(sha256(out / src.name) == sha256(src), "Pair discovery failed")
        print("PASS selected matching ZIP among 24 packages")
        bad = root / "校验测试.zip"
        dest = folder(root, "空目录")
        modified_script(ticket, bad)
        run(app, "--recover", exe, bad, dest, reject=True)
        check(not list(dest.iterdir()), "Unexpected output after script mismatch")
        print("PASS changed script with valid DEFLATE and CRC rejected by trusted application")
        with exe.open("rb") as f:
            f.seek(-8, 2)
            offset = int.from_bytes(f.read(8), "little")
        flip(exe, offset)
        run(app, "--recover", exe, ticket, dest, reject=True)
        check(not list(dest.iterdir()), "Unexpected output after data mismatch")
        print("PASS damaged package rejected before publishing data")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("app", type=Path)
    test(p.parse_args().app.resolve(strict=True))
