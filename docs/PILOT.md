# Pilot

Pilot runs are excluded from the confirmatory analysis. Each value is set by the
rule in the Methodology and frozen before the first confirmatory run.

## Calibration and timing

| Item | Rule | Value | Evidence |
|---|---|---|---|
| Kubernetes version | In EKS standard support | 1.35 (standard support until 2027-03-27) | aws eks describe-cluster-versions, 2026-11-04 |
| Base rate R | B-S: frontend at 3 replicas, CPU 70-90% of target | 28 iterations/s: frontend 75.3% of target at 3 replicas; confirmed under B-S: 74.3% (pilot-cal-bs-01, k6 s 300-1351) | k6 probe 2026-11-05 at 5/10/20/40 per s gave frontend 28/54/96/202m; manual-c0-01 pre-fault window (k6 s 180-420), analysis/pilot_cpu.py |
| Other services' CPU | 50-95% of target, else adjust request once | At R = 28 with 100m requests: productcatalogservice 36.2%, currencyservice 40.9% of target. Requests set once to 45m and 50m; under B-S with the new requests: productcatalogservice 71.4%, currencyservice 76.5% (pilot-cal-bs-01, k6 s 300-1351), no HPA scaling actions | manual-c0-01 pre-fault window (k6 s 180-420), analysis/pilot_cpu.py |
| Request-rate ratios | Each autoscaled service relative to frontend | currencyservice: 3.90 requests per frontend iteration (2.69 conversions + 1.21 currency-list calls), split evenly across its 3 pods (7853/7349/7356 conversions). productcatalogservice logs no requests; received packets per frontend iteration 32.9/34.4/31.3 at 5/10/20 per s (proportional within 5%) | currencyservice logs, all pods, 300 s of pilot-cal-bs-01 (11:45-11:50); container_network_receive_packets_total during the k6 probe |
| maxReplicas | 8 fits with no Pending pods, else lower | 8 fits by request calculation: 15 extra pods need 975m CPU and 960Mi; app nodes have 3385m CPU and 19398Mi free (745/845/815m of 1930m requested per node). Empirical scale-out test pending | node and pod requests during pilot-cal-bs-01 |
| Adapter units | 600m = 0.60 utilisation | Confirmed: HPA reports cpu_util_all in milli-units (frontend 454m/600m at 0.45 utilisation) | manual-c0-01, kubectl get hpa at 10:29 |
| Reset duration | Within the 5-min reset phase | 181 s until all pods Ready; the harness pads the reset to 300 s | manual-c0-01 |
| Pod-kill to Ready (p95) | Measured | TBD | |
| H | p95 pod-kill to Ready + 60 s, max 300 s | TBD | |
| T_r | 600 s unless start-up + metric delay > 300 s | TBD | |
| D_max | <= 90 s keeps 12-min fault spacing | TBD | |
| SLO threshold | 500 ms if B-S p95 <= 250 ms, else 2 x p95 | TBD | |
| Unfiltered metric vs metrics-server | Same HPA recommendation at steady load | Same: both give 3 replicas for frontend (metrics-server 0.453, cpu_util_all 0.425-0.453; three readings 20 s apart) | pilot-cal-bs-01 at steady B-S load, 11:51-11:52 |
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
