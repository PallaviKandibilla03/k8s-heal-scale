# Progress

## 4-5 Nov: Testbed build
- [x] Local tools installed and versions recorded
- [x] Repository created
- [x] AWS Budgets alerts (budget eks-study-150: US$150 annual, alerts at 10-100%)
- [x] EKS cluster (3 app nodes, 1 tools node)
- [x] S3 bucket for raw run data
- [ ] Online Boutique deployed
- [ ] Prometheus and kube-state-metrics deployed
- [ ] Prometheus Adapter (cpu_util_all, cpu_util_ready)
- [ ] Chaos Mesh deployed
- [ ] k6 running in the cluster
- [ ] HPA for C0
- [ ] One manual C0 run with raw data exported

## 6 Nov: Automation and pilot start
- [ ] Run harness (reset, load, faults, export)
- [ ] Health-filtered metric check (M1)
- [ ] Remediation-aware controller (M2)
- [ ] Spurious-action classifier v1 and independent v2
- [ ] Pilot calibration values recorded in PILOT.md

## 7 Nov: Pilot completion
- [ ] Noise runs (B-S x3, C0 x3)
- [ ] C4 tuning (8 candidates x 2 runs)
- [ ] Verification items checked
- [ ] Measured cost per run and budget re-projection

## 8 Nov: Freeze
- [ ] frozen.yaml written, SHA-256 and date recorded
- [ ] Seeded run order created
- [ ] Primary runs started

## 8-11 Nov: Primary runs
- [ ] 70 valid primary runs

## 12-14 Nov: Secondary runs
- [ ] Best mitigation selected
- [ ] 60 valid secondary runs

## 15 Nov: 60% milestone
- [ ] All data collected
- [ ] Analysis pipeline producing all tables and figures
- [ ] Implementation chapter drafted
- [ ] Cluster deleted

## 16-30 Nov: Write-up and demo
- [ ] Evaluation chapter
- [ ] Conclusion and abstract
- [ ] Final demo
