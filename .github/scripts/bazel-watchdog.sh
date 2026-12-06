#!/usr/bin/env bash
# Usage: bazel-watchdog.sh <silence-seconds> bazel <args...>
#
# On macOS runners the Bazel client sometimes stops printing and never exits: the server ends the
# command about 25 s later and then sits idle, but the client waits until the job's 6 h timeout.
# Bazel prints progress at least every ~65 s while it works, so a long silence means the client is
# stuck. Collect diagnostics, kill the client and run the command once more: the server is still
# up and keeps what it already built, so the retry only does the remaining work.
set -uo pipefail
silence=$1
shift
poll=${BAZEL_WATCHDOG_POLL:-15}
diag="${RUNNER_TEMP:-/tmp}/bazel-hang"

# `sample` and friends may block on a wedged process; never let diagnostics hang the step.
capped() {
  "$@" &
  local p=$!
  (sleep 30 && kill -9 "$p" 2>/dev/null) &
  local guard=$!
  wait "$p" 2>/dev/null
  kill "$guard" 2>/dev/null
  wait "$guard" 2>/dev/null
}

collect_diagnostics() {
  local dir=$1 pid=$2 p
  mkdir -p "$dir"
  ps -axo pid,ppid,pgid,stat,etime,rss,command >"$dir/ps.txt" 2>&1
  for p in $(pgrep -g "$pid") $(pgrep -f 'A-server.jar'); do
    capped sample "$p" 3 -file "$dir/sample-$p.txt" >/dev/null 2>&1
  done
  capped netstat -m >"$dir/netstat-m.txt" 2>&1
  capped netstat -an -p tcp >"$dir/netstat-an.txt" 2>&1
  vm_stat >"$dir/vm_stat.txt" 2>&1
  cp -L "$HOME"/Library/Caches/bazel/_bazel_*/*/java.log "$dir/" 2>/dev/null
}

rc=1
for attempt in 1 2; do
  heartbeat=$(mktemp)
  fifo=$(mktemp -u)
  mkfifo "$fifo"
  while IFS= read -r line; do
    printf '%s\n' "$line"
    touch "$heartbeat"
  done <"$fifo" &
  reader=$!
  # Start Bazel in its own process group so that the client and any process it leaves behind can
  # be killed together; the server has its own session and survives.
  set -m
  "$@" >"$fifo" 2>&1 &
  pid=$!
  set +m
  hung=false
  while kill -0 "$pid" 2>/dev/null; do
    sleep "$poll"
    if (($(date +%s) - $(stat -f %m "$heartbeat") >= silence)); then
      hung=true
      echo "::warning::Bazel printed nothing for ${silence}s (attempt $attempt); collecting diagnostics and killing the client"
      collect_diagnostics "$diag/attempt-$attempt" "$pid"
      kill -9 -- "-$pid" 2>/dev/null
      break
    fi
  done
  wait "$pid" 2>/dev/null
  rc=$?
  # A process that survived the kill may still hold the FIFO open, so don't wait for EOF.
  if $hung; then
    kill "$reader" 2>/dev/null
    wait "$reader" 2>/dev/null
  else
    wait "$reader"
  fi
  rm -f "$fifo" "$heartbeat"
  $hung || exit "$rc"
done
echo "::error::Bazel went silent again after a retry; giving up"
exit "$rc"
