#!/bin/bash
# Usage: run.sh <bin dir with workerd-before/after> <parse runner script> <out dir> <rounds>
# Rounds alternate which build goes first, so neither always runs on a cooler or warmer machine.
set -u
BIN=$1 PARSE=$2 OUT=$3 ROUNDS=$4
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$OUT"
for i in $(seq 1 "$ROUNDS"); do
  if (( i % 2 )); then order="before after"; else order="after before"; fi
  for label in $order; do
    echo "round $i $label $(date +%T) load=$(cut -d' ' -f1-3 /proc/loadavg)"
    (cd "$HERE" && "$BIN/workerd-$label" bench upload.wd-bench --compat-date=2026-12-01 \
      --no-startup --format=json > "$OUT/whole-$label-$i.json" 2> "$OUT/whole-$label-$i.err") || echo "  whole failed"
    (cd "$PARSE.runfiles/_main" && "$PARSE" "$BIN/workerd-$label" bench src/bench/streams/body/body-cpp.wd-bench \
      --compat-date=latest '*:formData/*' --no-startup --format=json --output="$OUT/parse-$label-$i.json" \
      > "$OUT/parse-$label-$i.err" 2>&1) || echo "  parse failed"
  done
done
