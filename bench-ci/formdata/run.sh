#!/bin/bash
# FormData load test: CPU time per request of `workerd serve`, for each binary, in rotating order.
# Usage: run.sh <rounds> <out-dir> <name>=<workerd binary>...
set -uo pipefail
ROUNDS=$1; OUT=$2; shift 2
HERE=$(cd "$(dirname "$0")" && pwd)
DATA="$OUT/data"; mkdir -p "$OUT"
python3 "$HERE/gen-data.py" "$DATA"
JWT=$(cat "$DATA/jwt.txt"); B=$(cat "$DATA/boundary.txt"); PORT=18787
declare -A BIN; NAMES=()
for spec in "$@"; do BIN[${spec%%=*}]=${spec#*=}; NAMES+=("${spec%%=*}"); done
# workerd and ab run on separate cores, so the load generator doesn't take CPU from the server.
NCPU=$(nproc); SERVER_CPUS=0; CLIENT_CPUS=1-$((NCPU - 1))
cputime_ms() { awk -v hz="$(getconf CLK_TCK)" '{ print ($14 + $15) * 1000 / hz }' "/proc/$1/stat"; }
CASES="parse-only:bin-64k:20000 parse-only:bin-256k:6000 parse-only:bin-1m:2000 parse-only:bin-4m:600 parse-only:bin-16m:150
parse-only:text-1m:2000 parse-only:multi-5x1m:500
body-only:bin-64k:20000 body-only:bin-256k:6000 body-only:bin-1m:2000 body-only:bin-4m:600 body-only:bin-16m:150
upload:upload-256k:3000 upload:upload-4m:400"
echo "round,endpoint,body,variant,requests,failed,cpu_us_per_req,rps,p50_ms" > "$OUT/results.csv"
for r in $(seq 1 "$ROUNDS"); do
  set -- "${NAMES[@]}"; for _ in $(seq 1 $(( (r - 1) % $# ))); do set -- "${@:2}" "$1"; done
  ORDER="$*"; echo "round $r: $ORDER"
  for c in $CASES; do
    IFS=: read -r ep body n <<< "$c"
    for v in $ORDER; do
      (cd "$HERE" && exec taskset -c $SERVER_CPUS "${BIN[$v]}" serve config.capnp) > "$OUT/server-$v.log" 2>&1 &
      SP=$!
      for _ in $(seq 1 50); do curl -s -o /dev/null "http://127.0.0.1:$PORT/" && break; sleep 0.2; done
      ARGS=(-k -c 4 -p "$DATA/$body.body" -T "multipart/form-data; boundary=$B" -H "Authorization: Bearer $JWT" "http://127.0.0.1:$PORT/$ep")
      taskset -c $CLIENT_CPUS ab -q -n $(( n / 10 > 4 ? n / 10 : 4 )) "${ARGS[@]}" > /dev/null 2>&1
      c0=$(cputime_ms $SP)
      taskset -c $CLIENT_CPUS ab -n "$n" "${ARGS[@]}" > "$OUT/ab.txt" 2>&1
      # ab stops early, and still exits with the numbers it has, when the server goes away.
      if ! kill -0 $SP 2>/dev/null; then
        echo "workerd ($v) exited during $ep $body:" >&2; cat "$OUT/server-$v.log" >&2; exit 1
      fi
      c1=$(cputime_ms $SP)
      kill $SP; wait $SP 2>/dev/null
      complete=$(awk '/^Complete requests/ {print $3}' "$OUT/ab.txt")
      if [ "${complete:-0}" != "$n" ]; then
        echo "only ${complete:-0} of $n requests completed for $v $ep $body:" >&2; cat "$OUT/ab.txt" >&2; exit 1
      fi
      failed=$(awk '/^Failed requests/ {print $3}' "$OUT/ab.txt")
      non2xx=$(awk '/^Non-2xx responses/ {print $3}' "$OUT/ab.txt")
      rps=$(awk '/^Requests per second/ {print $4}' "$OUT/ab.txt")
      p50=$(awk '/^  50%/ {print $2}' "$OUT/ab.txt")
      cpu=$(awk -v a="$c0" -v b="$c1" -v n="$n" 'BEGIN { printf "%.1f", (b - a) * 1000 / n }')
      echo "$r,$ep,$body,$v,$n,$(( ${failed:-0} + ${non2xx:-0} )),$cpu,$rps,$p50" | tee -a "$OUT/results.csv"
    done
  done
done
python3 "$HERE/summarize.py" "$OUT/results.csv" "${NAMES[@]}" | tee "$OUT/summary.txt"
