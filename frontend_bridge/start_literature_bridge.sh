#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
env_file="${1:-$script_dir/literature_bridge.env}"
if [[ -f "$env_file" ]]; then
  # shellcheck disable=SC1090
  source "$env_file"
elif [[ -f "$script_dir/literature_bridge.env.example" ]]; then
  # shellcheck disable=SC1090
  source "$script_dir/literature_bridge.env.example"
fi

: "${LITERATURE_BRIDGE_ALLOWED_ROOTS:=/path/to/quests}"
: "${LITERATURE_BRIDGE_TIMEOUT:=120}"
: "${LITERATURE_BRIDGE_HOST:=127.0.0.1}"
: "${LITERATURE_BRIDGE_PORT:=8765}"
: "${LITERATURE_BRIDGE_RUN_DIR:=/tmp/evidence-guided-agent-briefing-bridge}"
: "${LITERATURE_BRIDGE_VENV:=$script_dir/.venv}"

if [[ -x "$LITERATURE_BRIDGE_VENV/bin/python" ]]; then
  python_cmd="$LITERATURE_BRIDGE_VENV/bin/python"
else
  python_cmd="${PYTHON:-python3}"
fi

mkdir -p "$LITERATURE_BRIDGE_RUN_DIR"
pid_file="$LITERATURE_BRIDGE_RUN_DIR/literature_bridge.pid"
log_file="$LITERATURE_BRIDGE_RUN_DIR/literature_bridge.log"

if [[ -f "$pid_file" ]]; then
  old_pid="$(cat "$pid_file")"
  if [[ -n "$old_pid" ]] && kill -0 "$old_pid" 2>/dev/null; then
    echo "Bridge already running: pid=$old_pid log=$log_file"
    exit 0
  fi
  rm -f "$pid_file"
fi

export LITERATURE_BRIDGE_ALLOWED_ROOTS
export LITERATURE_BRIDGE_TIMEOUT

"$python_cmd" "$script_dir/literature_http_bridge.py" \
  --host "$LITERATURE_BRIDGE_HOST" \
  --port "$LITERATURE_BRIDGE_PORT" \
  >"$log_file" 2>&1 &

pid="$!"
printf '%s\n' "$pid" >"$pid_file"
sleep 1

if ! kill -0 "$pid" 2>/dev/null; then
  echo "Bridge failed to start. Log: $log_file" >&2
  tail -50 "$log_file" >&2 || true
  rm -f "$pid_file"
  exit 1
fi

echo "Bridge started: pid=$pid url=http://$LITERATURE_BRIDGE_HOST:$LITERATURE_BRIDGE_PORT/api/evidence-guided-agent-briefing"
echo "Log: $log_file"
echo "PID: $pid_file"
