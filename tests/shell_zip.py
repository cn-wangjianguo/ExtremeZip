"""Use the Windows compressed-folder Shell API to extract only Restore.exe.

Run on a desktop Windows account. Uses only synthetic files in a new temp dir.
Use --small for the forced 1.2 format. Otherwise check the 1.4 manual recovery
path by temporarily renaming the large EXE. Never run the ZIP script.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from integration import MiB, GiB, check, compact_reader_hash, folder, pack, sha256, scratch
from gui_smoke import recover_auto


COPY_MEMBER = r"""
$ErrorActionPreference='Stop'
$shell = New-Object -ComObject Shell.Application
$source = $shell.Namespace($env:EZ_TEST_CONTAINER)
$dest = $shell.Namespace($env:EZ_TEST_DIR)
if (!$source -or !$dest -or $source.Items().Count -ne 1) {throw 'Shell cannot open archive'}
$entry = $source.ParseName('Restore.exe')
if (!$entry -or $entry.IsFolder) { throw 'Expected a file named Restore.exe' }
$target = Join-Path $env:EZ_TEST_DIR 'Restore.exe'
if (Test-Path -LiteralPath $target) {throw 'Target must be absent'}
# FOF_SILENT | FOF_NOERRORUI. No overwrite flag, no automatic launch.
$dest.CopyHere($entry,0x404)
for ($n=0; $n -lt 200; $n++) {
    Start-Sleep -Milliseconds 100
    if ((Test-Path -LiteralPath $target) -and (Get-Item -LiteralPath $target).Length -eq $entry.Size) {
        Write-Output "Shell.Application extracted $($entry.Size) bytes"
        exit 0
    }
}
throw 'Shell could not extract the member'
"""

def test(app, small=False, capture=None):
    with scratch(tempfile.gettempdir()) as tmp:
        check(small or shutil.disk_usage(tmp).free > 13 * GiB, "Need 13 GiB temp space")
        src = tmp / "窗口提取.bin"
        with src.open("wb") as stream:
            for _ in range(1 if small else 4097):
                stream.write(os.urandom(MiB))
        expected = sha256(src)
        dest = folder(tmp, "还原")
        inbox = folder(tmp, "接收")
        ticket, exe = pack(app,inbox,[src],compact=small)
        print(f"Input={src.stat().st_size:,}, ZIP={ticket.stat().st_size:,}, "
              f"EXE={exe.stat().st_size:,}, two received files",flush=True)
        tool_hash = compact_reader_hash(ticket, exe)
        renamed = inbox / (exe.name + ".zip")
        exe.rename(renamed)
        try:
            env = dict(os.environ, EZ_TEST_CONTAINER=str(renamed), EZ_TEST_DIR=str(inbox))
            powershell = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
            subprocess.run([powershell,"-NoProfile","-NonInteractive","-Command",COPY_MEMBER],
                           env=env, creationflags=subprocess.CREATE_NO_WINDOW, check=True, timeout=60)
        finally:
            renamed.rename(exe)
        tool = inbox / "Restore.exe"
        check(sha256(tool)==tool_hash, "Unexpected tool SHA-256")
        with exe.open("rb") as f, tool.open("rb") as g:
            for b in iter(lambda:g.read(MiB), b""):
                check(b == f.read(len(b)), "Reader prefix differs from tool")
        print(f"Reader SHA-256 verified: {tool_hash}",flush=True)
        recover_auto(tool,ticket,exe,dest,timeout=1800,capture=capture)
        check(sha256(dest/src.name)==expected, "Restored SHA-256 differs")
        print(f"PASS Shell extraction + restored via GUI, SHA-256 = {expected}",flush=True)

if __name__=="__main__":
    test(Path(sys.argv[1]).resolve(strict=True), "--small" in sys.argv)
