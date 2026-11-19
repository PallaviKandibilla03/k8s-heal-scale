"""Summary of the threshold-proximity runs (DEVIATIONS.md #6 and #7), descriptive only.

Per run: validity (analysis/validity.py), rate, measured-phase HPA-view utilisation per autoscaled
service, every change in HPA desired replicas (Prometheus series, the classifier's input) with its
phase and the most recent earlier fault, and the spurious-action count from analysis/spurious.py.
Totals per condition and the per-block C0 minus B-S difference cover block runs only
(block names starting threshold-b); the confirmation run is listed but not totalled.
Usage: python3 analysis/threshold_summary.py RUN_DIR [...]
"""
import json
import os
import re
import statistics
import subprocess
import sys

from run_data import manifest, series
from validity import check

HERE = os.path.dirname(os.path.abspath(__file__))
SERVICES = ["frontend", "productcatalogservice", "currencyservice"]


def phase(m, t):
    if t < m["k6_start"]:
        return "before load"
    return "warm-up" if t < m["measured_start"] else ("measured" if t <= m["measured_end"] else "cool-down")


def spurious(run_dir):
    out = subprocess.run([sys.executable, os.path.join(HERE, "spurious.py"), run_dir],
                         capture_output=True, text=True).stdout
    found = re.search(r"total spurious actions in measured phase: (\d+)", out)
    return int(found.group(1)) if found else None


def utilisation(run_dir, m):
    util, result = series(run_dir, "cpu_util_all", "pod"), {}
    for s in SERVICES:
        by_t = {}
        for pod, pts in util.items():
            if pod.startswith(s + "-"):
                for t, v in pts:
                    if m["measured_start"] <= t <= m["measured_end"]:
                        by_t.setdefault(t, []).append(v)
        result[s] = statistics.mean(statistics.mean(v) for v in by_t.values())
    return result


def actions(run_dir, m, faults):
    found = []
    for name, pts in series(run_dir, "hpa_desired_replicas", "horizontalpodautoscaler").items():
        prev = None
        for t, v in sorted(pts):
            if prev is not None and v != prev:
                earlier = [f for f in faults if f["created"] <= t]
                found.append((t, name, prev, v, phase(m, t), earlier[-1] if earlier else None))
            prev = v
    return sorted(found, key=lambda a: a[0])


def main(run_dirs):
    totals, by_block = {}, {}
    for d in run_dirs:
        m = manifest(d)
        valid, reasons = check(d)
        path = os.path.join(d, "faults.jsonl")
        faults = [json.loads(l) for l in open(path)] if os.path.exists(path) else []
        acts, n_spur, util = actions(d, m, faults), spurious(d), utilisation(d, m)
        t0 = m["k6_start"]
        print(f"{m['run_id']}  {m['condition']}  rate {m['rate']:g}  {'valid' if valid else 'INVALID: ' + '; '.join(reasons)}")
        print("   utilisation (measured phase): " + "  ".join(f"{s} {util[s]:.3f}" for s in SERVICES))
        if faults:
            print("   faults: " + "; ".join(f"+{f['created'] - t0:.0f} s {f['action']} {f['target']}" for f in faults))
        for t, name, a, b, ph, f in acts:
            since = f"{t - f['created']:.0f} s after fault {f['fault']} ({f['action']} {f['target']})" if f else "no earlier fault"
            print(f"   scaling: +{t - t0:.0f} s {name} {a:g} -> {b:g} ({ph}, {since})")
        if not acts:
            print("   scaling: none")
        print(f"   spurious actions (measured phase): {n_spur}")
        if not m["block"].startswith(("threshold-b", "followup-")) or not valid:
            continue
        c = totals.setdefault(m["condition"], {"runs": 0, "faults": 0, "warm-up": 0, "measured": 0, "cool-down": 0, "spurious": 0})
        c["runs"] += 1; c["faults"] += len(faults); c["spurious"] += n_spur or 0
        for a in acts:
            if a[4] != "before load":
                c[a[4]] += 1
        by_block.setdefault(m["block"], {})[m["condition"]] = n_spur
    print("\nTotals over valid block runs")
    for cond, c in sorted(totals.items()):
        print(f"   {cond:4s} runs {c['runs']}  faults {c['faults']}  scaling actions: warm-up {c['warm-up']}, "
              f"measured {c['measured']}, cool-down {c['cool-down']}  spurious {c['spurious']}")
    print("Per block, spurious C0 minus B-S: " + "  ".join(
        f"{b} {v['C0'] - v['B-S']:+d}" for b, v in sorted(by_block.items()) if "C0" in v and "B-S" in v))


if __name__ == "__main__":
    main(sys.argv[1:])
