#!/usr/bin/env bash
# run_eks_r3b.sh -- adds the arms that batch2 and batch4 left out: FP+A+B
# (the method, needed by pre-registered H2 and H4) with a same-session NONE
# control, in the spike, hang and stall scenarios. Waits for batch5 (started
# by run_eks_r3.sh) to finish, then deletes the cluster and the ECR repository.
cd "$(dirname "$0")/.."
set -uo pipefail
REGION=us-east-1
export KUBECONFIG=$HOME/.kube/eks.yaml
ACCT=$(aws sts get-caller-identity --query Account --output text) || { echo "AWS credentials not working"; exit 1; }
export TOOLS_IMAGE_OVERRIDE=$ACCT.dkr.ecr.$REGION.amazonaws.com/g18-tools:latest
LOGF=results/r3/LOG.md
CAL=results/r3/eks_cal
echo "run_eks_r3b start $(date -Iseconds); waiting for batch5"
while pgrep -f "run_r3.sh batch5" >/dev/null; do sleep 60; done
n=$(find results/r3/batch5 -name meta.json | wc -l); inv=$(cat results/r3/batch5/invalid.log 2>/dev/null | wc -l)
grep -q "batch5 (X:80" $LOGF || echo "$(date -Iseconds) batch5 (X:80; NONE FP KDEF A B AB): $n runs, $inv invalid" >> $LOGF
run() {
  mkdir -p results/r3/$1/calibration && cp $CAL/calibration/CAPACITY results/r3/$1/calibration/
  bash experiments/run_r3.sh "$1" eks "$2" "$3" "$4"
  n=$(find results/r3/$1 -name meta.json | wc -l); inv=$(cat results/r3/$1/invalid.log 2>/dev/null | wc -l)
  echo "$(date -Iseconds) $1 ($2; $4): $n runs, $inv invalid" >> $LOGF
}
run batch2b "P:70" 10 "NONE AB"
run batch4b "H:70 D:70" 10 "NONE AB"
echo "EKS BATCHES COMPLETE $(date -Iseconds)"
if [[ ${EKS_KEEP:-0} != 1 ]]; then
  eksctl delete cluster -f cluster/eks.yaml --disable-nodegroup-eviction --wait
  aws ecr delete-repository --repository-name g18-tools --force --region $REGION >/dev/null && echo "ECR repo deleted"
  echo "$(date -Iseconds) cluster and ECR repository deleted" >> $LOGF
fi
echo "EKS R3 DONE $(date -Iseconds)"
