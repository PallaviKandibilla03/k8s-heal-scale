"""M2 verification: frontend desired-replica changes per run, from the 2 s harness timeline.

Compares a control run with a run in which the HPA behavior was patched (scale-up window = H)
during the scale-down hold that follows a 2R-to-R load drop (load/verify.js). If the patch reset
the HPA recommendation history, the patched run would scale down soon after the patch.
Usage: python3 analysis/verify_m2.py RUN_ID [RUN_ID ...]
"""
import json, sys
for run in sys.argv[1:]:
    d = f"data/raw/{run}/a1"
    k6 = json.load(open(f"{d}/manifest.json"))["k6_start"]
    changes, last = [], None
    for line in open(f"{d}/kubernetes/timeline.jsonl"):
        r = json.loads(line)
        desired = r["hpa"].get("frontend", {}).get("desired")
        if desired != last:
            changes.append((r["t"] - k6, desired)); last = desired
    print(f"{run}: frontend desired replicas over time (s from k6 start)")
    print("   " + "   ".join(f"{t:+6.0f} s -> {v}" for t, v in changes))
    peak = max(v for _, v in changes if v is not None)
    back = next((t for t, v in changes if v == 3 and t > 240), None)
    print(f"   peak {peak}; back to 3 at k6 + {back:.0f} s" if back else f"   peak {peak}; not back to 3 in the run")
