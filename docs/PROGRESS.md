# Progress

Final state, 30 Nov 2026. Changes from the original plan are in DEVIATIONS.md.

## 4-5 Nov: Testbed build (own account, eu-west-1)
- [x] Local tools installed and versions recorded
- [x] Repository, S3 bucket and budget alerts
- [x] EKS cluster (3 app nodes, 1 tools node)
- [x] Online Boutique, Prometheus, kube-state-metrics, Prometheus Adapter, Chaos Mesh, k6
- [x] HPA for C0 and one manual C0 run with raw data exported

## 5-6 Nov: Automation and pilot
- [x] Run harness (reset, load, faults, export)
- [x] Spurious-action classifier v1 and independent v2
- [x] Health-filtered metric check (M1)
- [x] Remediation-aware controller (M2) and its verification runs
- [x] Pilot calibration values recorded in PILOT.md
- [x] Noise runs (B-S x3, C0 x3)
- [x] C4 tuning (8 candidates x 2 runs)
- [x] Verification items checked
- [ ] Configuration freeze: not carried out (DEVIATIONS #12)

## 7-15 Nov: Account closure and supervisor review
- [x] Own AWS account closed by AWS; runs paused
- [x] HPA mechanism verified in the Kubernetes 1.35 source (PILOT.md)
- [x] Threshold-proximity test defined before any run (DEVIATIONS #6)

## 16-17 Nov: Threshold proximity (Learner Lab, us-east-1)
- [x] Learner Lab testbed (DEVIATIONS #7)
- [x] Confirmation run and one-time rate correction (R = 37.3)
- [x] Three blocks of B-S and C0, all valid

## 18-22 Nov: Follow-up runs (Learner Lab)
- [x] Allocation fixed with the supervisor before any run (DEVIATIONS #8-#10)
- [x] 24 runs, all valid: B-F 5, B-S 5, C0 6, C1-C4 2 each
- [x] Cluster deleted and account checked empty
- [ ] Planned 130 confirmatory runs and secondary profiles: replaced by the follow-up (DEVIATIONS #8)

## 23-26 Nov: Analysis
- [x] Per-fault and per-run analysis, three scale-up categories, 76 s and 120 s windows (DEVIATIONS #11)
- [x] Secondary metrics and M2 window summary
- [x] Figures
- [x] `make analyse` reproduces every output from the raw data

## 30 Nov - 5 Dec: Write-up and submission
- [ ] Demo
- [x] Records completed (DEVIATIONS #12, versions.lock, PILOT.md, README, RUNBOOK)
- [ ] Report
- [ ] Configuration manual
- [ ] Submission (5 Dec)
