#!/usr/bin/env bash
# run_eks.sh -- revision R3: spike (P), hang (H) and dependency stall (D) on a
# real four-node Amazon EKS cluster (3 x m5.large for the service under test,
# 1 x m5.large for load generator, dependency and governor). Resumable.
# The cluster is deleted at the end so it does not keep costing money.
cd "$(dirname "$0")/.."
set -uo pipefail
export PROFILE=r1
export KUBECONFIG=$HOME/.kube/eks.yaml
export TOOLS_IMAGE_OVERRIDE=$(cat cluster/EKS_IMAGE) NODE_SPLIT=1 SUT_APPS=sut
export RESULTS_DIR=results/eks
source experiments/lib.sh
set +e
EKS_REPEATS=${EKS_REPEATS:-10}
echo "run_eks start $(date -Iseconds)"
mkdir -p $RESULTS_DIR
kubectl get nodes -L role -o wide > $RESULTS_DIR/nodes.txt
kubectl version > $RESULTS_DIR/version.txt 2>&1
kubectl apply -f manifests/cgreader.yaml >/dev/null
kubectl -n g18-sys rollout status ds/cgreader --timeout=300s
clean_partial() {
  find "$1" -mindepth 2 -maxdepth 3 -type d -name '*_r[0-9]*' 2>/dev/null |
    while read -r d; do [[ -f $d/meta.json ]] || { echo "removing partial $d"; rm -rf "$d"; }; done
}
clean_partial $RESULTS_DIR
if [[ ! -f $RESULTS_DIR/calibration/CAPACITY ]]; then
  CR_RATES="30 45 60 75 90 105 120 135 150 170 190 220 250" bash experiments/08_calibrate_cluster.sh
fi
log "EKS capacity per replica: $(cat $RESULTS_DIR/calibration/CAPACITY)"
case_sut() { ( set -e; run_sut_case "$@" ); [[ $? -eq 0 ]] || log "    case $1 $2 r$4 FAILED"; }
for rep in $(seq 1 $EKS_REPEATS); do
  log "== EKS repeat $rep"
  for arm in NONE FP A B AB; do case_sut P "$arm" 70 "$rep" $RESULTS_DIR/P; done
  for arm in NONE FP A B AB; do case_sut H "$arm" 70 "$rep" $RESULTS_DIR/H; done
  for arm in NONE FP A B AB; do case_sut D "$arm" 70 "$rep" $RESULTS_DIR/D; done
done
n=$(find $RESULTS_DIR -name meta.json | wc -l)
echo "EKS RUNS COMPLETE: $n runs $(date -Iseconds)"
if [[ ${EKS_KEEP:-0} != 1 && $n -ge 140 ]]; then
  echo "deleting EKS cluster"
  eksctl delete cluster -f cluster/eks.yaml --disable-nodegroup-eviction --wait
  aws ecr delete-repository --repository-name g18-tools --force --region us-east-1 >/dev/null && echo "ECR repo deleted"
fi
echo "EKS DONE $(date -Iseconds)"
