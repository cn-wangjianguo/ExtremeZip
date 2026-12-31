"""Run this build's original launcher against a damaged copy of its reader.

Open the synthetic ZIP in Explorer for discovery. Run its unmodified .cmd under
cmd in the scratch directory to capture stderr and send a newline to 'pause'.
This test never runs a supplied archive, a modified script, or restored files.
"""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile
import time
import zipfile
from integration import check, flip, folder, run, scratch, sha256
from launch14 import inspect, OPEN


def test(app):
    system = Path(os.environ["SystemRoot"]) / "System32"
    print("App SHA-256=" + sha256(app), flush=True)
    with scratch(tempfile.gettempdir()) as root:
        inbox = folder(root, "测试接收区 " + root.name)
        src = root / "原件.txt"
        src.write_text("请验证工具完整性。", encoding="utf8")
        run(app, "--pack-script", inbox, src)
        ticket, exe = inbox / "原件.zip", inbox / "专属解压器.exe"
        name, _ = inspect(ticket, exe)
        with zipfile.ZipFile(ticket) as z:
            (root / name).write_bytes(z.read(name))
        flip(exe, 0)
        ready, done = root / "ready", root / "done"
        command = OPEN.replace("invoking default Open on the one member", "waiting for corruption check")
        command = command.replace("$entry.InvokeVerb()", "[IO.File]::WriteAllText($env:EZ_READY,'1')")
        check("InvokeVerb" not in command, "Unexpected Explorer helper")
        helper = subprocess.Popen([system / "WindowsPowerShell/v1.0/powershell.exe",
                                   "-NoProfile", "-Command", command],
                                  env=dict(os.environ, EZ_ENTRY=name, EZ_INBOX=str(inbox),
                                           EZ_READY=str(ready), EZ_DONE=str(done), EZ_PAIR=str(ticket)),
                                  creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            until = time.monotonic() + 40
            while time.monotonic() < until and not ready.exists() and helper.poll() is None:
                time.sleep(.1)
            check(ready.exists(), "Could not open the test ZIP")
            staging = folder(root, "tmp")
            # A Python process hosted by pwsh 7 inherits that version's modules.
            # Use Windows PowerShell's own module discovery as Explorer does.
            env = dict(os.environ, TEMP=str(staging), TMP=str(staging))
            env.pop("PSMODULEPATH", None)
            result = subprocess.run([system / "cmd.exe", "/d", "/c", name], cwd=root,
                                    env=env,
                                    capture_output=True, input=b"\r\n", timeout=25,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
            check(b"SHA256" in result.stderr, f"Expected reader hash rejection: {result.stderr!r}")
            check(not list(staging.glob("ExtremeZip-*.exe")), "Unexpected temporary program left behind")
            check(set(inbox.iterdir()) == {ticket, exe}, "Delivery contents changed")
            print("PASS one flipped byte in reader prefix rejected at SHA256 check before launch")
        finally:
            done.touch()
            check(helper.wait(timeout=15) == 0, "Explorer cleanup failed")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("app", type=Path)
    test(p.parse_args().app.resolve(strict=True))
