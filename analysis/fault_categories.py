"""Second-round fault analysis, following supervisor feedback on 25 Nov 2026.

1. Scale-ups at two window lengths (76 s and 120 s), per fault and per run.
2. Run-level comparison: native-HPA runs with a fault at utilisation >= 0.50 against native-HPA
   runs whose faults were all below 0.50 (one-sided Fisher exact test).
3. Each fault-associated scale-up (within T_r = 600 s) placed in one of three categories:
   reversed (spurious candidate), kept and effective, kept but ineffective. A scale-up is
   effective if the added pods' mean CPU utilisation 60-300 s after it is at least EFFECTIVE.
Usage: python3 analysis/fault_categories.py FAULT_EVENTS_CSV
"""
import csv
import json
import os
import statistics
import sys
from math import comb

from run_data import series

MITIGATIONS = ("C1", "C2", "C3")
DEFAULT_HPA = ("C0", "C4", "C4-t01")
NEAR = 0.50
WINDOWS = (76, 120)
EFFECTIVE = 0.20


def delay(r):
    return float(r["scaleup_delay_s"]) if r.get("scaleup_delay_s") else None


def up_within(r, w):
    d = delay(r)
    return d is not None and d <= w


def util(r):
    return float(r["util_at_fault"]) if r.get("util_at_fault") else None


def fisher_greater(a, n1, c, n2):
    """One-sided p: probability of a or more events among n1 runs, given a + c events in n1 + n2 runs."""
    k = a + c
    return sum(comb(n1, x) * comb(n2, k - x) for x in range(a, min(n1, k) + 1)) / comb(n1 + n2, k)


def main(path):
    rows = list(csv.DictReader(open(path)))
    native = [r for r in rows if r["condition"] not in MITIGATIONS and util(r) is not None]
    groups = [("native HPA, all", native),
              ("native HPA, util < 0.50", [r for r in native if util(r) < NEAR]),
              ("native HPA, util >= 0.50", [r for r in native if util(r) >= NEAR]),
              ("default HPA", [r for r in native if r["condition"] in DEFAULT_HPA])]
    print("Scale-ups of the faulted service, per fault")
    for name, g in groups:
        print(f"   {name:26s} " + "   ".join(f"{w} s: {sum(up_within(r, w) for r in g)}/{len(g)}" for w in WINDOWS))

    runs = {}
    for r in native:
        runs.setdefault(r["run_id"], []).append(r)
    near = {k: v for k, v in runs.items() if any(util(r) >= NEAR for r in v)}
    far = {k: v for k, v in runs.items() if k not in near}
    print("\nPer run (primary): native-HPA runs with at least one scale-up")
    for w in WINDOWS:
        a = sum(any(up_within(r, w) for r in v) for v in near.values())
        c = sum(any(up_within(r, w) for r in v) for v in far.values())
        print(f"   {w} s: runs with a fault at >= 0.50: {a}/{len(near)}; runs with all faults < 0.50: {c}/{len(far)}; "
              f"one-sided Fisher p = {fisher_greater(a, len(near), c, len(far)):.3f}")

    print(f"\nFault-associated scale-ups within 600 s (effective if added pods' mean load >= {EFFECTIVE})")
    largest = 0.0
    for r in rows:
        if r.get("scaleup_within_Tr") != "True" or delay(r) is None:
            continue
        d = os.path.join("data", "raw", r["run_id"], "a1")
        faults = [json.loads(x) for x in open(os.path.join(d, "faults.jsonl")) if x.strip()]
        f = next(x for x in faults if x["fault"] == int(r["fault"]))
        t_up = f["created"] + delay(r)
        pods = {p: sorted(v) for p, v in series(d, "cpu_util_all", "pod").items() if p.startswith(r["target"] + "-")}
        added = {p for p, v in pods.items() if v and v[0][0] > t_up - 5}
        loads = {p: statistics.mean(w) for p in pods for w in [[x for t, x in pods[p] if t_up + 60 <= t <= t_up + 300]] if w}
        last = [v[-1] for v in [[x for t, x in pods[p] if t_up - 30 <= t <= t_up] for p in pods] if v]
        before = statistics.mean(last) if last else None
        added_load = statistics.mean(loads[p] for p in added if p in loads) if any(p in loads for p in added) else None
        share = sum(loads[p] for p in added if p in loads) / sum(loads.values()) if added_load is not None and sum(loads.values()) else None
        if added_load is not None:
            largest = max(largest, added_load)
        kept = str(r.get("kept", "")).lower()
        category = ("reversed (spurious candidate)" if kept == "false"
                    else "?" if added_load is None
                    else "kept and effective" if added_load >= EFFECTIVE else "kept but ineffective")
        print(f"   {r['run_id']:20s} {r['condition']:6s} f{r['fault']} {r['target']:22s} after {delay(r):.0f} s; "
              f"util at fault {util(r) if util(r) is not None else '?'}, just before scale-up "
              f"{'?' if before is None else f'{before:.2f}'}; added pod load "
              f"{'?' if added_load is None else f'{added_load:.2f}'} "
              f"({'?' if share is None else f'{100 * share:.0f}'}% of service load); kept={r.get('kept', '?')}; {category}")
    print(f"\nLargest added-pod load: {largest:.2f}, so any threshold above this gives the same categories")


if __name__ == "__main__":
    main(sys.argv[1])
