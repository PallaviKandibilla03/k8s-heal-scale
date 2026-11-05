# Runbook

Exact commands to build, operate and analyse the testbed. Run from the repository root in a
Linux shell (tested on Ubuntu 26.04 under WSL2) with the tools in `config/versions.lock`.

## Build the testbed (once)

    make cluster-up                      # EKS 1.35, 3 app nodes + 1 tools node (about 15 min)
    make bucket                          # private, versioned S3 bucket for run records
    make deploy                          # monitoring, Prometheus Adapter, Chaos Mesh, Online Boutique
    make harness-iam                     # harness ServiceAccount with S3 write access
    kubectl apply -f harness/rbac.yaml   # harness Kubernetes permissions

## Work sessions

    make resume      # start of a session: 4 nodes back and Ready
    make pause       # end of a session: nodes stopped; never while a run is in progress

Billing: about US$0.56/hour with nodes running, US$0.10/hour paused (control plane only).

## Runs

Every run is carried out inside the cluster by the harness, from the committed code only
(`make bundle` refuses uncommitted changes and records the commit in each run's manifest).

    make run-one CONDITION=C0 PROFILE=sustained RUN_ID=<lowercase-id>
    make run-block BLOCKS=config/blocks/pilot.csv
    kubectl -n harness logs -f job/<job name printed by make>

Run orders are written by `harness/make_blocks.py` (seeded; the committed CSV is the record).
A run is complete only when `raw/<run_id>/a<attempt>/_COMPLETE` exists in S3.

## Data

    make sync        # download all run records from S3 into data/raw/

Each run: `prometheus/*.csv` (13 series, 15 s step), `kubernetes/*.json` and
`kubernetes/timeline.jsonl` (2 s pod and HPA timeline), `k6/requests.csv.gz` and `stdout.log`,
`faults.jsonl`, `manifest.json`, `versions.lock`.

## Analysis

    python3 -m unittest analysis/tests/test_classify.py analysis/tests/test_classify_check.py
    python3 analysis/check_classifiers.py data/raw/<run_id>/a1     # v1 and v2 must agree
    python3 analysis/spurious.py data/raw/<run_id>/a1              # primary outcome per run
    python3 analysis/pilot_cpu.py data/raw/<run_id>/a1 [START END] # CPU as % of HPA target
    python3 analysis/pilot_timing.py data/raw/<run_id>/a1          # recovery, D_max, metric lag

## Tear down

    make teardown    # deletes the cluster; the S3 bucket and its records are kept
