#!/usr/bin/env bash
# Starts Ryu (Member 3), the validator (Member 2) and the backend. Ctrl+C stops all.

# ===== EDIT THESE =====
BASE="$HOME/IBN_Project"
M1_DIR="$BASE/member1"
VAL_PY="$BASE/val_env/bin/python3"
M2_DIR="$BASE/member2"
M2_CMD="$VAL_PY api.py"                 # Member 2's server is api.py
M3_DIR="$BASE/member3"                  # Member 3's folder on Ubuntu
RYU="$BASE/ryu_env/bin/ryu-manager"     # full path to ryu-manager in ryu_env
# ======================

HERE="$(cd "$(dirname "$0")" && pwd)"
LOGS="$HERE/logs"; mkdir -p "$LOGS"
PIDS=()
trap 'kill "${PIDS[@]}" 2>/dev/null' EXIT

wait_port() {   # name port
  for _ in $(seq 30); do
    (echo > /dev/tcp/127.0.0.1/"$2") 2>/dev/null && return 0
    sleep 1
  done
  echo "$1 did not start, see $LOGS"; exit 1
}

sudo -v || exit 1
sudo mn -c >/dev/null 2>&1         # must run before Ryu: it kills running controllers

( cd "$M3_DIR" && PYTHONPATH="$M3_DIR" exec $RYU --observe-links \
    controller/topology_controller.py ryu.app.ofctl_rest ) > "$LOGS/ryu.log" 2>&1 &
PIDS+=($!)
wait_port Ryu 8080

( cd "$M2_DIR" && exec $M2_CMD ) > "$LOGS/validator.log" 2>&1 &
PIDS+=($!)
wait_port Validator 5001

cd "$HERE" && sudo env PYTHONPATH="$HERE" M1_DIR="$M1_DIR" VAL_PY="$VAL_PY" /usr/bin/python3 backend.py
