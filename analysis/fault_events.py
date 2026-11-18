"""Per-fault table: the faulted service's utilisation at the fault and whether it then scaled up.

For every fault in the given runs: condition, target, action; the target's HPA-view utilisation
(mean of cpu_util_all over its pods) at the last 15 s sample before the fault and over the 60 s
before it; its desired replicas then; the faulted pod's own utilisation and share of the target's
load; the HPA status recorded at injection (runs from 2026-11-18 on); the first increase of the
target's desired replicas within H = 76 s and within T_r = 600 s, its delay and whether it was kept
for T_r; and the replacement pod's first utilisation sample. Summary: events within H per
configuration group and per utilisation band, with the one-sided 95% upper bound on the per-fault
probability (Clopper-Pearson; 1 - 0.05^(1/n) when no event is seen).
Usage: python3 analysis/fault_events.py [--out CSV] RUN_DIR [...]
"""
import argparse
import csv
import os
import statistics
from math import comb

from pilot_pods import faulted_pod, load_jsonl
from run_data import manifest, series

H_S, TR_S = 76, 600
DEFAULT_HPA = {"C0", "C4", "C4-t01"}
BANDS = [(0.0, 0.50), (0.50, 0.55), (0.55, 0.60), (0.60, 9.0)]


def upper95(k, n):
    if n == 0:
        return float("nan")
    cdf = lambda p: sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))
    lo, hi = k / n, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if cdf(mid) > 0.05 else (lo, mid)
    return hi


def group(cond):
    if cond in DEFAULT_HPA:
        return "default HPA"
    if cond.startswith("C4-t"):
        return "tuned HPA candidate"
    return "no HPA" if cond == "B-F" else "mitigation"


def rows_for(run_dir):
    m = manifest(run_dir)
    path = os.path.join(run_dir, "faults.jsonl")
    if not m.get("faults") or not os.path.exists(path):
        return []
    timeline = load_jsonl(os.path.join(run_dir, "kubernetes", "timeline.jsonl"))
    util = {p: dict(v) for p, v in series(run_dir, "cpu_util_all", "pod").items()}
    has_hpa = os.path.exists(os.path.join(run_dir, "prometheus", "hpa_desired_replicas.csv"))
    desired = series(run_dir, "hpa_desired_replicas", "horizontalpodautoscaler") if has_hpa else {}
    out = []
    for f in load_jsonl(path):
        t, target = f["created"], f["target"]
        pods = {p: v for p, v in util.items() if p.startswith(target + "-")}
        stamps = sorted({ts for v in pods.values() for ts in v if ts <= t})
        means = {ts: statistics.mean(x) for ts in stamps
                 for x in [[v[ts] for v in pods.values() if ts in v]] if x}
        last = stamps[-1] if stamps else None
        hit, _ = faulted_pod(f, timeline)
        total = sum(v[last] for v in pods.values() if last in v) if last else None
        hit_util = pods.get(hit, {}).get(last) if hit else None
        d = sorted(desired.get(target, []))
        before = next((v for ts, v in reversed(d) if ts <= t), None)
        up = next(((ts, v) for ts, v in d if t < ts <= t + TR_S and before is not None and v > before), None)
        kept = None if not up else not any(v <= before for ts, v in d if up[0] < ts <= up[0] + TR_S)
        new = [min(v.items()) for p, v in pods.items() if p != hit and v and min(v) > t]
        first_new = min(new) if new else None
        snap = f.get("hpa_at_fault") or {}
        out.append({
            "run_id": m["run_id"], "condition": m["condition"], "group": group(m["condition"]),
            "rate": m["rate"], "fault": f["fault"], "action": f["action"], "target": target,
            "util_at_fault": means.get(last), "util_60s": statistics.mean([v for ts, v in means.items() if ts >= t - 60] or [float("nan")]),
            "total_at_fault": total, "replicas_at_fault": before,
            "hit_util": hit_util, "hit_share": hit_util / total if hit_util is not None and total else None,
            "hpa_metric_at_fault": snap.get("metric"),
            "scaleup_within_H": bool(up and up[0] - t <= H_S), "scaleup_within_Tr": bool(up),
            "scaleup_delay_s": up[0] - t if up else None, "scaleup_to": up[1] if up else None, "kept": kept,
            "replacement_first_s": first_new[0] - t if first_new else None,
            "replacement_first_util": first_new[1] if first_new else None})
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out")
    p.add_argument("run_dirs", nargs="+")
    a = p.parse_args()
    rows = [r for d in a.run_dirs for r in rows_for(d)]
    fmt = lambda x, s="{:.2f}": "-" if x is None else s.format(x)
    for r in rows:
        if r["scaleup_within_Tr"]:
            print(f"{r['run_id']:24s} f{r['fault']} {r['action']:14s} {r['target']:22s} util {fmt(r['util_at_fault'])} "
                  f"hit {fmt(r['hit_util'])} -> scale-up {r['replicas_at_fault']:g}->{r['scaleup_to']:g} after "
                  f"{r['scaleup_delay_s']:.0f} s, kept {r['kept']}, replacement first {fmt(r['replacement_first_util'])}")
    print(f"\n{len(rows)} faults; scale-ups of the faulted service within {H_S} s, with the one-sided 95% upper bound")
    hpa_rows = [r for r in rows if r["group"] != "no HPA"]
    for g in ["default HPA", "tuned HPA candidate", "mitigation"]:
        sel = [r for r in hpa_rows if r["group"] == g]
        if sel:
            k = sum(r["scaleup_within_H"] for r in sel)
            print(f"   {g:20s} {k}/{len(sel)}  upper 95% {upper95(k, len(sel)):.3f}")
    native = [r for r in hpa_rows if r["group"] != "mitigation"]
    print(f"   {'all native HPA':20s} {sum(r['scaleup_within_H'] for r in native)}/{len(native)}  "
          f"upper 95% {upper95(sum(r['scaleup_within_H'] for r in native), len(native)):.3f}")
    print("By utilisation of the faulted service at the fault (native HPA)")
    for lo, hi in BANDS:
        sel = [r for r in native if r["util_at_fault"] is not None and lo <= r["util_at_fault"] < hi]
        k = sum(r["scaleup_within_H"] for r in sel)
        label = f"{lo:.2f}-{hi:.2f}" if hi < 9 else f">= {lo:.2f}"
        print(f"   {label:10s} {k}/{len(sel)}" + (f"  upper 95% {upper95(k, len(sel)):.3f}" if sel else ""))
    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        with open(a.out, "w", newline="") as fh:
            w = csv.DictWriter(fh, list(rows[0]))
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main()
