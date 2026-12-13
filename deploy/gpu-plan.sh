#!/usr/bin/env bash
# Create a reviewable change set only. Provisioning requires execution in the target account.
set -euo pipefail
: "${ACCOUNT_ID:?}" "${AWS_REGION:?}" "${CLUSTER_NAME:?}" "${NODE_ROLE_ARN:?}" "${PRIVATE_SUBNETS:?}" "${GPU_INSTANCE:?}"
test "$(aws sts get-caller-identity --query Account --output text)" = "$ACCOUNT_ID"
export AWS_DEFAULT_REGION=$AWS_REGION
aws cloudformation validate-template --template-body file://deploy/gpu-nodegroup.yaml >/dev/null
aws cloudformation deploy --stack-name govwiniq-inference --template-file deploy/gpu-nodegroup.yaml --no-execute-changeset --parameter-overrides "ClusterName=$CLUSTER_NAME" "NodeRoleArn=$NODE_ROLE_ARN" "PrivateSubnets=$PRIVATE_SUBNETS" "GPUInstance=$GPU_INSTANCE" "DesiredNodes=${DESIRED_NODES:-0}"
