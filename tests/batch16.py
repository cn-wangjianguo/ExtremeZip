"""Exercise small-file workers, cache rollover, and a nested mixed archive."""
import argparse
import os
from pathlib import Path
import tempfile
from integration import MiB, check, folder, launcher_info, run, scratch, sha256, snapshot


def test(app, reader):
    print(f"Pack app={sha256(app)}, recovery app={sha256(reader)}", flush=True)
    with scratch(tempfile.gettempdir()) as root:
        group = folder(root, "多线程批次")
        folder(group, "空目录")
        for i in range(26):
            # 78 MiB of independent random data alone exceeds the 64 MiB
            # retained-frame budget. Each input still benefits from compression.
            with (group/f"档案-{i:03}.bin").open("xb") as f:
                for _ in range(3):
                    f.write(os.urandom(MiB))
                f.write(bytes([i])*MiB)
        tiny = folder(group, "小文件")
        for i in range(521):
            (tiny/f"项目-{i:03}.txt").write_bytes(("样本"*i).encode("utf8"))
        with (group/"大文件.bin").open("xb") as f:
            for _ in range(12):
                f.write(b"y"*MiB)
        before = snapshot([group])
        out = folder(root,"两件套")
        run(app,"--pack-script","--level","3","--threads","4",out,group)
        ticket, exe = out/"多线程批次.zip", out/"专属解压器.exe"
        check(set(out.iterdir())=={ticket,exe},"Unexpected published files")
        record, _ = launcher_info(ticket, exe)
        check(record[:8]==b"EZTKT015" and record[-32:].hex()==sha256(exe),"Invalid 1.5 pairing")
        check(exe.stat().st_size > 64*MiB, "Cache limit not exercised")
        target = folder(root, "还原")
        run(reader,"--recover",exe,"-",target)
        check(snapshot(list(target.iterdir()))==before==snapshot([group]),
              "Directory or SHA-256 mismatch")
        print(f"PASS --pack-script L3/T4, {len(before)} entries, ZIP={ticket.stat().st_size} B, "
              f"EXE={exe.stat().st_size:,} B, multiple batches and cache rollover, all SHA-256 OK")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("--reader", type=Path)
    args=parser.parse_args()
    test(args.app.resolve(strict=True),(args.reader or args.app).resolve(strict=True))
