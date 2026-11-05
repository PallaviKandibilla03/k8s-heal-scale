"""Per-fault timings for the pilot, from the harness 2-second timeline and the fault record.

For every fault of a run, prints:
  recovery            fault -> faulted Deployment has its pre-fault number of Ready pods again
                      (pod-kill values give H = p95 + 60 s, max 300 s; also pod recovery time)
  first_action        fault -> first change in the faulted Deployment's HPA desired replicas (D_max)
  replacement_metric  fault -> first cpu_util_all sample of a pod created after the fault
                      (pod start-up plus metric delay; must not exceed 300 s for T_r = 600 s)
Values are None when the event did not occur within T_r = 600 s. If a fault's effect is
confirmed but the Ready count never drops in the 2 s timeline, recovery is 0 s.
Usage: python3 analysis/pilot_timing.py data/raw/<run_id>/a<attempt> [...]
"""
import json
import os
import sys

from pilot_pods import faulted_pod
from run_data import series

T_R = 600


def load_jsonl(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def ready(record, app):
    return sum(1 for p in record["pods"] if p["app"] == app and p["ready"] and not p["deleting"])


def fault_timings(run_dir, fault, timeline, util_first_seen):
    t0, app = fault["created"], fault["target"]
    before = [r for r in timeline if r["t"] <= t0]
    after = [r for r in timeline if t0 < r["t"] <= t0 + T_R]
    if not before:
        return None, None, None
    pre_ready = ready(before[-1], app)
    pre_desired = before[-1]["hpa"].get(app, {}).get("desired")
    pre_pods = {p["name"] for p in before[-1]["pods"] if p["app"] == app}

    recovery, dropped = None, False
    for r in after:
        if ready(r, app) < pre_ready:
            dropped = True
        elif dropped:
            recovery = r["t"] - t0
            break
    if recovery is None and not dropped and faulted_pod(fault, timeline)[0] is not None:
        recovery = 0.0  # effect confirmed but no drop in Ready pods at the 2 s timeline resolution

    first_action = None
    for r in after:
        desired = r["hpa"].get(app, {}).get("desired")
        if pre_desired is not None and desired is not None and desired != pre_desired:
            first_action = r["t"] - t0
            break

    new_pods = {p["name"] for r in after for p in r["pods"] if p["app"] == app} - pre_pods
    firsts = [util_first_seen[p] for p in new_pods if p in util_first_seen and util_first_seen[p] > t0]
    replacement_metric = min(firsts) - t0 if firsts else None
    return recovery, first_action, replacement_metric


def main(run_dirs):
    fmt = lambda v: "None" if v is None else f"{v:6.1f} s"
    for run_dir in run_dirs:
        faults = load_jsonl(os.path.join(run_dir, "faults.jsonl"))
        timeline = load_jsonl(os.path.join(run_dir, "kubernetes", "timeline.jsonl"))
        util_first_seen = {pod: pts[0][0] for pod, pts in series(run_dir, "cpu_util_all", "pod").items() if pts}
        for fault in faults:
            rec, act, met = fault_timings(run_dir, fault, timeline, util_first_seen)
            print(f"{os.path.basename(os.path.dirname(run_dir))} f{fault['fault']} {fault['action']:14s} "
                  f"{fault['target']:22s} recovery={fmt(rec)} first_action={fmt(act)} replacement_metric={fmt(met)}")


if __name__ == "__main__":
    main(sys.argv[1:])
