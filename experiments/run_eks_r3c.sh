#!/usr/bin/env bash
# run_eks_r3c.sh -- recovery after the node groups were deleted by mistake on
# 2026-12-11 (results/r3/LOG.md). Recreates both node groups on the existing
# control plane, starts a new session (calibration + drift check against the
# first session, stop if > 10 %), finishes batch2b and batch4b with the
# first session's capacity (identical offered rates), and deletes the
# cluster and the ECR repository only when every planned run has a meta.json.
cd "$(dirname "$0")/.."
set -uo pipefail
REGION=us-east-1
export KUBECONFIG=$HOME/.kube/eks.yaml
ACCT=$(aws sts get-caller-identity --query Account --output text) || { echo "AWS credentials not working"; exit 1; }
export TOOLS_IMAGE_OVERRIDE=$ACCT.dkr.ecr.$REGION.amazonaws.com/g18-tools:latest
LOGF=results/r3/LOG.md
echo "run_eks_r3c start $(date -Iseconds)"
# 1. wait for the old node groups to be gone, then recreate them
if ! aws eks describe-nodegroup --cluster-name g18-eks --nodegroup-name sut --region $REGION >/dev/null 2>&1; then
  eksctl create nodegroup -f cluster/eks.yaml || { echo "nodegroup creation FAILED"; exit 1; }
fi
# the partial delete also removed the VPC CNI add-on; nodes stay NotReady without it
aws eks describe-addon --cluster-name g18-eks --addon-name vpc-cni --region $REGION >/dev/null 2>&1 \
  || eksctl create addon --name vpc-cni --cluster g18-eks --region $REGION
for ng in sut aux; do aws eks wait nodegroup-active --cluster-name g18-eks --nodegroup-name $ng --region $REGION; done
eksctl utils write-kubeconfig --cluster g18-eks --region $REGION --kubeconfig "$KUBECONFIG" >/dev/null
kubectl get nodes -L role
aws ecr describe-repositories --repository-names g18-tools --region $REGION >/dev/null 2>&1 \
  || aws ecr create-repository --repository-name g18-tools --region $REGION >/dev/null
aws ecr get-login-password --region $REGION | docker login --username AWS --password-stdin "$ACCT.dkr.ecr.$REGION.amazonaws.com" >/dev/null
docker tag g18/tools:latest "$TOOLS_IMAGE_OVERRIDE" && docker push "$TOOLS_IMAGE_OVERRIDE" >/dev/null || { echo "image push FAILED"; exit 1; }
kubectl -n g18-sys rollout status ds/cgreader --timeout=300s
# 2. new session: calibrate and check drift
CAL=results/r3/eks_cal  CAL2=${CAL2:-results/r3/eks_cal2}
if [[ ! -f $CAL2/calibration/CAPACITY ]]; then
  ( export PROFILE=r1 NODE_SPLIT=1 SUT_APPS=sut RESULTS_DIR=$CAL2
    CR_RATES="30 45 60 75 90 105 120 135 150 170 190 220 250" bash experiments/08_calibrate_cluster.sh )
fi
new=$(cat $CAL2/calibration/CAPACITY); old=$(cat $CAL/calibration/CAPACITY)
drift=$(python3 -c "print(round(abs($new-$old)/$old*100,1))")
echo "$(date -Iseconds) eks session $(basename $CAL2) (new nodes): capacity/replica=$new session1=$old drift=${drift}%" >> $LOGF
echo "EKS capacity per replica: session 2 $new, session 1 $old, drift $drift %"
if python3 -c "import sys; sys.exit(0 if $drift > 10 else 1)"; then
  echo "DRIFT CHECK FAILED (> 10 %): stopping (cluster kept)"; exit 2
fi
run() {   # loads scaled to session 1's capacity, so offered rates are identical
  mkdir -p results/r3/$1/calibration && cp $CAL/calibration/CAPACITY results/r3/$1/calibration/
  bash experiments/run_r3.sh "$1" eks "$2" "$3" "$4" || echo "run_r3 $1 exited with $?"
  n=$(find results/r3/$1 -name meta.json | wc -l); inv=$(cat results/r3/$1/invalid.log 2>/dev/null | wc -l)
  echo "$(date -Iseconds) $1 ($2; $4): $n runs, $inv invalid (cumulative)" >> $LOGF
}
run batch2b "P:70" 10 "NONE AB"
run batch4b "H:70 D:70" 10 "NONE AB"
n2=$(find results/r3/batch2b -name meta.json | wc -l); n4=$(find results/r3/batch4b -name meta.json | wc -l)
echo "batch2b $n2/20 batch4b $n4/40"
if [[ $n2 -ge 20 && $n4 -ge 40 && ${EKS_KEEP:-0} != 1 ]]; then
  eksctl delete cluster -f cluster/eks.yaml --disable-nodegroup-eviction --wait
  aws ecr delete-repository --repository-name g18-tools --force --region $REGION >/dev/null && echo "ECR repo deleted"
  echo "$(date -Iseconds) all EKS runs complete; cluster and ECR repository deleted" >> $LOGF
  echo "EKS R3 DONE $(date -Iseconds)"
else
  echo "EKS R3 INCOMPLETE: cluster kept for reruns $(date -Iseconds)"
  echo "$(date -Iseconds) EKS runs incomplete (batch2b $n2/20, batch4b $n4/40): cluster kept" >> $LOGF
fi
