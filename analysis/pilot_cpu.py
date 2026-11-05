"""Mean CPU utilisation per autoscaled Deployment over a window of a run, as % of HPA target.

Pilot R calibration (Methodology 2.3): under B-S, frontend should settle at 3 replicas with
mean CPU at 70-90% of target; productcatalogservice and currencyservice at 50-95%, otherwise
their CPU request is adjusted once. At each sample the per-pod values are averaged (as the
HPA does), then averaged over the window. For a service outside 50-95%, the request that
would place it at 80% of target (the frontend calibration midpoint) is suggested.
Usage: python3 analysis/pilot_cpu.py data/raw/<run_id>/a<attempt> [START_S END_S]
START_S and END_S are seconds from the start of k6 (default: measured phase, 300-2100).
"""
import statistics
import sys
from collections import defaultdict

from run_data import manifest, series

TARGET = 0.60
CURRENT_REQUEST_M = 100
AUTOSCALED = ("frontend", "productcatalogservice", "currencyservice")


def main(run_dir, start_s=300, end_s=2100):
    m = manifest(run_dir)
    lo, hi = m["k6_start"] + start_s, m["k6_start"] + end_s
    samples = defaultdict(lambda: defaultdict(list))
    for pod, points in series(run_dir, "cpu_util_all", "pod").items():
        deployment = pod.rsplit("-", 2)[0]
        if deployment in AUTOSCALED:
            for t, v in points:
                if lo <= t < hi:
                    samples[deployment][t].append(v)
    print(f"window: {start_s}-{end_s} s from k6 start")
    for d in AUTOSCALED:
        per_sample = [statistics.mean(v) for v in samples[d].values()]
        pods = [len(v) for v in samples[d].values()]
        u = statistics.mean(per_sample)
        pct = 100 * u / TARGET
        line = f"{d:22s} {u:.3f} = {pct:5.1f}% of target  (pods per sample {min(pods)}-{max(pods)})"
        if d != "frontend" and not 50 <= pct <= 95:
            suggested = 5 * round(CURRENT_REQUEST_M * u / (0.8 * TARGET) / 5)
            line += f"  -> outside 50-95%: request {suggested}m would give 80%"
        print(line)


if __name__ == "__main__":
    args = sys.argv[1:]
    main(args[0], *(int(x) for x in args[1:3]))
