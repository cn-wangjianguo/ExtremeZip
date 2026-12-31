"""Measure local Windows x64 loader behavior using a native, self-built PE.

Use an x64 Native Tools Command Prompt (MSVC) and Python >= 3.9.
Run this in a writable directory on an NTFS volume.
"""
import ctypes as C
import ctypes.wintypes as W
import datetime
import hashlib
import msvcrt
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import winreg


FSCTL_SET_SPARSE = 0x000900C4
FILE_ATTRIBUTE_SPARSE_FILE = 0x200
K = C.WinDLL("kernel32", use_last_error=True)
K.DeviceIoControl.argtypes = (W.HANDLE, W.DWORD, W.LPVOID, W.DWORD, W.LPVOID,
                              W.DWORD, C.POINTER(W.DWORD), W.LPVOID)
K.DeviceIoControl.restype = W.BOOL
K.SetFilePointerEx.argtypes = (W.HANDLE, C.c_int64, W.LPVOID, W.DWORD)
K.SetFilePointerEx.restype = W.BOOL
K.SetEndOfFile.argtypes = (W.HANDLE,)
K.SetEndOfFile.restype = W.BOOL
K.GetCompressedFileSizeW.argtypes = (W.LPCWSTR, C.POINTER(W.DWORD))
K.GetCompressedFileSizeW.restype = W.DWORD


def trial(path, stub, length):
    with path.open("xb") as f:
        handle = msvcrt.get_osfhandle(f.fileno())
        n = W.DWORD()
        if not K.DeviceIoControl(handle, FSCTL_SET_SPARSE, None, 0, None, 0, C.byref(n), None):
            raise C.WinError(C.get_last_error())
        f.write(stub)
        f.flush()
        if length > len(stub):
            if not K.SetFilePointerEx(handle, length, None, 0) or not K.SetEndOfFile(handle):
                raise C.WinError(C.get_last_error())
    info = path.stat()
    if info.st_size != length or not info.st_file_attributes & FILE_ATTRIBUTE_SPARSE_FILE:
        raise RuntimeError("Unexpected file length or sparse attribute")
    high = W.DWORD()
    allocated = K.GetCompressedFileSizeW(str(path), C.byref(high)) + (high.value << 32)
    if allocated > (8 << 20):
        raise RuntimeError("Expected an NTFS sparse file, allocated >8 MiB")
    try:
        child = subprocess.Popen([str(path)], executable=str(path),
                                 creationflags=subprocess.CREATE_NO_WINDOW)
    except OSError as exc:
        return f"CreateProcessW failed: Win32 {exc.winerror}"
    try:
        rc = child.wait(timeout=30)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait()
        return "TIMEOUT"
    return f"Exit {rc}" + (" (OK)" if rc == 37 else " (unexpected)")


def probe():
    print("# PE launch probe\n")
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as key:
        ubr = winreg.QueryValueEx(key, "UBR")[0]
    print(f"Local time {datetime.datetime.now().astimezone().isoformat(timespec='seconds')}  ")
    print(f"Windows {platform.version()}.{ubr}, {platform.machine()}, Python {platform.python_version()}  ")
    version = subprocess.run(["cl"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    print("MSVC " + version.stderr.decode("mbcs", errors="replace").splitlines()[0] + "  ")
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
        work = Path(tmp)
        src = Path(__file__).resolve().with_name("return37.cpp")
        subprocess.run(["cl", "/nologo", "/utf-8", "/O1", "/MT", "/Fe:stub.exe", str(src)],
                       cwd=work, stdout=sys.stderr, check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
        stub = (work / "stub.exe").read_bytes()
        pe = struct.unpack_from("<I", stub, 0x3c)[0]
        if struct.unpack_from("<H", stub, pe + 4)[0] != 0x8664:
            raise RuntimeError("Build from the x64 Native Tools Command Prompt.")
        print(f"PE x64, {len(stub)} bytes, SHA-256 {hashlib.sha256(stub).hexdigest()}\n")
        print("NTFS sparse overlay. Only the file size changes. Success requires exit code 37.  ")
        print("This measures local launch only. It does not test payload storage or recovery.\n")
        print("| Total PE bytes | Relative to boundary | CreateProcessW result |")
        print("| ---: | --- | --- |")
        cases = [(len(stub), "stub")]
        for gib in (4, 2):
            for diff in (1048576, 268435456, -1048576, -1, 0, 1, 65536):
                cases.append(((gib << 30) + diff, f"{gib} GiB {diff:+d} B"))
        for i, (length, label) in enumerate(cases):
            # A filesystem filter can allocate the sparse ranges after CreateProcessW.
            if shutil.disk_usage(work).free < length + (2 << 30):
                raise OSError("Free space must exceed the candidate length by 2 GiB")
            path = work / f"probe-{i}.exe"
            try:
                print(f"| {length} | {label} | {trial(path, stub, length)} |", flush=True)
            finally:
                # Delete each file before testing the next. Some systems hold an
                # executable for around a minute after its process exits.
                deadline = time.monotonic() + 180
                while True:
                    try:
                        path.unlink(missing_ok=True)
                        break
                    except PermissionError:
                        if time.monotonic() > deadline:
                            raise
                        time.sleep(1)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    # Do not show a loader error dialog in this probe process or its children.
    old = K.SetErrorMode(K.GetErrorMode() | 0x0001 | 0x0002 | 0x8000)
    try:
        probe()
    finally:
        K.SetErrorMode(old)
