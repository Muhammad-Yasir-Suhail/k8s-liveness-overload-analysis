#!/usr/bin/env bash
# bench_sidecar.sh -- review R1, minor point 1: overhead of Component A's
# sidecar proxy (pblproxy). One SUT container (200m CPU, as in the
# experiments) is loaded directly and through the sidecar, at 50 % and 90 %
# of one replica's capacity, 3 alternating repetitions of 120 s each.
# Records the loadgen summary (latency, success) and the CPU seconds used by
# the sidecar and the SUT (cgroup cpu.stat). Output: results/r3/bench_sidecar/
cd "$(dirname "$0")/.."
set -uo pipefail
OUT=results/r3/bench_sidecar
mkdir -p $OUT
IMG=g18/tools:latest
CAP=${BENCH_CAP:-14}          # req/s per replica (testbed calibration, 200m CPU)
cleanup() { docker rm -f g18b-sut g18b-proxy >/dev/null 2>&1; }
trap cleanup EXIT
cleanup
docker run -d --name g18b-sut --network host --cpus 0.2 -e PORT=18080 -e WORKERS=4 -e WORK_UNITS=100000 $IMG >/dev/null
docker run -d --name g18b-proxy --network host --cpus 0.2 --entrypoint /pblproxy \
  -e LISTEN=:18081 -e UPSTREAM=127.0.0.1:18080 $IMG >/dev/null
sleep 3
cpu() { docker exec "$1" cat /sys/fs/cgroup/cpu.stat | awk '/usage_usec/ {print $2}'; }
echo "rep,load,path,rate,sut_cpu_s,proxy_cpu_s,summary" > $OUT/runs.csv
for rep in 1 2 3; do
  for load in 50 90; do
    rate=$(python3 -c "print($CAP*$load/100)")
    for path in direct sidecar; do
      port=18080; [[ $path == sidecar ]] && port=18081
      s0=$(cpu g18b-sut); p0=$(cpu g18b-proxy)
      sum=$(docker run --rm --network host --entrypoint /loadgen -e TARGET=http://127.0.0.1:$port/work \
        -e PROBE_URLS= -e RATE=$rate -e DURATION_S=120 -e SEED=$rep $IMG 2>/dev/null | grep '^SUMMARY' | sed 's/^SUMMARY //')
      s1=$(cpu g18b-sut); p1=$(cpu g18b-proxy)
      sc=$(python3 -c "print(round(($s1-$s0)/1e6,2))"); pc=$(python3 -c "print(round(($p1-$p0)/1e6,2))")
      echo "$rep,$load,$path,$rate,$sc,$pc,'$sum'" >> $OUT/runs.csv
      echo "rep $rep load $load $path: sut ${sc}s proxy ${pc}s $sum" | cut -c1-200
      sleep 5
    done
  done
done
echo "BENCH DONE"
