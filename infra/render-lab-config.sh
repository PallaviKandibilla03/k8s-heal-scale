#!/bin/sh
# Print infra/cluster-lab.yaml with the Learner Lab's pre-created EKS cluster and node roles.
set -e
CR=$(aws iam list-roles --query "Roles[?contains(RoleName,'LabEksClusterRole')].Arn" --output text)
NR=$(aws iam list-roles --query "Roles[?contains(RoleName,'LabEksNodeRole')].Arn" --output text)
[ -n "$CR" ] && [ -n "$NR" ] || { echo "Learner Lab EKS roles not found" >&2; exit 1; }
sed -e "s|__CLUSTER_ROLE__|$CR|" -e "s|__NODE_ROLE__|$NR|" infra/cluster-lab.yaml
