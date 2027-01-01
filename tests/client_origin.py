"""Measure existing Beta behavior. Never launch a marked file or confirm system prompts."""
from pathlib import Path
import sys
import tempfile

from integration import check, folder, pack, run, scratch, sha256


def probe(app, root, script):
    original = root / "样本 & 数据.txt"
    original.write_bytes("合成数据".encode() * 32768)
    digest = sha256(original)
    inbox, dest = folder(root, "收到"), folder(root, "还原")
    ticket, exe = pack(app, inbox, [original], script=script)
    before = (sha256(ticket), sha256(exe))
    mark = b"[ZoneTransfer]\r\nZoneId=3\r\n"
    for item in (ticket, exe):
        with open(str(item) + ":Zone.Identifier", "xb") as f:
            f.write(mark)
    run(app, "--recover", exe, ticket, dest)
    saved = dest / original.name
    check(sha256(saved) == digest and sha256(original) == digest, "SHA-256 differs")
    check((sha256(ticket), sha256(exe)) == before, "Pair changed")
    for item in (ticket, exe):
        check(Path(str(item) + ":Zone.Identifier").read_bytes() == mark, "Marker changed")
    zone = Path(str(saved) + ":Zone.Identifier")
    inherited = zone.exists() and zone.read_bytes() == mark
    print(f"script format={script}, pair ZoneId=3, ZIP={ticket.stat().st_size}, "
          f"restore SHA-256 verified, output ZoneId=3: {inherited}", flush=True)
    return inherited


if __name__ == "__main__":
    application = Path(sys.argv[1]).resolve(strict=True)
    count = 0
    for _ in range(3):
        for mode in (False, True):
            with scratch(tempfile.gettempdir()) as directory:
                count += probe(application, directory, mode)
    print(f"Data-only restores 6/6, inherited markers {count}/6. No shell launch tested.")
    if count != 6:
        print("::warning::Beta failed to preserve all markers on restored data")
