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

: "${LITERATURE_BRIDGE_RUN_DIR:=/tmp/evidence-guided-agent-briefing-bridge}"
pid_file="$LITERATURE_BRIDGE_RUN_DIR/literature_bridge.pid"

if [[ ! -f "$pid_file" ]]; then
  echo "Bridge is not running: missing $pid_file"
  exit 0
fi

pid="$(cat "$pid_file")"
if [[ -z "$pid" ]] || ! kill -0 "$pid" 2>/dev/null; then
  echo "Bridge is not running: stale pid=$pid"
  rm -f "$pid_file"
  exit 0
fi

kill "$pid" 2>/dev/null || true
for _ in $(seq 1 20); do
  if ! kill -0 "$pid" 2>/dev/null; then
    rm -f "$pid_file"
    echo "Bridge stopped: pid=$pid"
    exit 0
  fi
  sleep 0.2
done

kill -9 "$pid" 2>/dev/null || true
rm -f "$pid_file"
echo "Bridge force-stopped: pid=$pid"
