"""M2 controller windows in C2 and C3 runs, counting only windows opened during the k6 run.

Windows opened outside the run (e.g. during the namespace reset) are listed but not analysed.
For in-run windows: close reasons, open durations, windows that reached the 300 s cap, windows
still open when the log ends, and the controller's scale_down events during the run.
Usage: python3 analysis/m2_windows.py RUN_DIR [...]
"""
import json
import os
import statistics
import sys
from collections import Counter

from run_data import manifest

CAP_S = 300


def events(run_dir):
    path = os.path.join(run_dir, "kubernetes", "controller.log")
    out = []
    if os.path.exists(path):
        for line in open(path):
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if isinstance(e, dict) and "event" in e and "t" in e:
                out.append(e)
    return sorted(out, key=lambda e: e["t"])


def main(dirs):
    total, durations = Counter(), []
    for d in dirs:
        m = manifest(d)
        if m.get("condition") not in ("C2", "C3"):
            continue
        start, end = m["k6_start"], m["k6_end"]
        c, in_run = Counter(), {}
        for e in events(d):
            dep = e.get("deployment")
            if e["event"] == "open":
                in_run[dep] = start <= e["t"] <= end
                c["opened in run" if in_run[dep] else "opened outside run"] += 1
            elif e["event"] == "close" and dep in in_run:
                if in_run.pop(dep):
                    c[f"closed: {e.get('reason', '?')}"] += 1
                    s = e.get("open_seconds")
                    if s is not None:
                        durations.append(s)
                        if s >= CAP_S - 1:
                            c["reached the 300 s cap"] += 1
            elif e["event"] == "scale_down" and start <= e["t"] <= end:
                c["scale_down during run"] += 1
        c["still open at end of log"] += sum(in_run.values())
        c = Counter({k: v for k, v in c.items() if v})
        print(f"{d.rstrip('/').split('/')[-2]:24s} {m['condition']}  " + "; ".join(f"{k}: {v}" for k, v in sorted(c.items())))
        total += c
    print("\nTotal: " + "; ".join(f"{k}: {v}" for k, v in sorted(total.items())))
    if durations:
        print(f"Open time of in-run windows: n = {len(durations)}, median {statistics.median(durations):.0f} s, "
              f"max {max(durations):.0f} s")


if __name__ == "__main__":
    main(sys.argv[1:])
