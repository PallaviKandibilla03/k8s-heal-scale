"""Per-pod load of the faulted Deployment just before every fault, and which replica was hit.

For every fault: each pod's mean cpu_util_all over the 60 s before the fault (fraction of its
CPU request), with * on the replica the fault affected (pod-kill: present before the fault,
deleting or gone within 60 s; container-kill: restart count increased within 60 s), and that
replica's share of the Deployment's total load (about 33% means an even split over 3 pods).
Usage: python3 analysis/pilot_pods.py data/raw/<run_id>/a<attempt> [...]
"""
import json
import os
import statistics
import sys

from run_data import series


def load_jsonl(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def faulted_pod(fault, timeline):
    t0, app = fault["created"], fault["target"]
    before = [r for r in timeline if r["t"] <= t0]
    after = [r for r in timeline if t0 < r["t"] <= t0 + 60]
    if not before or not after:
        return None, []
    prev = {p["name"]: p for p in before[-1]["pods"] if p["app"] == app}
    for r in after:
        now = {p["name"]: p for p in r["pods"] if p["app"] == app}
        for name, p in prev.items():
            if fault["action"] == "pod-kill" and (name not in now or now[name]["deleting"]):
                return name, list(prev)
            if fault["action"] == "container-kill" and name in now and now[name]["restarts"] > p["restarts"]:
                return name, list(prev)
    return None, list(prev)


def main(run_dirs):
    for run_dir in run_dirs:
        if not all(os.path.exists(os.path.join(run_dir, f)) for f in ("faults.jsonl", "kubernetes/timeline.jsonl")):
            continue
        run = os.path.basename(os.path.dirname(run_dir))
        faults = load_jsonl(os.path.join(run_dir, "faults.jsonl"))
        timeline = load_jsonl(os.path.join(run_dir, "kubernetes", "timeline.jsonl"))
        util = series(run_dir, "cpu_util_all", "pod")
        for fault in faults:
            t0 = fault["created"]
            hit, pods = faulted_pod(fault, timeline)
            loads = {}
            for name in pods:
                values = [v for t, v in util.get(name, []) if t0 - 60 <= t < t0]
                loads[name] = statistics.mean(values) if values else float("nan")
            total = sum(v for v in loads.values() if v == v)
            listing = "  ".join(f"{'*' if n == hit else ' '}{v:.2f}" for n, v in sorted(loads.items(), key=lambda x: -x[1]))
            share = f"{100 * loads[hit] / total:4.0f}%" if hit and total else "  n/a"
            print(f"{run:24s} f{fault['fault']} {fault['action']:14s} {fault['target']:22s} {listing}   hit share {share}")


if __name__ == "__main__":
    main(sys.argv[1:])
