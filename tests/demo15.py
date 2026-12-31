"""Build an Explorer demonstration that compresses the same CSV as the direct demo."""
import shutil
import tempfile

from integration import check, folder, run, scratch, sha256
from example import demo_args, sample
from launch15 import inspect_frame
from launch14 import exercise, inspect


def verify(app, create):
    with scratch(tempfile.gettempdir()) as root:
        source = root / "脚本还原演示.csv"
        with source.open("xb") as f:
            f.writelines(sample())
        digest = sha256(source)
        demo = folder(root, "脚本演示 " + root.name)
        run(app, "--pack-script", demo, source)
        ticket, exe = demo / source.with_suffix(".zip").name, demo / "专属解压器.exe"
        # Only invoke the newly built member, never files from the export location.
        exercise(root, source, ticket, exe, digest)
        check(set(demo.iterdir()) == {ticket, exe}, "Expected only a ZIP and an EXE")
        inspect(ticket, exe)
        inspect_frame(source, ticket, exe, digest, False)
        out = folder(root, "兼容还原")
        run(app, "--recover", exe, ticket, out)
        check(sha256(out / source.name) == digest, "Restored CSV differs from the generated data")
        if create:
            shutil.copytree(demo, create)
        print(f"PASS recovered {source.name}, bytes={source.stat().st_size:,}, SHA-256={digest}")


if __name__ == "__main__":
    verify(*demo_args("script-demo"))
