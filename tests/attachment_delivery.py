"""Ephemeral Windows runner only. Download the synthetic fixture with the real browser."""
import http.client
import os
from pathlib import Path
import sys
import tempfile
import time
import re
import subprocess
import threading
from urllib.parse import urlsplit
import zipfile
import hashlib

from attachment_desktop import observe, wait_for, zone, shell, find_window, report, window_status
from integration import pack, folder, sha256, check, run
from restricted191 import inspect_pair, open_view
from shell_open import Opened, close
import gui_smoke as gui


def generate():
    root = Path("test-delivery").resolve()
    root.mkdir()
    source = Path("试验数据.txt").resolve()
    with source.open("xb") as f:
        f.write(b"tabular sample\r\n" * 22000)
    app = Path("build/Release/ExtremeZip.exe").resolve(strict=True)
    for mode in ("companion", "script"):
        inbox = folder(root, mode)
        if mode == "companion":
            run(app, "--pack-no-script", inbox, source)
            ticket, exe = inspect_pair(inbox)
        else:
            ticket, exe = pack(app, inbox, [source], script=True)
        check(len(list(inbox.iterdir())) == 2 and ticket.stat().st_size <= 1000, "Pair size")
        print(mode, "ZIP", ticket.stat().st_size, sha256(ticket), "EXE", exe.stat().st_size, sha256(exe))


def received(key="ARTIFACT_HASH"):
    digest = os.environ[key].lower().removeprefix("sha256:")
    for path in (Path.home() / "Downloads").glob("*.zip"):
        if path.stat().st_size < 8 * 1024 * 1024 and sha256(path) == digest:
            return path
    return None


def browser():
    # The bearer token stays on the GitHub API request. Never log the short-lived URL.
    ident = os.environ["ARTIFACT_ID"]
    check(ident.isdecimal() and not received(), "Expected a new artifact")
    api = http.client.HTTPSConnection("api.github.com", timeout=20)
    api.request("GET", f"/repos/cn-wangjianguo/ExtremeZip/actions/artifacts/{ident}/zip",
                headers={"User-Agent": "ExtremeZip-compatibility",
                         "Authorization": "Bearer " + os.environ.pop("GH_READ_TOKEN")})
    response = api.getresponse()
    check(response.status == 302, f"Artifact lookup HTTP {response.status}")
    url = response.getheader("Location")
    api.close()
    parsed = urlsplit(url)
    check(parsed.scheme == "https" and parsed.hostname and parsed.hostname.endswith(
        (".blob.core.windows.net", ".githubusercontent.com", ".github.com")), "Unexpected host")
    try:
        os.startfile(url)
    except OSError:
        raise RuntimeError("Browser could not open the GitHub artifact address") from None
    download = wait_for(received, 75)
    check(download, "Browser did not produce the expected archive")
    time.sleep(4)
    print("Browser artifact digest verified, outer ZIP zone =", zone(download))


def control_app():
    control = Path(os.environ["RUNNER_TEMP"]) / "control/ExtremeZip.exe"
    check(sha256(control) == os.environ["CONTROL_HASH"].lower() and zone(control) == "absent",
          "Expected the trusted build from this run")
    return control


def recover_both(control, dest, case):
    inbox = dest / case
    ticket, = inbox.glob("*.zip")
    exe, = inbox.glob("*.exe")
    check(zone(exe) == 3 and zone(ticket) == 3, "Missing actual Internet mark")
    def fingerprint():
        return [(sha256(p), Path(str(p) + ":Zone.Identifier").read_bytes()) for p in (ticket, exe)]
    before = fingerprint()
    for method in ("cli", "gui"):
        output = folder(dest, method + "-" + case)
        saved = output / "试验数据.txt"
        if method == "cli":
            run(control, "--recover", exe, ticket, output)
        else:
            with open_view(control, ticket) as win:
                win.wait(lambda: Path(win.text(win.control(gui.ZIP))) == ticket and
                         Path(win.text(win.control(gui.DATA_FILE))) == exe, "Auto-pair failed")
                win.set_output(output)
                win.wait(win.idle, "Start unavailable")
                check(not any(output.iterdir()), "Unconfirmed output")
                win.click(gui.START)
                win.wait(lambda: win.idle() and saved.is_file(), "GUI restore failed")
        check(sha256(saved) == hashlib.sha256(b"tabular sample\r\n" * 22000).hexdigest(),
              "Unexpected output SHA-256")
        check(zone(saved) == 3 and fingerprint() == before, "Zone or originals changed")
        print("PASS data-only restore", case, method, "SHA-256 matched, all zones = 3")


def extract(mode, key="ARTIFACT_HASH"):
    path = received(key)
    check(path and zone(path) == 3, "No authentic Internet mark, stopped")
    dest = Path(tempfile.mkdtemp(prefix="ez-receive-")).resolve()
    hashes = {}
    with zipfile.ZipFile(path) as z:
        expected = {f"{d}/{f}" for d in ("companion", "script")
                    for f in ("专属解压器.exe", "试验数据.zip")}
        if mode == "main":
            expected = {"ExtremeZip.exe"}
        check(set(z.namelist()) == expected and len(z.namelist()) == len(expected), "Unexpected members")
        for item in z.infolist():
            check(item.file_size < 4 * 1024 * 1024, "Unexpected size")
            hashes[item.filename] = hashlib.sha256(z.read(item)).hexdigest()
    helper = shell("""
        $s=New-Object -ComObject Shell.Application
        $to=$s.NameSpace($env:EZ_EXTRACT)
        $to.CopyHere($s.NameSpace($env:EZ_DOWNLOAD).Items(),0)
        """, EZ_DOWNLOAD=path, EZ_EXTRACT=dest)
    check(helper.wait(timeout=45) == 0, "Shell extraction did not complete")
    check(wait_for(lambda: all((dest / n).is_file() and sha256(dest / n) == digest
                               for n, digest in hashes.items()), 30), "Extracted hashes differ")
    print("Explorer extracted", len(hashes), "members. SHA-256 verified.")
    return dest, hashes


def marked_app(directory):
    app = directory / "ExtremeZip.exe"
    check(sha256(app) == os.environ["CONTROL_HASH"].lower() and zone(app) == 3,
          "Expected a verified, marked candidate")
    print("Browser delivery, candidate EXE zone =", zone(app), flush=True)
    return app


def combined(dest):
    # As with a drop on the app icon, only the ZIP is passed to the main EXE.
    # Do not launch the received companion or invoke any ZIP member.
    directory, _ = extract("main", "APP_ARCHIVE_HASH")
    app = marked_app(directory)
    for case in ("script", "companion"):
        ticket, = (dest / case).glob("*.zip")
        package, = (dest / case).glob("*.exe")
        def state():
            return [(sha256(p), Path(str(p) + ":Zone.Identifier").read_bytes())
                    for p in (app, ticket, package)]
        check(all(zone(p) == 3 for p in (app, ticket, package)), "Missing original zone")
        before = state()
        folder_out = folder(dest, "combined-" + case)
        saved = folder_out / "试验数据.txt"
        threading.Thread(target=os.startfile, args=(str(app), "open", subprocess.list2cmdline([str(ticket)])),
                         daemon=True).start()
        result = wait_for(lambda: find_window(app), 45)
        if not result:
            report("No verified marked application, stopped. " + window_status())
            return
        handle, path = result
        try:
            process = Opened(handle, path)
            win = gui.Window(process)
            win.wait(lambda: all(gui.item(win.hwnd, i) for i in (gui.ZIP, gui.DATA_FILE, gui.START, gui.CANCEL))
                     and win.idle() and Path(win.text(win.control(gui.ZIP))) == ticket
                     and Path(win.text(win.control(gui.DATA_FILE))) == package, "Wrong selected pair")
            check(gui.visible(win.hwnd) and not any(folder_out.iterdir()), "Expected visible confirmation")
            win.set_output(folder_out)
            win.click(gui.START)
            win.wait(lambda: win.idle() and saved.is_file(), "Restore failed")
            check(sha256(saved) == hashlib.sha256(b"tabular sample\r\n" * 22000).hexdigest()
                  and zone(saved) == 3 and before == state(), "Unexpected digest or source zone")
            check(gui.post(win.own(win.hwnd), gui.WM_CLOSE, 0, 0), "Could not close app")
            check(wait_for(lambda: process.poll() is not None, 15), "Application did not close")
            report(f"{case} | browser app + pair, automatic pairing, SHA-256 and all zones = 3", passed=True)
        finally:
            close(handle)


def receive(mode):
    dest, hashes = extract(mode)
    if mode == "combined":
        combined(dest)
        return
    if mode == "main":
        observe("browser", candidate=marked_app(dest))
        return
    if mode == "data":
        control = control_app()
        for case in ("companion", "script"):
            recover_both(control, dest, case)
        return
    for name in hashes:
        if name.startswith(mode + "/"):
            mark = Path(str(dest / name) + ":Zone.Identifier").read_bytes()
            print(name, "zone bytes", len(mark), "NUL count", mark.count(b"\0"),
                  "trailing NULs", len(mark) - len(mark.rstrip(b"\0")), flush=True)
    try:
        observe(mode, dest / mode)
    finally:
        log = Path(os.environ["LOCALAPPDATA"]) / "ExtremeZip/events.log"
        if log.exists():
            # Include only the known application messages and OS codes. URLs
            # from the attachment source are never logged.
            for line in log.read_text(encoding="utf8").splitlines()[-6:]:
                text = re.sub(r"\[[0-9: -]+\]", "", line)
                text = re.sub(r"[a-zA-Z]:[\\/].*|https?://.*", "", text)
                print("App diagnostic", text[:100])


if __name__ == "__main__":
    check(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted" and
          os.environ.get("GITHUB_REPOSITORY") == "cn-wangjianguo/ExtremeZip",
          "Requires a fresh GitHub-hosted runner")
    mode = sys.argv[1]
    if mode == "generate":
        generate()
    elif mode == "browser":
        browser()
    elif mode == "local":
        started = int(time.time())
        observe("script-local", candidate=control_app())
        # Read-only on this disposable runner. Never publish paths, event text,
        # command lines or identities. An empty channel cannot prove a cause.
        shell(r"""
            $since = [DateTimeOffset]::FromUnixTimeSeconds([long]$env:TRIAL_START).LocalDateTime
            $channels = @{
                'AppLocker/EXE and DLL' = @(8004)
                'AppLocker/MSI and Script' = @(8007,8029)
                'CodeIntegrity/Operational' = @(3033,3077)
                'Windows Defender/Operational' = @(1116,1117,1121,1123)
            }
            foreach ($key in $channels.Keys) {
                $filter = @{LogName="Microsoft-Windows-$key";Id=$channels[$key];StartTime=$since}
                try {
                    $events = @(Get-WinEvent -FilterHashtable $filter -ErrorAction Stop)
                    foreach ($group in ($events | Group-Object Id)) {
                        Write-Host 'Trial events' $key 'ID' $group.Name 'count' $group.Count
                    }
                } catch {
                    if ($_.FullyQualifiedErrorId -like 'NoMatchingEventsFound*') {
                        Write-Host 'Trial events' $key 'none'
                    } else { Write-Host 'Trial events' $key 'unavailable' }
                }
            }
        """, TRIAL_START=started).wait(timeout=20)
    elif mode in ("main", "companion", "script", "data", "combined"):
        receive(mode)
    else:
        raise ValueError("Unknown mode")
