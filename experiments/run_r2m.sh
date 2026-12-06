#!/usr/bin/env bash
# run_r2m.sh -- phase M of run_r2.sh on its own (spike P on a pinned
# three-worker kind cluster). The idle single-node cluster g18 is stopped
# while g18m exists: with fs.inotify.max_user_instances=128 a fifth kind
# node cannot start its kubelet. Resumable like run_r2.sh.
cd "$(dirname "$0")/.."
set -uo pipefail
export PROFILE=r1
source experiments/lib.sh
set +e
echo "run_r2m start $(date -Iseconds)"
clean_partial() {
  find "$1" -mindepth 2 -maxdepth 3 -type d -name '*_r[0-9]*' 2>/dev/null |
    while read -r d; do [[ -f $d/meta.json ]] || { echo "removing partial $d"; rm -rf "$d"; }; done
}
case_sut() { ( set -e; run_sut_case "$@" ); [[ $? -eq 0 ]] || log "    case $1 $2 r$4 FAILED"; }

export RESULTS_DIR=results/testbed3m; clean_partial $RESULTS_DIR
mkdir -p $RESULTS_DIR/calibration
cp results/testbed2/calibration/CAPACITY $RESULTS_DIR/calibration/CAPACITY
docker stop g18-control-plane >/dev/null
for pass in 1 2; do
  if ! kind get clusters 2>/dev/null | grep -qx g18m; then
    kind create cluster --config cluster/kind-multi-pinned.yaml || { log "kind create failed"; continue; }
  fi
  kind load docker-image g18/tools:latest --name g18m >/dev/null 2>&1
  docker update --cpuset-cpus 0-1  g18m-control-plane >/dev/null
  docker update --cpuset-cpus 2-4  g18m-worker  >/dev/null
  docker update --cpuset-cpus 5-7  g18m-worker2 >/dev/null
  docker update --cpuset-cpus 8-10 g18m-worker3 >/dev/null
  kubectl config use-context kind-g18m >/dev/null
  kubectl wait --for=condition=Ready nodes --all --timeout=300s >/dev/null
  docker inspect -f '{{.Name}} {{.HostConfig.CpusetCpus}}' g18m-control-plane g18m-worker g18m-worker2 g18m-worker3 \
    > $RESULTS_DIR/cpuset.txt
  log "== M (pass $pass): spike on the pinned three-worker cluster"
  for rep in 1 2 3; do
    for arm in NONE FP A B AB; do case_sut P "$arm" 70 "$rep" $RESULTS_DIR/P; done
  done
done
kind get clusters 2>/dev/null | grep -qx g18m && kind delete cluster --name g18m >/dev/null 2>&1
docker start g18-control-plane >/dev/null
docker update --cpuset-cpus 0-11 g18-control-plane >/dev/null 2>&1
kubectl config use-context kind-g18 >/dev/null
echo "R2M DONE $(date -Iseconds)"
