#!/usr/bin/env bash
# Starts this folder as one stack: Ryu, the validator, then the Mininet backend.
# Ctrl+C stops all of them.
#
# Layout used here (nothing is expected under member1/member2/member3):
#   M1_translator.py, M1_intent_schema.py     translator
#   api.py and the validator files            validator, port 5001
#   Network Compiler and Flow Rules/          Ryu app, port 8080
#   Verifier and Testing Module/              imported by backend.py
#   backend.py                                Mininet Track 4 topology, port 8000
#
# Virtualenvs can be overridden:
#   RYU=/path/to/ryu-manager VAL_PY=/path/to/python bash start_all.sh

set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
M3_DIR="$HERE/Network Compiler and Flow Rules"
LOGS="$HERE/logs"
mkdir -p "$LOGS"

pick() {
  if [ -n "${1:-}" ] && [ -x "$1" ]; then
    printf '%s\n' "$1"
    return 0
  fi
  shift
  for c in "$@"; do
    if [ -x "$c" ]; then
      printf '%s\n' "$c"
      return 0
    fi
  done
  return 1
}

RYU_BIN="$(pick "${RYU:-}" \
  "$HOME/ryu_env/bin/ryu-manager" \
  "$HOME/IBN_Project/ryu_env/bin/ryu-manager" \
  "$HERE/ryu_env/bin/ryu-manager" \
)" || { echo "ryu-manager not found. Set RYU=/full/path/to/ryu-manager"; exit 1; }

VAL_PY="$(pick "${VAL_PY:-}" \
  "$HOME/val_env/bin/python3" \
  "$HOME/IBN_Project/val_env/bin/python3" \
  "$HERE/val_env/bin/python3" \
)" || { echo "validator python not found. Set VAL_PY=/full/path/to/val_env/bin/python3"; exit 1; }

echo "Using Ryu: $RYU_BIN"
echo "Using validator Python: $VAL_PY"

PIDS=()
trap 'kill "${PIDS[@]}" 2>/dev/null' EXIT

wait_port() {   # name port
  for _ in $(seq 30); do
    (echo > /dev/tcp/127.0.0.1/"$2") 2>/dev/null && return 0
    sleep 1
  done
  echo "$1 did not start, see $LOGS"
  exit 1
}

sudo -v || exit 1
sudo mn -c >/dev/null 2>&1         # must run before Ryu: it kills running controllers

( cd "$M3_DIR" && PYTHONPATH="$M3_DIR" exec "$RYU_BIN" --observe-links \
    controller/topology_controller.py ryu.app.ofctl_rest ) > "$LOGS/ryu.log" 2>&1 &
PIDS+=($!)
wait_port Ryu 8080

( cd "$HERE" && exec "$VAL_PY" api.py ) > "$LOGS/validator.log" 2>&1 &
PIDS+=($!)
wait_port Validator 5001

cd "$HERE" && sudo env PYTHONPATH="$HERE/Verifier and Testing Module" \
  M1_DIR="$HERE" VAL_PY="$VAL_PY" /usr/bin/python3 backend.py
