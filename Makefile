# Testbed operations. Recipe lines start with ">" instead of a tab.
.RECIPEPREFIX = >
CLUSTER := k8s-heal-scale
REGION  := eu-west-1
ACCOUNT_ID = $(shell aws sts get-caller-identity --query Account --output text)
BUCKET     = k8s-heal-scale-data-$(ACCOUNT_ID)

.PHONY: cluster-up pause resume teardown bucket

# Create the EKS cluster and both node groups from infra/cluster.yaml
cluster-up:
> eksctl create cluster -f infra/cluster.yaml

# Scale both node groups to 0 between work sessions (control plane keeps running)
pause:
> eksctl scale nodegroup --cluster $(CLUSTER) --region $(REGION) --name app --nodes 0 --nodes-min 0
> eksctl scale nodegroup --cluster $(CLUSTER) --region $(REGION) --name tools --nodes 0 --nodes-min 0

# Restore the fixed node counts: 3 application nodes, 1 tools node
resume:
> eksctl scale nodegroup --cluster $(CLUSTER) --region $(REGION) --name app --nodes 3 --nodes-min 0 --nodes-max 3
> eksctl scale nodegroup --cluster $(CLUSTER) --region $(REGION) --name tools --nodes 1 --nodes-min 0 --nodes-max 1

# Delete the cluster, node groups and VPC (the S3 bucket is kept)
teardown:
> eksctl delete cluster -f infra/cluster.yaml --disable-nodegroup-eviction --wait

# Create the private, versioned S3 bucket that stores raw run data
bucket:
> aws s3api create-bucket --bucket $(BUCKET) --region $(REGION) --create-bucket-configuration LocationConstraint=$(REGION)
> aws s3api put-public-access-block --bucket $(BUCKET) --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
> aws s3api put-bucket-versioning --bucket $(BUCKET) --versioning-configuration Status=Enabled
