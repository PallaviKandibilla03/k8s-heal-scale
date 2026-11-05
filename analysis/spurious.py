"""Primary outcome for one run with classifier v1: spurious scaling actions per Deployment.

Prints every scaling action (time relative to the start of the measured phase, change,
label) and the number of spurious actions in the measured phase, summed over Deployments.
Usage: python3 analysis/spurious.py data/raw/<run_id>/a<attempt>
"""
import sys

from classify import classify
from run_data import manifest, replica_histories
from schedule import schedule


def main(run_dir):
    m = manifest(run_dir)
    lam = schedule(m["profile"], m["rate"], m["k6_start"])
    total = 0
    for hpa, samples in sorted(replica_histories(run_dir).items()):
        labelled = classify(samples, lam)
        count = sum(1 for a, label in labelled
                    if label == "spurious" and m["measured_start"] <= a.t < m["measured_end"])
        total += count
        print(f"{hpa}: {count} spurious")
        for a, label in labelled:
            print(f"    t={a.t - m['measured_start']:+6.0f} s  {a.before} -> {a.after}  {label}")
    print(f"total spurious actions in measured phase: {total}")


if __name__ == "__main__":
    main(sys.argv[1])
