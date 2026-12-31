"""Check CLI settings and data round trips. These fixtures do not measure concurrency."""
import argparse
from pathlib import Path
import random
import struct
import tempfile
import zipfile

from integration import check, folder, launcher_info, pack, run, scratch, sha256, snapshot


def verify(app, work, src, expected, label, options, script=False):
    inbox = folder(work, label)
    if options:
        run(app, "--pack-script" if script else "--pack", *options, inbox, src)
        ticket, = inbox.glob("*.zip")
        exe = inbox / "专属解压器.exe"
    else:
        ticket, exe = pack(app, inbox, [src])
    check(set(inbox.iterdir()) == {ticket, exe}, "Unexpected delivery files")
    check(0 < ticket.stat().st_size <= 1000, "ZIP exceeds 1,000 bytes")
    if script:
        record, _ = launcher_info(ticket, exe)
        check(record[:8] == b"EZTKT015", "Expected the 1.5 compressed launcher format")
    else:
        with zipfile.ZipFile(ticket) as z:
            check(z.namelist() == ["pair.bin"], "Unexpected ZIP members")
            record = z.read("pair.bin")
        check(record[:8] == b"EZINDEX1", "Expected inline record")
    check(sha256(exe) == record[-32:].hex(), "Whole EXE hash mismatch")
    output = folder(work, label + "-out")
    run(app, "--recover", exe, "-", output)
    check(snapshot(list(output.iterdir())) == expected, "Restored content differs")
    check(snapshot([src]) == expected, "Source modified")
    check(set(inbox.iterdir()) == {ticket, exe}, "Delivery directory changed")
    print(f"PASS {label}, ZIP={ticket.stat().st_size} B, EXE={exe.stat().st_size:,} B, "
          "names and SHA-256 verified", flush=True)
    return record


def test(app, root):
    tree = folder(root, "混合 目录")
    folder(tree, "空目录")
    subdir = folder(tree, "分组")
    (subdir / "零字节.bin").touch()
    (subdir / "随机.dat").write_bytes(random.Random(16).randbytes(256 * 1024 + 13))
    src = tree / "数据.csv"
    with src.open("xb") as f:
        for i in range(48000):
            f.write(f"{i},地区{i % 13},观测站{i % 37},温度{(i // 11) % 39},湿度{i % 71}\r\n".encode())
    print(f"App SHA-256={sha256(app)}, CSV={src.stat().st_size:,} B", flush=True)
    expected = snapshot([src])
    lengths = {}
    cases = [
        ("default", ()),
        ("smart-auto", ("--level", "auto", "--threads", "0")),
        ("L1-T1", ("--level", "1", "--threads", "1")),
        ("L3-auto", ("--level", "3", "--threads", "0")),
        ("L3-T1", ("--level", "3", "--threads", "1")),
        ("L3-T4", ("--level", "3", "--threads", "4")),
        ("L6-T16", ("--level", "6", "--threads", "16")),
        ("L9-auto", ("--level", "9", "--threads", "0")),
        ("L15-T2", ("--level", "15", "--threads", "2")),
        ("L19-T1", ("--level", "19", "--threads", "1")),
    ]
    for label, options in cases:
        record = verify(app, root, src, expected, label, options)
        count, kind, name_bytes = struct.unpack_from("<IBI", record, 56)
        check((count, kind) == (1, 2) and record[65:65+name_bytes] == src.name.encode(),
              "Expected one Zstandard entry")
        size, frame = struct.unpack_from("<QQ", record, 65 + name_bytes)
        check(size == src.stat().st_size and 0 < frame < size, "Bad compressed length")
        lengths[label] = frame
    check(lengths["default"] == lengths["smart-auto"], "Default differs from explicit smart mode")
    check(len({lengths[k] for k in ("L1-T1", "L3-T1", "L19-T1")}) > 1,
          "All serial compression levels produced the same length")
    print(f"PASS level-sensitive frame sizes (bytes): {lengths}", flush=True)

    mixed = snapshot([tree])
    for threads in ("1", "4"):
        verify(app, root, tree, mixed, "mixed-script-L6-T" + threads,
               ("--level", "6", "--threads", threads), script=True)

    rejected = folder(root, "拒绝")
    invalid = [
        ("--level", "0"), ("--level", "20"), ("--level", "3x"),
        ("--level", "4294967299"), ("--threads", "-1"), ("--threads", "17"),
        ("--threads", "1.5"), ("--threads", "4294967297"),
    ]
    for flag, value in invalid:
        run(app, "--pack", flag, value, rejected, src, reject=True)
        check(not list(rejected.iterdir()), f"Partial output after {flag} {value}")
    check(snapshot([tree]) == mixed, "Invalid options changed input")
    print(f"PASS {len(invalid)} invalid options rejected, no output left behind", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    args = parser.parse_args()
    with scratch(tempfile.gettempdir()) as tmp:
        test(args.app.resolve(strict=True), tmp)
