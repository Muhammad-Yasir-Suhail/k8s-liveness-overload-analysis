#!/usr/bin/env bash
# run_r3.sh -- Journal revision experiment runner (Phase 2, Step 1.5).
#
# Usage:
#   bash experiments/run_r3.sh SESSION PLATFORM SCENARIOS REPEATS [ARMS]
#
# Examples:
#   bash experiments/run_r3.sh batch1 eks "O:100" 10 "NONE FP KDEF PROD TUNED AB"
#   bash experiments/run_r3.sh batch2 eks "P:70" 10 "KDEF PROD TUNED"
#   bash experiments/run_r3.sh batch5 eks "X:80" 10 "NONE FP KDEF A B AB"
#   bash experiments/run_r3.sh smoke  eks "O:100 X:80" 1 "KDEF PROD TUNED"
#
# Output:
#   results/r3/<session>/<scenario>/<arm>/<rep>/
#   results/r3/<session>/order_seed.txt
#   results/r3/<session>/invalid.log
#   results/r3/<session>/host.txt  (on kind)
set -uo pipefail
cd "$(dirname "$0")/.."

if [[ $# -lt 4 ]]; then
  echo "Usage: $0 SESSION PLATFORM SCENARIOS REPEATS [ARMS]" >&2
  exit 1
fi

SESSION=$1
PLATFORM=$2
SCENARIOS=$3
REPEATS=$4
ARMS=${5:-"NONE FP KDEF PROD TUNED AB"}

if [[ "$PLATFORM" != "eks" && "$PLATFORM" != "kind" ]]; then
  echo "ERROR: PLATFORM must be 'eks' or 'kind' (got '$PLATFORM')" >&2
  exit 1
fi

export PROFILE=r1
if [[ "$PLATFORM" == "eks" ]]; then
  export KUBECONFIG=${KUBECONFIG:-$HOME/.kube/eks.yaml}
  export TOOLS_IMAGE_OVERRIDE=${TOOLS_IMAGE_OVERRIDE:-$(cat cluster/EKS_IMAGE)}
  export NODE_SPLIT=${NODE_SPLIT:-1}
  export SUT_APPS=${SUT_APPS:-sut}
else
  kubectl config use-context kind-g18 >/dev/null 2>&1 || true
fi

export RESULTS_DIR="results/r3/$SESSION"
mkdir -p "$RESULTS_DIR"

source experiments/lib.sh
set +e

# Log host details on kind (Step 0.7)
if [[ "$PLATFORM" == "kind" ]]; then
  {
    echo "date=$(date -Iseconds)"
    echo "nproc=$(nproc 2>/dev/null || echo unknown)"
    grep -m1 "model name" /proc/cpuinfo 2>/dev/null || true
    free -h 2>/dev/null || true
  } > "$RESULTS_DIR/host.txt"
fi

# Save cluster version & nodes
kubectl get nodes -L role -o wide > "$RESULTS_DIR/nodes.txt" 2>&1
kubectl version > "$RESULTS_DIR/version.txt" 2>&1
kubectl apply -f manifests/cgreader.yaml >/dev/null 2>&1 || true
kubectl -n g18-sys rollout status ds/cgreader --timeout=300s >/dev/null 2>&1 || true

# Seed for interleaved arm order
SEED_FILE="$RESULTS_DIR/order_seed.txt"
if [[ ! -f "$SEED_FILE" ]]; then
  date +%s > "$SEED_FILE"
fi
ORDER_SEED=$(cat "$SEED_FILE")
INVALID_LOG="$RESULTS_DIR/invalid.log"

log "run_r3 start: session=$SESSION platform=$PLATFORM scenarios='$SCENARIOS' repeats=$REPEATS seed=$ORDER_SEED"

for rep in $(seq 1 "$REPEATS"); do
  # Shuffle arm order deterministically per repetition using ORDER_SEED + rep
  SHUFFLED_ARMS=$(python3 -c "
import random, sys
arms = sys.argv[1].split()
rng = random.Random(int(sys.argv[2]) + int(sys.argv[3]))
rng.shuffle(arms)
print(' '.join(arms))
" "$ARMS" "$ORDER_SEED" "$rep")

  log "=== Repetition $rep/$REPEATS | order: $SHUFFLED_ARMS ==="

  for sc_spec in $SCENARIOS; do
    sc=${sc_spec%%:*}
    load=${sc_spec#*:}
    [[ "$sc" == "$load" ]] && load=100

    for arm in $SHUFFLED_ARMS; do
      run_dir="$RESULTS_DIR/$sc/$arm/$rep"
      if [[ -f "$run_dir/meta.json" ]]; then
        log "  skip $sc/$arm/$rep (already has meta.json)"
        continue
      fi

      log "  running $sc (load=${load}%) arm=$arm rep=$rep -> $run_dir"
      (
        set -e
        export RUN_DIR="$run_dir"
        run_sut_case "$sc" "$arm" "$load" "$rep" "$RESULTS_DIR/$sc"
      )
      rc=$?
      if [[ $rc -ne 0 || ! -f "$run_dir/meta.json" ]]; then
        msg="$(date -Iseconds) INVALID session=$SESSION scen=$sc load=$load arm=$arm rep=$rep rc=$rc"
        log "  $msg"
        echo "$msg" >> "$INVALID_LOG"
        # a failed run may leave its namespace behind and block the next runs'
        # pods (seen on EKS after an API timeout): remove every run namespace
        for leak in $(kubectl get ns -o name 2>/dev/null | cut -d/ -f2 | grep '^g18-' | grep -v -E '^g18-(sys|ts)$'); do
          log "  cleanup: deleting leftover namespace $leak"
          kubectl delete ns "$leak" --wait=true --timeout=180s >/dev/null 2>&1 || true
        done
      fi
    done
  done
done

log "run_r3 finished: session=$SESSION"
