"""NTFS attachment-origin tests. Only the trusted build runs, never the marked inputs."""
from __future__ import annotations

import argparse
from pathlib import Path
import tempfile

from integration import check, folder, pack, run, scratch, sha256, snapshot


def stream(file: Path) -> Path:
    return Path(str(file) + ":Zone.Identifier")


def read_zone(file: Path) -> bytes | None:
    try:
        return stream(file).read_bytes()
    except FileNotFoundError:
        return None


def minimal(zone: int) -> bytes:
    return f"[ZoneTransfer]\r\nZoneId={zone}\r\n".encode("ascii")


def mark_fixture(file: Path, mark: bytes | None) -> None:
    if mark is not None:
        with stream(file).open("xb") as target:
            target.write(mark)
    check(read_zone(file) == mark, "Test directory must support named streams")


def verify(app: Path, root: Path) -> None:
    source = folder(root, "样本 资料")
    nested = folder(source, "层次 & 空格")
    (source / "空白.txt").touch()
    (nested / "data.bin").write_bytes(bytes(range(256)) * 1024)
    expected = snapshot([source])
    internet = minimal(3) + b"HostUrl=https://example.invalid/synthetic?private=1\r\n"
    restricted = minimal(4)
    cases = [
        # label, force script format, ZIP mark, EXE mark, expected zone (-1 rejects)
        ("local", False, None, None, 0),
        ("intranet", True, minimal(1), minimal(2), 0),
        ("zip-only", False, internet, None, 3),
        ("exe-only", True, None, internet, 3),
        ("both", True, internet, internet, 3),
        ("explorer", False, internet + b"\0", internet + b"\0", 3),
        ("explorer-mixed", True, restricted + b"\0", internet + b"\0", 4),
        ("utf16-terminated", True, None, "[ZoneTransfer]\r\nZoneId=3\r\n\0".encode("utf-16"), 3),
        ("embedded-nul", False, internet + b"\0ZoneId=4", None, -1),
        ("repeated-nul", True, None, internet + b"\0\0", -1),
        ("restricted-zip", True, restricted, internet, 4),
        ("restricted-exe", False, internet, restricted, 4),
        ("utf16", False, "[ZoneTransfer]\nZoneId=3\n".encode("utf-16"), None, 3),
        ("mixed-keys", True, None, b"\xef\xbb\xbf [ZoneTransfer]\r\n ZoneID = 4 \r\nZoneId=1\n", 4),
        ("malformed", False, b"[ZoneTransfer]\nZoneId=9\n", internet, -1),
        ("missing-zone", True, internet, b"[Unexpected]\nZoneId=3\n", -1),
        ("empty", False, b"", None, -1),
        ("oversized", True, None, restricted + b"X" * 65536, -1),
    ]
    for label, script, zm, em, zone in cases:
        case = folder(root, label)
        inbox, out = folder(case, "接收"), folder(case, "还原")
        ticket, exe = pack(app, inbox, [source], script=script)
        mark_fixture(ticket, zm)
        mark_fixture(exe, em)
        before = (sha256(ticket), sha256(exe))
        run(app, "--recover", exe, ticket, out, reject=zone < 0)
        check((sha256(ticket), sha256(exe)) == before and
              (read_zone(ticket), read_zone(exe)) == (zm, em), f"{label}: pair changed")
        if zone < 0:
            check(not list(out.iterdir()), f"{label}: partial output")
        else:
            check(snapshot(list(out.iterdir())) == expected, f"{label}: bad tree or SHA-256")
            for saved in out.rglob("*"):
                if saved.is_file():
                    check(read_zone(saved) == (minimal(zone) if zone else None),
                          f"{label}: lost zone or exposed download metadata")
        print(f"PASS {label} (synthetic zone, data-only restore)", flush=True)
    check(snapshot([source]) == expected, "Input tree changed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    args = parser.parse_args()
    with scratch(tempfile.gettempdir()) as directory:
        verify(args.app.resolve(strict=True), directory)
