"""Pilot timing decisions (Methodology 2.2, 2.3, 3.4) from every fault in the valid pilot runs.

  H        p95 (inclusive quantiles) of all pod-kill recovery times + 60 s, rounded up to whole
           seconds, capped at 300 s
  T_r      kept at 600 s only if the longest replacement-pod metric delay (pod start-up plus
           metric delay) is at most 300 s
  D_max    longest fault-to-scaling-action delay; not estimable if no fault was followed by an
           action within T_r
Usage: python3 analysis/pilot_summary.py RUN_DIR [...]
"""
import math
import os
import statistics
import sys

from pilot_timing import fault_timings, load_jsonl
from run_data import series
from validity import check


def main(run_dirs):
    pod_kill, container_kill, actions, metric_delays, faults, used = [], [], [], [], 0, 0
    for run_dir in run_dirs:
        if not os.path.exists(os.path.join(run_dir, "faults.jsonl")):
            continue
        valid, reasons = check(run_dir)
        if not valid:
            print(f"excluded (invalid): {run_dir}: {'; '.join(reasons)}")
            continue
        used += 1
        timeline = load_jsonl(os.path.join(run_dir, "kubernetes", "timeline.jsonl"))
        first_seen = {pod: pts[0][0] for pod, pts in series(run_dir, "cpu_util_all", "pod").items() if pts}
        for fault in load_jsonl(os.path.join(run_dir, "faults.jsonl")):
            faults += 1
            recovery, action, metric = fault_timings(run_dir, fault, timeline, first_seen)
            if recovery is not None:
                (pod_kill if fault["action"] == "pod-kill" else container_kill).append(recovery)
            if action is not None:
                actions.append(action)
            if metric is not None:
                metric_delays.append(metric)

    print(f"{used} valid runs with faults, {faults} faults")
    if len(pod_kill) >= 2:
        p95 = statistics.quantiles(pod_kill, n=100, method="inclusive")[94]
        h = min(math.ceil(p95 + 60), 300)
        print(f"pod-kill recovery: n={len(pod_kill)}, min {min(pod_kill):.1f} s, median "
              f"{statistics.median(pod_kill):.1f} s, max {max(pod_kill):.1f} s, p95 {p95:.1f} s")
        print(f"H = ceil({p95:.1f} + 60) = {h} s")
    if container_kill:
        below = sum(1 for x in container_kill if x == 0)
        print(f"container-kill recovery: n={len(container_kill)}, {min(container_kill):.1f}-{max(container_kill):.1f} s"
              f" ({below} below the 2 s timeline resolution, recorded as 0 s)")
    if metric_delays:
        worst = max(metric_delays)
        print(f"replacement-pod metric delay: n={len(metric_delays)}, max {worst:.1f} s -> "
              f"T_r = 600 s {'retained (<= 300 s)' if worst <= 300 else 'must be increased (> 300 s)'}")
    if actions:
        print(f"D_max = {max(actions):.1f} s over {len(actions)} faults followed by a scaling action")
    else:
        print(f"D_max not estimable: no scaling action followed any of the {faults} faults")


if __name__ == "__main__":
    main(sys.argv[1:])
