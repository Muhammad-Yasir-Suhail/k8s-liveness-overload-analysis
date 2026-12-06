#!/usr/bin/env bash
# 07_app2.sh -- second application: the unmodified SockShop catalogue with the
# pblproxy sidecar (Component A without code changes) and the governor
# (Component B). Scenarios: O2 (sustained load) and P2 (load spike).
#   bash experiments/07_app2.sh calibrate   -> measures one replica's capacity
#   bash experiments/07_app2.sh run         -> O2 and P2, all arms, A2_REPEATS
cd "$(dirname "$0")/.."
source experiments/lib.sh
check_cluster

CPU2="${CPU2:-50m}"
A2_ARMS="${A2_ARMS:-NONE FP A B AB}"
A2_REPEATS="${A2_REPEATS:-3}"
A2_O_LOAD="${A2_O_LOAD:-90}"
A2_P_LOAD="${A2_P_LOAD:-70}"
A2_RATES="${A2_RATES:-20 40 60 80 100 130 160 200 250 300}"
OUT="$RESULTS_DIR/app2"
mkdir -p "$OUT"
export CPU2 WINDOW_MS

liveness2() {
  local path port
  case "$1" in
    NONE|B|AB) return 0 ;;
    FP) path=/health; port=8080 ;;
    A)  path=/livez;  port=8081 ;;
    *) die "unknown arm $1" ;;
  esac
  cat <<EOF
          livenessProbe:
            httpGet: { path: ${path}, port: ${port} }
            initialDelaySeconds: 5
            periodSeconds: 1
            timeoutSeconds: 1
            failureThreshold: 1
EOF
}

deploy_app2() {
  local ns=$1 arm=$2
  export NS=$ns LIVENESS="$(liveness2 "$arm")" REPLICAS
  render manifests/app2/catalogue.yaml | kubectl apply -f - >/dev/null
  if [[ $arm == B || $arm == AB ]]; then
    export PROBE_PATH=/health
    [[ $arm == AB ]] && PROBE_PATH=/livez
    export THRESHOLD=$GOV_THRESHOLD CORR_FRAC=$GOV_CORR_FRAC BUDGET_FRAC=$GOV_BUDGET_FRAC HOLD_S=$GOV_HOLD_S
    render manifests/app2/governor.yaml | kubectl apply -f - >/dev/null
    kubectl -n "$ns" rollout status deploy/governor --timeout=120s >/dev/null
  fi
  kubectl -n "$ns" rollout status deploy/cat --timeout=300s >/dev/null
}

capacity2() { cat "$OUT/CAPACITY"; }

calibrate2() {
  local ns=g18-app2-calib
  delete_ns "$ns"
  local saved=$REPLICAS; REPLICAS=${CAL_REPLICAS:-1}
  deploy_app2 "$ns" NONE
  REPLICAS=$saved
  sleep "$SETTLE_S"
  local i=0
  for rate in $A2_RATES; do
    i=$((i+1))
    log "app2 calibration: rate ${rate}/s for ${C_STEP_S}s"
    export TARGET="http://cat/catalogue" MODE=open RATE=$rate USERS=0 PACE_MS=0 \
           DURATION_S=$C_STEP_S TIMEOUT_MS=$CLIENT_TIMEOUT_MS SEED=$i \
           BURST_AT_S=-1 BURST_LEN_S=0 BURST_RATE=0
    start_loadgen "$ns" "lg-$i"
    wait_load_start "$ns" "lg-$i" >/dev/null
    wait_loadgen_done "$ns" "lg-$i" "$C_STEP_S"
    kubectl -n "$ns" logs "lg-$i" > "$OUT/calib_rate${rate}.log" 2>&1 || true
    grep '^SUMMARY' "$OUT/calib_rate${rate}.log" | cut -c1-200 || true
    kubectl -n "$ns" delete pod "lg-$i" --wait=false >/dev/null 2>&1 || true
    sleep 10
  done
  python3 - "$OUT" <<'EOF'
import json, sys, glob, os, re
out = sys.argv[1]; best = 0.0; rows = []
for f in glob.glob(os.path.join(out, "calib_rate*.log")):
    rate = float(re.search(r"rate(\d+)", f).group(1))
    for line in open(f):
        if line.startswith("SUMMARY "):
            s = json.loads(line[8:])
            rows.append((rate, s["goodput_rps"], s["success_rate"], s["p95_ms"]))
            if s["success_rate"] >= 0.95:
                best = max(best, s["goodput_rps"])
import os as _o
best = best / int(_o.environ.get("CAL_REPLICAS", "1"))
rows.sort()
print("rate  goodput  success  p95_ms")
for r in rows: print(f"{r[0]:5.0f} {r[1]:8.1f} {r[2]:8.3f} {r[3]:8.0f}")
open(os.path.join(out, "CAPACITY"), "w").write(f"{best:.1f}\n")
print(f"app2 capacity of one replica: {best:.1f} req/s")
EOF
  delete_ns "$ns"
}

# run_app2_case SC ARM LOAD REP   (SC = O2 or P2)
run_app2_case() {
  local sc=$1 arm=$2 load=$3 rep=$4
  local id="${sc}_${arm}_l${load}_r${rep}" dir
  dir="$OUT/$sc/$id"
  if [[ -f "$dir/meta.json" ]]; then log "    $id exists, skipping"; return 0; fi
  mkdir -p "$dir"
  local ns="g18-$(echo "$id" | tr 'A-Z_' 'a-z-')"
  local cap rate peak_rate=0
  cap=$(capacity2)
  rate=$(python3 -c "print(round($REPLICAS*$cap*$load/100.0, 1))")
  log "    $id  rate=${rate}/s  ns=$ns"
  delete_ns "$ns"
  deploy_app2 "$ns" "$arm"
  sleep "$SETTLE_S"
  start_sampler "$ns" app=cat catalogue "$dir/timeseries.csv"
  export TARGET="http://cat/catalogue" MODE=open RATE=$rate USERS=0 PACE_MS=0 \
         DURATION_S=$LOAD_DURATION_S TIMEOUT_MS=$CLIENT_TIMEOUT_MS SEED=$rep
  if [[ $sc == P2 ]]; then
    peak_rate=$(python3 -c "print(round($REPLICAS*$cap*$P_PEAK_PCT/100.0, 1))")
    export BURST_AT_S=$INJECT_AT_S BURST_LEN_S=$P_LEN_S BURST_RATE=$peak_rate
  else
    export BURST_AT_S=-1 BURST_LEN_S=0 BURST_RATE=0
  fi
  start_loadgen "$ns" loadgen
  local t0 t_inj=0 victim="" stall=0; t0=$(wait_load_start "$ns" loadgen)
  cgsnap "$ns" app=cat "$dir/throttle.json" start
  if [[ $sc == H2 ]]; then
    # silent hang: freeze the catalogue process of one replica (SIGSTOP via
    # the sidecar, which shares the Pod's PID namespace). "[/]app" keeps
    # pgrep from matching the shell that runs it.
    victim=$(kubectl -n "$ns" get pod -l app=cat -o jsonpath='{.items[0].metadata.name}')
    sleep_until $(( t0 + INJECT_AT_S * 1000 ))
    t_inj=$(now_ms)
    kubectl -n "$ns" exec "$victim" -c pbl -- sh -c 'kill -STOP $(pgrep -f "[/]app -port")' \
      || log "    WARNING: hang injection failed"
    log "    catalogue frozen in $victim at +$(( (t_inj - t0)/1000 ))s"
  elif [[ $sc == D2 ]]; then
    # shared dependency stall: freeze MySQL for D_STALL_S seconds
    stall=$D_STALL_S
    local node cid dbpid
    node=$(kubectl -n g18-db2 get pod -o jsonpath='{.items[0].spec.nodeName}')
    cid=$(docker exec "$node" crictl ps -q --label io.kubernetes.pod.namespace=g18-db2 | head -1)
    dbpid=$(docker exec "$node" crictl inspect "$cid" | grep -m1 '"pid"' | tr -dc 0-9)
    sleep_until $(( t0 + INJECT_AT_S * 1000 ))
    t_inj=$(now_ms)
    docker exec "$node" kill -STOP "$dbpid" || log "    WARNING: stall injection failed"
    log "    MySQL (pid $dbpid on $node) frozen for ${stall}s at +$(( (t_inj - t0)/1000 ))s"
    sleep "$stall"
    docker exec "$node" kill -CONT "$dbpid"
  fi
  wait_loadgen_done "$ns" loadgen "$LOAD_DURATION_S"
  cgsnap "$ns" app=cat "$dir/throttle.json" end
  sleep 2
  stop_sampler
  kubectl -n "$ns" logs loadgen > "$dir/loadgen.log" 2>&1 || true
  collect "$ns" "$dir"
  write_meta "$dir/meta.json" scenario="$sc" arm="$arm" load_pct="$load" repeat="$rep" \
    replicas="$REPLICAS" capacity_per_replica="$cap" offered_rate="$rate" \
    t0_ms="$t0" t_inject_ms="$t_inj" victim="$victim" duration_s="$LOAD_DURATION_S" \
    inject_at_s="$INJECT_AT_S" stall_s="$stall" window_ms="$WINDOW_MS" cpu="$CPU2" \
    workers=0 work_units=0 governor_cg="NA NA" \
    peak_pct="${P_PEAK_PCT}" peak_rate="$peak_rate" burst_len_s="${P_LEN_S}" app=catalogue
  delete_ns "$ns"
}

case "${1:-run}" in
  calibrate) calibrate2 ;;
  run)
    [[ -f $OUT/CAPACITY ]] || calibrate2
    log "app2 capacity per replica: $(capacity2) req/s, replicas: $REPLICAS"
    A2_SCEN="${A2_SCEN:-O2 P2}"
    for rep in $(seq 1 "$A2_REPEATS"); do
      for sc in $A2_SCEN; do
        case $sc in O2) l=$A2_O_LOAD ;; *) l=$A2_P_LOAD ;; esac
        for arm in $A2_ARMS; do run_app2_case "$sc" "$arm" "$l" "$rep"; done
      done
    done
    log "app2 finished -> $OUT" ;;
  one) run_app2_case "$2" "$3" "$4" "$5" ;;
  *) die "usage: 07_app2.sh calibrate|run|one SC ARM LOAD REP" ;;
esac
