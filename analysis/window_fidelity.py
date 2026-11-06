"""Metric-window fidelity: which CPU rate window best matches metrics-server per pod?

For the two observed pilot faults (data/raw/obs-fidelity-01), recomputes each pod's CPU
utilisation (usage rate / CPU request) from the exported container CPU counters with rate windows
of 15, 30 and 60 s, at each moment metrics-server was sampled, and reports the mean absolute
difference from metrics-server over the window from 30 s before to 150 s after the fault, for all
pods and for the replacement pod alone. Criterion, stated in advance: lowest mean absolute
difference over all pods. Uses only CPU values, not scaling outcomes.
Usage: python3 analysis/window_fidelity.py
"""
import csv
import json
import os
import statistics
from collections import defaultdict
from datetime import datetime

OBS = [  # (observation file, run directory, CPU request in millicores, fault time UTC)
    ("data/raw/obs-fidelity-01/currencyservice.jsonl", "data/raw/pilot-tune-b01-c4-t02/a1", 50, "2026-11-05T18:10:04+00:00"),
    ("data/raw/obs-fidelity-01/frontend.jsonl", "data/raw/pilot-tune-b01-c4-t06/a1", 100, "2026-11-05T18:36:38+00:00"),
]
WINDOWS = (15, 30, 60)


def counters(run_dir):
    out = defaultdict(lambda: defaultdict(float))
    with open(os.path.join(run_dir, "prometheus", "container_cpu_seconds.csv"), newline="") as f:
        for row in csv.DictReader(f):
            labels = json.loads(row["labels"])
            out[labels["pod"]][float(row["timestamp"])] += float(row["value"])
    return {pod: sorted(points.items()) for pod, points in out.items()}


def util_at(points, t, window, request_m):
    before = [(ts, v) for ts, v in points if ts <= t]
    if not before:
        return None
    t1, c1 = before[-1]
    older = [(ts, v) for ts, v in before if ts <= t1 - window]
    if not older:
        return None
    t0, c0 = older[-1]
    return (c1 - c0) / (t1 - t0) * 1000 / request_m if t1 > t0 else None


def main():
    errors = {w: [] for w in WINDOWS}
    new_errors = {w: [] for w in WINDOWS}
    for obs_path, run_dir, request_m, fault_iso in OBS:
        fault = datetime.fromisoformat(fault_iso).timestamp()
        cpu = counters(run_dir)
        first_seen = {}
        records = [json.loads(line) for line in open(obs_path)]
        for r in records:
            for item in filter(None, r["metrics_server"].split(",")):
                first_seen.setdefault(item.split("=")[0], r["t"])
        for r in records:
            if not -30 <= r["t"] - fault <= 150:
                continue
            for item in filter(None, r["metrics_server"].split(",")):
                pod, value = item.split("=")
                ms = int(value.rstrip("m")) / request_m
                is_new = first_seen[pod] > fault
                for w in WINDOWS:
                    u = util_at(cpu.get(pod, []), r["t"], w, request_m)
                    if u is not None:
                        errors[w].append(abs(u - ms))
                        if is_new:
                            new_errors[w].append(abs(u - ms))
    print(f"{'window':>7s} {'MAE all pods':>13s} {'n':>5s} {'MAE replacement pod':>20s} {'n':>4s}")
    for w in WINDOWS:
        mae = statistics.mean(errors[w]) if errors[w] else float("nan")
        mae_new = statistics.mean(new_errors[w]) if new_errors[w] else float("nan")
        print(f"{w:5d} s {mae:13.3f} {len(errors[w]):5d} {mae_new:20.3f} {len(new_errors[w]):4d}")
    best = min(WINDOWS, key=lambda w: statistics.mean(errors[w]) if errors[w] else float("inf"))
    print(f"closest to metrics-server over all pods: {best} s")


if __name__ == "__main__":
    main()
