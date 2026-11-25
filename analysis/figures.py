"""Thesis figures from the fault analysis.

fig_util_scaleup.png  utilisation of the faulted service at each native-HPA fault, split by whether
                      it scaled up within H = 76 s (lines: 0.50 band edge, 0.60 target, 0.66 =
                      target + 10% tolerance)
fig_events.png        each fault-associated scale-up (within T_r): CPU utilisation of every pod of
                      the faulted service (added pods red, dashed) and HPA desired replicas (grey)
Usage: python3 analysis/figures.py FAULT_EVENTS_CSV OUT_DIR
"""
import csv
import json
import os
import random
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator

from run_data import series

MITIGATIONS = ("C1", "C2", "C3")
SERVICE_COLOURS = {"frontend": "#4C72B0", "currencyservice": "#DD8452", "productcatalogservice": "#55A868"}
POD_COLOURS = ["#4C72B0", "#8172B3", "#937860", "#64B5CD", "#55A868"]
ADDED = "#C44E52"


def fig_util(rows, out):
    native = [r for r in rows if r["condition"] not in MITIGATIONS and r.get("util_at_fault")]
    rnd = random.Random(1)
    fig, ax = plt.subplots(figsize=(7, 2.8))
    for svc, colour in SERVICE_COLOURS.items():
        pts = [r for r in native if r["target"] == svc]
        ax.scatter([float(r["util_at_fault"]) for r in pts],
                   [(1 if r["scaleup_within_H"] == "True" else 0) + rnd.uniform(-0.15, 0.15) for r in pts],
                   s=18, color=colour, alpha=0.8, label=svc)
    for x, style in [(0.50, "--"), (0.60, "-"), (0.66, ":")]:
        ax.axvline(x, color="grey", linestyle=style, linewidth=1)
    ax.set_yticks([0, 1])
    ax.set_yticklabels(["no scale-up", "scale-up\nwithin 76 s"])
    ax.set_ylim(-0.5, 1.6)
    ax.set_xlim(right=0.68)
    for x, label in [(0.50, "0.50"), (0.60, "target 0.60"), (0.66, "+10%")]:
        ax.text(x, 1.55, label, fontsize=7, color="grey", ha="center", va="top", backgroundcolor="white")
    ax.set_xlabel("CPU utilisation of the faulted service at the fault")
    ax.set_title(f"Native-HPA faults (n = {len(native)})", fontsize=10)
    ax.legend(fontsize=8, loc="upper left", frameon=False)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "fig_util_scaleup.png"), dpi=200)
    plt.close(fig)


def fig_events(rows, out):
    events = [r for r in rows if r.get("scaleup_within_Tr") == "True" and r.get("scaleup_delay_s")]
    fig, axes = plt.subplots(len(events), 1, figsize=(7, 2.3 * len(events)), sharex=True, squeeze=False)
    for ax, r in zip(axes[:, 0], events):
        d = os.path.join("data", "raw", r["run_id"], "a1")
        faults = [json.loads(x) for x in open(os.path.join(d, "faults.jsonl")) if x.strip()]
        t0 = next(x for x in faults if x["fault"] == int(r["fault"]))["created"]
        delay = float(r["scaleup_delay_s"])
        pods = {p: sorted(v) for p, v in series(d, "cpu_util_all", "pod").items() if p.startswith(r["target"] + "-")}
        for i, (p, pts) in enumerate(sorted(pods.items())):
            window = [(t - t0, v) for t, v in pts if -120 <= t - t0 <= 480]
            if not window:
                continue
            added = pts[0][0] > t0 + delay - 5
            ax.plot(*zip(*window), linestyle="--" if added else "-", linewidth=1.3,
                    color=ADDED if added else POD_COLOURS[i % len(POD_COLOURS)])
        ax.axvline(0, color="black", linewidth=1)
        ax.axvline(delay, color=ADDED, linewidth=1, linestyle=":")
        ax.set_ylabel("pod CPU util.", fontsize=8)
        ax.tick_params(labelsize=7)
        hpa = sorted(series(d, "hpa_desired_replicas", "horizontalpodautoscaler").get(r["target"], []))
        steps = [(t - t0, v) for t, v in hpa if -120 <= t - t0 <= 480]
        ax2 = ax.twinx()
        if steps:
            ax2.step(*zip(*steps), where="post", color="grey", linewidth=1)
        ax2.yaxis.set_major_locator(MaxNLocator(integer=True))
        ax2.set_ylabel("desired replicas", fontsize=7, color="grey")
        ax2.tick_params(labelsize=7, colors="grey")
        ax.set_title(f"{r['run_id']} ({r['condition']}): {r['action']} on {r['target']}, "
                     f"utilisation {float(r['util_at_fault']):.2f}, scale-up after {delay:.0f} s", fontsize=8)
    axes[-1, 0].set_xlabel("seconds since the fault")
    fig.legend(handles=[Line2D([], [], color=POD_COLOURS[0], label="other pods (one colour each)"),
                        Line2D([], [], color=ADDED, linestyle="--", label="added pod"),
                        Line2D([], [], color="black", label="fault"),
                        Line2D([], [], color=ADDED, linestyle=":", label="scale-up"),
                        Line2D([], [], color="grey", label="HPA desired replicas")],
               loc="lower center", ncol=5, fontsize=7, frameon=False)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(os.path.join(out, "fig_events.png"), dpi=200)
    plt.close(fig)


def main(path, out):
    os.makedirs(out, exist_ok=True)
    rows = list(csv.DictReader(open(path)))
    fig_util(rows, out)
    fig_events(rows, out)
    print("written:", *sorted(os.listdir(out)))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
