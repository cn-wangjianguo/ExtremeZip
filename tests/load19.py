"""Bounded local workload for the Windows desktop tests.

Use Load(scratch_root) outside the delivery directory. CPU time counts the
load workers only. Byte counters are application I/O, including cached reads.
Interval endpoints use time.perf_counter() and interpolate adjacent samples.
"""
from __future__ import annotations

import ctypes as ct
from ctypes import wintypes as wt
import json
import math
import os
from pathlib import Path
import random
import tempfile
import threading
import time
import zlib


_times = ct.WinDLL("kernel32", use_last_error=True).GetSystemTimes
_times.argtypes = [ct.POINTER(wt.FILETIME)] * 3
_times.restype = wt.BOOL
_BLOCK = 256 * 1024
_PERIOD = 0.125
_WRITE_LIMIT = 256 * 1024 * 1024


def _system():
    values = [wt.FILETIME() for _ in range(3)]
    if not _times(*(ct.byref(f) for f in values)):
        raise ct.WinError(ct.get_last_error())
    idle, kernel, user = [(f.dwHighDateTime << 32) | f.dwLowDateTime for f in values]
    return idle, kernel + user  # Kernel time includes idle time.


class Load:
    """One workload per context. All threads observe the same wall deadline."""

    def __init__(self, root: Path, workers: int = 6, seconds: float = 120):
        self.root = Path(root).resolve(strict=True)
        self.workers = min(workers, (os.cpu_count() or 1) - 1)
        if self.workers < 1 or not math.isfinite(seconds) or seconds <= 0:
            raise ValueError("Need two logical CPUs, a positive worker count and a finite duration")
        self.seconds = seconds
        self._stop = threading.Event()
        self._threads = []
        self._errors = []
        self._lock = threading.Lock()
        self._samples = []
        self._cpu = [0.0] * (self.workers + 1)
        self._read = self._write = 0
        self._buffer = random.Random(1901).randbytes(_BLOCK)

    def _active(self):
        return not self._stop.is_set() and time.perf_counter() < self.deadline

    def _compress(self, index):
        begin = time.thread_time()
        while self._active():
            zlib.compress(self._buffer, 3)
            self._cpu[index] = time.thread_time() - begin

    def _io(self):
        start = time.thread_time()
        # Rotate over an 8 MiB working file. At most eight 256 KiB writes/s.
        # Windows deletes this handle's private file on close, even on error.
        with tempfile.TemporaryFile(dir=self.root, prefix="ez-load-", buffering=0) as f:
            buf = bytearray(_BLOCK)
            offset = 0
            while self._active():
                next_io = time.perf_counter() + _PERIOD
                if self._write < _WRITE_LIMIT:
                    f.seek(offset)
                    if f.write(self._buffer) != _BLOCK:
                        raise OSError("Short workload write")
                    self._write += _BLOCK
                    if self._write % (8 * _BLOCK) == 0:
                        os.fsync(f.fileno())
                f.seek(offset)
                if f.readinto(buf) != _BLOCK:
                    raise OSError("Short workload read")
                self._read += _BLOCK
                offset = (offset + _BLOCK) % (32 * _BLOCK)
                self._cpu[-1] = time.thread_time() - start
                self._stop.wait(max(0, min(next_io, self.deadline) - time.perf_counter()))

    def _snapshot(self):
        idle, total = _system()
        return time.perf_counter(), idle, total, sum(self._cpu), self._read, self._write

    def _sample(self):
        while self._active():
            self._stop.wait(min(.5, max(0, self.deadline - time.perf_counter())))
            with self._lock:
                self._samples.append(self._snapshot())
        self._stop.set()

    def _run(self, func, *args):
        try:
            func(*args)
        except BaseException as exc:
            self._errors.append(exc)
            self._stop.set()

    def __enter__(self):
        if self._samples:
            raise RuntimeError("Create a fresh Load for each trial")
        self._samples.append(self._snapshot())
        self.start = self._samples[0][0]
        self.deadline = self.start + self.seconds
        jobs = [(self._compress, i) for i in range(self.workers)]
        jobs.extend([(self._io,), (self._sample,)])
        try:
            for job in jobs:
                t = threading.Thread(target=self._run, args=job, name="ez-load-" + job[0].__name__)
                self._threads.append(t)
                t.start()
            self._stop.wait(min(1, self.seconds / 4))
            if self._errors:
                raise self._errors[0]
            return self
        except BaseException:
            self._close()
            raise

    def _close(self):
        self._stop.set()
        for t in self._threads:
            if t.ident is not None:
                t.join()

    def __exit__(self, kind, value, tb):
        self._close()
        result = self.stats()
        result["errors"] = [str(e) for e in self._errors]
        print("EZLOAD " + json.dumps(result, separators=(",", ":")), flush=True)
        if self._errors and kind is None:
            raise self._errors[0]

    def stats(self, start=None, end=None):
        """Report the measured overlap with [start, end] in perf_counter seconds."""
        with self._lock:
            data = self._samples.copy()
            if self._active():
                data.append(self._snapshot())
        finish = min(data[-1][0], self.deadline)
        a = self.start if start is None else start
        b = finish if end is None else end
        elapsed = max(0, min(finish, b) - max(a, self.start))
        totals = [0.0] * 5
        intervals = 0
        for left, right in zip(data, data[1:]):
            width = min(b, finish, right[0]) - max(a, left[0])
            if width <= 0:
                continue
            weight = width / (right[0] - left[0])
            for index in range(5):
                totals[index] += weight * (right[index+1] - left[index+1])
            intervals += 1
        idle, total, cpu, reads, writes = totals
        busy = max(0, total - idle)
        return dict(system_cpu_pct=round(100 * busy / total, 2) if total else None,
                    system_cpu_s=round(busy / 10_000_000, 3), cpu_s=round(cpu, 3),
                    read_bytes=round(reads), write_bytes=round(writes),
                    elapsed_s=round(elapsed, 3), workers=self.workers, samples=intervals,
                    expired=finish >= self.deadline,
                    coverage_pct=round(100 * elapsed / (b - a), 2) if b > a else 0)
