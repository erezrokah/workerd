#!/bin/bash
# Samples each workerd binary with perf under a 4 MiB parse-only and upload load, and draws flame graphs.
# Usage: profile.sh <out-dir> <name>=<workerd binary>...
set -u
OUT=$1; shift
HERE=$(cd "$(dirname "$0")" && pwd)
DATA="$OUT/data"; mkdir -p "$OUT"
[ -f "$DATA/jwt.txt" ] || python3 "$HERE/gen-data.py" "$DATA"
JWT=$(cat "$DATA/jwt.txt"); B=$(cat "$DATA/boundary.txt"); PORT=18787
NCPU=$(nproc)
for ep in parse-only upload; do
  body=bin-4m; [ "$ep" = upload ] && body=upload-4m
  for spec in "$@"; do
    v=${spec%%=*}; bin=${spec#*=}
    (cd "$HERE" && exec taskset -c 0 "$bin" serve config.capnp) > "$OUT/server-$v.log" 2>&1 &
    SP=$!
    for _ in $(seq 1 50); do curl -s -o /dev/null "http://127.0.0.1:$PORT/" && break; sleep 0.2; done
    taskset -c 1-$((NCPU - 1)) ab -k -c 4 -t 40 -n 1000000 -p "$DATA/$body.body" -T "multipart/form-data; boundary=$B" \
      -H "Authorization: Bearer $JWT" "http://127.0.0.1:$PORT/$ep" > "$OUT/ab-profile-$ep-$v.txt" 2>&1 &
    AP=$!
    sleep 3
    sudo perf record -F 999 -g -p $SP -o "$OUT/perf-$ep-$v.data" -- sleep 20 2> "$OUT/perf-record-$ep-$v.log"
    kill $AP 2>/dev/null; wait $AP 2>/dev/null; kill $SP; wait $SP 2>/dev/null
    sudo perf script -i "$OUT/perf-$ep-$v.data" > "$OUT/perf-$ep-$v.txt" 2> /dev/null
    sudo rm -f "$OUT/perf-$ep-$v.data"
    python3 "$HERE/flame.py" "$OUT/perf-$ep-$v.txt" "$OUT/flame-$ep-$v.svg" "$v: $ep, 4 MiB file (Linux x86-64, perf)"
    gzip -f "$OUT/perf-$ep-$v.txt"
  done
done
