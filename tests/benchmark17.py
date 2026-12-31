"""Compare the default v1.9 and v1.8 packers on three identical Windows workloads.

Only the explicitly supplied applications are run. Recovery uses --recover and
all timings exclude input generation, recovery and independent hash checks.
"""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import random
from statistics import median
import tempfile
import zipfile

from benchmark16 import generate, measure
from integration import MiB, check, folder, run, scratch, sha256, snapshot


def make_archive(source: Path, target: Path, budget: int) -> None:
    """Stream the sensor log into a real, reproducible DEFLATE archive.

    Cycle the log until the compressed bytes reach the requested size. The
    last compressed block and directory make the final size approximate.
    """
    entry = zipfile.ZipInfo("sensors.log", (2020, 1, 1, 0, 0, 0))
    entry.compress_type = zipfile.ZIP_DEFLATED
    with source.open("rb") as src, target.open("xb") as out:
        with zipfile.ZipFile(out, "w") as z:
            with z.open(entry, "w", force_zip64=True) as member:
                while out.tell() < budget:
                    block = src.read(64 * 1024)
                    if not block:
                        src.seek(0)
                        continue
                    member.write(block)
    with zipfile.ZipFile(target) as z:
        item = z.getinfo(entry.filename)
        check(item.compress_type == zipfile.ZIP_DEFLATED and item.compress_size < item.file_size
              and z.testzip() is None, "Expected a compressed ZIP with a valid CRC")


def inputs(root: Path, mib: int) -> list[tuple[str, Path]]:
    size = mib * MiB
    log = root / "传感器记录.log"
    generate(log, mib)
    archive = root / "已压缩记录.zip"
    make_archive(log, archive, size)

    tree = folder(root, "混合目录")
    text = tree / "观测记录.txt"
    with log.open("rb") as src, text.open("xb") as out:
        remaining = size // 2
        while remaining:
            block = src.read(min(remaining, MiB))
            check(bool(block), "Unexpected end of sensor log")
            out.write(block)
            remaining -= len(block)
    make_archive(text, tree / "数据备份.zip", size // 4)
    rng = random.Random(1701)
    with (tree / "采样.bin").open("xb") as out:
        for _ in range(mib):
            out.write(rng.randbytes(MiB // 8))
    small = folder(tree, "分组")
    folder(tree, "空目录")
    (small / "空文件").touch()
    for i in range(32):
        line = f"{i:02d},温度传感器,测试记录,正常\r\n".encode("utf-8")
        block = line * (4096 // len(line))
        with (small / f"记录{i:02d}.csv").open("xb") as out:
            for _ in range(mib):
                out.write(block)
    return [("log", log), ("deflate", archive), ("mixed", tree)]


def benchmark(app: Path, baseline: Path | None, mib: int, repeat: int, base: Path) -> None:
    builds = [("1.9", app)]
    if baseline:
        check(not app.samefile(baseline), "Supply different v1.8 and v1.9 applications")
        builds.insert(0, ("1.8", baseline))
    print(f"Windows logical CPUs={os.cpu_count()}, target={mib} MiB per workload, "
          f"repeats={repeat}, sensor seed=1601, random seed=1701")
    for label, binary in builds:
        print(f"v{label} default --pack, SHA-256={sha256(binary)}", flush=True)
    print("Wall time includes process startup, packing, write and flush. CPU/wall is "
          "process CPU seconds divided by wall seconds. Peak WS sampled every 25 ms.")
    print("Rate uses actual input bytes. Output % includes both ZIP and EXE.")
    summary = []
    with scratch(str(base)) as tmp:
        for scenario, source in inputs(tmp, mib):
            expected = snapshot([source])
            size = (sum(p.stat().st_size for p in source.rglob("*") if p.is_file())
                    if source.is_dir() else source.stat().st_size)
            manifest = "\n".join(f"{k}\t{v}" for k, v in sorted(expected.items()))
            digest = (hashlib.sha256(manifest.encode()).hexdigest() if source.is_dir()
                      else expected[source.name])
            kind = "manifest" if source.is_dir() else "file"
            print(f"RUN {scenario}, input={size:,} B, entries={len(expected)}, "
                  f"{kind} SHA-256={digest}", flush=True)
            results = {label: [] for label, _ in builds}
            for turn in range(repeat):
                for label, binary in (builds if turn % 2 == 0 else reversed(builds)):
                    with scratch(str(tmp)) as case:
                        out = folder(case, "输出")
                        # Warm the same source cache before measuring each build.
                        check(snapshot([source]) == expected, "Source changed before pack")
                        sec, cpu, peak = measure([str(binary), "--pack", str(out), str(source)])
                        ticket = out / (source.stem + ".zip")
                        exe = out / "专属解压器.exe"
                        check(set(out.iterdir()) == {ticket, exe}, "Expected two output files")
                        z, e = ticket.stat().st_size, exe.stat().st_size
                        check(0 < z <= 1000 and e > 0, "Unexpected ZIP or EXE length")
                        with zipfile.ZipFile(ticket) as arc:
                            check(arc.infolist() and arc.testzip() is None, "Invalid ZIP CRC")
                        dest = folder(case, "还原")
                        run(binary, "--recover", exe, ticket, dest)
                        check(snapshot(list(dest.iterdir())) == expected, "Restored data differs")
                        check(snapshot([source]) == expected, "Input changed during test")
                        check(set(out.iterdir()) == {ticket, exe}, "Delivery directory changed")
                        ratio = 100 * (z + e) / size
                        results[label].append((sec, cpu, cpu/sec, peak, z+e, ratio))
                        print(f"PASS {turn+1} {scenario} v{label} pack={sec:.3f}s "
                              f"rate={size/MiB/sec:.2f} MiB/s CPU={cpu:.3f}s "
                              f"CPU/wall={cpu/sec:.2f} peakWS={peak:.1f} MiB ZIP={z} B "
                              f"EXE={e:,} B combined={z+e:,} B ratio={ratio:.4f}% SHA-256 OK",
                              flush=True)
            for label, rows in results.items():
                sec, cpu, parallel, peak, total, ratio = map(median, zip(*rows))
                summary.append(f"{scenario:8} {label} {sec:8.3f} {size/MiB/sec:9.2f} "
                               f"{cpu:8.3f} {parallel:8.2f} {peak:10.1f} "
                               f"{total:12,.0f} {ratio:10.4f}")
    print("Medians   ver   pack_s     MiB/s    CPU_s CPU/wall peakWS_MiB "
          "   combined_B   output_pct")
    print("\n".join(summary), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path, help="Trusted v1.9 main application")
    parser.add_argument("--baseline", type=Path, help="Trusted v1.8 main application")
    parser.add_argument("--mib", type=int, default=64)
    parser.add_argument("--repeat", type=int, default=2, help="Alternate the build order")
    parser.add_argument("--temp-dir", type=Path, default=Path(tempfile.gettempdir()))
    args = parser.parse_args()
    if args.mib < 1 or args.repeat < 1:
        parser.error("--mib and --repeat must both be positive")
    benchmark(args.app.resolve(strict=True),
              args.baseline.resolve(strict=True) if args.baseline else None,
              args.mib, args.repeat, args.temp_dir.resolve(strict=True))
