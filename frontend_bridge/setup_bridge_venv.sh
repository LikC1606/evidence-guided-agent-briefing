#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
venv_dir="${LITERATURE_BRIDGE_VENV:-$script_dir/.venv}"
python_bin="${PYTHON:-python3}"

if [[ ! -d "$venv_dir" ]]; then
  if "$python_bin" -m venv "$venv_dir" 2>/tmp/literature_bridge_venv.err; then
    true
  elif command -v uv >/dev/null 2>&1; then
    echo "python -m venv failed; falling back to uv venv" >&2
    rm -rf "$venv_dir"
    uv venv --python "$python_bin" "$venv_dir"
  else
    cat /tmp/literature_bridge_venv.err >&2 || true
    echo "Failed to create venv. Install python3-venv or install uv." >&2
    exit 1
  fi
fi

if "$venv_dir/bin/python" -m pip --version >/dev/null 2>&1; then
  "$venv_dir/bin/python" -m pip install --upgrade pip
  "$venv_dir/bin/python" -m pip install -r "$script_dir/requirements.txt"
elif command -v uv >/dev/null 2>&1; then
  uv pip install --python "$venv_dir/bin/python" -r "$script_dir/requirements.txt"
else
  echo "pip is unavailable in venv and uv is not installed." >&2
  exit 1
fi
"$venv_dir/bin/python" "$script_dir/literature_http_bridge.py" --self-test

echo "Bridge venv ready: $venv_dir"
echo "Python: $venv_dir/bin/python"
