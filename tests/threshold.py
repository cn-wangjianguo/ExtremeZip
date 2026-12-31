"""Test the first input size whose classic EXE would reach 4 GiB.

Verify the 1.4 ticket's keyless index length and ZIP64 reader. Recovery uses
Windows tar and the extracted reader GUI. The ZIP script is never launched.
"""
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile

import gui_smoke as gui
from integration import MiB, GiB, check, folder, pack, scratch, sha256, extract_compact_tool, launcher_info


def test(app: Path, capture=None):
    with scratch(tempfile.gettempdir()) as tmp:
        check(shutil.disk_usage(tmp).free > 13 * GiB, "Need at least 13 GiB temporary space")
        # Derive the actual stub size from the current build, without relying
        # on a particular toolchain, product version or resource size.
        empty = tmp / "empty.dat"
        empty.touch()
        _, reference = pack(app, folder(tmp, "参考"), [empty])
        with reference.open("rb") as f:
            f.seek(-8, os.SEEK_END)
            stub, = struct.unpack("<Q",f.read(8))
        check(1024 < stub <= 4 * MiB and stub % 16 == 0, "Invalid stub length")
        # A full final AES block requires 16 bytes of padding.
        length = 4 * GiB - stub - 64 - 16
        data = tmp / "边界样本.bin"
        print(f"Classic calculation: {length:,} + 16 padding + {stub:,} stub + 64 footer = 4 GiB", flush=True)
        with data.open("wb") as stream:
            remaining = length
            while remaining:
                n = min(MiB, remaining)
                stream.write(os.urandom(n))
                remaining -= n
        expected = sha256(data)
        inbox = folder(tmp, "接收")
        ticket, exe = pack(app, inbox, [data])
        body = 4 + 61 + len(data.name.encode("utf-8"))
        record, _ = launcher_info(ticket, exe)
        check(int.from_bytes(record[56:64], "little") == body, "Unexpected index length")
        check(exe.stat().st_size == 4 * GiB - 64 + body + stub + 272, "Unexpected total size")
        print(f"EXE = {exe.stat().st_size:,}, ZIP = {ticket.stat().st_size:,}", flush=True)
        reader = extract_compact_tool(ticket,exe)
        dst = folder(tmp, "还原")
        gui.recover_auto(reader,ticket,exe,dst,1800,capture)
        result = dst/data.name
        check(result.stat().st_size==length and sha256(result)==expected,"SHA-256 mismatch")
        print(f"PASS 4 GiB transition, 1.4 ticket + tar + GUI recovery, SHA-256 = {expected}",flush=True)


if __name__ == "__main__":
    test(Path(sys.argv[1]).resolve(strict=True))
