"""Cross-check --explain against actual per-file methods and lossless recovery.

Only the trusted application is invoked. The script ZIP and delivery EXE are
parsed as data, including the keyless manifest in the compressed script format.
"""
import argparse
import json
from pathlib import Path
import random
import struct
import subprocess
import tempfile
import zipfile

from integration import MiB, check, folder, launcher_info, make_avi, make_png, run, scratch, sha256, snapshot


def storage_methods(ticket, exe, script):
    if script:
        record, _ = launcher_info(ticket, exe)
        check(record[:8] == b"EZTKT015", "Missing compressed script format")
        length = int.from_bytes(record[56:64], "little")
        check(4 <= length <= MiB, "Unexpected test manifest length")
        with zipfile.ZipFile(exe) as z:
            start = z.getinfo("Restore.exe").header_offset - length
        with exe.open("rb") as f:
            f.seek(start)
            body = f.read(length)
    else:
        with zipfile.ZipFile(ticket) as z:
            record = z.read("pair.bin")
        check(record[:8] == b"EZINDEX1", "Expected inline record for one file")
        body = record[56:-32]
    check(sha256(exe) == record[-32:].hex(), "Bad EXE SHA-256")
    count, = struct.unpack_from("<I", body)
    methods = {}
    pos = 4
    for _ in range(count):
        method, n = struct.unpack_from("<BI", body, pos)
        pos += 5
        # All fixture paths are short enough for UTF-8 metadata.
        name = body[pos:pos+n].decode("utf8").replace("\\", "/")
        pos += n
        size, = struct.unpack_from("<Q", body, pos)
        if method == 2:
            encoded, = struct.unpack_from("<Q", body, pos+8)
            check(0 < encoded < size, f"No frame savings for {name}")
            pos += 8
        check(method in (0, 1, 2), f"Unexpected method {method}")
        if method != 1:
            methods[name] = "zstd" if method == 2 else "store"
        pos += 56
    check(pos == len(body), "Incorrect manifest length")
    return methods


def exercise(app, root, inputs, label, *options, script=False):
    expected = snapshot(inputs)
    sources = {item.name: item for item in inputs}
    inbox = folder(root, label)
    command = [app, "--pack-script" if script else "--pack", "--explain", *options, inbox, *inputs]
    result = subprocess.run(command, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
                            timeout=180)
    log = result.stderr.decode("utf8")
    check(result.returncode == 0, f"Packing failed for {label}: {log}")
    ticket, = inbox.glob("*.zip")
    exe = inbox/"专属解压器.exe"
    check(set(inbox.iterdir()) == {ticket, exe} and 0 < ticket.stat().st_size <= 1000,
          "Expected exactly two files and ZIP within 1,000 bytes")
    with zipfile.ZipFile(ticket) as z:
        check(z.testzip() is None, "ZIP CRC failure")
    methods = storage_methods(ticket, exe, script)
    plans = {}
    for line in log.splitlines():
        if not line.startswith("EZPLAN "):
            continue
        plan = json.loads(line[len("EZPLAN "):])
        name = plan["path"].replace("\\", "/")
        check(name not in plans and name in methods, f"Unexpected or duplicate plan {name}")
        check(plan["action"] == methods[name], f"Plan differs from stored method for {name}")
        check(type(plan["level"]) is int and 0 <= plan["level"] <= 19, f"Bad level {name}")
        check(type(plan["threads"]) is int and 1 <= plan["threads"] <= 16, f"Bad threads {name}")
        check(type(plan["sample"]) is int and 0 <= plan["sample"] <= min(640*1024,plan["original"]),
              f"Bad sample {name}")
        parts = Path(name).parts
        size = sources[parts[0]].joinpath(*parts[1:]).stat().st_size
        check(plan["original"] == size, f"Reported original length differs for {name}")
        if plan["level"] == 0 or size <= 4 * MiB:
            check(plan["threads"] == 1, f"Unexpected per-file worker count for {name}")
        if plan["action"] == "zstd":
            check(plan["level"] > 0, f"Missing selected level for {name}")
        plans[name] = plan
        print(f"  {name}: {plan['type']} {plan['action']} L{plan['level']} "
              f"T{plan['threads']} batch={plan['batch']} sample={plan['sample']} "
              f"reason={plan['reason']} stored={plan['stored']}/{plan['original']}", flush=True)
    check(set(plans) == {k for k, v in expected.items() if v != "<dir>"},
          f"Expected one plan per source file: {log}")
    out = folder(root, label+"-out")
    run(app, "--recover", exe, "-", out)
    check(snapshot(list(out.iterdir())) == expected == snapshot(inputs),
          "Source changed or recovered file names, directories or SHA-256 differ")
    check(set(inbox.iterdir()) == {ticket, exe}, "Unexpected output in delivery directory")
    print(f"PASS {label}, {len(plans)} plans match manifest, ZIP={ticket.stat().st_size} B, "
          f"EXE={exe.stat().st_size:,} B, SHA-256 verified", flush=True)
    return plans


def test(app, root):
    print(f"App SHA-256={sha256(app)}", flush=True)
    rng = random.Random(1701)
    group = folder(root, "测试 资料")
    sub = folder(group, "嵌套")
    folder(sub, "空目录")
    text = root/"无扩展名"
    with text.open("xb") as f:
        for i in range(100000):
            f.write(f"event={i:06d} sensor={i % 11} city=Shanghai temperature={i % 27}\r\n".encode())
    fake = group/"其实是文本.zip"
    fake.write_bytes("这是一份可压缩的中文文本，不能只根据后缀判断。\r\n".encode()*10000)
    png = sub/"实际图片.txt"
    png.write_bytes(make_png())
    avi = sub/"实际视频.dat"
    avi.write_bytes(make_avi())
    real_zip = group/"实际压缩包.bin"
    with zipfile.ZipFile(real_zip, "x", zipfile.ZIP_DEFLATED) as z:
        with z.open("inside.dat", "w") as member:
            for _ in range(2):
                member.write(rng.randbytes(MiB))
    stored_zip = group/"可压缩的容器.bin"
    with zipfile.ZipFile(stored_zip, "x", zipfile.ZIP_STORED) as z:
        z.writestr("notes.txt", b"plaintext for compression\n"*20000)
    utf16 = sub/"记录.dat"
    utf16.write_bytes("工业传感器记录\r\n".encode("utf-16") + "噪声 30 dB\r\n".encode("utf-16-le")*900)
    (sub/"空白.jpg").touch()
    (sub/"随机.dat").write_bytes(rng.randbytes(MiB + 37))
    late = group/"混合数据.bin"
    with late.open("xb") as f:
        f.write(rng.randbytes(MiB))
        for _ in range(5):
            f.write(b"X"*MiB)
    wide = group/"远距离重复"
    with wide.open("xb") as out:
        block = rng.randbytes(MiB)
        for _ in range(10):
            out.write(block)

    plans = exercise(app, root, [group, text], "智能混合", script=True)
    for file, kind in ((text, "text"), (fake, "text"), (real_zip, "zip"), (png, "png"),
                       (stored_zip, "zip"), (utf16, "text"), (avi, "avi"),
                       (sub/"空白.jpg", "empty")):
        name = file.relative_to(root).as_posix()
        check(plans[name]["type"] == kind, f"Incorrect type for {name}")
    for file in (text, fake, late, stored_zip, utf16, avi, wide):
        p = plans[file.relative_to(root).as_posix()]
        check(p["action"] == "zstd" and p["sample"] > 0, f"Missed compressible input: {file.name}")
    skipped = plans[real_zip.relative_to(root).as_posix()]
    check(skipped["action"] == "store" and skipped["reason"] == "packed-samples"
          and skipped["level"] == 0, "Expected to skip full DEFLATE ZIP recompression")
    check(plans[utf16.relative_to(root).as_posix()]["level"] == 6,
          "Expected small text to use synchronous level 6")
    check(plans[late.relative_to(root).as_posix()]["threads"] <= 2, "Excess jobs for 6 MiB")
    broad = plans[wide.relative_to(root).as_posix()]
    check(broad["sample"] == 640*1024 and broad["level"] == 3
          and broad["stored"] < 2*MiB and broad["threads"] <= 3,
          "Unexpected sampling budget, worker count or long-distance match result")
    check(plans[fake.relative_to(root).as_posix()]["sample"] < fake.stat().st_size//10,
          "Excessive sampling for a sub-MiB file")
    print("PASS file signatures, Unicode content, misleading or missing extensions and mixed data")

    auto = exercise(app, root, [text], "自动单线程", "--threads", "1")[text.name]
    check(auto["threads"] == 1 and auto["action"] == "zstd", "Automatic mode ignored thread cap")
    manual = exercise(app, root, [text], "手动覆盖", "--level", "9", "--threads", "1")[text.name]
    check(manual["level"] == 9 and manual["threads"] == 1 and manual["action"] == "zstd",
          "Manual overrides not honored")
    print("PASS smart mode with thread cap and explicit level/thread override")
    full = exercise(app, root, [real_zip], "手动全量试压", "--level", "3")[real_zip.name]
    check(full["type"] == "zip" and full["reason"] == "manual" and full["level"] == 3
          and full["action"] == "store", "Manual level did not override sample shortcut")
    print("PASS manual full trial for a DEFLATE container, stored without expansion")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    args = parser.parse_args()
    with scratch(tempfile.gettempdir()) as tmp:
        test(args.app.resolve(strict=True), tmp)
