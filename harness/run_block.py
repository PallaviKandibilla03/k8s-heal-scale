#!/usr/bin/env python3
"""Carry out the runs listed in a block file, in order, inside the cluster.

Each CSV row (block,position,run_id,condition,profile,fault_schedule,seed) is one run.
A run that already has a _COMPLETE marker in S3 is skipped, so a restarted harness resumes
where it stopped. A failed attempt (judged by run_one from the harness logs, never from the
outcome) is repeated in the same block, up to --max-attempts attempts in total.
"""
import argparse
import csv
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def s3_state(bucket, run_id):
    result = subprocess.run(["aws", "s3", "ls", "--recursive", f"s3://{bucket}/raw/{run_id}/"],
                            text=True, capture_output=True)
    keys = [line.split()[-1] for line in result.stdout.splitlines() if line.strip()]
    complete = any(k.endswith("/_COMPLETE") for k in keys)
    attempts = {k.split("/")[2] for k in keys if len(k.split("/")) > 3}
    return complete, len(attempts)


def log(msg):
    print(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), msg, flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--blocks-file", required=True)
    p.add_argument("--rate", required=True)
    p.add_argument("--bucket", required=True)
    p.add_argument("--max-attempts", type=int, default=3)
    p.add_argument("--confirmatory", action="store_true")
    a = p.parse_args()

    with open(a.blocks_file) as f:
        rows = list(csv.DictReader(f))
    log(f"{len(rows)} runs in {a.blocks_file}")
    for row in rows:
        complete, previous = s3_state(a.bucket, row["run_id"])
        if complete:
            log(f"{row['run_id']}: already complete, skipped")
            continue
        for attempt in range(previous + 1, a.max_attempts + 1):
            cmd = [sys.executable, os.path.join(HERE, "run_one.py"),
                   "--run-id", row["run_id"], "--attempt", str(attempt), "--block", row["block"],
                   "--seed", row["seed"], "--condition", row["condition"], "--profile", row["profile"],
                   "--rate", a.rate, "--fault-schedule", row["fault_schedule"], "--bucket", a.bucket]
            if a.confirmatory:
                cmd.append("--confirmatory")
            if subprocess.run(cmd).returncode == 0:
                break
            log(f"{row['run_id']}: attempt {attempt} failed")
        else:
            log(f"{row['run_id']}: no valid attempt after {a.max_attempts} attempts")
    log("block finished")


if __name__ == "__main__":
    main()
