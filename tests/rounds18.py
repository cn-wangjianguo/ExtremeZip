"""Run independent, serial Explorer restores. Only fresh synthetic pairs are opened.
Each trial inherits launch14's 55 s startup budget. Failures are never retried.
"""
import argparse
import json
from pathlib import Path
import statistics
import subprocess
import sys
from integration import check, sha256


def run_rounds(app, rounds):
    print(f"App SHA-256={sha256(app)}", flush=True)
    variants = [("compressed", "launch15.py", []), ("numbered", "launch14.py", ["--numbered"]),
                ("raw", "launch14.py", [])]
    ready, opened, durations = [], [], []
    for i in range(rounds):
        label, script, flags = variants[i % len(variants)]
        print(f"Trial {i+1}/{rounds} {label}", flush=True)
        child = subprocess.run([sys.executable, "-X", "utf8", "-B",
                                Path(__file__).with_name(script), app, *flags],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               encoding="utf8", errors="replace")
        print(child.stdout, end="", flush=True)
        traces = [json.loads(line[9:]) for line in child.stdout.splitlines()
                  if line.startswith("EZTIMING ")]
        if child.returncode or len(traces) != 1 or traces[0]["status"] != "pass":
            print(f"FAIL trial {i+1} (exit={child.returncode})", flush=True)
            continue
        trace = traces[0]
        check(0 <= trace["invoke_s"] <= trace["ready_s"] <= 55, "Invalid startup timing")
        ready.append(trace["ready_s"])
        opened.append(trace["ready_s"]-trace["invoke_s"])
        durations.append(trace["total_s"])
    for k, values in (("start-to-ready",ready),("default-open-to-ready",opened),
                      ("total-including-verify",durations)):
        if values:
            print(f"{k} in seconds min={min(values):.3f} median={statistics.median(values):.3f} "
                  f"max={max(values):.3f}",flush=True)
    print(f"Explorer trials: {len(ready)}/{rounds} passed, no retry", flush=True)
    check(len(ready) == rounds, "One or more Explorer trials failed, see EZTIMING")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("--rounds", type=int, default=6)
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("Use a positive trial count")
    run_rounds(args.app.resolve(strict=True),args.rounds)
