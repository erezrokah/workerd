#!/bin/bash
# --run_under wrapper: records CPU time of the whole test and samples the workerd process.
OUT=/tmp/prof/samples
mkdir -p "$OUT"
name=$(printf '%s' "${TEST_TARGET:-unknown}" | tr '/:@ ' '____')
/usr/bin/time -l -o "$OUT/$name.time.txt" "$@" &
pid=$!
(
  for _ in $(seq 1 2000); do
    w=$(/usr/bin/pgrep -n -x workerd)
    if [ -n "$w" ]; then
      /usr/bin/sudo /usr/bin/sample "$w" 60 1 -mayDie -file "$OUT/$name.sample.txt" > /dev/null 2>&1
      break
    fi
    sleep 0.002
  done
) &
sampler=$!
wait $pid
rc=$?
wait $sampler
exit $rc
