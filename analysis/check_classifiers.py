"""Check that classifiers v1 and v2 give the same spurious count for every run and Deployment.

Must pass on all confirmatory runs before any statistical test is performed.
Usage: python3 analysis/check_classifiers.py data/raw/<run_id>/a<attempt> [...]
Exits with status 1 if any count differs.
"""
import sys

from classify import count_spurious
from classify_check import count_spurious_v2
from run_data import manifest, replica_histories
from schedule import schedule


def main(run_dirs):
    disagreements = 0
    for run_dir in run_dirs:
        m = manifest(run_dir)
        lam = schedule(m["profile"], m["rate"], m["k6_start"])
        for hpa, samples in sorted(replica_histories(run_dir).items()):
            v1 = count_spurious(samples, lam, m["measured_start"], m["measured_end"])
            v2 = count_spurious_v2(samples, lam, m["measured_start"], m["measured_end"])
            disagreements += v1 != v2
            print(f"{m['run_id']} {hpa}: v1={v1} v2={v2} {'agree' if v1 == v2 else 'DISAGREE'}")
    print(f"{disagreements} disagreements")
    sys.exit(1 if disagreements else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
