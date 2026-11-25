"""Secondary metrics per condition: n, mean, min and max of each metric in the analysis/metrics.py output.
Usage: python3 analysis/metrics_summary.py METRICS_CSV
"""
import csv
import math
import statistics
import sys
from collections import defaultdict

METRICS = ["oscillation", "recovery_s", "stable_s", "p95_ms", "success_pct", "slo_violation_s", "cost_per_1000"]
ORDER = ["B-S", "B-F", "C0", "C1", "C2", "C3", "C4"]


def num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def main(path):
    by = defaultdict(list)
    for r in csv.DictReader(open(path)):
        by[r["condition"]].append(r)
    for m in METRICS:
        print(f"\n{m}")
        for c in sorted(by, key=lambda c: ORDER.index(c) if c in ORDER else 99):
            v = [x for x in (num(r[m]) for r in by[c]) if x is not None]
            if v:
                print(f"   {c:5s} n={len(v):2d}  mean {statistics.mean(v):10.4g}  min {min(v):10.4g}  max {max(v):10.4g}")
            else:
                print(f"   {c:5s} n= 0  (not applicable)")


if __name__ == "__main__":
    main(sys.argv[1])
