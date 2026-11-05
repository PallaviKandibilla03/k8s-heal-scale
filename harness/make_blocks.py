#!/usr/bin/env python3
"""Write a block file for run_block.py: every condition once per block, in a seeded random order.

Block b (1-based) shuffles the condition list with random.Random(seed * 100 + b), so each
order is reproducible from the seed; the per-block seed is written on every row. The
committed CSV is the record of the order actually run.

Example:
  python3 harness/make_blocks.py --name primary --conditions B-F,B-S,C0,C1,C2,C3,C4 --blocks 10 \
      --profile sustained --fault-schedule standard --seed 20261108 --out config/blocks/primary.csv
"""
import argparse
import csv
import os
import random

FIELDS = ["block", "position", "run_id", "condition", "profile", "fault_schedule", "seed"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--name", required=True)
    p.add_argument("--conditions", required=True)
    p.add_argument("--blocks", type=int, required=True)
    p.add_argument("--profile", required=True)
    p.add_argument("--fault-schedule", required=True)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--append", action="store_true")
    a = p.parse_args()

    conditions = a.conditions.split(",")
    rows = []
    for b in range(1, a.blocks + 1):
        block_seed = a.seed * 100 + b
        order = list(conditions)
        random.Random(block_seed).shuffle(order)
        for position, cond in enumerate(order, 1):
            rows.append({"block": f"{a.name}-b{b:02d}", "position": position,
                         "run_id": f"{a.name}-b{b:02d}-{cond.lower()}", "condition": cond,
                         "profile": a.profile, "fault_schedule": a.fault_schedule, "seed": block_seed})
    append = a.append and os.path.exists(a.out)
    with open(a.out, "a" if append else "w", newline="") as f:
        writer = csv.DictWriter(f, FIELDS)
        if not append:
            writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} runs {'appended to' if append else 'written to'} {a.out}")


if __name__ == "__main__":
    main()
