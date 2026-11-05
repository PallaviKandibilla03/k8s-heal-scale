# Testbed operations. Recipe lines start with ">" instead of a tab.
.RECIPEPREFIX = >
CLUSTER := k8s-heal-scale
REGION  := eu-west-1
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
> aws s3api create-bucket --bucket $(BUCKET) --region $(REGION) --create-bucket-configuration LocationConstraint=$(REGION)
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
