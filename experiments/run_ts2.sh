#!/usr/bin/env bash
# run_ts2.sh -- R3 fix: TeaStore hang (H4) and stall (D4) with 90 s warm-up steps,
# on an idle host. Old 40 s-warm-up H4 runs are archived, not deleted.
cd "$(dirname "$0")/.."
set -uo pipefail
export PROFILE=r1
source experiments/lib.sh
set +e
export RESULTS_DIR=results/testbed2
TS=results/testbed2/teastore
echo "run_ts2 start $(date -Iseconds)"
kubectl config use-context kind-g18 >/dev/null
for ns in $(kubectl get ns -o name | sed 's#namespace/##' | grep -E '^g18-.*-l[0-9]+-r[0-9]+$|^g18-ts-warm$'); do
  kubectl delete ns "$ns" --wait=false >/dev/null 2>&1; done
resume_db() {
  for n in $(docker ps --format '{{.Names}}' | grep -- '-control-plane$'); do
    for p in $(docker exec "$n" pgrep mysqld 2>/dev/null) $(docker exec "$n" pgrep mariadbd 2>/dev/null); do
      docker exec "$n" kill -CONT "$p"; done; done; }
if [[ -d $TS/H4 && ! -d results/testbed2/teastore_h4_warm40 ]]; then
  mkdir -p results/testbed2/teastore_h4_warm40 && mv $TS/H4 results/testbed2/teastore_h4_warm40/H4
  log "archived 40 s warm-up H4 runs to teastore_h4_warm40"
fi
kubectl -n g18-ts scale deploy --all --replicas=1 >/dev/null 2>&1
b() { TS_WARM_S=90 TS_ARMS="NONE FP A AB" TS_SCEN="$1" TS_REPEATS="$2" bash experiments/09_teastore.sh run || log "    teastore $1 r$2 FAILED"; resume_db; }
log "==== TS2: H4 r1, D4 r2, H4 r2, D4 r3, H4 r3"
b H4 1; b D4 2; b H4 2; b D4 3; b H4 3
kubectl -n g18-ts scale deploy --all --replicas=0 >/dev/null 2>&1
resume_db
log "TS2 DONE"
echo "TS2 DONE $(date -Iseconds)"
