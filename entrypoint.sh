#!/usr/bin/env bash
set -euo pipefail

: "${SLEEP_SECONDS:=3600}"
: "${JITTER_SECONDS:=300}"
: "${RUN_ONCE:=false}"

run_once() {
  python -m src.checker || true
}

if [ "${RUN_ONCE}" = "true" ]; then
  run_once
  exit 0
fi

echo "[entrypoint] Starting hourly loop with jitter: ${SLEEP_SECONDS}s ± ${JITTER_SECONDS}s"
while true; do
  start_ts=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  echo "[entrypoint] Run at ${start_ts}"
  run_once
  base=${SLEEP_SECONDS}
  jitter=${JITTER_SECONDS}
  if [ "$jitter" -gt 0 ]; then
    # random between -jitter and +jitter
    offset=$(( RANDOM % (2*jitter + 1) - jitter ))
  else
    offset=0
  fi
  sleep_for=$(( base + offset ))
  if [ "$sleep_for" -lt 30 ]; then sleep_for=30; fi
  echo "[entrypoint] Sleeping for ${sleep_for}s"
  sleep "$sleep_for"
done

