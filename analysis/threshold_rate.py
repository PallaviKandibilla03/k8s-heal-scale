"""Threshold-proximity rate R* from the pilot scaling-only runs (supervisor request, 2026-11-12).

Rule, fixed before any run at R*: R* is the arrival rate at which the most heavily loaded
autoscaled service has a mean HPA-view utilisation of 0.57 (95% of the 0.60 target) under B-S.
The HPA view is the mean of cpu_util_all over that service's pods at each 15 s sample; its mean
over the measured phase is taken per run, then averaged over runs. Utilisation is taken as
proportional to the arrival rate (pilot probe: frontend 28/54/96/202 m at 5/10/20/40 per s).
R* is rounded down to 0.1 iteration/s.
Usage: python3 analysis/threshold_rate.py RUN_DIR [...]
"""
import math
import statistics
import sys

from run_data import manifest, series

SERVICES = ["frontend", "productcatalogservice", "currencyservice"]
TARGET, FRACTION = 0.60, 0.95


def hpa_view(run_dir):
    m = manifest(run_dir)
    lo, hi = m["measured_start"], m["measured_end"]
    util = series(run_dir, "cpu_util_all", "pod")
    means = {}
    for s in SERVICES:
        by_t = {}
        for pod, pts in util.items():
            if pod.startswith(s + "-"):
                for t, v in pts:
                    if lo <= t <= hi:
                        by_t.setdefault(t, []).append(v)
        means[s] = statistics.mean(statistics.mean(v) for v in by_t.values())
    return m, means


def main(run_dirs):
    per_run, rates = [], set()
    for d in run_dirs:
        m, means = hpa_view(d)
        rates.add(m["rate"])
        per_run.append(means)
        print(f"{m['run_id']:22s} " + "  ".join(f"{s} {means[s]:.3f}" for s in SERVICES))
    if len(rates) != 1:
        raise SystemExit(f"runs differ in rate: {sorted(rates)}")
    rate = rates.pop()
    avg = {s: statistics.mean(r[s] for r in per_run) for s in SERVICES}
    top = max(SERVICES, key=avg.get)
    r_star = math.floor(rate * TARGET * FRACTION / avg[top] * 10) / 10
    print(f"\nmean at R = {rate:g}:  " + "  ".join(f"{s} {avg[s]:.3f}" for s in SERVICES))
    print(f"most loaded: {top}; R* = floor({rate:g} x {TARGET * FRACTION:.2f} / {avg[top]:.3f}) = {r_star} iterations/s")
    print("predicted at R*:  " + "  ".join(f"{s} {avg[s] * r_star / rate:.3f}" for s in SERVICES))


if __name__ == "__main__":
    main(sys.argv[1:])
