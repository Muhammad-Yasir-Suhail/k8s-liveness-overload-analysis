#!/usr/bin/env bash
# run_b6_more.sh -- review R1, point 2: more TeaStore repetitions beyond the
# pre-registered 5, until 10 repetitions are valid in both O4 and P4 (rule 3)
# or 15 have been made. New session, so calibrate first and stop if capacity
# drifted more than 10 % from batch6; the offered rate keeps batch6's capacity.
cd "$(dirname "$0")/.."
set -uo pipefail
export PROFILE=r1
source experiments/lib.sh
set +e
B6=results/r3/batch6
CAL=results/r3/batch6_more_cal
LOGF=results/r3/LOG.md
if [[ ! -f $CAL/teastore/CAPACITY ]]; then
  RESULTS_DIR=$CAL bash experiments/09_teastore.sh calibrate || { echo "calibration FAILED"; exit 1; }
fi
new=$(cat $CAL/teastore/CAPACITY); old=$(cat $B6/teastore/CAPACITY)
drift=$(python3 -c "print(round(abs($new-$old)/$old*100,1))")
echo "$(date -Iseconds) batch6_more session: capacity/replica=$new batch6=$old drift=${drift}%" >> $LOGF
if python3 -c "import sys; sys.exit(0 if $drift > 10 else 1)"; then
  echo "DRIFT CHECK FAILED"; exit 2
fi
valid() {
  python3 - <<'PY'
import re
warm, cur = {}, None
for f in ("logs/run_b6.log", "logs/run_b6_rerun.log", "logs/run_b6_more.log"):
    try:
        for line in open(f, errors="replace"):
            m = re.search(r"\]\s+(O4|P4)_NONE_l\d+_r(\d+)\s+rate=", line)
            if m: cur = (m.group(1), int(m.group(2))); continue
            if re.search(r"\]\s+(O4|P4)_\w+_l\d+_r\d+\s+rate=", line): cur = None
            m = re.search(r'warm-up 75%: "success_rate":([0-9.eE-]+)', line)
            if m and cur: warm[cur] = float(m.group(1))
    except FileNotFoundError:
        pass
ok = lambda s, r: warm.get((s, r), 0) >= 0.9
print(sum(1 for r in range(1, 16) if ok("O4", r) and ok("P4", r)))
PY
}
reps=$(ls -d $B6/teastore/O4/O4_NONE_l70_r* | sed 's/.*_r//' | sort -n | tail -1)
while [[ $(valid) -lt 10 && $reps -lt 15 ]]; do
  reps=$((reps + 1))
  echo "$(date -Iseconds) batch6_more: repetition $reps (valid in both so far $(valid))" >> $LOGF
  RESULTS_DIR=$B6 TS_WARM_S=90 TS_O_LOAD=70 TS_SHUFFLE_SEED=$(cat $B6/order_seed.txt) \
    TS_ARMS="NONE FP KDEF A AB" TS_SCEN="O4 P4" TS_REPEATS=$reps bash experiments/09_teastore.sh run
done
kubectl -n g18-ts scale deploy --all --replicas=0 >/dev/null 2>&1
echo "$(date -Iseconds) batch6_more done: $reps repetitions made, $(valid) valid in both" >> $LOGF
echo "B6 MORE DONE $(date -Iseconds)"
