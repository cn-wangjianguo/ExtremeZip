"""End-to-end on Windows Explorer, using only a pair freshly made by our application.

This desktop test invokes the default Open verb on the ZIP member. It does
not interact with any system security prompt or change any Windows setting.
"""
import argparse
from contextlib import nullcontext
import ctypes as c
from ctypes import wintypes as w
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import time
import zipfile
import gui_smoke as g
from integration import check, folder, scratch, run, sha256, MiB, GiB
from shell_open import bind, kernel, Opened, close, wait_for
from large13 import pack_gui, make_input, SIZE
from load19 import Load

# Confine navigation and closure to the temporary directory created by this test.
# No global key or mouse input. Wait for the app to open before closing Explorer.
OPEN = r"""
$ErrorActionPreference='Stop'
$folder=$env:EZ_INBOX
$zip=$env:EZ_PAIR
function Write-ExplorerTime([string]$stage) {
    $tick=[Diagnostics.Stopwatch]::GetTimestamp()
    [IO.File]::AppendAllText(($env:EZ_DONE+'.times'),"$stage $tick"+[Environment]::NewLine)
}
Write-ExplorerTime shell_s
$s=New-Object -ComObject Shell.Application
$initial=@($s.Windows()|ForEach-Object{$_.HWND})
$w=$null
try {
    Start-Process -FilePath "$env:WINDIR\explorer.exe" -WindowStyle Hidden -ArgumentList ('/n,"'+$folder+'"')
    for($i=0;$i -lt 100 -and !$w;$i++){
        Start-Sleep -Milliseconds 150
        $w=$s.Windows()|Where-Object {$initial -notcontains $_.HWND -and $_.Document.Folder.Self.Path -eq $folder}|Select-Object -First 1
    }
    if(!$w){throw 'No test Explorer window'}
    Write-ExplorerTime folder_s
    $w.Visible=$false
    $w.Navigate2($zip)
    for($i=0;$i -lt 100;$i++){
        Start-Sleep -Milliseconds 150
        if($w.Document.Folder.Self.Path -eq $zip){break}
    }
    if($w.Document.Folder.Self.Path -ne $zip){throw 'Could not open ZIP with Explorer'}
    Write-ExplorerTime zip_s
    $w.Visible=$false
    $entry=$w.Document.Folder.ParseName($env:EZ_ENTRY)
    if(!$entry -or $entry.IsFolder -or $entry.Path -ne ($zip+'\'+$env:EZ_ENTRY)){throw 'Member path differs'}
    Write-Output 'Explorer compressed folder opened, invoking default Open on the one member'
    Write-ExplorerTime invoke_s
    $entry.InvokeVerb()
    Write-ExplorerTime returned_s
    for($i=0;$i -lt 400;$i++){
        if(Test-Path -LiteralPath $env:EZ_DONE){break}
        Start-Sleep -Milliseconds 200
    }
} finally {
    if($w -and $initial -notcontains $w.HWND -and $w.Document.Folder.Self.Path -in @($folder,$zip)){
        $w.Quit()
    }
}
"""

open_process=bind(kernel.OpenProcess,w.HANDLE,w.DWORD,w.BOOL,w.DWORD)
image_name=bind(kernel.QueryFullProcessImageNameW,w.BOOL,w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD))
show=bind(g.user.ShowWindow,w.BOOL,w.HWND,c.c_int)
counter=bind(kernel.QueryPerformanceCounter,w.BOOL,c.POINTER(c.c_int64))
frequency=bind(kernel.QueryPerformanceFrequency,w.BOOL,c.POINTER(c.c_int64))


def read_counter(fn=counter):
    value=c.c_int64()
    if not fn(c.byref(value)):
        raise c.WinError(c.get_last_error())
    return value.value


class Timings:
    """Stopwatch and QueryPerformanceCounter use the same Windows counter.

    Cumulative seconds start immediately before the Explorer helper is created.
    The trace is outside the two-file inbox, in this run's scratch directory.
    """
    shell_fields=("shell_s","folder_s","zip_s","invoke_s","returned_s")

    def __init__(self,signal):
        self.trace=Path(str(signal)+".times")
        self.data=dict.fromkeys((*self.shell_fields,"window_s","ready_s","restored_s",
                                 "post_click_s","load"))
        self.stage="explorer"
        self.hz=read_counter(frequency)
        self.load_start=time.perf_counter()
        self.start=read_counter()

    def mark(self,name):
        self.data[name]=round((read_counter()-self.start)/self.hz,3)

    def report(self):
        self.mark("total_s")
        if self.trace.exists():
            for row in self.trace.read_text(encoding="utf8").splitlines():
                key,_,ticks=row.partition(" ")
                if key in self.shell_fields and ticks.isdecimal():
                    self.data[key]=round((int(ticks)-self.start)/self.hz,3)
        if self.data["ready_s"] is not None and self.data["invoke_s"] is not None:
            self.data["post_click_s"]=round(self.data["ready_s"]-self.data["invoke_s"],3)
        if self.stage=="explorer":
            for key,stage in zip(self.shell_fields,
                    ("shell_start","find_folder","navigate_zip","find_member","default_open")):
                if self.data[key] is None:
                    self.stage=stage
                    break
            else:
                self.stage="match_reader"
        self.data.update(status="pass" if self.stage=="done" else "fail",stage=self.stage)
        print("EZTIMING "+json.dumps(self.data,separators=(",",":")),flush=True)


def existing_readers():
    pids=set()
    @g.callback
    def visit(hwnd,_):
        cls=c.create_unicode_buffer(128)
        g.get_class(hwnd,cls,len(cls))
        if cls.value==g.WINDOW_CLASS:
            pids.add(g.pid(hwnd))
        return True
    check(g.enum_windows(visit,0),"Could not snapshot existing windows")
    return pids


def same_pair(window,exe,ticket):
    return (all(g.item(window.hwnd,i) for i in (g.DATA_FILE,g.ZIP,g.START,g.CANCEL))
            and Path(window.text(window.control(g.DATA_FILE))).samefile(exe)
            and Path(window.text(window.control(g.ZIP))).samefile(ticket))


def locate(reader_hash,ignored=(),pair=None):
    found=[]
    @g.callback
    def visit(hwnd,_):
        cls=c.create_unicode_buffer(128)
        g.get_class(hwnd,cls,len(cls))
        pid=g.pid(hwnd)
        if cls.value!=g.WINDOW_CLASS or not pid or pid in ignored:
            return True
        h=open_process(0x101000,False,pid)
        if not h:
            return True
        buf=c.create_unicode_buffer(32768)
        n=w.DWORD(len(buf))
        try:
            if image_name(h,0,buf,c.byref(n)):
                file=Path(buf.value)
                if (file.parent.samefile(Path(tempfile.gettempdir())) and
                        re.fullmatch(r"ExtremeZip-[a-fA-F0-9-]{36}\.exe",file.name) and
                        file.is_file() and sha256(file)==reader_hash):
                    # The same build can be open for a different archive.
                    # Only inspect controls until both test paths match.
                    if pair is not None:
                        candidate=g.Window(Opened(h,file))
                        candidate.hwnd=hwnd
                        if not same_pair(candidate,*pair):
                            return True
                    found.append((h,file))
                    return False
        except (OSError,AssertionError):
            # Window or controls disappeared while enumerating.
            pass
        finally:
            if not found:
                close(h)
        return True
    g.enum_windows(visit,0)
    return found[0] if found else (None,None)


def inspect(ticket,exe):
    check(ticket.stat().st_size<=1000,"ZIP budget")
    with zipfile.ZipFile(ticket) as z:
        check(z.testzip() is None and len(z.infolist())==1,"Expected a single member and good CRC")
        item=z.infolist()[0]
        check(item.compress_type==8 and re.fullmatch(r"Restore-[0-9a-f]{8}\.cmd",item.filename),
              "Unexpected member type")
        code=z.read(item).decode("utf8")
        check(struct.unpack("<HH",item.extra[:4])==(0x5a45,96),"Unexpected private field")
        record=item.extra[4:]
        check(len(record)==96 and record[:8] in (b"EZTKT014",b"EZTKT015"),"Expected launcher data")
        check(record[-32:].hex()==sha256(exe),"Complete EXE SHA-256 mismatch")
        check(item.filename=="Restore-"+record[8:12].hex()+".cmd","Name and ID mismatch")
    with exe.open("rb") as f:
        f.seek(-64,2)
        footer=f.read(64)
        check(footer[:8]==b"EZPAIR0"+record[7:8] and record[8:24]==footer[8:24],"Pairing error")
        n=int.from_bytes(footer[-8:],"little")
        check(1024<=n<=4*MiB,"Invalid reader size")
        f.seek(0)
        reader_hash=hashlib.sha256(f.read(n)).hexdigest()
        check(reader_hash in code and str(n) in code,"Missing pinned reader identity")
    api="Get-FileHash" if "Get-FileHash" in code else ".NET SHA256"
    print(f"Pair: EXE={exe.stat().st_size:,} B, ZIP={ticket.stat().st_size} B, "
          f"{item.filename}={item.file_size} B ({item.compress_size} B compressed), "
          f"tool={n:,} B, SHA-256={reader_hash}, API={api}",flush=True)
    return item.filename,reader_hash


def exercise(root,src,ticket,exe,digest,capture=None,workers=0):
    inbox=ticket.parent
    check(set(inbox.iterdir())=={ticket,exe},"Extra file in delivery")
    name,reader_hash=inspect(ticket,exe)
    dest=folder(root,"还原")
    signal=root/"done.flag"
    powershell=Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    env=dict(os.environ,EZ_ENTRY=name,EZ_PAIR=str(ticket),EZ_INBOX=str(inbox),EZ_DONE=str(signal))
    ignored=existing_readers()
    helper=None
    h=None
    window=None
    timing=None
    try:
        # Keep input creation, inspection, warm-up and restore out of the load interval.
        with (Load(root,workers) if workers else nullcontext()) as pressure:
            timing=Timings(signal)
            try:
                until=time.monotonic()+55
                helper=subprocess.Popen([powershell,"-NoProfile","-Command",OPEN],
                                        env=env,creationflags=subprocess.CREATE_NO_WINDOW)
                while not h and time.monotonic()<until:
                    check(helper.poll() is None,"Explorer test ended before the UI opened")
                    h,tool=locate(reader_hash,ignored,(exe,ticket))
                    if not h:
                        time.sleep(min(.2,max(0,until-time.monotonic())))
                check(h is not None,"No verified reader for this pair within 55 s")
                timing.mark("window_s")
                timing.stage="reader_ready"
                child=Opened(h,tool)
                window=g.Window(child)
                window.wait(lambda: window.idle() and same_pair(window,exe,ticket),
                            "Reader for this pair not ready within startup budget",until-time.monotonic())
                check("开始还原" in window.text(window.control(g.START)),
                      "Reader precheck did not succeed, title="+window.text(window.hwnd))
                timing.mark("ready_s")
                check(time.monotonic()<=until,"Reader startup exceeded 55 s")
            finally:
                if pressure is not None:
                    timing.data["load"]=pressure.stats(timing.load_start,time.perf_counter())
        timing.stage="close_explorer"
        show(window.own(window.hwnd),0)
        signal.touch()
        check(helper.wait(timeout=15)==0,"Explorer operation failed")
        print("PASS original ZIP and EXE discovered automatically, verified GUI process and both controls",flush=True)
        check(not any(dest.iterdir()) and set(inbox.iterdir())=={ticket,exe},"Unexpected automatic restoration")
        timing.stage="restore"
        window.set_output(dest)
        # For true large pairs also measure a separate bounded pressure
        # interval during the full hash, streaming restore and readback.
        stress_restore=workers and exe.stat().st_size>=4*GiB
        with (Load(root,workers,seconds=240) if stress_restore else nullcontext()) as pressure:
            restore_start=time.perf_counter()
            try:
                window.click(g.START)
                restored=dest/src.name
                window.wait(lambda: window.idle() and restored.is_file(),"GUI restoration timed out",1800)
                timing.mark("restored_s")
            finally:
                if pressure is not None:
                    timing.data["restore_load"]=pressure.stats(restore_start,time.perf_counter())
        timing.stage="close_reader"
        if capture:
            capture(window.hwnd)
        check(g.post(window.own(window.hwnd),g.WM_CLOSE,0,0),"Could not close reader")
        check(wait_for(h,30000)==0 and child.poll()==0,"Reader did not exit cleanly")
        for _ in range(150):
            if not tool.exists():
                break
            time.sleep(.2)
        check(not tool.exists(),"Temporary reader not cleaned up")
        check(set(inbox.iterdir())=={ticket,exe},"Delivery folder changed")
        print("PASS temporary reader removed on close, only two original files in inbox",flush=True)
        timing.stage="verify_files"
        check(list(dest.iterdir())==[restored] and restored.stat().st_size==src.stat().st_size,
              "Filename or size mismatch")
        check(sha256(restored)==digest and sha256(src)==digest,"SHA-256 mismatch")
        print(f"PASS source and restored SHA-256={digest}",flush=True)
        timing.stage="done"
    finally:
        try:
            signal.touch()
            if helper is not None and helper.poll() is None:
                helper.wait(timeout=20)
        finally:
            try:
                # A late reader still belongs to this test only if its hash and both
                # paths match. Finding it here never counts as startup success.
                if h is None and helper is not None:
                    h,tool=locate(reader_hash,ignored,(exe,ticket))
                    if h:
                        window=g.Window(Opened(h,tool))
                if window and not window.hwnd and window.process.poll() is None:
                    window.refresh()
                if window and window.hwnd and g.pid(window.hwnd)==window.process.pid and window.process.poll() is None:
                    g.post(window.hwnd,g.WM_CLOSE,0,0)
                    wait_for(h,10000)
            finally:
                if h:
                    close(h)
                if timing is not None:
                    timing.report()
    return timing.data


def test(app,base,large=False,capture=None,pack_capture=None,numbered=False,workers=0):
    started=time.monotonic()
    print("App SHA-256="+sha256(app),flush=True)
    with scratch(str(base)) as root:
        inbox=folder(root,("接收 [资料] & O'Brien " if numbered else "接收 资料 ")+root.name)
        src=root/("项目 [甲] & 乙.bin" if numbered else "随机 数据.bin")
        if large:
            check(shutil.disk_usage(root).free>13*GiB,"Need 13 GiB free space")
            digest=make_input(src,False)
            check(src.stat().st_size==SIZE,"Wrong sample size")
            ticket,exe=pack_gui(app,src,inbox,pack_capture)
            check(exe.stat().st_size>=4*GiB,"Expected automatic large fallback")
        else:
            src.write_bytes(os.urandom(MiB+37))
            digest=sha256(src)
            occupied=inbox/"专属解压器.exe"
            if numbered:
                occupied.write_bytes(b"occupied")
            run(app,"--pack-script",inbox,src)
            suffix=" (2)" if numbered else ""
            ticket=inbox/(src.stem+suffix+".zip")
            exe=inbox/("专属解压器"+suffix+".exe")
            if numbered:
                check(occupied.read_bytes()==b"occupied","Existing file changed")
                occupied.unlink()
        exercise(root,src,ticket,exe,digest,capture,workers)
    print(f"PASS Explorer end-to-end, {time.monotonic()-started:.2f} s",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("app",type=Path)
    p.add_argument("--temp-dir",type=Path,default=Path(tempfile.gettempdir()))
    p.add_argument("--workers",type=int,default=0,help="CPU load workers during startup (0 disables load)")
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--large",action="store_true")
    mode.add_argument("--numbered",action="store_true",help="Test duplicate naming and special characters")
    args=p.parse_args()
    if args.workers<0:
        p.error("Use a nonnegative worker count")
    test(args.app.resolve(strict=True),args.temp_dir.resolve(strict=True),args.large,
         numbered=args.numbered,workers=args.workers)
