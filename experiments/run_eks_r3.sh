#!/usr/bin/env bash
# run_eks_r3.sh -- journal revision, EKS Batches 1-5 (docs/PREREGISTRATION.md).
# One session: create the two-node cluster (cluster/eks.yaml), push the tools
# image to ECR, calibrate the six-replica capacity, drift check against the
# earlier EKS value (stop if it differs by more than 10 %), smoke test the new
# arms (not reported), then the batches in the guide's order. Resumable: runs
# with a meta.json are skipped. The cluster and the ECR repository are deleted
# at the end (EKS_KEEP=1 keeps them).
cd "$(dirname "$0")/.."
set -uo pipefail
REGION=us-east-1
export KUBECONFIG=$HOME/.kube/eks.yaml
ACCT=$(aws sts get-caller-identity --query Account --output text) || { echo "AWS credentials not working"; exit 1; }
export TOOLS_IMAGE_OVERRIDE=$ACCT.dkr.ecr.$REGION.amazonaws.com/g18-tools:latest
LOGF=results/r3/LOG.md
mkdir -p results/r3
echo "run_eks_r3 start $(date -Iseconds)"

# 1. cluster and image
if ! eksctl get cluster --name g18-eks --region $REGION >/dev/null 2>&1; then
  eksctl create cluster -f cluster/eks.yaml --kubeconfig "$KUBECONFIG" || { echo "cluster creation FAILED"; exit 1; }
fi
eksctl utils write-kubeconfig --cluster g18-eks --region $REGION --kubeconfig "$KUBECONFIG" >/dev/null
aws ecr describe-repositories --repository-names g18-tools --region $REGION >/dev/null 2>&1 \
  || aws ecr create-repository --repository-name g18-tools --region $REGION >/dev/null
aws ecr get-login-password --region $REGION | docker login --username AWS --password-stdin "$ACCT.dkr.ecr.$REGION.amazonaws.com" >/dev/null
docker tag g18/tools:latest "$TOOLS_IMAGE_OVERRIDE" && docker push "$TOOLS_IMAGE_OVERRIDE" >/dev/null || { echo "image push FAILED"; exit 1; }
kubectl get nodes -L role

# 2. calibration and drift check (session protocol)
CAL=results/r3/eks_cal
if [[ ! -f $CAL/calibration/CAPACITY ]]; then
  ( export PROFILE=r1 NODE_SPLIT=1 SUT_APPS=sut RESULTS_DIR=$CAL
    CR_RATES="30 45 60 75 90 105 120 135 150 170 190 220 250" bash experiments/08_calibrate_cluster.sh )
fi
new=$(cat $CAL/calibration/CAPACITY); old=$(cat results/eks/calibration/CAPACITY)
drift=$(python3 -c "print(round(abs($new-$old)/$old*100,1))")
echo "$(date -Iseconds) eks session: k8s $(kubectl version -o json 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["serverVersion"]["gitVersion"])'), capacity/replica=$new earlier=$old drift=${drift}%" >> $LOGF
echo "EKS capacity per replica: now $new, earlier $old, drift $drift %"
if python3 -c "import sys; sys.exit(0 if $drift > 10 else 1)"; then
  echo "DRIFT CHECK FAILED (> 10 %): stopping before any measured run (cluster kept for inspection)"; exit 2
fi

run() {   # run SESSION SCENARIOS REPEATS ARMS
  mkdir -p results/r3/$1/calibration && cp $CAL/calibration/CAPACITY results/r3/$1/calibration/
  bash experiments/run_r3.sh "$1" eks "$2" "$3" "$4"
  n=$(find results/r3/$1 -name meta.json | wc -l); inv=$(cat results/r3/$1/invalid.log 2>/dev/null | wc -l)
  echo "$(date -Iseconds) $1 ($2; $4): $n runs, $inv invalid" >> $LOGF
}

# 3. smoke test (120 s load, one repetition, never reported)
if [[ ! -f results/r3/smoke_eks/SMOKE_OK ]]; then
  LOAD_DURATION_S=120 run smoke_eks "O:100" 1 "KDEF PROD TUNED"
  LOAD_DURATION_S=120 run smoke_eks "X:80" 1 "NONE AB"
  ok=$(find results/r3/smoke_eks -name meta.json | wc -l)
  [[ $ok -ge 5 ]] || { echo "SMOKE FAILED ($ok of 5 runs complete; cluster kept)"; exit 3; }
  kubectl get nodes > results/r3/smoke_eks/nodes.txt
  touch results/r3/smoke_eks/SMOKE_OK
fi

# 4. batches, decisive one first
run batch1 "O:100" 10 "NONE FP KDEF PROD TUNED AB"
run batch2 "P:70" 10 "NONE FP KDEF PROD TUNED"
run batch3 "O:90" 10 "NONE FP KDEF PROD TUNED AB"
run batch3b "O:100" 10 "A B"
run batch4 "H:70 D:70" 10 "NONE FP KDEF PROD TUNED"
run batch5 "X:80" 10 "NONE FP KDEF A B AB"

n=$(find results/r3 -path '*batch[1-5]*' -name meta.json | wc -l)
echo "EKS BATCHES COMPLETE: $n runs $(date -Iseconds)"
echo "$(date -Iseconds) eks batches 1-5 complete: $n runs" >> $LOGF
if [[ ${EKS_KEEP:-0} != 1 ]]; then
  eksctl delete cluster -f cluster/eks.yaml --disable-nodegroup-eviction --wait
  aws ecr delete-repository --repository-name g18-tools --force --region $REGION >/dev/null && echo "ECR repo deleted"
  echo "$(date -Iseconds) cluster and ECR repository deleted" >> $LOGF
fi
echo "EKS R3 DONE $(date -Iseconds)"
