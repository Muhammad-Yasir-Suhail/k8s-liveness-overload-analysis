#!/usr/bin/env bash
# run_fast.sh -- cut-down R3 local campaign that must end by a hard deadline.
# Hands over from run_r3.sh at a run boundary (after the first warmed TeaStore
# run), then runs batches in priority order. A batch starts only if its
# estimated length fits before DEADLINE, so whatever gets cut is the tail.
cd "$(dirname "$0")/.."
set -uo pipefail
export PROFILE=r1
source experiments/lib.sh
set +e
DEADLINE=$(date -d "${FAST_DEADLINE:-2026-12-05 05:00}" +%s)
TSDIR=results/testbed2/teastore
echo "run_fast start $(date -Iseconds), deadline $(date -d @$DEADLINE)"

kubectl config use-context kind-g18 >/dev/null
# leftover run namespaces only (per-run names end in -l<load>-r<rep>)
for ns in $(kubectl get ns -o name | sed 's#namespace/##' | grep -E '^g18-.*-l[0-9]+-r[0-9]+$|^g18-ts-warm$'); do
  log "deleting leftover run namespace $ns"; kubectl delete ns "$ns" --wait=false >/dev/null 2>&1
done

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
fits() { (( $(date +%s) + $1*60 < DEADLINE )); }
case_sut() { fits 7 || { log "    deadline: skip $1 $2 r$4"; return; }
  ( set -e; run_sut_case "$@" ); [[ $? -eq 0 ]] || log "    case $1 $2 r$4 FAILED"; }
ts_scale() { kubectl -n g18-ts scale deploy --all --replicas="$1" >/dev/null 2>&1; }
ARMS4="NONE FP A AB"
ts_batch() {  # ts_batch "SCENS" REPS EST_MIN
  fits "$3" || { log "    deadline: skip teastore $1 r$2"; return; }
  TS_ARMS="$ARMS4" TS_SCEN="$1" TS_REPEATS="$2" bash experiments/09_teastore.sh run || log "    teastore $1 r$2 FAILED"
  resume_db
}
resume_db
clean_partial results/testbed2
kubectl apply -f manifests/cgreader.yaml >/dev/null

# 2. TeaStore spike and hang, runs 1-2
log "==== FAST batch 1: TeaStore P4 H4 r1-r2"
export RESULTS_DIR=results/testbed2
ts_scale 1
ts_batch "P4 H4" 1 95
ts_batch "P4 H4" 2 95
ts_scale 0

# 3. main SUT spike to 10 runs (core arms)
log "==== FAST batch 2: main P r9-r10"
for k in 9 10; do for arm in NONE FP A B AB; do case_sut P "$arm" 70 "$k" $RESULTS_DIR/P; done; done

# 4. main SUT hang and DB stall to 5 runs
log "==== FAST batch 3: main H D r4-r5"
for k in 4 5; do
  for arm in NONE FP A B AB; do case_sut H "$arm" 70 "$k" $RESULTS_DIR/H; done
  for arm in NONE FP A B AB; do case_sut D "$arm" 70 "$k" $RESULTS_DIR/D; done
  resume_db
done

# 5. TeaStore third run, then DB stall
log "==== FAST batch 4: TeaStore P4 H4 r3, D4 r1-r3"
ts_scale 1
ts_batch "P4 H4" 3 95
for r in 1 2 3; do ts_batch "D4" "$r" 50; done
ts_scale 0
resume_db
echo "FAST CAMPAIGN DONE $(date -Iseconds)"
echo "R3 CAMPAIGN DONE (fast) $(date -Iseconds)" >> logs/run_r3.log
