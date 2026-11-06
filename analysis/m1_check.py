"""M1 verification: which pod samples does the health filter remove?

For every 15 s sample, compares cpu_util_all with cpu_util_ready per pod of the autoscaled
Deployments and classifies the pod's state from the exported kube-state-metrics series:
  ready        Ready and no deletion timestamp
  not_ready    phase Running but not Ready, no deletion timestamp (restarting or starting)
  terminating  has a deletion timestamp
  pending      phase Pending
Expected: ready samples in both metrics; not_ready and terminating samples only in cpu_util_all;
pending pods never in cpu_util_ready (they can appear in cpu_util_all when phase and CPU are
scraped at slightly different moments). A pod's first samples have no CPU rate yet.
Usage: python3 analysis/m1_check.py RUN_DIR [...]
"""
import csv
import json
import os
import sys
from collections import Counter

from run_data import series

AUTOSCALED = ("frontend", "productcatalogservice", "currencyservice")


def keyed(run_dir, name):
    return {(pod, t): v for pod, pts in series(run_dir, name, "pod").items()
            if pod.rsplit("-", 2)[0] in AUTOSCALED for t, v in pts}


def main(run_dirs):
    tally = Counter()
    for run_dir in run_dirs:
        all_ = keyed(run_dir, "cpu_util_all")
        ready_metric = keyed(run_dir, "cpu_util_ready")
        ready = keyed(run_dir, "pod_ready")
        deleting = keyed(run_dir, "pod_deletion_timestamp")
        phase = {}
        with open(os.path.join(run_dir, "prometheus", "pod_phase.csv"), newline="") as f:
            for row in csv.DictReader(f):
                labels = json.loads(row["labels"])
                if labels["pod"].rsplit("-", 2)[0] in AUTOSCALED:
                    phase[(labels["pod"], float(row["timestamp"]))] = labels["phase"]
        for key, ph in phase.items():
            if key in deleting:
                state = "terminating"
            elif ph == "Pending":
                state = "pending"
            elif ready.get(key) == 1:
                state = "ready"
            else:
                state = "not_ready"
            tally[(state, key in all_, key in ready_metric)] += 1
    print(f"{'state':12s} {'in cpu_util_all':>16s} {'in cpu_util_ready':>18s} {'samples':>8s}")
    for (state, in_all, in_ready), n in sorted(tally.items()):
        print(f"{state:12s} {str(in_all):>16s} {str(in_ready):>18s} {n:8d}")
    wrong = sum(n for (state, in_all, in_ready), n in tally.items()
                if (state == "ready" and in_all and not in_ready)
                or (state in ("not_ready", "terminating") and in_ready)
                or (state == "pending" and in_ready))
    print(f"samples contradicting the filter definition: {wrong}")


if __name__ == "__main__":
    main(sys.argv[1:])
