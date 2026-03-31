#!/usr/bin/env bash
set -euo pipefail

: "${SLEEP_SECONDS:=3600}"
: "${JITTER_SECONDS:=300}"
: "${RUN_ONCE:=false}"

# Ensure user data dir exists and clear stale Chromium profile locks
PROFILE_DIR="${USER_DATA_DIR:-/data/profile}"
mkdir -p "$PROFILE_DIR"
echo "[entrypoint] Using profile dir: $PROFILE_DIR"
if compgen -G "$PROFILE_DIR/Singleton*" > /dev/null; then
  echo "[entrypoint] Removing stale Chromium lock files in profile dir"
  rm -f "$PROFILE_DIR"/Singleton* || true
fi
if [ -f "$PROFILE_DIR/LOCK" ]; then
  rm -f "$PROFILE_DIR/LOCK" || true
fi

run_once() {
  if [ "${HEADLESS:-true}" = "false" ]; then
    echo "[entrypoint] HEADLESS=false; running under Xvfb"
    xvfb-run -a python -m src.checker || true
  else
    python -m src.checker || true
  fi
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
