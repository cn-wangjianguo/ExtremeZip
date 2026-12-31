"""Drive native input, free-space and cancellation checks on generated fixtures."""
from pathlib import Path
import subprocess
import sys
import tempfile
from integration import MiB, folder, pack, scratch, check, sha256

if __name__ == "__main__":
    app, native = [Path(x).resolve(strict=True) for x in sys.argv[1:]]
    with scratch(tempfile.gettempdir()) as root:
        src = root / "拖入 数据.bin"
        with src.open("wb") as stream:
            # Keep this file outside the <=4 MiB batch so the native change
            # fixture can edit its first source between two distinct trials.
            for i in range(12):
                stream.write(bytes([i]) * MiB)
        tree = folder(root, "空目录")
        out = folder(root, "目标")
        expected = sha256(src)
        archive, exe = pack(app, folder(root, "pack"), [src, tree])
        result = subprocess.run([native, src, tree, exe, archive, out], capture_output=True,
                                creationflags=subprocess.CREATE_NO_WINDOW, timeout=60)
        print((result.stdout + result.stderr).decode("utf-8", "replace"), end="")
        result.check_returncode()
        check(not list(out.iterdir()) and sha256(src) == expected, "Cleanup or source check failed")
