"""Secondary metrics per run (Methodology Table 2), one value per run.

  oscillation      changes of direction in HPA desired replicas r(t) during the measured phase,
                   summed over the autoscaled Deployments
  recovery_s       mean over faults of: fault -> faulted Deployment again has its pre-fault
                   number of Ready pods (2-second harness timeline)
  stable_s         mean over faults of: fault -> start of the first period of at least 300 s
                   with no scaling action on any autoscaled Deployment, censored at 600 s
  p95_ms           95th percentile of k6 request duration in the measured phase
                   (statistics.quantiles, inclusive method = linear interpolation)
  success_pct      successful requests / requests sent in the measured phase (k6 http_req_failed)
  slo_violation_s  60 s x number of fixed one-minute windows, from the start of the measured phase
                   to the end of the cool-down, whose p95 exceeds the SLO threshold or whose
                   success rate is below 99%
  cost_per_1000    CPU-request-attributed cost of the autoscaled pods over the measured phase
                   (Equation 2, u = on-demand price per hour / 2 vCPU) per 1,000 successful requests
Usage: python3 analysis/metrics.py --price USD_PER_HOUR [--slo-ms 500] [--out CSV] RUN_DIR [...]
"""
import argparse
import csv
import gzip
import os
import statistics

from classify import actions_from_series
from pilot_timing import fault_timings, load_jsonl
from run_data import manifest, replica_histories, series

AUTOSCALED = ("frontend", "productcatalogservice", "currencyservice")
STABLE_S, STABLE_CENSOR_S = 300, 600
TEST_SECONDS, STEP_S, WINDOW_S = 2700, 15, 60
FIELDS = ["run_id", "condition", "oscillation", "recovery_s", "stable_s", "p95_ms",
          "success_pct", "slo_violation_s", "cost_per_1000", "requests", "faults"]


def p95(values):
    return statistics.quantiles(values, n=100, method="inclusive")[94] if len(values) >= 2 else float("nan")


def k6_requests(run_dir, start, end):
    durations, failed = [], []
    with gzip.open(os.path.join(run_dir, "k6", "requests.csv.gz"), "rt", newline="") as f:
        for row in csv.DictReader(f):
            name = row["metric_name"]
            if name in ("http_req_duration", "http_req_failed"):
                t = float(row["timestamp"])
                if start <= t < end:
                    (durations if name == "http_req_duration" else failed).append((t, float(row["metric_value"])))
    return durations, failed


def oscillation(histories, start, end):
    total = 0
    for samples in histories.values():
        directions = [a.up for a in actions_from_series(samples) if start <= a.t < end]
        total += sum(1 for x, y in zip(directions, directions[1:]) if x != y)
    return total


def time_to_stable(fault_t, action_times):
    start = fault_t
    for a in sorted(t for t in action_times if t >= fault_t):
        if a - start >= STABLE_S:
            break
        start = a
    return min(start - fault_t, STABLE_CENSOR_S)


def cost(run_dir, start, end, price):
    u = price / 2
    total = 0.0
    for pod, points in series(run_dir, "pod_cpu_request", "pod").items():
        if pod.rsplit("-", 2)[0] in AUTOSCALED:
            total += sum(v * STEP_S for t, v in points if start <= t < end) / 3600 * u
    return total


def run_metrics(run_dir, price, slo_ms):
    m = manifest(run_dir)
    ms, me, end = m["measured_start"], m["measured_end"], m["k6_start"] + TEST_SECONDS
    durations, failed = k6_requests(run_dir, ms, end)
    d_meas = [v for t, v in durations if t < me]
    f_meas = [v for t, v in failed if t < me]
    successes = sum(1 for v in f_meas if v == 0)

    violated = 0
    for w in range(int(ms), int(end), WINDOW_S):
        d = [v for t, v in durations if w <= t < w + WINDOW_S]
        f = [v for t, v in failed if w <= t < w + WINDOW_S]
        if d and (p95(d) > slo_ms or 1 - statistics.mean(f) < 0.99):
            violated += 1

    histories = replica_histories(run_dir)
    recoveries, stables = [], []
    faults_path = os.path.join(run_dir, "faults.jsonl")
    if os.path.exists(faults_path):
        timeline = load_jsonl(os.path.join(run_dir, "kubernetes", "timeline.jsonl"))
        action_times = [a.t for samples in histories.values() for a in actions_from_series(samples)]
        for fault in load_jsonl(faults_path):
            recovery, _, _ = fault_timings(run_dir, fault, timeline, {})
            if recovery is not None:
                recoveries.append(recovery)
            stables.append(time_to_stable(fault["created"], action_times))

    nan = float("nan")
    return {"run_id": m["run_id"], "condition": m["condition"],
            "oscillation": oscillation(histories, ms, me),
            "recovery_s": statistics.mean(recoveries) if recoveries else nan,
            "stable_s": statistics.mean(stables) if stables else nan,
            "p95_ms": p95(d_meas),
            "success_pct": 100 * successes / len(f_meas) if f_meas else nan,
            "slo_violation_s": WINDOW_S * violated,
            "cost_per_1000": 1000 * cost(run_dir, ms, me, price) / successes if successes else nan,
            "requests": len(f_meas), "faults": len(stables)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--price", type=float, required=True)
    p.add_argument("--slo-ms", type=float, default=500)
    p.add_argument("--out")
    p.add_argument("run_dirs", nargs="+")
    a = p.parse_args()
    rows = [run_metrics(d, a.price, a.slo_ms) for d in a.run_dirs]
    print(" ".join(f"{h:>15s}" if i else f"{h:24s}" for i, h in enumerate(FIELDS)))
    for r in rows:
        print(" ".join(f"{r[h]:>15.4g}" if isinstance(r[h], float) else
                       (f"{r[h]:>15}" if i else f"{r[h]:24s}") for i, h in enumerate(FIELDS)))
    if a.out:
        with open(a.out, "w", newline="") as f:
            writer = csv.DictWriter(f, FIELDS)
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
