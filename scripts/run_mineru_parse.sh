#!/usr/bin/env bash

set -euo pipefail

if [[ $# -lt 2 || $# -gt 4 ]]; then
  echo "Usage: $0 <input_path> <output_dir> [backend] [method]" >&2
  echo "Environment: MINERU_BIN, MINERU_BACKEND, MINERU_METHOD, MINERU_MODEL_SOURCE" >&2
  exit 1
fi

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

input_path="$1"
output_dir="$2"
backend="${3:-${MINERU_BACKEND:-pipeline}}"
method="${4:-${MINERU_METHOD:-auto}}"

if [[ ! -e "$input_path" ]]; then
  echo "Error: input_path does not exist: $input_path" >&2
  exit 1
fi

export MINERU_MODEL_SOURCE="${MINERU_MODEL_SOURCE:-modelscope}"

is_executable_command() {
  command -v "$1" >/dev/null 2>&1
}

find_repo_local_mineru() {
  local start_dir="$1"
  local current_dir="$start_dir"

  while [[ "$current_dir" != "/" ]]; do
    if [[ -x "$current_dir/.venv-mineru/bin/mineru" ]]; then
      printf '%s\n' "$current_dir/.venv-mineru/bin/mineru"
      return 0
    fi
    current_dir="$(dirname "$current_dir")"
  done

  return 1
}

mineru_bin="${MINERU_BIN:-}"

if [[ -n "$mineru_bin" ]]; then
  if ! is_executable_command "$mineru_bin"; then
    echo "Error: MINERU_BIN is set but not executable: $mineru_bin" >&2
    exit 1
  fi
elif is_executable_command mineru; then
  mineru_bin="mineru"
elif mineru_bin="$(find_repo_local_mineru "$PWD")"; then
  :
elif mineru_bin="$(find_repo_local_mineru "$script_dir")"; then
  :
elif is_executable_command magic-pdf; then
  mineru_bin="magic-pdf"
else
  cat >&2 <<'EOF_HELP'
Error: MinerU CLI not found.

Install MinerU in a Python 3.10-3.13 environment, then retry. Example:

  uv venv --python 3.11 .venv-mineru
  source .venv-mineru/bin/activate
  uv pip install -U "mineru[all]"
  mineru --help

If MinerU is installed under a non-standard command name or path, set:

  MINERU_BIN=/path/to/mineru scripts/run_mineru_parse.sh <input_path> <output_dir>

EOF_HELP
  exit 1
fi

mkdir -p "$output_dir"

cmd=("$mineru_bin" -p "$input_path" -o "$output_dir" -b "$backend")

if [[ -n "$method" && "$method" != "default" && "$method" != "none" ]]; then
  cmd+=(-m "$method")
fi

printf 'Using MinerU: %s\n' "$mineru_bin" >&2
printf 'MinerU backend: %s; method: %s; model source: %s\n' "$backend" "${method:-default}" "$MINERU_MODEL_SOURCE" >&2

"${cmd[@]}"
