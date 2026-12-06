#!/usr/bin/env bash
# run_r1.sh -- revision R1 testbed campaign (~10 h), resumable.
#   second application first (catalogue + pblproxy + governor), then the
#   SUT gap scenarios with more repeats: O x5, P x3, H x3, D x3.
#   PROFILE=r1 RESULTS_DIR=results/testbed2 bash experiments/run_r1.sh
cd "$(dirname "$0")/.."
set -uo pipefail
export PROFILE=${PROFILE:-r1} RESULTS_DIR=${RESULTS_DIR:-results/testbed2}
source experiments/config.env
echo "PROFILE=$PROFILE RESULTS_DIR=$RESULTS_DIR start $(date -Iseconds)"
# a run that died half-way leaves a folder without meta.json; remove it so
# the next pass starts that run clean (the sampler appends to its CSV)
clean_partial() {
  find "$RESULTS_DIR" -mindepth 2 -maxdepth 3 -type d -name '*_r[0-9]*' 2>/dev/null |
    while read -r d; do [[ -f $d/meta.json ]] || { echo "removing partial $d"; rm -rf "$d"; }; done
}
for pass in 1 2; do
  echo "== pass $pass $(date -Iseconds)"
  clean_partial
  bash experiments/07_app2.sh run
  [[ -f $RESULTS_DIR/calibration/CAPACITY ]] || bash experiments/02_calibrate.sh
  bash experiments/03_overload.sh
  bash experiments/03b_spike.sh
  bash experiments/04_hang.sh
  bash experiments/05_stall.sh
done
echo "CAMPAIGN DONE $(date -Iseconds)"
