# Testbed operations. Recipe lines start with ">" instead of a tab.
.RECIPEPREFIX = >
CLUSTER := k8s-heal-scale
REGION  ?= eu-west-1
ACCOUNT_ID = $(shell aws sts get-caller-identity --query Account --output text)
BUCKET     = k8s-heal-scale-data-$(ACCOUNT_ID)

.PHONY: cluster-up pause resume teardown bucket deploy

# Create the EKS cluster and both node groups from infra/cluster.yaml
cluster-up:
> eksctl create cluster -f infra/cluster.yaml

# Scale both node groups to 0, then stop any node still draining after 60 s
pause:
> eksctl scale nodegroup --cluster $(CLUSTER) --region $(REGION) --name app --nodes 0 --nodes-min 0
> eksctl scale nodegroup --cluster $(CLUSTER) --region $(REGION) --name tools --nodes 0 --nodes-min 0
> sleep 60
> IDS=$$(aws ec2 describe-instances --region $(REGION) --filters Name=tag:eks:cluster-name,Values=$(CLUSTER) Name=instance-state-name,Values=pending,running --query 'Reservations[].Instances[].InstanceId' --output text); if [ -n "$$IDS" ]; then echo "Stopping remaining nodes: $$IDS"; aws ec2 terminate-instances --region $(REGION) --instance-ids $$IDS > /dev/null; fi
> @echo "All nodes stopped. Only the control plane is billing."

# Restore 3 application nodes and 1 tools node, and wait until all 4 are Ready
resume:
> eksctl scale nodegroup --cluster $(CLUSTER) --region $(REGION) --name app --nodes 3 --nodes-min 0 --nodes-max 3
> eksctl scale nodegroup --cluster $(CLUSTER) --region $(REGION) --name tools --nodes 1 --nodes-min 0 --nodes-max 1
> timeout 900 bash -c 'until [ "$$(kubectl get nodes --no-headers 2>/dev/null | grep -c " Ready ")" -eq 4 ]; do sleep 15; done'
> kubectl get nodes -L role

# Delete the cluster, node groups and VPC (the S3 bucket is kept)
teardown:
> eksctl delete cluster -f infra/cluster.yaml --disable-nodegroup-eviction --wait

# Create the private, versioned S3 bucket that stores raw run data
bucket:
> aws s3api create-bucket --bucket $(BUCKET) --region $(REGION) $(if $(filter us-east-1,$(REGION)),,--create-bucket-configuration LocationConstraint=$(REGION))
> aws s3api put-public-access-block --bucket $(BUCKET) --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
> aws s3api put-bucket-versioning --bucket $(BUCKET) --versioning-configuration Status=Enabled

# Install monitoring, Prometheus Adapter, Chaos Mesh and Online Boutique at pinned versions
deploy:
> helm repo add prometheus-community https://prometheus-community.github.io/helm-charts --force-update
> helm repo add chaos-mesh https://charts.chaos-mesh.org --force-update
> helm upgrade --install mon prometheus-community/kube-prometheus-stack --version 92.18.0 -n monitoring --create-namespace -f deploy/monitoring/values.yaml --wait --timeout 10m
> helm upgrade --install adapter prometheus-community/prometheus-adapter --version 5.4.0 -n monitoring -f deploy/prometheus-adapter/values.yaml --wait --timeout 5m
> helm upgrade --install chaos chaos-mesh/chaos-mesh --version 2.8.7 -n chaos-mesh --create-namespace -f deploy/chaos-mesh/values.yaml --wait --timeout 10m
> kubectl create namespace boutique --dry-run=client -o yaml | kubectl apply -f -
> kubectl apply -k deploy/online-boutique
> kubectl -n boutique wait --for=condition=Available deployment --all --timeout=10m
> kubectl create namespace load --dry-run=client -o yaml | kubectl apply -f -
> kubectl -n load create configmap k6-scripts --from-file=load/common.js --from-file=load/sustained.js --from-file=load/ramp.js --from-file=load/burst.js --dry-run=client -o yaml | kubectl apply -f -

.PHONY: harness-iam

# IAM policy (S3 run-data bucket only) and the harness ServiceAccount linked to it
harness-iam:
> aws iam get-policy --policy-arn arn:aws:iam::$(ACCOUNT_ID):policy/k8s-heal-scale-harness-s3 > /dev/null 2>&1 || aws iam create-policy --policy-name k8s-heal-scale-harness-s3 --policy-document file://infra/harness-s3-policy.json > /dev/null
> kubectl create namespace harness --dry-run=client -o yaml | kubectl apply -f -
> eksctl create iamserviceaccount --cluster $(CLUSTER) --region $(REGION) --namespace harness --name harness --attach-policy-arn arn:aws:iam::$(ACCOUNT_ID):policy/k8s-heal-scale-harness-s3 --approve --override-existing-serviceaccounts

.PHONY: bundle run-one run-block

# Harness run settings (RATE is read from config/frozen.yaml unless given)
CONDITION ?= C0
PROFILE   ?= sustained
FAULTS    ?= standard
RATE      ?= $(shell awk '$$1=="rate:" {print $$2}' config/frozen.yaml)
BLOCK     ?= manual
NEWCONN   ?= false
SEED      ?= 0
ifndef RUN_ID
RUN_ID := $(shell echo $(CONDITION)-$(PROFILE)-$$(date +%m%d%H%M) | tr A-Z a-z)
endif
ifndef JOB
JOB := harness-$(shell date +%m%d%H%M%S)
endif

# Pack the committed repository into the ConfigMap the harness unpacks
bundle:
> @git diff --quiet HEAD || { echo "Commit your changes first: the harness only runs committed code"; exit 1; }
> git archive --format=tar.gz -o /tmp/k8s-heal-scale-repo.tar.gz HEAD
> kubectl -n harness create configmap harness-bundle --from-file=repo.tar.gz=/tmp/k8s-heal-scale-repo.tar.gz --from-literal=commit=$$(git rev-parse HEAD) --dry-run=client -o yaml | kubectl apply --server-side --force-conflicts -f -

# One run in the cluster, e.g. make run-one CONDITION=C0 PROFILE=sustained
run-one: bundle
> sed -e 's|__NAME__|$(JOB)|' -e 's|__SCRIPT__|run_one.py|' -e 's|__BUCKET__|$(BUCKET)|' -e 's|__NEWCONN__|$(NEWCONN)|' -e 's|__REGION__|$(REGION)|' -e 's|__ARGS__|--run-id $(RUN_ID) --block $(BLOCK) --seed $(SEED) --condition $(CONDITION) --profile $(PROFILE) --rate $(RATE) --fault-schedule $(FAULTS)|' harness/job.yaml | kubectl apply -f -
> @echo "Run $(RUN_ID) started as job $(JOB). Follow: kubectl -n harness logs -f job/$(JOB)"

# Every run in a block file, e.g. make run-block BLOCKS=config/blocks/pilot.csv
run-block: bundle
> sed -e 's|__NAME__|$(JOB)|' -e 's|__SCRIPT__|run_block.py|' -e 's|__BUCKET__|$(BUCKET)|' -e 's|__NEWCONN__|$(NEWCONN)|' -e 's|__REGION__|$(REGION)|' -e 's|__ARGS__|--blocks-file /repo/$(BLOCKS) --rate $(RATE)$(if $(CONFIRMATORY), --confirmatory)|' harness/job.yaml | kubectl apply -f -
> @echo "Block $(BLOCKS) started as job $(JOB). Follow: kubectl -n harness logs -f job/$(JOB)"

.PHONY: sync

# Download all run records from S3 into data/raw/ (raw data is never edited)
sync:
> aws s3 sync --only-show-errors s3://$(BUCKET)/raw/ data/raw/

.PHONY: controller

H ?= $(shell awk '$$1=="h_seconds:" {print $$2}' config/frozen.yaml)

# Remediation-aware controller (C2, C3). H is the pilot-derived hold in seconds, e.g. make controller H=75
controller:
> @echo "$(H)" | grep -qE '^[0-9]+$$' || { echo "H must be a whole number of seconds (set h_seconds in config/frozen.yaml, or H=...)"; exit 1; }
> kubectl apply -f controller/rbac.yaml
> kubectl -n controller create configmap remediation-controller-code --from-file=app.py=controller/app.py --dry-run=client -o yaml | kubectl apply -f -
> sed 's|__H__|$(H)|' controller/deploy.yaml | kubectl apply -f -
> kubectl -n controller rollout restart deploy/remediation-controller
> kubectl -n controller rollout status deploy/remediation-controller --timeout=3m

.PHONY: freeze

# Record the SHA-256 and date of the committed frozen configuration (refuses while TBD values remain)
freeze:
> @! grep -n "TBD" config/frozen.yaml || { echo "config/frozen.yaml still has the TBD values listed above"; exit 1; }
> @git diff --quiet HEAD -- config/frozen.yaml || { echo "Commit config/frozen.yaml first"; exit 1; }
> printf '%s  config/frozen.yaml  frozen %s\n' "$$(sha256sum config/frozen.yaml | cut -d' ' -f1)" "$$(date -u +%FT%TZ)" > config/frozen.sha256
> @cat config/frozen.sha256

# Learner Lab (DEVIATIONS.md #7): run with REGION=us-east-1 exported in the shell
.PHONY: cluster-up-lab teardown-lab harness-sa-lab lab-credentials
cluster-up-lab:
> sh infra/render-lab-config.sh > /tmp/cluster-lab.yaml
> eksctl create cluster -f /tmp/cluster-lab.yaml

teardown-lab:
> eksctl delete cluster --name $(CLUSTER) --region $(REGION) --disable-nodegroup-eviction --wait

# Harness service account without its own IAM role; S3 access comes from the lab node role
harness-sa-lab:
> kubectl create namespace harness --dry-run=client -o yaml | kubectl apply -f -
> kubectl -n harness create serviceaccount harness --dry-run=client -o yaml | kubectl apply -f -
> kubectl apply -f harness/rbac.yaml

# Learner Lab session credentials for the harness (S3 upload); refresh at the start of each session
lab-credentials:
> kubectl -n harness create secret generic lab-aws-credentials --from-literal=AWS_ACCESS_KEY_ID=$$(aws configure get aws_access_key_id) --from-literal=AWS_SECRET_ACCESS_KEY=$$(aws configure get aws_secret_access_key) --from-literal=AWS_SESSION_TOKEN=$$(aws configure get aws_session_token) --dry-run=client -o yaml | kubectl apply -f - > /dev/null && echo "lab credentials secret updated"

# Learner Lab: build and deploy everything for runs in one step, and save data and delete everything in one step
.PHONY: lab-up lab-down
lab-up: cluster-up-lab
> $(MAKE) deploy
> $(MAKE) harness-sa-lab
> $(MAKE) controller
> kubectl -n controller rollout status deploy/remediation-controller --timeout=300s
> $(MAKE) lab-credentials

lab-down:
> $(MAKE) sync
> $(MAKE) teardown-lab
> @echo "clusters: $$(aws eks list-clusters --region $(REGION) --query clusters --output text)"
> @echo "instances: $$(aws ec2 describe-instances --region $(REGION) --filters Name=instance-state-name,Values=pending,running,stopped --query 'length(Reservations[].Instances[])' --output text)"
> @echo "unattached disks: $$(aws ec2 describe-volumes --region $(REGION) --filters Name=status,Values=available --query 'length(Volumes)' --output text)"

# Rebuild every analysis output from data/raw: 54 runs (pilot, threshold, follow-up; test runs excluded).
# The fault analysis leaves out B-F runs, which have no HPA, so no fault there can be followed by a scale-up.
ANALYSIS_RUNS = $(sort $(wildcard data/raw/pilot-*/a1 data/raw/threshold-*/a1 data/raw/followup-*/a1))
FAULT_RUNS = $(filter-out %-b-f/a1,$(ANALYSIS_RUNS))
FOLLOWUP_RUNS = $(sort $(wildcard data/raw/followup-*/a1))
OUT = data/analysis
.PHONY: analyse
analyse:
> mkdir -p $(OUT)
> python3 analysis/validity.py --out $(OUT)/validity.csv $(ANALYSIS_RUNS) > $(OUT)/validity.txt
> python3 analysis/check_classifiers.py $(ANALYSIS_RUNS) > $(OUT)/check_classifiers.txt
> python3 analysis/threshold_summary.py $(sort $(wildcard data/raw/threshold-*/a1)) $(FOLLOWUP_RUNS) > $(OUT)/threshold_summary.txt
> python3 analysis/fault_events.py --out $(OUT)/fault_events_all.csv $(FAULT_RUNS) > $(OUT)/fault_events.txt
> python3 analysis/fault_details.py $(OUT)/fault_events_all.csv > $(OUT)/fault_details.txt
> python3 analysis/fault_categories.py $(OUT)/fault_events_all.csv > $(OUT)/fault_categories.txt
> python3 analysis/metrics.py --price 0.096 --slo-ms 500 --out $(OUT)/metrics_followup.csv $(FOLLOWUP_RUNS) > /dev/null
> python3 analysis/metrics_summary.py $(OUT)/metrics_followup.csv > $(OUT)/metrics_summary.txt
> python3 analysis/m2_windows.py $(FOLLOWUP_RUNS) > $(OUT)/m2_windows.txt
> python3 analysis/figures.py $(OUT)/fault_events_all.csv $(OUT)/figures
> @echo "analysis written to $(OUT)"
