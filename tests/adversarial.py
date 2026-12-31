"""重建外层校验后测试还原器。用法：python tests/adversarial.py <主程序>"""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
from struct import pack, unpack_from
import tempfile
import zipfile
import zlib

from integration import check, folder, pack as make_pair, run, scratch, snapshot


def store(data: bytes) -> bytes:
    """Reproduce the exact STORE representation, including DOS date and flags."""
    name = b"pair.bin"
    fields = pack("<5H3I2H", 20, 0, 0, 0, 33, zlib.crc32(data),
                  len(data), len(data), len(name), 0)
    local = b"PK\x03\x04" + fields + name + data
    central = b"PK\x01\x02\x14\x00" + fields + bytes(14) + name
    end = pack("<I4H2IH", 0x06054B50, 0, 0, 1, 1, len(central), len(local), 0)
    return local + central + end


def read_records(meta: bytes) -> list[tuple[str, bytes]]:
    # Header = magic + pair ID + key + number of entries. The last 32 bytes
    # cover the complete executable. Entries between them are variable sized.
    check(unpack_from("<I", meta, 56)[0] == 2, "Expected two regular files")
    offset = 60
    records = []
    for _ in range(2):
        kind, length = unpack_from("<BI", meta, offset)
        check(kind == 0, "Unexpected directory or changed record format")
        offset += 5
        name = meta[offset:offset + length].decode("utf-8")
        offset += length
        records.append((name, meta[offset:offset + 56]))  # length, IV, SHA-256
        offset += 56
    check(offset + 32 == len(meta), "Unexpected manifest format")
    return records


def fixture(app: Path, root: Path) -> None:
    sources = [root / "one.txt", root / "two.txt"]
    for item in sources:
        # Keep both file records in the original inline raw representation.
        item.write_bytes(item.name.encode())
    archive, exe = make_pair(app, folder(root, "pack"), sources)
    with zipfile.ZipFile(archive) as z:
        meta = z.read("pair.bin")
    check(store(meta) == archive.read_bytes(), "ZIP representation changed")
    records = read_records(meta)
    # Keep the original ciphertext and the program untouched. Only update the
    # footer digest of a private copy. The generated EXE is never executed.
    template = exe.read_bytes()
    check(template[-56:-40] == meta[8:24] and
          template[-40:-8] == sha256(meta[:-32]).digest() and
          meta[-32:] == sha256(template).digest(), "Unexpected pairing format")
    candidate = root / "test.exe"
    ticket = root / "test.zip"

    def rewrite(names: tuple[str, str], bad_hash: bool = False) -> None:
        body = bytearray(meta[:60])
        for name, (_, fields) in zip(names, records):
            encoded = name.encode("utf-8")
            body.extend(pack("<BI", 0, len(encoded)) + encoded + fields)
        if bad_hash:
            body[-1] ^= 1  # Only the second file's expected plaintext digest.
        image = template[:-40] + sha256(body).digest() + template[-8:]
        candidate.write_bytes(image)
        ticket.write_bytes(store(body + sha256(image).digest()))

    # A positive control proves the rewritten pair passes outer validation.
    good = ("first.txt", "第二份.txt")
    rewrite(good)
    target = folder(root, "control")
    run(app, "--recover", candidate, ticket, target)
    for renamed, (original, _) in zip(good, records):
        check((target / renamed).read_bytes() == (root / original).read_bytes(),
              "Rebuilt positive control failed")
    print("PASS rebuilt positive control")

    # Even if relative names were mishandled, both traversal levels and every
    # absolute path below point inside the disposable fixture.
    output = folder(root, "nested/target")
    outside = str(root / "outside.txt")
    cases = [
        ("parent traversal", good[0], r"..\..\outside.txt"),
        ("forward slash traversal", good[0], "../../outside.txt"),
        ("absolute path", good[0], outside),
        ("device path", good[0], "\\\\.\\" + outside),
        ("extended absolute path", good[0], "\\\\?\\" + outside),
        ("reserved DOS name", good[0], "NuL.txt"),
        ("alternate data stream", good[0], "first.txt:hidden"),
        ("embedded NUL", good[0], "short\x00ignored"),
        ("trailing dot", good[0], "name."),
        ("duplicate path", good[0], good[0]),
        ("case collision", good[0], good[0].upper()),
        ("file as parent", good[0], r"first.txt\child.txt"),
        ("bad plaintext SHA-256", *good),
    ]
    for label, first, second in cases:
        rewrite((first, second), bad_hash=(first, second) == good)
        before = snapshot([root])
        run(app, "--recover", candidate, ticket, output, reject=True)
        check(snapshot([root]) == before, f"{label}: changed or leaked files")
        print(f"PASS {label}")
    print(f"{len(cases) + 1} PASS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    args = parser.parse_args()
    with scratch(tempfile.gettempdir()) as directory:
        fixture(args.app.resolve(strict=True), directory)
