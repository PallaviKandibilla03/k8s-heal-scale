"""Run validity, judged from harness, load, fault and telemetry records only (Methodology 2.5).

A run is invalid only if the reset, load generator, fault injection or telemetry failed. No
outcome (spurious actions, latency, success rate, cost) is read. Checks:
  harness/reset  _COMPLETE present, no error.json, k6 start and end times recorded
  load           k6 exit code 0, completed iterations within 1% of the schedule, dropped
                 iterations at most 0.1% of the schedule (from the k6 summary, or, since k6
                 prints that line only when non-zero, from its per-sample output, which must hold
                 one iterations row per completed iteration)
  faults         every scheduled fault [offset, action, target] matched by exactly one record
                 with the same fault number, action and target, scheduled within 1 s of
                 k6 start + offset, created without error within 5 s of its schedule, and with a
                 visible effect on its target in the 2 s timeline; no extra records, and no fault
                 records at all in runs without scheduled faults
  telemetry      HPA setting known (manifest, else config/conditions/<condition>.yaml); every
                 required Prometheus series (HPA series only for conditions with an HPA;
                 pod_deletion_timestamp may be empty) with distinct samples inside the k6 run
                 covering at least 95% of the scheduled duration; the 2 s timeline starting and
                 ending within 30 s of the k6 run with no gap longer than 30 s
  mitigation     C2 and C3: controller log available, and the controller pod Running with every
                 container started before the run's reset (so it did not restart during the run)
All times are Unix epoch seconds. Durations come from the profile schedule (analysis/schedule.py).
Usage: python3 analysis/validity.py [--out CSV] RUN_DIR [...]
"""
import argparse
import csv
import gzip
import json
import os
import re
from datetime import datetime

from pilot_pods import faulted_pod, load_jsonl
from run_data import manifest
from schedule import PROFILES

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STEP_S = 15
COVERAGE = 0.95
DROPPED_MAX_FRACTION = 0.001   # load-generator criterion, fixed before confirmatory runs
FAULT_TOLERANCE_S = 5
TIMELINE_MAX_GAP_S = 30
SERIES = ["hpa_desired_replicas", "hpa_current_replicas", "deployment_spec_replicas",
          "deployment_ready_replicas", "pod_ready", "pod_phase", "pod_created", "container_restarts",
          "pod_cpu_request", "container_cpu_seconds", "cpu_util_all", "cpu_util_ready"]


def scheduled_iterations(profile, rate):
    points = PROFILES[profile]
    return sum((t2 - t1) * rate * (f1 + f2) / 2 for (t1, f1), (t2, f2) in zip(points, points[1:]))


def k6_csv_counts(csv_gz):
    """Iteration rows and summed dropped iterations in k6's per-sample output, or None if absent."""
    if not os.path.exists(csv_gz):
        return None
    counts = {"iterations": 0, "dropped_iterations": 0.0}
    with gzip.open(csv_gz, "rt", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or not {"metric_name", "metric_value"} <= set(reader.fieldnames):
            return None
        for row in reader:
            if row["metric_name"] == "iterations":
                counts["iterations"] += 1
            elif row["metric_name"] == "dropped_iterations":
                counts["dropped_iterations"] += float(row["metric_value"])
    return counts


def condition_hpa(m):
    """HPA setting from the manifest, else from the condition file; None if neither records it."""
    hpa = m.get("condition_settings", {}).get("hpa")
    if hpa is None:
        config = os.path.join(REPO, "config", "conditions", f"{m.get('condition')}.yaml")
        if not os.path.exists(config):
            return None
        with open(config) as f:
            for line in f:
                if line.startswith("hpa:"):
                    hpa = line.split(":", 1)[1].strip()
                    break
    return hpa


def epoch(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


def check_faults(m, records, timeline):
    reasons = []
    scheduled = m.get("faults") or []
    known = set(range(1, len(scheduled) + 1))
    for extra in sorted({r.get("fault") for r in records} - known, key=str):
        reasons.append(f"unexpected fault record {extra}")
    for i, (offset, action, target) in enumerate(scheduled, 1):
        matches = [r for r in records if r.get("fault") == i]
        if len(matches) != 1:
            reasons.append(f"fault {i}: {len(matches)} records (expected 1)")
            continue
        r = matches[0]
        if (r.get("action"), r.get("target")) != (action, target):
            reasons.append(f"fault {i}: recorded {r.get('action')} {r.get('target')}, scheduled {action} {target}")
        elif abs(r["scheduled"] - (m["k6_start"] + offset)) > 1:
            reasons.append(f"fault {i}: scheduled time differs from k6 start + {offset} s")
        elif not r.get("ok"):
            reasons.append(f"fault {i} failed")
        elif abs(r["created"] - r["scheduled"]) > FAULT_TOLERANCE_S:
            reasons.append(f"fault {i}: created {r['created'] - r['scheduled']:+.1f} s from schedule")
        elif faulted_pod(r, timeline)[0] is None:
            reasons.append(f"fault {i} had no visible effect")
    return reasons


def check_controller(run_dir, m):
    reasons = []
    log_path = os.path.join(run_dir, "kubernetes", "controller.log")
    clog = open(log_path).read() if os.path.exists(log_path) else "unavailable: no file"
    if clog.startswith("unavailable"):
        reasons.append("controller log unavailable")
    status_path = os.path.join(run_dir, "kubernetes", "controller_pod.json")
    if not os.path.exists(status_path):
        return reasons + ["controller pod status not recorded"]
    try:
        pods = json.load(open(status_path)).get("items", [])
    except ValueError:
        return reasons + ["controller pod status unreadable"]
    reset = m.get("reset_start")
    alive = []
    for pod in pods:
        statuses = pod.get("status", {}).get("containerStatuses", [])
        started = [s.get("state", {}).get("running", {}).get("startedAt") for s in statuses]
        if (pod.get("status", {}).get("phase") == "Running" and statuses and all(started)
                and reset is not None and all(epoch(s) <= reset for s in started)):
            alive.append(pod)
    if not alive:
        reasons.append("controller pod not running continuously since before the run's reset")
    return reasons


def check(run_dir):
    reasons = []
    path = lambda *p: os.path.join(run_dir, *p)
    if not os.path.exists(path("_COMPLETE")):
        reasons.append("no _COMPLETE marker")
    if os.path.exists(path("error.json")):
        reasons.append("harness error (error.json)")
    if not os.path.exists(path("manifest.json")):
        return False, reasons + ["no manifest"]
    m = manifest(run_dir)
    k6_start, k6_end = m.get("k6_start"), m.get("k6_end")
    if k6_start is None or k6_end is None:
        return False, reasons + ["k6 start or end time not recorded"]
    duration = PROFILES[m["profile"]][-1][0]
    expected_samples = duration / STEP_S
    hpa_setting = condition_hpa(m)
    if hpa_setting is None:
        reasons.append("HPA setting missing from manifest and condition config")
    has_hpa = hpa_setting not in (None, "", "none")

    if m.get("k6_exit_code") != 0:
        reasons.append(f"k6 exit code {m.get('k6_exit_code')}")
    log = open(path("k6", "stdout.log")).read() if os.path.exists(path("k6", "stdout.log")) else ""
    expected = scheduled_iterations(m["profile"], m["rate"])
    done = re.search(r"^\s*iterations\.*:\s*(\d+)", log, re.M)
    if not done or abs(int(done.group(1)) - expected) > 0.01 * expected:
        reasons.append(f"iterations {done.group(1) if done else 'missing'} vs scheduled {expected:.0f}")
    dropped = re.search(r"^\s*dropped_iterations\.*:\s*(\d+)", log, re.M)
    if dropped:
        n_dropped = int(dropped.group(1))
    else:
        # k6 prints dropped_iterations only when it is non-zero; verify from the per-sample output
        counts = k6_csv_counts(path("k6", "requests.csv.gz"))
        if counts is None:
            n_dropped = None
            reasons.append("dropped iterations unverifiable (k6 sample output missing or without expected columns)")
        elif not done or counts["iterations"] != int(done.group(1)):
            n_dropped = None
            reasons.append("dropped iterations unverifiable (k6 sample output incomplete)")
        else:
            n_dropped = counts["dropped_iterations"]
    if n_dropped is not None and n_dropped > DROPPED_MAX_FRACTION * expected:
        reasons.append(f"{n_dropped:.0f} dropped iterations (limit {DROPPED_MAX_FRACTION * expected:.0f})")

    timeline = load_jsonl(path("kubernetes", "timeline.jsonl")) if os.path.exists(path("kubernetes", "timeline.jsonl")) else []
    records = load_jsonl(path("faults.jsonl")) if os.path.exists(path("faults.jsonl")) else []
    if m.get("faults"):
        reasons += check_faults(m, records, timeline)
    elif records:
        reasons.append(f"{len(records)} fault records in a run without scheduled faults")

    for name in SERIES:
        if name.startswith("hpa_") and not has_hpa:
            continue
        p = path("prometheus", f"{name}.csv")
        if not os.path.exists(p):
            reasons.append(f"series {name} missing")
            continue
        with open(p, newline="") as f:
            stamps = {float(row["timestamp"]) for row in csv.DictReader(f)}
        inside = [t for t in stamps if k6_start <= t <= k6_start + duration]
        if len(inside) < COVERAGE * expected_samples:
            reasons.append(f"series {name} covers {len(inside)} of {expected_samples:.0f} samples in the run")

    times = sorted(r["t"] for r in timeline)
    inside = [t for t in times if k6_start - TIMELINE_MAX_GAP_S <= t <= k6_end + TIMELINE_MAX_GAP_S]
    if not inside:
        reasons.append("timeline missing")
    elif inside[0] > k6_start + TIMELINE_MAX_GAP_S or inside[-1] < k6_end - TIMELINE_MAX_GAP_S:
        reasons.append("timeline does not span the k6 run")
    else:
        gap = max((b - a for a, b in zip(inside, inside[1:])), default=0)
        if gap > TIMELINE_MAX_GAP_S:
            reasons.append(f"timeline gap of {gap:.0f} s")

    if m.get("condition") in ("C2", "C3"):
        reasons += check_controller(run_dir, m)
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
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        with open(a.out, "w", newline="") as f:
            writer = csv.DictWriter(f, ["run_id", "attempt", "valid", "reasons"])
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
