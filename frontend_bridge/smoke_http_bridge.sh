#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
skill_root="$(cd "$script_dir/.." && pwd)"

venv_dir="${LITERATURE_BRIDGE_VENV:-$script_dir/.venv}"
if [[ -x "$venv_dir/bin/python" ]]; then
  python_cmd="$venv_dir/bin/python"
else
  python_cmd="${PYTHON:-python3}"
fi

if ! "$python_cmd" - <<'PY' >/dev/null 2>&1
import fastapi, uvicorn
PY
then
  echo "SKIP: fastapi/uvicorn are not installed for $python_cmd. Run: frontend_bridge/setup_bridge_venv.sh" >&2
  "$python_cmd" "$script_dir/literature_http_bridge.py" --self-test
  exit 0
fi

if ! command -v curl >/dev/null 2>&1; then
  echo "ERROR: curl is required for HTTP smoke" >&2
  exit 1
fi

work_dir="$(mktemp -d /tmp/lit-http-bridge-smoke.XXXXXX)"
run_dir="$work_dir/run"
quests_root="$work_dir/DeepScientist/quests"
quest_root="$quests_root/http-smoke"
env_file="$work_dir/literature_bridge.env"

cleanup() {
  "$script_dir/stop_literature_bridge.sh" "$env_file" >/dev/null 2>&1 || true
}
trap cleanup EXIT

"$python_cmd" "$skill_root/scripts/start_deepscientist_literature_quest.py" \
  --quest-root "$quest_root" \
  --quest-id http-smoke \
  --objective "Validate literature HTTP bridge" \
  --decision "Check health, list, and safety rejection over HTTP" \
  --profile minimal \
  --register \
  --overwrite >/dev/null

cat > "$env_file" <<ENV
LITERATURE_BRIDGE_ALLOWED_ROOTS=$quests_root
LITERATURE_BRIDGE_TIMEOUT=120
LITERATURE_BRIDGE_HOST=127.0.0.1
LITERATURE_BRIDGE_PORT=8876
LITERATURE_BRIDGE_RUN_DIR=$run_dir
ENV

LITERATURE_BRIDGE_VENV="$venv_dir" "$script_dir/start_literature_bridge.sh" "$env_file" >/dev/null

base_url="http://127.0.0.1:8876"
for _ in $(seq 1 30); do
  if curl -fsS "$base_url/health" >/dev/null 2>&1; then
    break
  fi
  sleep 0.2
done

health_json="$work_dir/health.json"
list_json="$work_dir/list.json"
blocked_json="$work_dir/blocked.json"

curl -fsS "$base_url/health" > "$health_json"
curl -fsS \
  -X POST "$base_url/api/evidence-guided-agent-briefing" \
  -H 'content-type: application/json' \
  -d "{\"command\":\"list\",\"args\":[\"$quest_root\",\"--refresh\"]}" \
  > "$list_json"
curl -fsS \
  -X POST "$base_url/api/evidence-guided-agent-briefing" \
  -H 'content-type: application/json' \
  -d '{"command":"list","args":["/etc"]}' \
  > "$blocked_json"

"$python_cmd" - <<'PY' "$health_json" "$list_json" "$blocked_json" "$quest_root"
import json, sys
health=json.load(open(sys.argv[1], encoding='utf-8'))
listing=json.load(open(sys.argv[2], encoding='utf-8'))
blocked=json.load(open(sys.argv[3], encoding='utf-8'))
quest_root=sys.argv[4]
assert health['status'] == 'ok', health
assert listing['status'] == 'ok', listing
assert listing['payload']['index']['aggregate']['task_count'] == 1, listing['payload']['index']['aggregate']
assert listing['quest_root'] == quest_root, listing['quest_root']
assert blocked['status'] == 'error', blocked
assert 'outside allowed roots' in blocked['error'], blocked
print('HTTP_BRIDGE_SMOKE_OK')
print('QUEST_ROOT', quest_root)
print('PREVIEW_INDEX', listing['payload']['index_path'])
PY
