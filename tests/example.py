"""Build a fresh CSV demo and verify its own direct GUI reader."""
import argparse
from pathlib import Path
import shutil
import tempfile
import zipfile

from integration import check, folder, run, scratch, sha256
from shell_open import open_and_restore


def sample():
    yield b"\xef\xbb\xbf" + "序号,编号,城市,星期,温度,湿度,说明\r\n".encode()
    cities = ["成都", "杭州", "深圳", "武汉", "西安", "南京", "上海"]
    for i in range(100000):
        row = (f"{i+1},S-{i%37:02},{cities[i%7]},星期{'一二三四五六日'[(i//24)%7]},"
               f"{(i//3)%36},{40+(i//13)%60},极限无损压缩 1.9 示例数据\r\n")
        yield row.encode()


def demo_args(default_name):
    project = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description="Create and verify a new synthetic demo pair")
    parser.add_argument("--app", type=Path, default=project/"build"/"Release"/"ExtremeZip.exe")
    parser.add_argument("--create", type=Path, nargs="?", const=project/"out"/default_name,
                        help="Optionally copy the verified pair to a new directory")
    args = parser.parse_args()
    if args.create and args.create.exists():
        parser.error("Choose a new output directory")
    return args.app.resolve(strict=True), args.create


def verify(app: Path, create: Path | None):
    with scratch(tempfile.gettempdir()) as tmp:
        original = tmp/"模拟观测记录.csv"
        with original.open("xb") as f:
            for row in sample():
                f.write(row)
        demo = folder(tmp, "普通示例")
        run(app,"--pack",demo,original)
        restored = folder(tmp,"还原")
        exe = demo/"专属解压器.exe"
        ticket = demo/original.with_suffix(".zip").name
        check(set(demo.iterdir())=={exe,ticket},"Unexpected delivery contents")
        check(exe.stat().st_size + ticket.stat().st_size < original.stat().st_size,
              "Example did not shrink")
        check(ticket.stat().st_size <= 1000, "Example ZIP too large")
        with zipfile.ZipFile(ticket) as z:
            meta = z.read("pair.bin")
            check(meta[60]==2 and sha256(exe) == meta[-32:].hex(), "Invalid demo pair")
        open_and_restore(exe,ticket,restored,original.name)
        check(sha256(restored/original.name)==sha256(original),"Example differs from generated CSV")
        if create:
            shutil.copytree(demo,create)
        print(f"PASS CSV direct GUI restore, original={original.stat().st_size:,}, "
              f"ZIP={ticket.stat().st_size:,}, EXE={exe.stat().st_size:,}, SHA-256={sha256(original)}")


if __name__=="__main__":
    verify(*demo_args("direct-demo"))
