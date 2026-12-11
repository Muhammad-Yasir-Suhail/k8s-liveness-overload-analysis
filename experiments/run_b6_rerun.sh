#!/usr/bin/env bash
# run_b6_rerun.sh -- pre-registration rule 4: invalid TeaStore repetitions
# (NONE below 90 % in the last warm-up step, rule 3) are rerun at the end of
# the same session. Waits for run_b6.sh to finish, then adds repetitions with
# new numbers until 5 are valid in both scenarios or 10 have been made.
cd "$(dirname "$0")/.."
set -uo pipefail
while pgrep -f "experiments/run_b6.sh" >/dev/null; do sleep 60; done
export PROFILE=r1
source experiments/lib.sh
set +e
B6=results/r3/batch6
valid() {   # number of repetitions valid in both O4 and P4
  python3 - <<'EOF'
import re
warm, cur = {}, None
for f in ("logs/run_b6.log", "logs/run_b6_rerun.log"):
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
print(sum(1 for r in range(1, 11) if ok("O4", r) and ok("P4", r)))
EOF
}
reps=5
echo "rerun start $(date -Iseconds): valid repetitions $(valid)"
while [[ $(valid) -lt 5 && $reps -lt 10 ]]; do
  reps=$((reps + 1))
  echo "$(date -Iseconds) batch6: adding repetition $reps (valid so far $(valid))" >> results/r3/LOG.md
  RESULTS_DIR=$B6 TS_WARM_S=90 TS_O_LOAD=70 TS_SHUFFLE_SEED=$(cat $B6/order_seed.txt) \
    TS_ARMS="NONE FP KDEF A AB" TS_SCEN="O4 P4" TS_REPEATS=$reps bash experiments/09_teastore.sh run
done
kubectl -n g18-ts scale deploy --all --replicas=0 >/dev/null 2>&1
echo "$(date -Iseconds) batch6 reruns done: $reps repetitions made, $(valid) valid" >> results/r3/LOG.md
echo "B6 RERUN DONE $(date -Iseconds)"
