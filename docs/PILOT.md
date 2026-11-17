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
| maxReplicas | 8 fits with no Pending pods, else lower | 8 confirmed: all three autoscaled Deployments scaled to 8 replicas, 24 pods Ready, 0 Pending, spread over the 3 application nodes (capacity calculation also showed 3385m CPU free against 975m needed) | kubectl scale test, 2026-11-06 09:09 |
| Adapter units | 600m = 0.60 utilisation | Confirmed: HPA reports cpu_util_all in milli-units (frontend 454m/600m at 0.45 utilisation) | manual-c0-01, kubectl get hpa at 10:29 |
| Reset duration | Within the 5-min reset phase | 181 s until all pods Ready; the harness pads the reset to 300 s | manual-c0-01 |
| Pod-kill to Ready (p95) | Measured | 15.3 s: n = 38 pod-kills, median 13.5 s, range 3.4-15.6 s | analysis/pilot_summary.py on all 23 pilot runs, 2026-11-06 |
| H | p95 pod-kill to Ready + 60 s, max 300 s | 76 s = ceil(15.3 + 60) | analysis/pilot_summary.py, 2026-11-06 |
| T_r | 600 s unless start-up + metric delay > 300 s | 600 s retained: maximum start-up plus metric delay 29.9 s over n = 38 pod-kills (fallback rule, DEVIATIONS #3, not triggered) | analysis/pilot_summary.py on all 23 pilot runs, 2026-11-06 |
| D_max | <= 90 s keeps 12-min fault spacing | Not estimable: no scaling action followed any of the 57 faults in 19 fault-bearing pilot runs. Fault-spacing justification open | analysis/pilot_summary.py, 2026-11-06 |
| SLO threshold | 500 ms if B-S p95 <= 250 ms, else 2 x p95 | 500 ms: B-S p95 12.3 ms, 0 failed of 111,410 requests | pilot-cal-bs-01 k6 summary |
| Unfiltered metric vs metrics-server | Same HPA recommendation at steady load | Same: both give 3 replicas for frontend (metrics-server 0.453, cpu_util_all 0.425-0.453; three readings 20 s apart) | pilot-cal-bs-01 at steady B-S load, 11:51-11:52 |
| Run-to-run variation | B-S and C0, 3 runs each | Primary outcome 0 in all 6 runs (no variance). Secondary, 3 C0 runs: recovery 10.3-10.7 s, p95 12.2-12.5 ms, success 99.97-100%, cost per 1,000 equal within 0.1%. Spreads are far inside the margins (15 s, about 1.2 ms, 0.5 pp, 5%), so ten pairs can resolve them | analysis/metrics.py on pilot-noise-* |

## Verification items

| Item | Result | Evidence |
|---|---|---|
| M1 filter on Ready, Pending, terminating, restarting pods | Correct for all four states: of about 40,300 per-pod samples, every Ready sample was kept (40,274); every not-ready (15), terminating (3) and Pending (2) sample with a CPU value was excluded from cpu_util_ready. The filter changed the HPA input on only 20 samples (0.05%), because unhealthy states were shorter than the 15 s scrape | analysis/m1_check.py on 23 pilot runs, smoke-c2-01 and both verify-m2 runs, 2026-11-06 |
| M1: not-yet-ready handling for Pods metrics | Not applied: the documented set-aside of not-yet-ready pods applies when scaling on CPU, not to Pods-type custom metrics; the missing-metric rule (0% on scale-up, 100% on scale-down) does apply | Kubernetes HPA documentation (algorithm details), read 2026-11-06 |
| M2: HPA keeps recommendation history when behavior is patched | Yes. Two B-S runs with 2R for 4 min then R (load/verify.js); in one, the frontend HPA was patched exactly as the controller does (scale-up window 76 s) at k6 + 363 s, during the scale-down hold. The patched HPA held 5 replicas until k6 + 548 s, against k6 + 552 s without the patch; a reset history would have scaled down within about a minute of the patch. One control/patch pair | verify-m2-control, verify-m2-patch; analysis/verify_m2.py, 2026-11-06 |

## C4 tuning (faults at minutes 3, 15, 27; scale-down window 300 s)

| scaleUp window (s) | scaleUp policy | Run 1 | Run 2 | Mean | Margins met |
|---|---|---|---|---|---|
| 0 | default | 0 | 0 | 0.00 | yes |
| 0 | 1 pod per 60 s | 0 | 0 | 0.00 | yes |
| 60 | default | 0 | 0 | 0.00 | yes |
| 60 | 1 pod per 60 s | 0 | 0 | 0.00 | yes |
| 120 | default | 0 | 0 | 0.00 | yes |
| 120 | 1 pod per 60 s | 0 | 0 | 0.00 | yes |
| 180 | default | 0 | 0 | 0.00 | yes |
| 180 | 1 pod per 60 s | 0 | 0 | 0.00 | yes |

Winner: t01 (scale-up stabilisation 0 s, default scale-up policy, scale-down 300 s). All eight candidates scored 0 spurious actions in both runs and met all four margins on point estimates against the pilot C0 means (recovery 10.55 s, p95 12.4 ms, success 99.99%); t01 was selected by the tie-break (shorter window, then default policy). Its behaviour equals the default HPA behaviour, so C4 is configured identically to C0 (analysis/c4_tuning.py, 2026-11-06).

## Cost

| Item | Value | Evidence |
|---|---|---|
| m5.large on-demand price (eu-west-1) and date | US$0.107 per hour, read 2026-11-05 (provisional; re-read on freeze day) | AWS Price List API get-products: m5.large, eu-west-1, Linux, shared tenancy, on-demand |
| Measured cost per run | TBD | |
| Re-projected total | TBD | |

## Preliminary noise-pilot findings (2026-11-05)

These are preliminary pilot observations, not confirmatory findings. No confirmatory design
change has been made on the basis of them.

**Classifier agreement.** The independent v1 and v2 spurious-action classifiers agreed across
all six noise-pilot runs (zero disagreements). Neither B-S nor C0 produced a spurious scaling
action in the measured phase. No retries were required.

**Recovery and metric availability.** Across the nine fault events in the three C0 runs,
pod-kill recovery ranged from 13.4 to 14.6 s and container-kill recovery from 3.4 to 3.6 s.
The replacement pod's first cpu_util_all sample appeared 14.8-29.8 s after the fault. No HPA
scaling action followed any fault, so the fault-to-scaling-action delay cannot be estimated
from these observations.

**CPU utilisation and HPA behaviour.** Mean CPU utilisation over the measured phase stayed
below the HPA target in all six runs (66-78% of target per Deployment). In every noise run the
HPA desired replica count remained at three for all three Deployments after k6 started,
confirmed in three independent records: the Prometheus series, the 2-second harness timeline,
and the absence of SuccessfulRescale events. The current pilot conditions did not produce
measurable interference between pod recovery and HPA scaling.

**Metric-path comparison.** One sampled fault window (pod-kill on currencyservice in
pilot-tune-b01-c4-t02, 18:10:04, sampled about every 7 s; data/raw/obs-fidelity-01) showed
closely similar per-pod readings from metrics-server and cpu_util_all for existing pods
(busy pod 1.32 vs 1.26-1.29 of request). The newly started pod showed a higher metrics-server
reading than the one-minute rate-derived metric during start-up (0.78 vs 0.23), a possible
difference in start-up-period metric behaviour that requires further examination. The HPA's
computed average remained below the scale-up tolerance (0.65 against 0.66). Missing or
not-yet-ready pod metrics may also influence the HPA recommendation; the samples do not
establish which factor was decisive.

**Uneven request distribution.** In that window, currencyservice replicas carried very
different loads: before the fault, one pod used about 1.20 times its CPU request and the other
two about 0.06 and 0.02. The fault removed a low-utilisation replica. In the calibration run
(pilot-cal-bs-01) the currencyservice request split was even (7853/7349/7356 conversions), so
the distribution appears to differ between runs. Persistent gRPC connections are a possible
explanation; the connection-to-pod mapping has not been independently verified. This raises a
potential threat to validity: the effect of a pod failure may depend on the workload of the
selected replica, contrary to the assumption in Methodology 2.3 that the choice of replica does
not affect the outcome. Fault selection and per-pod workload distribution require further
investigation.

**Status.** The pilot continues (C4 tuning runs). Next: frontend pod-kill observation, per-pod
load of the faulted replica in every pilot fault, and the gRPC connection distribution.

**Per-replica load at each fault (investigation A).** For the 12 faults in the three C0 noise
runs and pilot-tune-b01-c4-t02 (analysis/pilot_pods.py; mean cpu_util_all over the 60 s before
each fault): frontend replicas were moderately uneven (e.g. 0.54/0.48/0.30 of request);
productcatalogservice typically had two busy replicas and one light one (e.g. 0.60/0.51/0.00);
currencyservice load was concentrated on one replica in 3 of 4 runs (e.g. 1.08/0.06/0.01). The
uneven distribution is therefore repeatable and service-specific, which is consistent with, but
does not prove, connection-level balancing of gRPC traffic. The share of the Deployment's load
on the faulted replica varied widely (currencyservice: 1%, 5%, 49%, 94%), so the assumption that
the choice of replica does not affect the outcome is not supported. In pilot-noise-b02-c0 the
pod-kill removed the most loaded currencyservice replica (94% of the load) and the HPA still
made no scaling change, so the absence of scaling is not explained solely by faults hitting
idle replicas. Effects of the selected replica on secondary outcomes (latency, recovery) have
not yet been examined.

**Metric implementation details (analysis/metrics.py).** p95 latency uses statistics.quantiles with the inclusive method (linear interpolation between closest ranks). SLO-violation duration counts fixed, consecutive one-minute windows from the start of the measured phase to the end of the cool-down. Pod lifetime for the cost model is taken from the 15 s kube_pod_container_resource_requests series.

**Frontend fault observation.** Pod-kill on frontend in pilot-tune-b01-c4-t06 at 18:36:38,
sampled every 2.6 s (data/raw/obs-fidelity-01/frontend.jsonl). Before the fault the replicas ran
at 0.45/0.36/0.56 of request; the most loaded replica was removed. metrics-server and
cpu_util_all agreed pod by pod throughout, within their sampling intervals (survivors 0.70 and
0.60-0.63 vs 0.70 and 0.61; replacement 0.01-0.03 vs 0.00), so no fidelity gap was observed for
existing pods. The replacement pod received almost no traffic for at least 150 s after the fault,
while the two surviving replicas ran at or above the 0.60 target. The HPA's average, which
includes the idle replacement, stayed at 0.27-0.43 and the desired replica count stayed at 3. A
possible explanation is connection reuse: k6 keeps a small number of active keep-alive
connections at this rate, connections broken by the fault are re-established to the surviving
pods, and no new connections reach the replacement. Between frontend and its gRPC back ends this
is a property of the application; between k6 and frontend it may be partly a property of the
load generator, which raises a workload-realism question for discussion. These observations are
preliminary (two sampled faults) and no design change has been made.

**Run validity criterion for dropped iterations.** pilot-tune-b01-c4-t02 had 4 dropped iterations
of 75,599 scheduled (0.005%), when k6 allocated 4 virtual users beyond the 50 pre-allocated
during a short latency spike (max 2.31 s); 75,595 iterations completed and no request failed.
Because iterations are dropped when responses slow down, a zero-tolerance rule would tend to
exclude runs with worse latency, i.e. partly on an outcome. The load generator is therefore
judged failed only if dropped iterations exceed 0.1% of the scheduled iterations (about 76 in a
45-minute run at R = 28), alongside the existing 1% tolerance on completed iterations. Fixed on
2026-11-05, before any confirmatory run (analysis/validity.py).

**Recovery time below the timeline resolution.** In pilot-tune-b01-c4-t02 the container-kill on
productcatalogservice restarted the container (restart count 0 to 1 within 2.4 s) but the pod
was Ready in every 2-second timeline record, so no drop in Ready pods was observed. Rule fixed on
2026-11-05, before any confirmatory run: when a fault's effect is confirmed (pod removed or
restart observed) but the Ready count never drops in the 2-second timeline, pod recovery time is
recorded as 0 s (below the timeline resolution) rather than excluded, and the number of such
faults is reported. Excluding these faults would bias the per-run mean recovery time upward.

**SLO measurement.** The scaling-only p95 used by the SLO rule is taken once, from the designated calibration run pilot-cal-bs-01 (12.3 ms), and frozen; it is not re-measured. The noise B-S runs (12.2-12.3 ms) are consistent but are not used to set the threshold.

**Metric rate window (fidelity to metrics-server).** Criterion stated before computing: choose the
rate window whose per-pod utilisation has the lowest mean absolute difference from metrics-server
over the two observed faults (30 s before to 150 s after). Recomputed from the exported CPU
counters: 15 s window 0.167, 30 s window 0.090, 60 s window 0.060 (fraction of CPU request; about
250 pod-samples). For the replacement pod alone the windows were similar (0.014-0.020). The
current 60 s window is therefore the closest to metrics-server and is retained
(analysis/window_fidelity.py, 2026-11-06). Evidence from two faults only.

**Connection model (load distribution, B-F, no HPA).** Two runs with the test-only realism profile
(R for 7 min, pod-kill on frontend at minute 4), differing only in the k6 connection model. With
reused connections (current): frontend replicas at 0.47/0.42/0.40 of request before the fault;
after it the survivors ran at 0.66 and 0.62 (above the 0.60 target) and the replacement pod
received no traffic within the run (0% share). With a new connection per iteration: 0.51/0.50/0.45
before; after the fault 0.46/0.46 and the replacement 0.44 (33% share), reaching half the
survivors' load 60 s after the fault as seen through the 1-minute metric. Frontend CPU cost was
4.59 vs 5.23 millicores per iteration/s (+14%), which at R = 28 corresponds to about 81% of the
frontend target, inside the 70-90% calibration window. Only load-distribution measures were
examined (analysis/realism_check.py; realism-reuse-01, realism-newconn-01, 2026-11-06). Decision on
the connection model pending with the supervisor.

**HPA mechanism verification (Kubernetes 1.35 source).** File
pkg/controller/podautoscaler/replica_calculator.go, branch release-1.35, read 2026-11-12. For a
Pods-type custom metric, GetMetricReplicas calls calcPlainMetricReplicas with an empty resource
name. groupPods then (1) ignores pods with a deletion timestamp or phase Failed, (2) sets aside
Pending pods as unready, (3) sets aside pods without a metric sample as missing, and (4) applies
its readiness check only when the resource is CPU, so Running pods that are not Ready keep their
metric for this HPA. calcPlainMetricReplicas removes ignored and unready pods from the average;
keeps the current replica count if no pods are missing or unready and the ratio is within
tolerance; on a scale-up counts missing and unready pods as 0 and recomputes; and keeps the current
count if the recomputed ratio is within tolerance or would reverse the scaling direction.
Implication for this testbed: while a replacement pod is Pending or has no metric (15-30 s in the
pilot), any scale-up decision uses the Deployment's total usage divided over all pods, with the
replacement counted as zero. A pod-kill can therefore raise the HPA's scale-up estimate only if the
Deployment's total usage rises during replacement, not merely because load concentrates on fewer
pods. A pod restarting after a container-kill stays in the average with the usage it reports. The
CPU-only readiness handling does not apply to this metric, which is the gap M1 fills explicitly.

**Test runs excluded from all analysis.** manual-c0-01, smoke-test-01, smoke-c2-01,
verify-m2-control, verify-m2-patch, realism-reuse-01 and realism-newconn-01 are verification or
exploratory runs, excluded from every pilot and confirmatory analysis except the check each was
run for.

**Threshold-proximity pilot (supervisor request, 2026-11-12).** Rule fixed before any run: R* is the
arrival rate at which the most heavily loaded autoscaled service has a mean HPA-view utilisation of
0.57 (95% of the 0.60 target) under B-S, utilisation taken as proportional to rate, rounded down to
0.1 iteration/s (analysis/threshold_rate.py). From the four B-S pilot runs at R = 28 (measured
phase): frontend 0.438, productcatalogservice 0.417, currencyservice 0.456 (0.441-0.468).
R* = 35.0 iterations/s; predicted frontend 0.548, productcatalogservice 0.521, currencyservice 0.570.
Confirmation, one B-S run at R* (sustained profile): accepted if the most loaded service's
measured-phase mean lies in 0.55-0.59 and no service exceeds 0.60; otherwise the rate is corrected
once in proportion (R* x 0.57 / measured, rounded down to 0.1) and fixed with no further change.
Then three blocks of {B-S, C0} at the fixed rate, sustained profile, standard fault schedule, C0's
HPA settings unchanged; analysed with the existing classifiers and reported separately from the
confirmatory runs. With the HPA's default 10% tolerance a scale-up needs an average above 0.66, so
at 0.57 the load would have to rise about 16% to trigger one. Runs pending restoration of AWS
access.

**Threshold-proximity confirmation (Learner Lab, 2026-11-16).** threshold-cal-bs-01: B-S, sustained,
R = 35, us-east-1. Measured-phase HPA-view means: frontend 0.534, productcatalogservice 0.497,
currencyservice 0.468 (most loaded: frontend). Below the 0.55-0.59 band, so the pre-stated one-time
correction applies: R = floor(35 x 0.57 / 0.534, 0.1) = 37.3 iterations/s, fixed for the threshold
blocks with no further change (predicted frontend 0.569, productcatalogservice 0.530,
currencyservice 0.499). Utilisation per unit rate was lower than in the eu-west-1 pilot; the cause
was not investigated. No scaling action occurred during the confirmation run.

**Threshold-proximity results (Learner Lab, R = 37.3, 2026-11-16/17).** Three blocks of {B-S, C0}, all
six runs valid (analysis/threshold_summary.py). Measured-phase utilisation of the busiest service
(frontend) 0.53-0.60 against the 0.60 target. Spurious actions 0 in every run; C0 minus B-S 0 in all
three blocks. In every run currencyservice scaled up once during the first 75 s of load (warm-up,
B-S and C0 alike) and back down in the measured phase. Of 9 faults, one was followed by a scale-up of
the faulted service: threshold-b03-c0, currencyservice 3 -> 4 at +1904 s, 44 s after its pod-kill.
Before the fault the service's total utilisation was 1.80 (one pod 1.77, two near 0.01; the killed pod
was an idle one), exactly 3 x target and held at 3 replicas by the 10% tolerance. The replacement pod's
first samples (0.17-0.24) added to the unchanged busy pod, the total reached 2.02 (trigger 1.98) and
the HPA scaled up. The total then settled at 1.82, which gives 3.03 replicas by the HPA formula, so the
scale-up was not reversed and is not spurious. The HPA's protection (missing and unready pods counted
as 0 on scale-up) ends when the replacement reports a metric; its start-up usage then counts.

**Threshold-proximity results (Learner Lab, R = 37.3, 2026-11-16/17).** Three blocks of {B-S, C0}, all
six runs valid (analysis/threshold_summary.py). Measured-phase utilisation of the busiest service
(frontend) 0.53-0.60 against the 0.60 target. Spurious actions 0 in every run; C0 minus B-S 0 in all
three blocks. In every run currencyservice scaled up once during the first 75 s of load (warm-up,
B-S and C0 alike) and back down in the measured phase. Of 9 faults, one was followed by a scale-up of
the faulted service: threshold-b03-c0, currencyservice 3 -> 4 at +1904 s, 44 s after its pod-kill.
Before the fault the service's total utilisation was 1.80 (one pod 1.77, two near 0.01; the killed pod
was an idle one), exactly 3 x target and held at 3 replicas by the 10% tolerance. The replacement pod's
first samples (0.17-0.24) added to the unchanged busy pod, the total reached 2.02 (trigger 1.98) and
the HPA scaled up. The total then settled at 1.82, which gives 3.03 replicas by the HPA formula, so the
scale-up was not reversed and is not spurious (fault-associated scaling justified by demand). The HPA's
protection (missing and unready pods counted as 0 on scale-up) ends when the replacement reports a
metric; its start-up usage then counts. Single case.
