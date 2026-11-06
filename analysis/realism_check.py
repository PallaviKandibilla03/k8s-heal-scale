"""Load-distribution check for the connection model (B-F runs, no HPA; realism profile).

For each run: frontend per-pod utilisation (cpu_util_all) in the 60 s before the pod-kill and
from 60 to 180 s after it, the replacement pod's share of the load after the fault, the time
until the replacement first carries at least half the survivors' mean load, and the frontend CPU
cost per iteration/s before the fault. Uses only load-distribution measures, not scaling outcomes.
Usage: python3 analysis/realism_check.py RUN_DIR [...]
"""
import json
import os
import statistics
import sys

from run_data import manifest, series

REQUEST_M = 100


def main(run_dirs):
    for run_dir in run_dirs:
        m = manifest(run_dir)
        fault = json.loads(open(os.path.join(run_dir, "faults.jsonl")).readline())["created"]
        util = {p: pts for p, pts in series(run_dir, "cpu_util_all", "pod").items() if p.startswith("frontend-")}
        first = {p: pts[0][0] for p, pts in util.items() if pts}
        mean = lambda pts, lo, hi: statistics.mean([v for t, v in pts if lo <= t < hi] or [float("nan")])
        before = {p: mean(pts, fault - 60, fault) for p, pts in util.items() if first[p] < fault - 60}
        after = {p: mean(pts, fault + 60, fault + 180) for p, pts in util.items()}
        new = [p for p in util if first[p] > fault]
        survivors = [p for p in after if p not in new and after[p] == after[p]]
        share = after[new[0]] / sum(v for v in after.values() if v == v) if new else float("nan")
        catch_up = None
        if new and survivors:
            for t, v in util[new[0]]:
                surv = [dict(util[s]).get(t) for s in survivors]
                surv = [x for x in surv if x is not None]
                if surv and v >= 0.5 * statistics.mean(surv):
                    catch_up = t - fault
                    break
        cpu_per_rate = sum(v for v in before.values() if v == v) * REQUEST_M / m["rate"]
        print(f"{m['run_id']}  (new connection per iteration: {m.get('new_connection_per_iteration', 'false')})")
        print("   before fault, per pod:  " + "  ".join(f"{v:.2f}" for v in sorted(before.values(), reverse=True)))
        print("   after fault, per pod:   " + "  ".join(f"{after[p]:.2f}{'*' if p in new else ''}" for p in sorted(after, key=lambda p: -after[p] if after[p] == after[p] else 0)))
        print(f"   replacement (*) share after fault: {100 * share:.0f}%   reaches half the survivors' load: "
              + (f"{catch_up:.0f} s after the fault" if catch_up is not None else "not within the run"))
        print(f"   frontend CPU before fault: {cpu_per_rate:.2f} millicores per iteration/s")


if __name__ == "__main__":
    main(sys.argv[1:])
