#!/usr/bin/env bash
# run_b6b.sh -- review R1, point 2: an independent TeaStore replication
# session. The top-up of batch6 stopped at its drift check (capacity 26.7
# against 21.4 req/s, +25 %), so the extra repetitions cannot be pooled with
# batch6. This session uses its own calibration (results/r3/batch6_more_cal),
# the same arms, scenarios, warm-up and validity rule (prereg rule 3), and
# runs until 5 repetitions are valid in both O4 and P4 (at most 8; raised to 11 after the host-load interruption).
cd "$(dirname "$0")/.."
set -uo pipefail
export PROFILE=r1
source experiments/lib.sh
set +e
B=results/r3/batch6b
LOGF=results/r3/LOG.md
mkdir -p $B/teastore
cp results/r3/batch6_more_cal/teastore/CAPACITY $B/teastore/CAPACITY
touch $B/teastore/WARMUP_V2
[[ -f $B/order_seed.txt ]] || date +%s > $B/order_seed.txt
echo "$(date -Iseconds) batch6b (TeaStore replication session): capacity/replica=$(cat $B/teastore/CAPACITY), order seed $(cat $B/order_seed.txt)" >> $LOGF
valid() {
  python3 - <<'PY'
import re
warm, cur = {}, None
import os
for line in [l for f in ("logs/run_b6b_part1.log", "logs/run_b6b_part2.log", "logs/run_b6b.log") if os.path.exists(f) for l in open(f, errors="replace")]:
    m = re.search(r"\]\s+(O4|P4)_NONE_l\d+_r(\d+)\s+rate=", line)
    if m: cur = (m.group(1), int(m.group(2))); continue
    if re.search(r"\]\s+(O4|P4)_\w+_l\d+_r\d+\s+rate=", line): cur = None
    m = re.search(r'warm-up 75%: "success_rate":([0-9.eE-]+)', line)
    if m and cur: warm[cur] = float(m.group(1))
ok = lambda s, r: warm.get((s, r), 0) >= 0.9
print(sum(1 for r in range(1, 13) if ok("O4", r) and ok("P4", r)))
PY
}
reps=${START_REPS:-4}
while :; do
  reps=$((reps + 1))
  RESULTS_DIR=$B TS_WARM_S=90 TS_O_LOAD=70 TS_SHUFFLE_SEED=$(cat $B/order_seed.txt) \
    TS_ARMS="NONE FP KDEF A AB" TS_SCEN="O4 P4" TS_REPEATS=$reps bash experiments/09_teastore.sh run
  v=$(valid); echo "$(date -Iseconds) batch6b: $reps repetitions made, $v valid in both" >> $LOGF
  [[ $v -ge 5 || $reps -ge ${MAX_REPS:-8} ]] && break
done
kubectl -n g18-ts scale deploy --all --replicas=0 >/dev/null 2>&1
echo "B6B DONE $(date -Iseconds)"
