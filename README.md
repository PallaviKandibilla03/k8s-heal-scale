# k8s-heal-scale

Code and configuration for the MSc Cloud Computing research project
"Characterising and Mitigating Interference Between Self-Healing and Autoscaling
in Kubernetes E-Commerce Deployments on AWS EKS" (National College of Ireland).

## Research question

To what extent does concurrent pod-level self-healing cause spurious scaling by the
native Horizontal Pod Autoscaler on Amazon EKS, and do health-filtered metric
aggregation and remediation-aware scaling stabilisation reduce this interference
relative to both an uncoordinated and a tuned native HPA?

## Repository layout

- `config/` - frozen configuration, versions, condition settings, run orders
- `infra/` - EKS cluster definition and AWS setup
- `deploy/` - Online Boutique, monitoring, Prometheus Adapter, Chaos Mesh, HPA
- `controller/` - remediation-aware stabilisation controller (C2, C3)
- `load/` - k6 load scripts
- `faults/` - Chaos Mesh fault definitions
- `harness/` - run automation and data export
- `analysis/` - spurious-action classifier, metrics, statistics, figures
- `data/` - raw run data (not committed) and derived results
- `docs/` - progress, pilot measurements, deviations, runbook

## Reproducing the experiment

Instructions are added as each component is completed.
