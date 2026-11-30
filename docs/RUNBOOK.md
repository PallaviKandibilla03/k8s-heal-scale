# Runbook

Exact commands to build, operate and analyse the testbed. Run from the repository root in a
Linux shell (tested on Ubuntu 26.04 under WSL2) with the tools in `config/versions.lock`.

## A. Own AWS account (eu-west-1, used for the pilot)

    make cluster-up                      # EKS 1.35, 3 app nodes + 1 tools node (about 15 min)
    make bucket                          # private, versioned S3 bucket for run records
    make deploy                          # monitoring, Prometheus Adapter, Chaos Mesh, Online Boutique
    make harness-iam                     # harness ServiceAccount with S3 write access
    kubectl apply -f harness/rbac.yaml   # harness Kubernetes permissions
    make controller                      # remediation-aware controller (used in C2 and C3)

Work sessions:

    make resume      # start of a session: 4 nodes back and Ready
    make pause       # end of a session: nodes stopped; never while a run is in progress

Billing: about US$0.56/hour with nodes running, US$0.10/hour paused (control plane only).

## B. AWS Academy Learner Lab (us-east-1, used for the threshold and follow-up runs)

The lab gives temporary credentials for a 4-hour session and pre-created IAM roles
(LabEksClusterRole, LabEksNodeRole); see docs/DEVIATIONS.md #7.

1. Start the lab and copy the session credentials (AWS Details) into the default profile
   in `~/.aws/credentials`. Never put them in the repository.
2. Build everything (about 20 min):

       export REGION=us-east-1
       make bucket          # first session only
       make lab-up          # cluster from infra/cluster-lab.yaml, deploy, harness, controller, credentials

3. At the start of every later session, after refreshing the credentials:

       make lab-credentials # refreshes the Kubernetes secret the harness uploads with

4. Lab nodes are stopped at the end of a session and do not rejoin the cluster, so finish
   each session with:

       make lab-down        # sync records, delete the cluster, print what is left (expect none)

## Runs

Every run is carried out inside the cluster by the harness, from the committed code only
(`make bundle` refuses uncommitted changes and records the commit in each run's manifest).

    make run-one CONDITION=C0 PROFILE=sustained RUN_ID=<lowercase-id>
    make run-block BLOCKS=config/blocks/followup-a.csv
    kubectl -n harness logs -f job/<job name printed by make>

The rate defaults to the pilot value; the threshold and follow-up runs used RATE=37.3
(`make run-block BLOCKS=... RATE=37.3`). Run orders are written by `harness/make_blocks.py`
(seeded; the committed CSV is the record). A run is complete only when
`raw/<run_id>/a<attempt>/_COMPLETE` exists in S3.

## Data

    make sync        # download all run records from S3 into data/raw/

Each run: `prometheus/*.csv` (13 series, 15 s step), `kubernetes/*.json` and
`kubernetes/timeline.jsonl` (2 s pod and HPA timeline), `k6/requests.csv.gz` and `stdout.log`,
`faults.jsonl`, `manifest.json`, `versions.lock`.

## Analysis

    make analyse     # every table and figure in the report, written to data/analysis/

Single-run tools:

    python3 analysis/validity.py data/raw/<run_id>/a1          # run validity
    python3 analysis/check_classifiers.py data/raw/<run_id>/a1 # v1 and v2 must agree
    python3 analysis/spurious.py data/raw/<run_id>/a1          # primary outcome per run
    python3 analysis/pilot_timing.py data/raw/<run_id>/a1      # recovery and metric lag

Tests:

    python3 -m unittest analysis/tests/test_classify.py analysis/tests/test_classify_check.py analysis/tests/test_stats.py
    python3 -m unittest controller/test_app.py

## Tear down

    make teardown    # own account: deletes the cluster; the S3 bucket and its records are kept
    make lab-down    # Learner Lab: syncs records first, then deletes the cluster
