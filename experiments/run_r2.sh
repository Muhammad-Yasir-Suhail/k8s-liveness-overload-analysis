#!/usr/bin/env bash
# run_r2.sh -- revision R2 testbed campaign (~13 h), resumable: every run
# with a meta.json is skipped, half-finished runs are removed first.
#   A  six-replica calibration, then O at 90 % of it (results/testbed3/O),
#      arms NONE DP FP ISO A B AB + FPH (FP+HPA) + TUNED (timeout > deadline)
#   B  catalogue hang (H2) and MySQL stall (D2)       (results/testbed2/app2)
#   C  spike P for FPH and TUNED, 5 runs              (results/testbed2/P)
#   M  spike P on a 3-worker cluster, nodes pinned to separate cores
#                                                     (results/testbed3m/P)
#   E  spike P runs 4-8 for the seven main arms        (results/testbed2/P)
# Usage: bash experiments/run_r2.sh
cd "$(dirname "$0")/.."
set -uo pipefail
export PROFILE=r1
source experiments/lib.sh
set +e
echo "run_r2 start $(date -Iseconds)"

resume_db() {   # never leave MySQL frozen after an interrupted D2 run
  for n in $(docker ps --format '{{.Names}}' | grep -- '-control-plane$'); do
    for p in $(docker exec "$n" pgrep mysqld 2>/dev/null); do docker exec "$n" kill -CONT "$p"; done
  done
}
clean_partial() {
  find "$1" -mindepth 2 -maxdepth 3 -type d -name '*_r[0-9]*' 2>/dev/null |
    while read -r d; do [[ -f $d/meta.json ]] || { echo "removing partial $d"; rm -rf "$d"; }; done
}
case_sut() {   # SC ARM LOAD REP OUTDIR   (RESULTS_DIR picks the capacity)
  # errexit must be on inside the subshell, and it is ignored in a || list
  ( set -e; run_sut_case "$@" )
  [[ $? -eq 0 ]] || log "    case $1 $2 r$4 FAILED (retried in pass 2)"
}
use_g18() { kubectl config use-context kind-g18 >/dev/null; }

phase_A() {
  use_g18; export RESULTS_DIR=results/testbed3; clean_partial $RESULTS_DIR
  [[ -f $RESULTS_DIR/calibration/CAPACITY ]] || bash experiments/08_calibrate_cluster.sh
  log "== A: O at 90 % of the six-replica capacity ($(cat $RESULTS_DIR/calibration/CAPACITY)/replica)"
  for rep in 1 2 3 4 5; do
    for arm in NONE DP FP ISO A B AB FPH TUNED; do case_sut O "$arm" 90 "$rep" $RESULTS_DIR/O; done
  done
}
phase_B() {
  use_g18; export RESULTS_DIR=results/testbed2; clean_partial $RESULTS_DIR/app2; resume_db
  log "== B: catalogue hang and stall"
  A2_SCEN="H2 D2" bash experiments/07_app2.sh run
  resume_db
}
phase_C() {
  use_g18; export RESULTS_DIR=results/testbed2; clean_partial $RESULTS_DIR
  log "== C: spike, FP+HPA and tuned probe"
  for rep in 1 2 3 4 5; do
    for arm in FPH TUNED; do case_sut P "$arm" 70 "$rep" $RESULTS_DIR/P; done
  done
}
phase_M() {
  export RESULTS_DIR=results/testbed3m; clean_partial $RESULTS_DIR
  mkdir -p $RESULTS_DIR/calibration
  cp results/testbed2/calibration/CAPACITY $RESULTS_DIR/calibration/CAPACITY
  if ! kind get clusters 2>/dev/null | grep -qx g18m; then
    kind create cluster --config cluster/kind-multi-pinned.yaml || { log "kind create failed"; use_g18; return; }
  fi
  kind load docker-image g18/tools:latest --name g18m >/dev/null 2>&1
  docker update --cpuset-cpus 0-1  g18m-control-plane >/dev/null
  docker update --cpuset-cpus 2-4  g18m-worker  >/dev/null
  docker update --cpuset-cpus 5-7  g18m-worker2 >/dev/null
  docker update --cpuset-cpus 8-10 g18m-worker3 >/dev/null
  docker update --cpuset-cpus 11   g18-control-plane >/dev/null   # idle cluster out of the way
  kubectl config use-context kind-g18m >/dev/null
  kubectl wait --for=condition=Ready nodes --all --timeout=300s >/dev/null
  docker inspect -f '{{.Name}} {{.HostConfig.CpusetCpus}}' g18m-control-plane g18m-worker g18m-worker2 g18m-worker3 g18-control-plane \
    > $RESULTS_DIR/cpuset.txt
  log "== M: spike on the pinned three-worker cluster"
  for rep in 1 2 3; do
    for arm in NONE FP A B AB; do case_sut P "$arm" 70 "$rep" $RESULTS_DIR/P; done
  done
  docker update --cpuset-cpus 0-11 g18-control-plane >/dev/null
  use_g18
}
phase_E() {
  use_g18; export RESULTS_DIR=results/testbed2; clean_partial $RESULTS_DIR
  log "== E: spike runs 4-8"
  for rep in 4 5 6 7 8; do
    for arm in NONE DP FP ISO A B AB; do case_sut P "$arm" 70 "$rep" $RESULTS_DIR/P; done
  done
}

for pass in 1 2; do
  log "==== pass $pass"
  phase_A; phase_B; phase_C; phase_M; phase_E
done
# the pinned cluster is no longer needed; its data is on disk
kind get clusters 2>/dev/null | grep -qx g18m && kind delete cluster --name g18m >/dev/null 2>&1
docker update --cpuset-cpus 0-11 g18-control-plane >/dev/null 2>&1
use_g18
echo "R2 CAMPAIGN DONE $(date -Iseconds)"
