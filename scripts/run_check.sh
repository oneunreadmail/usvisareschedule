#!/usr/bin/env bash
set -euo pipefail

# Change to repo root (this script lives in scripts/)
cd "$(dirname "$0")/.."

# Activate venv
if [ -f .venv/bin/activate ]; then
  # shellcheck disable=SC1091
  . .venv/bin/activate
else
  echo "[run_check] Missing .venv. Create it with: python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt" >&2
  exit 1
fi

# Load .env (simple KEY=VALUE lines; no spaces). Falls back gracefully if missing.
if [ -f .env ]; then
  echo "[run_check] Loading .env"
  # shellcheck disable=SC2046
  export $(grep -v '^[[:space:]]*#' .env | xargs) || true
fi

# Default paths for local runs
export USER_DATA_DIR="${USER_DATA_DIR:-$PWD/data/profile}"
export SCREENSHOTS_DIR="${SCREENSHOTS_DIR:-$PWD/screenshots}"
mkdir -p "$USER_DATA_DIR" "$SCREENSHOTS_DIR"

# # Optional jitter to avoid hammering exact intervals
# if [ -n "${JITTER_SECONDS:-}" ] && [ "${JITTER_SECONDS}" -gt 0 ]; then
#   jitter_sleep=$(( RANDOM % JITTER_SECONDS ))
#   echo "[run_check] Jitter: sleeping ${jitter_sleep}s before run"
#   sleep "$jitter_sleep"
# fi

# Prevent system sleep for the duration of this run
caffeinate -s -w $$ >/dev/null 2>&1 &

echo "[run_check] Starting checker (headless=${HEADLESS:-true})"
python -m src.checker

