# Pilot

Pilot runs are excluded from the confirmatory analysis. Each value is set by the
rule in the Methodology and frozen before the first confirmatory run.

## Calibration and timing

| Item | Rule | Value | Evidence |
|---|---|---|---|
| Kubernetes version | In EKS standard support | 1.35 (standard support until 2027-03-27) | aws eks describe-cluster-versions, 2026-11-04 |
| Base rate R | B-S: frontend at 3 replicas, CPU 70-90% of target | 28 iterations/s: frontend 75.3% of target at 3 replicas (to be confirmed by B-S calibration run) | k6 probe 2026-11-05 at 5/10/20/40 per s gave frontend 28/54/96/202m; manual-c0-01 pre-fault window (k6 s 180-420), analysis/pilot_cpu.py |
| Other services' CPU | 50-95% of target, else adjust request once | At R = 28 with 100m requests: productcatalogservice 36.2%, currencyservice 40.9% of target. Requests set once to 45m and 50m (expected about 80%), to be confirmed by B-S calibration run | manual-c0-01 pre-fault window (k6 s 180-420), analysis/pilot_cpu.py |
| Request-rate ratios | Each autoscaled service relative to frontend | TBD | |
| maxReplicas | 8 fits with no Pending pods, else lower | TBD | |
| Adapter units | 600m = 0.60 utilisation | Confirmed: HPA reports cpu_util_all in milli-units (frontend 454m/600m at 0.45 utilisation) | manual-c0-01, kubectl get hpa at 10:29 |
| Reset duration | Within the 5-min reset phase | 181 s until all pods Ready; the harness pads the reset to 300 s | manual-c0-01 |
| Pod-kill to Ready (p95) | Measured | TBD | |
| H | p95 pod-kill to Ready + 60 s, max 300 s | TBD | |
| T_r | 600 s unless start-up + metric delay > 300 s | TBD | |
| D_max | <= 90 s keeps 12-min fault spacing | TBD | |
| SLO threshold | 500 ms if B-S p95 <= 250 ms, else 2 x p95 | TBD | |
| Run-to-run variation | B-S and C0, 3 runs each | TBD | |

## Verification items

| Item | Result | Evidence |
|---|---|---|
| M1 filter on Ready, Pending, terminating, restarting pods | TBD | |
| M1: not-yet-ready handling for Pods metrics | TBD | |
| M2: HPA keeps recommendation history when behavior is patched | TBD | |

## C4 tuning (faults at minutes 3, 15, 27; scale-down window 300 s)

| scaleUp window (s) | scaleUp policy | Run 1 | Run 2 | Mean | Margins met |
|---|---|---|---|---|---|
| 0 | default | | | | |
| 0 | 1 pod per 60 s | | | | |
| 60 | default | | | | |
| 60 | 1 pod per 60 s | | | | |
| 120 | default | | | | |
| 120 | 1 pod per 60 s | | | | |
| 180 | default | | | | |
| 180 | 1 pod per 60 s | | | | |

Winner: TBD

## Cost

| Item | Value | Evidence |
|---|---|---|
| m5.large on-demand price (eu-west-1) and date | TBD | |
| Measured cost per run | TBD | |
| Re-projected total | TBD | |
