#!/usr/bin/env bash
# run_b6.sh -- journal revision, Batch 6 (pre-registered, docs/PREREGISTRATION.md):
# TeaStore WebUI on the local kind cluster, steady 70 % load (O4 at 70 %) and
# the load spike (P4), arms NONE FP KDEF A AB, 5 repetitions, seeded interleaved
# arm order. Session protocol: calibrate, drift check against the earlier
# capacity (stop if it differs by more than 10 %), one smoke run of the new arm
# (kept apart, never reported), then the batch. Resumable.
cd "$(dirname "$0")/.."
set -uo pipefail
export PROFILE=r1
source experiments/lib.sh
set +e
kubectl config use-context kind-g18 >/dev/null
B6=results/r3/batch6
SMOKE=results/r3/smoke6
mkdir -p $B6/teastore $SMOKE/teastore
{ echo "date=$(date -Iseconds)"; echo "nproc=$(nproc)"; grep -m1 "model name" /proc/cpuinfo; free -h; } > $B6/host.txt
echo "run_b6 start $(date -Iseconds)"

# 1. calibration for this session
if [[ ! -f $B6/teastore/CAPACITY ]]; then
  RESULTS_DIR=$B6 bash experiments/09_teastore.sh calibrate || { echo "calibration FAILED"; exit 1; }
fi
new=$(cat $B6/teastore/CAPACITY); old=$(cat results/testbed2/teastore/CAPACITY)
drift=$(python3 -c "print(round(abs($new-$old)/$old*100,1))")
echo "capacity per replica: now $new, earlier $old, drift $drift %"
echo "$(date -Iseconds) batch6 capacity=$new earlier=$old drift=${drift}%" >> results/r3/LOG.md
if python3 -c "import sys; sys.exit(0 if $drift > 10 else 1)"; then
  echo "DRIFT CHECK FAILED (> 10 %): stopping before any measured run"; exit 2
fi

# 2. smoke run of the new arm (not reported)
cp $B6/teastore/CAPACITY $SMOKE/teastore/CAPACITY; touch $SMOKE/teastore/WARMUP_V2
if [[ ! -f $SMOKE/teastore/O4/O4_KDEF_l70_r1/meta.json && ! -f $SMOKE/SMOKE_OK ]]; then
  RESULTS_DIR=$SMOKE TS_WARM_S=90 bash experiments/09_teastore.sh one O4 KDEF 70 1 || { echo "SMOKE FAILED"; exit 3; }
fi
touch $SMOKE/SMOKE_OK

# 3. the batch
[[ -f $B6/order_seed.txt ]] || date +%s > $B6/order_seed.txt
touch $B6/teastore/WARMUP_V2
RESULTS_DIR=$B6 TS_WARM_S=90 TS_O_LOAD=70 TS_SHUFFLE_SEED=$(cat $B6/order_seed.txt) \
  TS_ARMS="NONE FP KDEF A AB" TS_SCEN="O4 P4" TS_REPEATS=5 bash experiments/09_teastore.sh run
kubectl -n g18-ts scale deploy --all --replicas=0 >/dev/null 2>&1
n=$(find $B6 -name meta.json | wc -l)
echo "$(date -Iseconds) batch6 done: $n runs" >> results/r3/LOG.md
echo "B6 DONE $n runs $(date -Iseconds)"
