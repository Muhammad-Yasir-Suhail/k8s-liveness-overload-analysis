#!/usr/bin/env bash
# 08_calibrate_cluster.sh -- revision R2: measure capacity with ALL replicas.
# On a shared host the single-replica capacity (02_calibrate.sh) does not
# scale linearly to six replicas, so the per-replica capacity used by
# Experiment O is the highest cluster goodput (2xx within the deadline)
# divided by REPLICAS. No liveness probe.
# Usage: RESULTS_DIR=results/testbed3 bash experiments/08_calibrate_cluster.sh
cd "$(dirname "$0")/.."
source experiments/lib.sh
check_cluster
CR_RATES="${CR_RATES:-60 75 90 105 120 135 150 170 190 220}"
OUT="$RESULTS_DIR/calibration"
mkdir -p "$OUT"
ns=g18-calib6
delete_ns "$ns"
deploy_sut "$ns" NONE
sleep "$SETTLE_S"
i=0
for rate in $CR_RATES; do
  i=$((i+1))
  log "cluster calibration: ${rate} req/s for ${C_STEP_S}s (${REPLICAS} replicas)"
  export TARGET="http://sut/work" MODE=open RATE=$rate USERS=0 PACE_MS=0 \
         DURATION_S=$C_STEP_S TIMEOUT_MS=$CLIENT_TIMEOUT_MS SEED=$i \
         BURST_AT_S=-1 BURST_LEN_S=0 BURST_RATE=0
  start_loadgen "$ns" "lg-$i"
  wait_load_start "$ns" "lg-$i" >/dev/null
  wait_loadgen_done "$ns" "lg-$i" "$C_STEP_S"
  kubectl -n "$ns" logs "lg-$i" > "$OUT/cluster_rate${rate}.log" 2>&1 || true
  grep '^SUMMARY' "$OUT/cluster_rate${rate}.log" | cut -c1-200 || true
  kubectl -n "$ns" delete pod "lg-$i" --wait=false >/dev/null 2>&1 || true
  sleep 15
done
python3 - "$OUT" "$REPLICAS" <<'EOF'
import json, sys, glob, os, re
out, n = sys.argv[1], int(sys.argv[2])
best, rows = 0.0, []
for f in glob.glob(os.path.join(out, "cluster_rate*.log")):
    rate = float(re.search(r"rate(\d+)", f).group(1))
    for line in open(f):
        if line.startswith("SUMMARY "):
            s = json.loads(line[8:])
            rows.append((rate, s["goodput_rps"], s["success_rate"], s["p95_ms"]))
            best = max(best, s["goodput_rps"])
rows.sort()
print("rate  goodput  success  p95_ms")
for r in rows:
    print(f"{r[0]:5.0f} {r[1]:8.1f} {r[2]:8.3f} {r[3]:8.0f}")
open(os.path.join(out, "CAPACITY"), "w").write(f"{best/n:.1f}\n")
open(os.path.join(out, "CLUSTER_GOODPUT"), "w").write(f"{best:.1f}\n")
print(f"cluster goodput {best:.1f} req/s -> {best/n:.1f} per replica")
EOF
delete_ns "$ns"
