"""Run validity, judged from harness, load, fault and telemetry records only (Methodology 2.5).

A run is invalid only if the reset, load generator, fault injection or telemetry failed. No
outcome (spurious actions, latency, success rate, cost) is read. Checks:
  harness/reset  _COMPLETE present, no error.json
  load           k6 exit code 0, dropped iterations at most 0.1% of the schedule,
                 iterations within 1% of the schedule
  faults         fault-bearing conditions: exactly 3 faults, all created without error and within
                 5 s of schedule, each with a visible effect on its target in the 2 s timeline
  telemetry      all Prometheus series present (pod_deletion_timestamp may be empty), HPA desired
                 replicas covering at least 95% of the run, at least 900 timeline records
  mitigation     C2 and C3: controller log available and containing its start record
Usage: python3 analysis/validity.py [--out CSV] RUN_DIR [...]
"""
import argparse
import csv
import json
import os
import re

from pilot_pods import faulted_pod, load_jsonl
from run_data import manifest
from schedule import PROFILES

TEST_SECONDS, STEP_S = 2700, 15
DROPPED_MAX_FRACTION = 0.001  # load-generator criterion, fixed before confirmatory runs
SERIES = ["hpa_desired_replicas", "hpa_current_replicas", "deployment_spec_replicas",
          "deployment_ready_replicas", "pod_ready", "pod_phase", "pod_created", "container_restarts",
          "pod_cpu_request", "container_cpu_seconds", "cpu_util_all", "cpu_util_ready"]


def scheduled_iterations(profile, rate):
    points = PROFILES[profile]
    return sum((t2 - t1) * rate * (f1 + f2) / 2 for (t1, f1), (t2, f2) in zip(points, points[1:]))


def check(run_dir):
    reasons = []
    exists = lambda *p: os.path.exists(os.path.join(run_dir, *p))
    if not exists("_COMPLETE"):
        reasons.append("no _COMPLETE marker")
    if exists("error.json"):
        reasons.append("harness error (error.json)")
    if not exists("manifest.json"):
        return False, reasons + ["no manifest"]
    m = manifest(run_dir)

    if m.get("k6_exit_code") != 0:
        reasons.append(f"k6 exit code {m.get('k6_exit_code')}")
    log = open(os.path.join(run_dir, "k6", "stdout.log")).read() if exists("k6", "stdout.log") else ""
    dropped = re.search(r"dropped_iterations\.*:\s*(\d+)", log)
    done = re.search(r"\biterations\.*:\s*(\d+)", log)
    expected = scheduled_iterations(m["profile"], m["rate"])
    if dropped and int(dropped.group(1)) > DROPPED_MAX_FRACTION * expected:
        reasons.append(f"{dropped.group(1)} dropped iterations (limit {DROPPED_MAX_FRACTION * expected:.0f})")
    if not done or abs(int(done.group(1)) - expected) > 0.01 * expected:
        reasons.append(f"iterations {done.group(1) if done else 'missing'} vs scheduled {expected:.0f}")

    if m.get("faults"):
        faults = load_jsonl(os.path.join(run_dir, "faults.jsonl")) if exists("faults.jsonl") else []
        timeline = load_jsonl(os.path.join(run_dir, "kubernetes", "timeline.jsonl")) if exists("kubernetes", "timeline.jsonl") else []
        if len(faults) != len(m["faults"]):
            reasons.append(f"{len(faults)} of {len(m['faults'])} faults recorded")
        for f in faults:
            if not f.get("ok"):
                reasons.append(f"fault {f['fault']} failed")
            elif f["created"] - f["scheduled"] > 5:
                reasons.append(f"fault {f['fault']} {f['created'] - f['scheduled']:.1f} s late")
            elif faulted_pod(f, timeline)[0] is None:
                reasons.append(f"fault {f['fault']} had no visible effect")

    for name in SERIES:
        path = os.path.join(run_dir, "prometheus", f"{name}.csv")
        if not os.path.exists(path) or sum(1 for _ in open(path)) < 2:
            reasons.append(f"series {name} missing")
    if m["condition_settings"].get("hpa", "none") != "none" if "condition_settings" in m else True:
        path = os.path.join(run_dir, "prometheus", "hpa_desired_replicas.csv")
        if os.path.exists(path):
            with open(path) as f:
                stamps = {row["timestamp"] for row in csv.DictReader(f)}
            if len(stamps) < 0.95 * TEST_SECONDS / STEP_S:
                reasons.append(f"HPA series covers {len(stamps)} of {TEST_SECONDS // STEP_S} samples")
    records = sum(1 for _ in open(os.path.join(run_dir, "kubernetes", "timeline.jsonl"))) if exists("kubernetes", "timeline.jsonl") else 0
    if records < 900:
        reasons.append(f"timeline has {records} records")

    if m["condition"] in ("C2", "C3"):
        clog = open(os.path.join(run_dir, "kubernetes", "controller.log")).read() if exists("kubernetes", "controller.log") else ""
        if clog.startswith("unavailable") or '"event": "start"' not in clog:
            reasons.append("controller log unavailable or without start record")
    return not reasons, reasons


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out")
    p.add_argument("run_dirs", nargs="+")
    a = p.parse_args()
    rows = []
    for d in a.run_dirs:
        valid, reasons = check(d)
        run, attempt = d.rstrip("/").split("/")[-2:]
        rows.append({"run_id": run, "attempt": attempt, "valid": valid, "reasons": "; ".join(reasons)})
        print(f"{run:26s} {attempt}  {'valid' if valid else 'INVALID'}  {'; '.join(reasons)}")
    if a.out:
        with open(a.out, "w", newline="") as f:
            writer = csv.DictWriter(f, ["run_id", "attempt", "valid", "reasons"])
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
