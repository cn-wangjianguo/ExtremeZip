"""Evidence only, on fresh GitHub-hosted Windows clients. Never answer security UI."""
from __future__ import annotations

import ctypes as c
from ctypes import wintypes as w
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile

import gui_smoke as g
import launch14 as launcher
from integration import check, folder, pack, sha256
from shell_open import Opened, close


ARCHIVE = "ExtremeZip-v1.9.0-beta-windows-x64.zip"
URL = "https://github.com/cn-wangjianguo/ExtremeZip/releases/download/v1.9.0-beta/" + ARCHIVE
ZIP_HASH = "23bd63e460181bcd76a82f8e50a7460f3335f03113abee203015c34ebe542320"
APP_HASH = "0ae908793bf8a13c50774b7a9051da1de7ce4cda5d305220d268d0ff1ec10e1c"
MEMBER = "ExtremeZip-v1.9.0-beta/ExtremeZip.exe"
SHELL = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"


def zone(path):
    try:
        lines = Path(str(path) + ":Zone.Identifier").read_bytes().lower().splitlines()
        return next((n for n in range(5) if f"zoneid={n}".encode() in lines), "unknown")
    except FileNotFoundError:
        return "absent"


def wait_for(test, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if value := test():
            return value
        time.sleep(0.35)
    return None


def report(value, passed=False):
    message = f"{sys.argv[1]} | {value}"
    print("OBSERVATION " + message, flush=True)
    if not passed:
        print("::warning::" + message, flush=True)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf8") as log:
        print(message, file=log)


def window_status():
    # Report only the presence of known security surfaces. Never activate them.
    flags = set()
    title = g.api("GetWindowTextW", c.c_int, w.HWND, w.LPWSTR, c.c_int)

    @g.callback
    def inspect(hwnd, _):
        if g.visible(hwnd):
            text = c.create_unicode_buffer(256)
            title(hwnd, text, len(text))
            for label in ("security warning", "smartscreen", "compressed (zipped)",
                          "windows protected", "open file", "select a zip", "windows security",
                          "windows powershell", "cmd.exe", "command prompt", "terminal",
                          "极限无损压缩", "随包还原工具", "smart app control"):
                if label in text.value.lower():
                    flags.add(label)
            if text.value.strip().lower() == "open":
                flags.add("file picker")
        return True

    g.enum_windows(inspect, 0)
    return ", ".join(sorted(flags)) or "no recognized title"


def script_diagnostics():
    # Only aggregate diagnostics in a disposable job. No screen captures or input.
    shell(r"""
        foreach($name in 'cmd','powershell','WindowsTerminal','ExtremeZip-*'){
            Write-Host $name 'instance count' @(Get-Process $name -ErrorAction SilentlyContinue).Count
        }
        Write-Host 'Reader files' @(Get-ChildItem $env:TEMP -Filter ExtremeZip-*.exe).Count
        Add-Type -AssemblyName UIAutomationClient
        $root=[Windows.Automation.AutomationElement]::RootElement
        $all=[Windows.Automation.Condition]::TrueCondition
        foreach($w in $root.FindAll([Windows.Automation.TreeScope]::Children,$all)){
            if($w.Current.ClassName -notin 'ConsoleWindowClass','CASCADIA_HOSTING_WINDOW_CLASS'){continue}
            foreach($element in $w.FindAll([Windows.Automation.TreeScope]::Subtree,$all)){
                $obj=$null
                if($element.TryGetCurrentPattern([Windows.Automation.TextPattern]::Pattern,[ref]$obj)){
                    $text=$obj.DocumentRange.GetText(8192)
                    foreach($label in 'ParserError','Exception','UnauthorizedAccess','cannot find',
                        'is not recognized','access is denied','Press any key','not supported',
                        'file name','security policy','BadImageFormat','positional parameter',
                        'SHA256','CommandNotFound','failed to start','PathTooLong'){
                        if($text -match $label){Write-Host 'Console diagnostic' $label}
                    }
                }
            }
        }
    """).wait(timeout=25)


def shell(code, **variables):
    return subprocess.Popen([SHELL, "-NoProfile", "-Command",
                             "$ErrorActionPreference='Stop'; " + code],
                            env=dict(os.environ, **{k: str(v) for k, v in variables.items()}))


def browser_download(root):
    download = Path.home() / "Downloads" / ARCHIVE
    check(not download.exists(), "Expected fresh runner")
    # Default browser, normal settings. Do not interact with any prompt.
    os.startfile(URL)
    if not wait_for(lambda: download.exists() and download.stat().st_size == 739066, 55):
        report("Default browser did not finish a download in 55 s. " + window_status())
        return
    time.sleep(4)  # Allow the browser to finish persisting attachment metadata.
    check(sha256(download) == ZIP_HASH, "Archive digest mismatch")
    print(f"Browser download verified, ZIP zone = {zone(download)}", flush=True)
    if zone(download) == "absent":
        report("Browser ZIP had no mark. Testing a synthetic Internet mark separately.")
        add_test_mark(download)
    elif zone(download) != 3:
        report("Unexpected download zone. No launch attempted")
        return
    dest = folder(root, "提取")
    app = dest / MEMBER
    process = shell("""
        $s=New-Object -ComObject Shell.Application
        $from=$s.NameSpace($env:EZ_DOWNLOAD)
        $to=$s.NameSpace($env:EZ_EXTRACT)
        $to.CopyHere($from.Items(),0)
        """, EZ_DOWNLOAD=download, EZ_EXTRACT=dest)
    if not wait_for(lambda: app.exists() and app.stat().st_size == 1775104, 45):
        report(f"ZIP zone 3, no complete Explorer extraction. {window_status()}")
        return
    check(process.wait(timeout=30) == 0 and sha256(app) == APP_HASH, "Extraction failed")
    print(f"Shell extraction verified, application zone = {zone(app)}", flush=True)
    if zone(app) != 3:
        report("Explorer output lacks the expected mark. No launch attempted")
        return
    return app


def control(root):
    # Separate control from the browser path. Operate only on the pinned release.
    archive = root / ARCHIVE
    urllib.request.urlretrieve(URL, archive)
    check(sha256(archive) == ZIP_HASH and zone(archive) == "absent", "Unexpected control")
    with zipfile.ZipFile(archive) as z:
        data = z.read(MEMBER)
    check(hashlib.sha256(data).hexdigest() == APP_HASH, "Unexpected control executable")
    tool = root / "ExtremeZip.exe"
    with tool.open("xb") as out:
        out.write(data)
    return tool


def add_test_mark(path):
    with open(str(path) + ":Zone.Identifier", "xb") as f:
        f.write(b"[ZoneTransfer]\r\nZoneId=3\r\n")
    check(zone(path) == 3, "Synthetic Internet mark missing")


def find_window(path):
    matches = []

    @g.callback
    def visit(hwnd, _):
        name = c.create_unicode_buffer(128)
        g.get_class(hwnd, name, len(name))
        if name.value == g.WINDOW_CLASS and g.visible(hwnd):
            handle = launcher.open_process(0x101000, False, g.pid(hwnd))
            if handle:
                try:
                    Opened(handle, path)  # samefile check
                    matches.append(handle)
                    return False
                except (AssertionError, OSError):
                    close(handle)
        return True

    g.enum_windows(visit, 0)
    if matches:
        return matches[0], path


def open_script(ticket, name):
    # Standard compressed-folder open verb, never copy or execute script text.
    return shell(r"""
        $s=New-Object -ComObject Shell.Application
        $inbox=Split-Path -LiteralPath $env:EZ_TICKET
        $starting=$s.Windows().Count
        Write-Host 'Shell windows before opening directory:' $starting
        $s.Open($inbox)
        for ($i=0;$i -lt 65;$i++){
            Start-Sleep -Milliseconds 250
            $w=$s.Windows()|Where-Object {
                $_.Document.Folder.Self.Path -eq $inbox -or
                $_.Document.Folder.ParseName((Split-Path -Leaf $env:EZ_TICKET)).Path -eq $env:EZ_TICKET
            }|Select-Object -First 1
            if($w){break}
        }
        if(!$w){
            Write-Host 'Shell windows after opening directory:' $s.Windows().Count
            throw 'No Explorer window for the test directory'
        }
        Write-Host 'Explorer opened the test directory'
        $w.Navigate2($env:EZ_TICKET)
        for ($i=0;$i -lt 65;$i++){
            Start-Sleep -Milliseconds 250
            if($w.Document.Folder.Self.Path -eq $env:EZ_TICKET){break}
        }
        if($w.Document.Folder.Self.Path -ne $env:EZ_TICKET){throw 'Explorer did not enter ZIP'}
        Write-Host 'Explorer entered ZIP'
        for($i=0;$i -lt 36;$i++){
            Start-Sleep -Milliseconds 250
            $folder=$w.Document.Folder
            if($folder.Self.Path -ne $env:EZ_TICKET){throw 'Explorer left the test archive'}
            $items=$folder.Items()
            if($items.Count -ne 1){continue}
            $entry=$items.Item(0)
            if($entry -and !$entry.IsFolder){break}
        }
        if(!$entry -or $entry.IsFolder -or $items.Count -ne 1){throw "Unexpected ZIP item count $($items.Count)"}
        $parsed=$null -ne $folder.ParseName($env:EZ_NAME)
        $samePath=$entry.Path -eq ($env:EZ_TICKET+'\'+$env:EZ_NAME)
        $sameName=$entry.Name -eq $env:EZ_NAME
        $leaf=($entry.Path.Replace('/','\') -split '\\')[-1]
        Write-Host "Member lookup ParseName=$parsed path=$samePath name=$sameName leaf=$($leaf -eq $env:EZ_NAME)"
        if(!$samePath -and !$sameName -and $leaf -ne $env:EZ_NAME -and
            $entry.ExtendedProperty('System.FileName') -ne $env:EZ_NAME){throw 'Unrecognized ZIP member'}
        Write-Host 'Invoking default ZIP member verb'
        $entry.InvokeVerb()
        """, EZ_TICKET=ticket, EZ_NAME=name)


def observe(route, delivered=None, *, candidate=None):
    # Explorer expands the 8.3 user profile component used in hosted TEMP.
    short = Path(tempfile.mkdtemp(prefix="ez-attachment-"))
    root = short.resolve(strict=True)
    print("Normalized test directory:", root != short, flush=True)
    src = root / "试验数据.txt"
    src.write_bytes(b"tabular sample\r\n" * 22000)
    expected = sha256(src)
    dest = folder(root, "还原")
    inbox = folder(root, "接收")
    script = route in ("script", "script-local")
    main = route in ("browser", "main-synthetic")
    if delivered is not None:
        inbox = delivered
        ticket, = inbox.glob("*.zip")
        exe, = inbox.glob("*.exe")
        print(f"Browser delivery, EXE zone = {zone(exe)}, ZIP zone = {zone(ticket)}", flush=True)
        if zone(ticket) != 3 or zone(exe) != 3:
            report("Missing expected Internet mark on a received file, stopped before launch")
            return
    elif route == "browser":
        exe = candidate or browser_download(root)
        if not exe:
            return
    elif route == "main-synthetic":
        exe = control(root)
        add_test_mark(exe)
        print("Synthetic Internet mark on the verified Beta executable", flush=True)
    else:
        ticket, exe = pack(candidate or control(root), inbox, [src], script=script)
        if route != "script-local":
            for path in (ticket, exe):
                add_test_mark(path)
        print(f"Generated fixture, EXE zone = {zone(exe)}, ZIP zone = {zone(ticket)}", flush=True)
    if script:
        member, digest = launcher.inspect(ticket, exe)
        with zipfile.ZipFile(ticket) as z:
            script_hash = hashlib.sha256(z.read(member)).hexdigest()
        existing = launcher.existing_readers()
        helper = open_script(ticket, member)
        observed = set()
        next_scan = 0.0

        def lookup():
            nonlocal next_scan
            if time.monotonic() >= next_scan and not observed:
                next_scan = time.monotonic() + 1
                for path in root.parent.glob("*/" + member):
                    try:
                        if path.is_file() and sha256(path) == script_hash:
                            observed.add(zone(path))
                            print("Explorer materialized matching CMD, zone =", zone(path), flush=True)
                    except OSError:
                        pass
            handle, tool = launcher.locate(digest, existing, (exe, ticket))
            return (handle, tool) if handle else None

        result = wait_for(lookup, 55)
        print("Explorer helper exit:", helper.poll(), flush=True)
    else:
        # A normal default-verb request can be held by a system prompt.
        threading.Thread(target=os.startfile, args=(str(exe),), daemon=True).start()
        result = wait_for(lambda: find_window(exe), 45)
    if not result:
        status = window_status()
        warning = any(k in status for k in ("security warning", "smartscreen", "windows protected",
                                            "windows security", "smart app control"))
        report(("Security prompt observed, no interaction. " if warning else
                "No verified app window within the observation interval. ") + status)
        if script and not warning:
            script_diagnostics()
        return
    handle, path = result
    try:
        gui = g.Window(Opened(handle, path))
        gui.wait(lambda: g.visible(gui.hwnd) and g.item(gui.hwnd, g.START), "No visible GUI")
        print(f"Verified GUI image, ZoneId = {zone(path)}", flush=True)
        if main:
            gui.add(src)
            gui.set_output(inbox)
            gui.click(g.START)
            gui.wait(lambda: gui.idle() and len(list(inbox.iterdir())) == 2, "Pack failed")
            ticket, = inbox.glob("*.zip")
            companion, = inbox.glob("*.exe")
            gui.click(111)
            gui.set_path(g.DATA_FILE, companion)
            gui.set_path(g.ZIP, ticket)
        gui.wait(lambda: gui.idle() and Path(gui.text(gui.control(g.ZIP))) == ticket,
                 "Pair not ready")
        gui.set_output(dest)
        gui.click(g.START)
        saved = dest / src.name
        gui.wait(lambda: gui.idle() and saved.exists(), "No output")
        check(sha256(saved) == expected and sha256(src) == expected, "Digest mismatch")
        if delivered is not None:
            check(zone(saved) == 3, "Expected Internet mark on the restored file")
        report(f"Verified UI and restore SHA-256. Output zone = {zone(saved)}", passed=True)
        g.post(gui.own(gui.hwnd), g.WM_CLOSE, 0, 0)
    finally:
        close(handle)


if __name__ == "__main__":
    check(os.environ.get("GITHUB_ACTIONS") == "true" and
          os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted" and
          os.environ.get("RUNNER_OS") == "Windows", "Requires a disposable GitHub-hosted runner")
    check(sys.argv[1] in ("browser", "main-synthetic", "companion", "script", "script-local"), "Unknown route")
    observe(sys.argv[1])
