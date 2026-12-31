"""Serial Explorer startup and restore trials with measured CPU and file I/O.

Each trial builds its own pair from synthetic input. Every second candidate
trial is followed by the same case on the optional baseline. With --paired,
both programs do every case in alternating order. Failures count against
the original 55-second budget and are never retried.
"""
import argparse
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
from integration import check, sha256


CASES = (("compressed", "launch15.py", ()),
         ("numbered", "launch14.py", ("--numbered",)),
         ("raw", "launch14.py", ()))


def trial(app, case, workers, base):
    label, script, flags = case
    child = subprocess.run([sys.executable, "-X", "utf8", "-B",
                            Path(__file__).with_name(script), app, "--workers", str(workers),
                            "--temp-dir", base, *flags],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           encoding="utf8", errors="replace")
    print(child.stdout, end="", flush=True)
    check(child.returncode == 0, f"{label} process exit={child.returncode}")
    trace, = [json.loads(line[9:]) for line in child.stdout.splitlines()
              if line.startswith("EZTIMING ")]
    check(trace["status"] == "pass" and trace["stage"] == "done", "Incomplete restore")
    check(0 <= trace["invoke_s"] <= trace["ready_s"] <= 55, "Startup budget exceeded")
    check(trace["post_click_s"] == round(trace["ready_s"] - trace["invoke_s"], 3),
          "Inconsistent interval")
    load = trace["load"]
    check(not load["expired"] and load["coverage_pct"] == 100 and load["samples"] > 0,
          "Load did not cover the whole startup interval")
    check(load["system_cpu_pct"] is not None and load["cpu_s"] > 0
          and load["read_bytes"] > 0 and load["write_bytes"] > 0,
          "Missing CPU or file I/O workload")
    return trace


def run_rounds(app, baseline, rounds, workers, base, paired=False):
    versions = {"v1.9": (app, rounds)}
    if baseline:
        versions["v1.8"] = (baseline, rounds if paired else rounds // 2)
    samples = {v: [] for v in versions}
    for version, (binary, count) in versions.items():
        print(f"{version} app SHA-256={sha256(binary)} trials={count} "
              f"requested_workers={workers}", flush=True)
    for n in range(1, rounds + 1):
        case = CASES[(n - 1) % len(CASES)]
        order = list(versions.items())
        if paired and n % 2:
            order.reverse()
        for version, (binary, count) in order:
            if not paired and version == "v1.8" and n % 2:
                continue
            index = n if paired or version == "v1.9" else n // 2
            trial_id = f"{version} trial {index}/{count} {case[0]}"
            print(trial_id, flush=True)
            try:
                samples[version].append(trial(binary, case, workers, base))
            except (AssertionError, OSError, ValueError, TypeError, KeyError) as exc:
                print(f"FAIL {trial_id} {exc}", flush=True)
    passed = True
    for version, traces in samples.items():
        count = versions[version][1]
        print(f"{version} Explorer trials {len(traces)}/{count} passed, no trial repeated", flush=True)
        passed &= len(traces) == count
        if traces:
            for field in ("ready_s", "post_click_s", "system_cpu_pct"):
                values = [(row["load"] if field == "system_cpu_pct" else row)[field]
                          for row in traces]
                print(f"{version} {field} min={min(values):.3f} "
                      f"median={statistics.median(values):.3f} max={max(values):.3f}", flush=True)
    return 0 if passed else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("--baseline", type=Path, help="v1.8 application")
    parser.add_argument("--paired", action="store_true",
                        help="Run both builds in every round. Alternate which build runs first.")
    parser.add_argument("--rounds", type=int, default=6, help="Number of v1.9 trials")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--temp-dir", type=Path, default=Path(tempfile.gettempdir()))
    args = parser.parse_args()
    if args.rounds < 1 or args.workers < 1:
        parser.error("Use positive counts for trials and workers")
    if args.baseline and args.rounds < 2:
        parser.error("A baseline requires at least two v1.9 trials")
    if args.paired and (not args.baseline or args.rounds % 2):
        parser.error("--paired needs a baseline and an even number of rounds")
    old = args.baseline.resolve(strict=True) if args.baseline else None
    raise SystemExit(run_rounds(args.app.resolve(strict=True), old, args.rounds,
                                args.workers, args.temp_dir.resolve(strict=True), args.paired))
