"""Compare real pack operations on the same reproducible sensor log on Windows.

Time covers process startup through exit, including trial compression, hashing,
the final write and flush. Each recovery and the independent SHA-256 checks
run outside that interval. No generated EXE or ZIP member is executed.
"""
from __future__ import annotations

import argparse
import ctypes as ct
from ctypes import wintypes as wt
import os
from pathlib import Path
import random
from statistics import median
import subprocess
import tempfile
import time
import zipfile

from integration import MiB, check, folder, run, scratch, sha256


class ProcessMemoryCounters(ct.Structure):
    _fields_ = [("cb", wt.DWORD), ("page_faults", wt.DWORD),
                ("peak_working_set", ct.c_size_t), ("working_set", ct.c_size_t),
                ("quota_and_pagefile", ct.c_size_t * 6)]


kernel = ct.WinDLL("kernel32", use_last_error=True)
memory_info = kernel.K32GetProcessMemoryInfo
memory_info.argtypes = [wt.HANDLE, ct.POINTER(ProcessMemoryCounters), wt.DWORD]
memory_info.restype = wt.BOOL
process_times = kernel.GetProcessTimes
process_times.argtypes = [wt.HANDLE] + [ct.POINTER(ct.c_ulonglong)] * 4
process_times.restype = wt.BOOL


def generate(path: Path, mib: int) -> None:
    """Different records throughout, rounded down to an exact byte budget."""
    rng = random.Random(1601)
    left = mib * MiB
    seq = 0
    with path.open("xb") as f:
        while left:
            buf = bytearray()
            while len(buf) < min(left, MiB):
                sensor = rng.randrange(4096)
                buf.extend(b"ts=%010d seq=%010d sensor=%04d site=%02d temp=%03d "
                           b"pressure=%04d trace=%032x status=%03d\n" %
                           (1767225600 + seq // 32, seq, sensor, sensor % 41,
                            rng.randrange(145, 346), rng.randrange(970, 1030),
                            rng.getrandbits(128), 503 if rng.randrange(40) == 0 else 200))
                seq += 1
            n = min(left, len(buf))
            check(f.write(memoryview(buf)[:n]) == n, "Short benchmark input write")
            left -= n
    check(path.stat().st_size == mib * MiB, "Wrong input length")


def measure(command: list[str]) -> tuple[float, float, float]:
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = subprocess.SW_HIDE
    mem = ProcessMemoryCounters()
    mem.cb = ct.sizeof(mem)
    peak = 0
    with tempfile.TemporaryFile() as output:
        begin = time.perf_counter()
        with subprocess.Popen(command, startupinfo=startup, stdout=output,
                              stderr=subprocess.STDOUT,
                              creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            # CPython retains its process handle until Popen is released.
            handle = int(proc._handle)
            while True:
                if memory_info(handle, ct.byref(mem), mem.cb):
                    peak = max(peak, mem.peak_working_set)
                try:
                    proc.wait(timeout=0.025)
                    break
                except subprocess.TimeoutExpired:
                    if time.perf_counter() - begin > 1800:
                        proc.kill()
                        raise TimeoutError("Benchmark pack exceeded 30 minutes")
            wall = time.perf_counter() - begin
            if proc.returncode:
                output.seek(0)
                raise RuntimeError(f"pack exit={proc.returncode}: "
                                   + output.read().decode("utf8", errors="replace"))
            counters = [ct.c_ulonglong() for _ in range(4)]
            if not process_times(handle, *(ct.byref(v) for v in counters)):
                raise ct.WinError(ct.get_last_error())
            # FILETIME counters are expressed in 100 ns units, kernel then user.
            cpu = (counters[2].value + counters[3].value) / 10_000_000
            if memory_info(handle, ct.byref(mem), mem.cb):
                peak = max(peak, mem.peak_working_set)
    check(peak > 0, "Peak working set query failed")
    return wall, cpu, peak / MiB


def benchmark(app: Path, baseline: Path | None, mib: int, repeat: int, base: Path) -> None:
    print(f"Windows, logical CPUs={os.cpu_count()}, input={mib} MiB, repeats={repeat}")
    print(f"Current app SHA-256={sha256(app)}")
    cases = []
    if baseline:
        print(f"Baseline SHA-256={sha256(baseline)}")
        cases.append(("baseline", baseline, []))
    for level, threads in ((3, 1), (3, 8), (3, 0), (1, 0), (6, 0), (9, 0), (15, 0), (19, 0)):
        cases.append((f"L{level}-T{threads or 'auto'}", app,
                      ["--level", str(level), "--threads", str(threads)]))
    results = {name: [] for name, _, _ in cases}
    with scratch(str(base)) as tmp:
        source = tmp / "传感器记录.log"
        generate(source, mib)
        digest = sha256(source)
        print(f"Seed=1601, original SHA-256={digest}", flush=True)
        print("CPU/wall is average logical CPU use of the whole pack process. "
              "Peak working set via K32GetProcessMemoryInfo, polled every 25 ms.")
        print("Output ratio=(ZIP+EXE)/source. All rates include pack startup and disk I/O.")
        for iteration in range(repeat):
            # Alternate order on repeat runs. Warm the source cache before each pack.
            for name, binary, flags in (cases if iteration % 2 == 0 else reversed(cases)):
                with scratch(str(tmp)) as case:
                    out = folder(case, "输出")
                    check(sha256(source) == digest, "Source changed before pack")
                    wall, cpu, peak = measure([str(binary), "--pack", *flags, str(out), str(source)])
                    ticket = out / source.with_suffix(".zip").name
                    exe = out / "专属解压器.exe"
                    check(set(out.iterdir()) == {ticket, exe}, "Expected exactly ZIP and EXE")
                    z, e = ticket.stat().st_size, exe.stat().st_size
                    check(0 < z <= 1000, "ZIP too large")
                    with zipfile.ZipFile(ticket) as archive:
                        check(archive.testzip() is None, "ZIP CRC mismatch")
                    dest = folder(case, "还原")
                    run(binary, "--recover", exe, ticket, dest)
                    restored = dest / source.name
                    check(list(dest.iterdir()) == [restored] and sha256(restored) == digest,
                          "Restored filename or hash mismatch")
                    ratio = 100 * (z + e) / (mib * MiB)
                    results[name].append((wall, cpu / wall, peak, ratio))
                    print(f"PASS {iteration+1:2} {name:12} pack={wall:.3f}s "
                          f"{mib / wall:.2f} MiB/s cpu={cpu:.3f}s CPU/wall={cpu/wall:.2f} "
                          f"peakWS={peak:.1f} MiB ZIP={z} B EXE={e:,} B "
                          f"total={z+e:,} B ratio={ratio:.4f}% SHA-256 OK", flush=True)
        check(sha256(source) == digest, "Source changed during benchmark")
    print("Medians        pack_s    MiB/s    CPU/wall    peakWS_MiB    output_pct")
    for name, rows in results.items():
        wall, parallel, peak, ratio = map(median, zip(*rows))
        print(f"{name:13} {wall:7.3f} {mib/wall:9.2f} {parallel:11.2f} "
              f"{peak:13.1f} {ratio:13.4f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("--baseline", type=Path, help="Optional trusted earlier main program")
    parser.add_argument("--mib", type=int, default=128)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--temp-dir", type=Path, default=Path(tempfile.gettempdir()))
    args = parser.parse_args()
    if args.mib < 1 or args.repeat < 1:
        parser.error("--mib and --repeat must be positive")
    benchmark(args.app.resolve(strict=True),
              args.baseline.resolve(strict=True) if args.baseline else None,
              args.mib, args.repeat, args.temp_dir.resolve(strict=True))
