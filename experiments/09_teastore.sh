#!/usr/bin/env bash
# 09_teastore.sh -- third application (revision R3): the TeaStore WebUI
# (Java/Tomcat, DescartesResearch TeaStore 1.4.2), six replicas behind the
# pblproxy sidecar, backend in namespace g18-ts. Scenarios:
#   O4 sustained load, P4 load spike, H4 one WebUI JVM frozen (SIGSTOP),
#   D4 the TeaStore database frozen for D_STALL_S seconds.
#   bash experiments/09_teastore.sh calibrate  -> six-replica capacity
#   bash experiments/09_teastore.sh run        -> TS_SCEN x TS_ARMS x TS_REPEATS
cd "$(dirname "$0")/.."
source experiments/lib.sh
check_cluster

CPU4="${CPU4:-250m}"
TS_WARM_STEPS="${TS_WARM_STEPS:-25 50 75}"
TS_WARM_S="${TS_WARM_S:-90}"
TS_ARMS="${TS_ARMS:-NONE FP A B AB}"
TS_REPEATS="${TS_REPEATS:-10}"
TS_SCEN="${TS_SCEN:-O4 P4 H4 D4}"
TS_RATES="${TS_RATES:-20 30 40 50 60 75 90 110 130 160}"
TS_PATH="/tools.descartes.teastore.webui/category?category=2&page=1"
OUT="$RESULTS_DIR/teastore"
mkdir -p "$OUT"
export CPU4 WINDOW_MS

liveness4() {
  local path port period=1 timeout=1 thr=1
  case "$1" in
    NONE|B|AB) return 0 ;;
    FP)   path=/tools.descartes.teastore.webui/; port=8080 ;;
    KDEF) path=/tools.descartes.teastore.webui/; port=8080; period=10; timeout=1; thr=3 ;;
    A)    path=/livez; port=8081 ;;
    *) die "unknown arm $1" ;;
  esac
  cat <<EOF
          livenessProbe:
            httpGet: { path: ${path}, port: ${port} }
            periodSeconds: ${period}
            timeoutSeconds: ${timeout}
            failureThreshold: ${thr}
EOF
}

ensure_backend() {
  kubectl apply -f manifests/teastore/backend.yaml >/dev/null
  for d in db registry persistence auth image recommender; do
    kubectl -n g18-ts rollout status deploy/teastore-$d --timeout=900s >/dev/null
  done
  kubectl apply -f manifests/cgreader.yaml >/dev/null 2>&1 || true
}

deploy_ts() {
  local ns=$1 arm=$2
  export NS=$ns LIVENESS="$(liveness4 "$arm")" REPLICAS
  render manifests/teastore/webui.yaml | kubectl apply -f - >/dev/null
  if [[ $arm == B || $arm == AB ]]; then
    export PROBE_PATH=/tools.descartes.teastore.webui/
    [[ $arm == AB ]] && PROBE_PATH=/livez
    export THRESHOLD=$GOV_THRESHOLD CORR_FRAC=$GOV_CORR_FRAC BUDGET_FRAC=$GOV_BUDGET_FRAC HOLD_S=$GOV_HOLD_S
    render manifests/app2/governor.yaml | sed -e 's/"app=cat"/"app=webui"/' -e 's/value: "catalogue"/value: "webui"/' \
      | kubectl apply -f - >/dev/null
    kubectl -n "$ns" rollout status deploy/governor --timeout=120s >/dev/null
  fi
  kubectl -n "$ns" rollout status deploy/webui --timeout=600s >/dev/null
  # JIT warm-up: a cold JVM on a small CPU quota is several times slower
  # than a warm one, so every arm gets the same staged light load first
  # (TS_WARM_STEPS percent of the six-replica capacity, TS_WARM_S each).
  warm_ts "$ns" $TS_WARM_STEPS
}

# warm_ts NS PCT...  -> one short open-loop step per percentage
warm_ts() {
  local ns=$1; shift
  local cap=${TS_CAP_OVERRIDE:-$(cat "$OUT/CAPACITY" 2>/dev/null || echo 20)} pct i=0
  for pct in "$@"; do
    i=$((i+1))
    export TARGET="http://webui${TS_PATH}" MODE=open USERS=0 PACE_MS=0 \
           RATE=$(python3 -c "print(max(5, round($REPLICAS*$cap*$pct/100.0, 1)))") \
           DURATION_S=$TS_WARM_S TIMEOUT_MS=$CLIENT_TIMEOUT_MS SEED=0 \
           BURST_AT_S=-1 BURST_LEN_S=0 BURST_RATE=0
    start_loadgen "$ns" "warm-$i"
    wait_load_start "$ns" "warm-$i" >/dev/null
    wait_loadgen_done "$ns" "warm-$i" "$TS_WARM_S"
    log "    warm-up ${pct}%: $(kubectl -n "$ns" logs "warm-$i" 2>/dev/null | grep '^SUMMARY' | grep -o '"success_rate":[0-9.]*' || true)"
    kubectl -n "$ns" delete pod "warm-$i" --wait=false >/dev/null 2>&1 || true
  done
}

# warm_backend -> after the backend was (re)started, push a short ramp up to
# the full six-replica capacity through a throw-away WebUI so that the
# backend JVMs are warm before any measured run.
warm_backend() {
  local ns=g18-ts-warm
  delete_ns "$ns"
  deploy_ts "$ns" NONE
  warm_ts "$ns" 90 100 100
  delete_ns "$ns"
}

capacity4() { cat "$OUT/CAPACITY"; }

calibrate4() {
  local ns=g18-ts-calib
  delete_ns "$ns"
  deploy_ts "$ns" NONE
  sleep "$SETTLE_S"
  local i=0
  for rate in $TS_RATES; do
    i=$((i+1))
    log "teastore calibration: rate ${rate}/s for ${C_STEP_S}s"
    export TARGET="http://webui${TS_PATH}" MODE=open RATE=$rate USERS=0 PACE_MS=0 \
           DURATION_S=$C_STEP_S TIMEOUT_MS=$CLIENT_TIMEOUT_MS SEED=$i \
           BURST_AT_S=-1 BURST_LEN_S=0 BURST_RATE=0
    start_loadgen "$ns" "lg-$i"
    wait_load_start "$ns" "lg-$i" >/dev/null
    sleep $(( C_STEP_S - 10 ))
    kubectl top pod -n g18-ts --no-headers > "$OUT/calib_top_backend_rate${rate}.txt" 2>/dev/null || true
    kubectl top pod -n "$ns" --no-headers > "$OUT/calib_top_webui_rate${rate}.txt" 2>/dev/null || true
    wait_loadgen_done "$ns" "lg-$i" "$C_STEP_S"
    kubectl -n "$ns" logs "lg-$i" > "$OUT/calib_rate${rate}.log" 2>&1 || true
    grep '^SUMMARY' "$OUT/calib_rate${rate}.log" | cut -c1-200 || true
    kubectl -n "$ns" delete pod "lg-$i" --wait=false >/dev/null 2>&1 || true
    sleep 15
  done
  CAL_REPLICAS=$REPLICAS python3 - "$OUT" <<'EOF'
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
best = best / int(os.environ["CAL_REPLICAS"])
rows.sort()
print("rate  goodput  success  p95_ms")
for r in rows: print(f"{r[0]:5.0f} {r[1]:8.1f} {r[2]:8.3f} {r[3]:8.0f}")
open(os.path.join(out, "CAPACITY"), "w").write(f"{best:.1f}\n")
print(f"teastore capacity per replica (six together): {best:.1f} req/s")
EOF
  delete_ns "$ns"
}

db_pid() {   # prints "node pid" of the TeaStore database process
  local node cid
  node=$(kubectl -n g18-ts get pod -l app=ts-db -o jsonpath='{.items[0].spec.nodeName}')
  cid=$(docker exec "$node" crictl ps -q --label io.kubernetes.pod.namespace=g18-ts --label io.kubernetes.container.name=db | head -1)
  echo "$node $(docker exec "$node" crictl inspect "$cid" | grep -m1 '"pid"' | tr -dc 0-9)"
}

# run_ts_case SC ARM LOAD REP   (SC = O4 P4 H4 D4)
run_ts_case() {
  local sc=$1 arm=$2 load=$3 rep=$4
  local id="${sc}_${arm}_l${load}_r${rep}" dir
  dir="$OUT/$sc/$id"
  if [[ -f "$dir/meta.json" ]]; then log "    $id exists, skipping"; return 0; fi
  mkdir -p "$dir"
  local ns="g18-$(echo "$id" | tr 'A-Z_' 'a-z-')"
  local cap rate peak_rate=0
  cap=$(capacity4)
  rate=$(python3 -c "print(round($REPLICAS*$cap*$load/100.0, 1))")
  log "    $id  rate=${rate}/s  ns=$ns"
  delete_ns "$ns"
  deploy_ts "$ns" "$arm"
  sleep "$SETTLE_S"
  start_sampler "$ns" app=webui webui "$dir/timeseries.csv"
  export TARGET="http://webui${TS_PATH}" MODE=open RATE=$rate USERS=0 PACE_MS=0 \
         DURATION_S=$LOAD_DURATION_S TIMEOUT_MS=$CLIENT_TIMEOUT_MS SEED=$rep
  if [[ $sc == P4 ]]; then
    peak_rate=$(python3 -c "print(round($REPLICAS*$cap*$P_PEAK_PCT/100.0, 1))")
    export BURST_AT_S=$INJECT_AT_S BURST_LEN_S=$P_LEN_S BURST_RATE=$peak_rate
  else
    export BURST_AT_S=-1 BURST_LEN_S=0 BURST_RATE=0
  fi
  start_loadgen "$ns" loadgen
  local t0 t_inj=0 victim="" stall=0; t0=$(wait_load_start "$ns" loadgen)
  cgsnap "$ns" app=webui "$dir/throttle.json" start
  if [[ $sc == P4 ]]; then
    t_inj=$(( t0 + INJECT_AT_S * 1000 ))
  elif [[ $sc == H4 ]]; then
    victim=$(kubectl -n "$ns" get pod -l app=webui -o jsonpath='{.items[0].metadata.name}')
    sleep_until $(( t0 + INJECT_AT_S * 1000 ))
    t_inj=$(now_ms)
    # freeze every process of the victim's webui container from the node
    # (in-pod pgrep could not see the JVM, so the first H4 runs had no hang)
    local vnode vcid vpids
    vnode=$(kubectl -n "$ns" get pod "$victim" -o jsonpath='{.spec.nodeName}')
    vcid=$(docker exec "$vnode" crictl ps -q --label io.kubernetes.pod.name="$victim" --label io.kubernetes.container.name=webui | head -1)
    vpids=$(docker exec "$vnode" sh -c "grep -l $vcid /proc/[0-9]*/cgroup 2>/dev/null | cut -d/ -f3" | xargs)
    if [[ -z $vcid || -z $vpids ]] || ! docker exec "$vnode" kill -STOP $vpids; then
      log "    ERROR: hang injection failed (cid=$vcid pids=$vpids)"; return 1
    fi
    log "    WebUI JVM frozen in $victim (pids $vpids) at +$(( (t_inj - t0)/1000 ))s"
  elif [[ $sc == D4 ]]; then
    stall=$D_STALL_S
    local np node dbpid; np=$(db_pid); node=${np% *}; dbpid=${np#* }
    sleep_until $(( t0 + INJECT_AT_S * 1000 ))
    t_inj=$(now_ms)
    docker exec "$node" kill -STOP "$dbpid" || log "    WARNING: stall injection failed"
    log "    TeaStore DB (pid $dbpid) frozen for ${stall}s at +$(( (t_inj - t0)/1000 ))s"
    sleep "$stall"
    docker exec "$node" kill -CONT "$dbpid"
  fi
  wait_loadgen_done "$ns" loadgen "$LOAD_DURATION_S"
  cgsnap "$ns" app=webui "$dir/throttle.json" end
  sleep 2
  stop_sampler
  kubectl -n "$ns" logs loadgen > "$dir/loadgen.log" 2>&1 || true
  collect "$ns" "$dir"
  write_meta "$dir/meta.json" scenario="$sc" arm="$arm" load_pct="$load" repeat="$rep" \
    replicas="$REPLICAS" capacity_per_replica="$cap" offered_rate="$rate" \
    t0_ms="$t0" t_inject_ms="$t_inj" victim="$victim" duration_s="$LOAD_DURATION_S" \
    inject_at_s="$INJECT_AT_S" stall_s="$stall" window_ms="$WINDOW_MS" cpu="$CPU4" \
    workers=0 work_units=0 governor_cg="NA NA" \
    peak_pct="${P_PEAK_PCT}" peak_rate="$peak_rate" burst_len_s="${P_LEN_S}" app=teastore warmup="$TS_WARM_STEPS x ${TS_WARM_S}s"
  delete_ns "$ns"
}

resume_ts_db() {   # never leave the database frozen after an interrupted D4 run
  local np; np=$(db_pid 2>/dev/null) || return 0
  [[ -n ${np#* } ]] && docker exec "${np% *}" kill -CONT "${np#* }" 2>/dev/null || true
}

case "${1:-run}" in
  calibrate) ensure_backend; calibrate4 ;;
  run)
    ensure_backend; resume_ts_db
    [[ -f $OUT/CAPACITY ]] || calibrate4
    if [[ ! -f $OUT/WARMUP_V2 ]]; then
      # runs made before the staged warm-up started from cold JVMs: archive them
      mkdir -p "$OUT/../teastore_coldstart"
      for sc in O4 P4 H4 D4; do [[ -d $OUT/$sc ]] && mv "$OUT/$sc" "$OUT/../teastore_coldstart/$sc"; done
      touch "$OUT/WARMUP_V2"
    fi
    warm_backend
    log "teastore capacity per replica: $(capacity4) req/s, replicas: $REPLICAS"
    for rep in $(seq 1 "$TS_REPEATS"); do
      arms="$TS_ARMS"
      if [[ -n ${TS_SHUFFLE_SEED:-} ]]; then   # interleaved, seeded arm order per repetition
        arms=$(python3 -c 'import random,sys; a=sys.argv[1].split(); random.Random(int(sys.argv[2])+int(sys.argv[3])).shuffle(a); print(" ".join(a))' "$TS_ARMS" "$TS_SHUFFLE_SEED" "$rep")
        log "  repetition $rep arm order: $arms"
      fi
      for sc in $TS_SCEN; do
        case $sc in O4) l=${TS_O_LOAD:-90} ;; *) l=70 ;; esac
        for arm in $arms; do
          ( set -e; run_ts_case "$sc" "$arm" "$l" "$rep" ) || log "    case $sc $arm r$rep FAILED"
          resume_ts_db
        done
      done
    done
    log "teastore finished -> $OUT" ;;
  one) ensure_backend; run_ts_case "$2" "$3" "$4" "$5" ;;
  *) die "usage: 09_teastore.sh calibrate|run|one SC ARM LOAD REP" ;;
esac
