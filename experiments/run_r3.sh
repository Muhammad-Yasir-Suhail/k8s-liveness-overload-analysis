#!/usr/bin/env bash
# run_r3.sh -- revision R3 local campaign, resumable. Brings every testbed
# cell to R3_TARGET runs (default 10), in rounds, so that the cells stay
# balanced if the campaign is cut short. Every new run also records the
# pod-level CPU-throttling counters (throttle.json).
#   round k: main SUT O3, P, H, D, O up to k runs; catalogue O2 P2 H2 D2 up
#   to k runs; TeaStore O4 P4 H4 D4 run k (backend scaled up only then).
cd "$(dirname "$0")/.."
set -uo pipefail
export PROFILE=r1
source experiments/lib.sh
set +e
R3_TARGET=${R3_TARGET:-10}
echo "run_r3 start $(date -Iseconds)"
resume_db() {
  for n in $(docker ps --format '{{.Names}}' | grep -- '-control-plane$'); do
    for p in $(docker exec "$n" pgrep mysqld 2>/dev/null) $(docker exec "$n" pgrep mariadbd 2>/dev/null); do
      docker exec "$n" kill -CONT "$p"; done
  done
}
clean_partial() {
  find "$1" -mindepth 2 -maxdepth 3 -type d -name '*_r[0-9]*' 2>/dev/null |
    while read -r d; do [[ -f $d/meta.json ]] || { echo "removing partial $d"; rm -rf "$d"; }; done
}
case_sut() { ( set -e; run_sut_case "$@" ); [[ $? -eq 0 ]] || log "    case $1 $2 r$4 FAILED"; }
ts_scale() { kubectl -n g18-ts scale deploy --all --replicas="$1" >/dev/null 2>&1; }
kubectl config use-context kind-g18 >/dev/null
kubectl apply -f manifests/cgreader.yaml >/dev/null
resume_db
for d in results/testbed2 results/testbed3; do clean_partial $d; done
ts_scale 0
for k in $(seq 1 $R3_TARGET); do
  log "==== R3 round $k"
  export RESULTS_DIR=results/testbed3
  for arm in NONE DP FP ISO A B AB FPH TUNED; do case_sut O "$arm" 90 "$k" $RESULTS_DIR/O; done
  export RESULTS_DIR=results/testbed2
  for arm in NONE DP FP ISO A B AB FPH TUNED; do case_sut P "$arm" 70 "$k" $RESULTS_DIR/P; done
  for arm in NONE FP ISO A B AB; do case_sut H "$arm" 70 "$k" $RESULTS_DIR/H; done
  for arm in NONE FP ISO A B AB; do case_sut D "$arm" 70 "$k" $RESULTS_DIR/D; done
  for arm in NONE DP FP ISO A B AB; do case_sut O "$arm" 90 "$k" $RESULTS_DIR/O; done
  for sc in O2 P2 H2 D2; do
    A2_SCEN=$sc A2_REPEATS=$k bash experiments/07_app2.sh run || log "    app2 $sc round $k FAILED"
    resume_db
  done
  export RESULTS_DIR=results/testbed2
  ts_scale 1
  TS_REPEATS=$k bash experiments/09_teastore.sh run || log "    teastore round $k FAILED"
  resume_db
  ts_scale 0
done
echo "R3 CAMPAIGN DONE $(date -Iseconds)"
