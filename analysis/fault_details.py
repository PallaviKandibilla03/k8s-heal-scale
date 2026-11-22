"""Detail checks for the fault analysis (input: the CSV written by fault_events.py).

Reports: duplicate faults; scale-ups within H = 76 s by target and fault type, for all HPA faults and
for those at utilisation >= 0.50; how many runs with such faults had at least one scale-up; for each
fault-associated scale-up (within T_r), whether the killed pod was busy or idle and the load each of
the target's pods carried 60-300 s after the scale-up (added pods marked *); and the measured-phase
scaling actions of the follow-up C0 runs by cause.
Usage: python3 analysis/fault_details.py FAULT_EVENTS_CSV
"""
import csv
import json
import os
import statistics
import sys
from collections import Counter, defaultdict

from run_data import manifest, series

H_S, TR_S = 76, 600


def run_dir(run_id):
    return os.path.join("data", "raw", run_id, "a1")


def faults_of(d):
    with open(os.path.join(d, "faults.jsonl")) as f:
        return [json.loads(line) for line in f if line.strip()]


def main(path):
    rows = list(csv.DictReader(open(path)))
    print(f"faults: {len(rows)} rows, {len({(r['run_id'], r['fault']) for r in rows})} unique (run, fault)")
    k = lambda s: sum(r["scaleup_within_H"] == "True" for r in s)
    near = [r for r in rows if r["util_at_fault"] and float(r["util_at_fault"]) >= 0.50]
    print("\nScale-ups within 76 s by target and fault type (all HPA faults | utilisation >= 0.50)")
    for key in sorted({(r["target"], r["action"]) for r in rows}):
        a = [r for r in rows if (r["target"], r["action"]) == key]
        b = [r for r in near if (r["target"], r["action"]) == key]
        print(f"   {key[0]:22s} {key[1]:14s} {k(a)}/{len(a):<4d} | {k(b)}/{len(b)}")
    runs = defaultdict(list)
    for r in near:
        runs[r["run_id"]].append(r["scaleup_within_H"] == "True")
    print(f"\nRuns with faults at utilisation >= 0.50: {len(runs)}; with a scale-up within 76 s: {sum(any(v) for v in runs.values())}")

    print("\nFault-associated scale-ups (within 600 s): killed pod, and pod loads 60-300 s after the scale-up (* = added)")
    for r in rows:
        if r["scaleup_within_Tr"] != "True":
            continue
        d = run_dir(r["run_id"])
        f = next(x for x in faults_of(d) if x["fault"] == int(r["fault"]))
        t_up = f["created"] + float(r["scaleup_delay_s"])
        util = {p: sorted(v) for p, v in series(d, "cpu_util_all", "pod").items() if p.startswith(r["target"] + "-")}
        added = {p for p, v in util.items() if v and v[0][0] > t_up - 5}
        loads = {p: statistics.mean(w) for p in util for w in [[x for t, x in util[p] if t_up + 60 <= t <= t_up + 300]] if w}
        hit = float(r["hit_util"]) if r["hit_util"] else None
        state = "?" if hit is None else ("busy" if hit >= 0.2 else "idle")
        print(f"   {r['run_id']:20s} {r['condition']:3s} f{r['fault']} {r['action']:14s} {r['target']:22s} killed pod {state} "
              f"({'-' if hit is None else f'{hit:.2f}'}), scale-up after {float(r['scaleup_delay_s']):.0f} s; loads: "
              + "  ".join(f"{loads[p]:.2f}{'*' if p in added else ''}" for p in sorted(loads, key=lambda p: -loads[p])))

    print("\nMeasured-phase scaling actions in follow-up C0 runs, by cause")
    causes = Counter()
    for run in sorted({r["run_id"] for r in rows if r["condition"] == "C0" and r["run_id"].startswith("followup")}):
        d = run_dir(run)
        m, faults = manifest(d), faults_of(d)
        for name, pts in series(d, "hpa_desired_replicas", "horizontalpodautoscaler").items():
            rose_in_warmup, prev = False, None
            for t, v in sorted(pts):
                if prev is not None and v != prev:
                    if m["k6_start"] <= t < m["measured_start"] and v > prev:
                        rose_in_warmup = True
                    elif m["measured_start"] <= t <= m["measured_end"]:
                        if v < prev:
                            causes["scale-down, after a warm-up rise" if rose_in_warmup else "scale-down, other"] += 1
                        else:
                            gap = [t - x["created"] for x in faults if x["target"] == name and t > x["created"]]
                            near_s = min(gap) if gap else None
                            causes["scale-up within 76 s of a fault on the same service" if near_s is not None and near_s <= H_S
                                   else "scale-up 76-600 s after a fault on the same service" if near_s is not None and near_s <= TR_S
                                   else "scale-up, no recent fault on the same service"] += 1
                prev = v
    for cause, n in causes.most_common():
        print(f"   {n:3d}  {cause}")


if __name__ == "__main__":
    main(sys.argv[1])
