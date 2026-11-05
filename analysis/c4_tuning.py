"""C4 tuning: select the tuned native HPA candidate by the frozen rule (Methodology 3.5).

Each candidate (t01-t08) runs twice on the sustained profile with the tuning fault schedule.
  score    mean number of spurious actions over its valid runs (classifier v1, summed over the
           autoscaled Deployments, measured phase)
  margins  on point estimates: candidate mean minus the mean of the valid pilot C0 runs, against
           recovery <= max(10% of C0, 15 s), p95 <= +10% of C0, success >= -0.5 pp, cost <= +5% of C0
  winner   lowest score among candidates meeting all four margins; ties go to the shorter scale-up
           stabilisation window, then the default scale-up policy
Only valid runs (analysis/validity.py) are used; a candidate needs two. If no candidate meets
all four margins, no winner is selected and the case is reported.
Usage: python3 analysis/c4_tuning.py --price USD_PER_HOUR --tuning DIR [...] --c0 DIR [...]
"""
import argparse
import statistics

from classify import count_spurious
from metrics import run_metrics
from run_data import manifest, replica_histories
from schedule import schedule
from validity import check

GRID = {f"t{i:02d}": (w, p) for i, (w, p) in
        enumerate(((w, p) for w in (0, 60, 120, 180) for p in ("default", "1pod60s")), 1)}
METRICS = ("recovery_s", "p95_ms", "success_pct", "cost_per_1000")


def spurious_total(run_dir):
    m = manifest(run_dir)
    lam = schedule(m["profile"], m["rate"], m["k6_start"])
    return sum(count_spurious(samples, lam, m["measured_start"], m["measured_end"])
               for samples in replica_histories(run_dir).values())


def margins(cand, c0):
    limits = {"recovery_s": max(0.10 * c0["recovery_s"], 15.0), "p95_ms": 0.10 * c0["p95_ms"],
              "success_pct": -0.5, "cost_per_1000": 0.05 * c0["cost_per_1000"]}
    result = {}
    for k in METRICS:
        diff = cand[k] - c0[k]
        result[k] = (diff, limits[k], diff >= limits[k] if k == "success_pct" else diff <= limits[k])
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--price", type=float, required=True)
    p.add_argument("--tuning", nargs="+", required=True)
    p.add_argument("--c0", nargs="+", required=True)
    a = p.parse_args()

    def valid_runs(dirs):
        kept = []
        for d in dirs:
            ok, reasons = check(d)
            if ok:
                kept.append(d)
            else:
                print(f"excluded (invalid): {d}: {'; '.join(reasons)}")
        return kept

    c0_dirs = valid_runs(a.c0)
    c0_rows = [run_metrics(d, a.price, 500) for d in c0_dirs]
    c0 = {k: statistics.mean(r[k] for r in c0_rows) for k in METRICS}
    print(f"pilot C0 reference ({len(c0_dirs)} valid runs, standard fault schedule): "
          + ", ".join(f"{k}={v:.4g}" for k, v in c0.items()))

    by_cand = {}
    for d in valid_runs(a.tuning):
        cand = manifest(d)["condition"].split("-")[1]
        by_cand.setdefault(cand, []).append(d)

    print(f"\n{'cand':5s} {'window':>6s} {'policy':>8s} {'runs':>4s} {'spurious':>12s} {'score':>6s}  "
          + "  ".join(f"{k + ' diff (limit)':>26s}" for k in METRICS) + "  all met")
    scored = []
    for cand, (window, policy) in GRID.items():
        dirs = by_cand.get(cand, [])
        if len(dirs) < 2:
            print(f"{cand:5s} {window:6d} {policy:>8s} {len(dirs):4d}   needs 2 valid runs")
            continue
        counts = [spurious_total(d) for d in dirs]
        rows = [run_metrics(d, a.price, 500) for d in dirs]
        mean = {k: statistics.mean(r[k] for r in rows) for k in METRICS}
        mg = margins(mean, c0)
        met = all(ok for _, _, ok in mg.values())
        score = statistics.mean(counts)
        scored.append((score, window, policy != "default", cand, met))
        cells = "  ".join(f"{d:+12.4g} ({l:+.3g}) {'ok' if ok else 'NO':>2s}" for d, l, ok in mg.values())
        print(f"{cand:5s} {window:6d} {policy:>8s} {len(dirs):4d} {str(counts):>12s} {score:6.2f}  {cells}  {'yes' if met else 'no'}")

    eligible = sorted(s for s in scored if s[4])
    print()
    if len(scored) < len(GRID):
        print("not all candidates have two valid runs yet; no winner selected")
    elif not eligible:
        print("no candidate meets all four margins; no winner selected (case not defined by the methodology)")
    else:
        score, window, _, cand, _ = eligible[0]
        print(f"winner: {cand} (scale-up window {window} s, policy {GRID[cand][1]}), score {score:.2f}")


if __name__ == "__main__":
    main()
