"""Force a real sharing conflict at the first script read, then restore the file.

Explorer is used only for discovery in this test. To observe 'Retry' we run
the unmodified trusted, freshly generated member in cmd with stdout piped.
The ordinary launch14/15 and stress19 tests invoke the member in Explorer.
"""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile
from threading import Event, Thread
import time
import zipfile

import gui_smoke as g
from integration import check, folder, run, scratch, sha256
from launch14 import OPEN, existing_readers, inspect, locate, same_pair
from precheck18 import exclusive
from shell_open import Opened, close, wait_for


def test(app):
    print(f"App SHA-256={sha256(app)}", flush=True)
    system = Path(os.environ["SystemRoot"]) / "System32"
    with scratch(tempfile.gettempdir()) as root:
        src = root / "短时占用.txt"
        src.write_bytes("收到后先核对文件再还原。\r\n".encode() * 10000)
        digest = sha256(src)
        dest = folder(root, "还原")
        # The compact variant omits the optional console status. Only use a
        # pair with the notice so the test can release the lock deterministically.
        for n in range(16):
            inbox = folder(root, f"临时接收 {n}")
            run(app, "--pack-script", inbox, src)
            ticket, exe = inbox / "短时占用.zip", inbox / "专属解压器.exe"
            with zipfile.ZipFile(ticket) as z:
                name, = z.namelist()
                script = z.read(name)
            if b"'Retry';" in script:
                break
        else:
            raise AssertionError("No status-bearing launcher for this build")
        entry, reader = inspect(ticket, exe)
        check(entry == name and b".Item(--$i)" in script, "Unexpected discovery code")
        (root / entry).write_bytes(script)
        ready, done = root / "ready", root / "done"
        helper = OPEN.replace("$entry.InvokeVerb()", "[IO.File]::WriteAllText($env:EZ_READY,'1')")
        helper = helper.replace("invoking default Open on the one member", "waiting for locked test")
        check("InvokeVerb" not in helper, "Unexpected member invocation")
        explorer = subprocess.Popen([system / "WindowsPowerShell/v1.0/powershell.exe",
                                     "-NoProfile", "-Command", helper],
                                    env=dict(os.environ, EZ_ENTRY=name, EZ_INBOX=str(inbox),
                                             EZ_PAIR=str(ticket), EZ_DONE=str(done), EZ_READY=str(ready)),
                                    creationflags=subprocess.CREATE_NO_WINDOW)
        h = shell = win = None
        try:
            end = time.monotonic() + 45
            while not ready.exists() and time.monotonic() < end and explorer.poll() is None:
                time.sleep(.1)
            check(ready.exists(), "Explorer did not open the fresh ZIP")
            ignored = existing_readers()
            env = dict(os.environ)
            env.pop("PSMODULEPATH", None)
            retried = Event()
            messages = []

            def watch():
                for line in shell.stdout:
                    messages.append(line.strip())
                    if line.strip() == b"Retry":
                        retried.set()

            with exclusive(exe):
                shell = subprocess.Popen([system / "cmd.exe", "/d", "/c", entry], cwd=root, env=env,
                                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                         stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
                observer = Thread(target=watch, daemon=True)
                observer.start()
                check(retried.wait(30), f"Missing first read conflict notice {messages!r}")
            print("PASS first read actually failed while locked. Released on Retry.", flush=True)
            end = time.monotonic() + 30
            while time.monotonic() < end and shell.poll() is None:
                h, tool = locate(reader, ignored, (exe, ticket))
                if h:
                    break
                time.sleep(.1)
            check(h is not None, f"Reader did not recover after release {messages!r}")
            win = g.Window(Opened(h, tool))
            win.wait(lambda: win.idle() and same_pair(win, exe, ticket), "Reader not ready", 15)
            check("开始还原" in win.text(win.control(g.START)) and not any(dest.iterdir()),
                  "Precheck failed or automatic output")
            win.set_output(dest)
            win.click(g.START)
            win.wait(lambda: win.idle() and (dest / src.name).is_file(), "Restore failed", 30)
            check(sha256(dest / src.name) == digest == sha256(src), "Hash mismatch")
            check(g.post(win.own(win.hwnd), g.WM_CLOSE, 0, 0), "Close failed")
            check(wait_for(h, 15000) == 0 and win.process.poll() == 0, "Reader did not close")
            check(shell.wait(timeout=15) == 0, "Script did not close")
            observer.join(5)
            check(messages.count(b"Retry") == 1 and not tool.exists(), "Retry count or cleanup")
            check(set(inbox.iterdir()) == {ticket, exe}, "Delivery changed")
            print(f"PASS one retry, manually confirmed restore, two original files, SHA-256={digest}")
        finally:
            done.touch()
            if win and win.hwnd and win.process.poll() is None and g.pid(win.hwnd) == win.process.pid:
                g.post(win.hwnd, g.WM_CLOSE, 0, 0)
                wait_for(h, 10000)
            if h:
                close(h)
            check(explorer.wait(timeout=20) == 0, "Explorer cleanup failed")
            if shell is not None:
                shell.wait(timeout=20)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    test(parser.parse_args().app.resolve(strict=True))
