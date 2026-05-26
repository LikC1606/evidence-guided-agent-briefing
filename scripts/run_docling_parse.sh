#!/usr/bin/env bash

set -euo pipefail

if [[ $# -lt 2 || $# -gt 4 ]]; then
  echo "Usage: $0 <input_path> <output_dir> [formats] [pipeline]" >&2
  echo "Environment: DOCLING_BIN, DOCLING_FORMATS, DOCLING_PIPELINE, DOCLING_TABLE_MODE, DOCLING_OCR, HF_ENDPOINT" >&2
  exit 1
fi

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

input_path="$1"
output_dir="$2"
formats="${3:-${DOCLING_FORMATS:-md,json}}"
pipeline="${4:-${DOCLING_PIPELINE:-standard}}"
table_mode="${DOCLING_TABLE_MODE:-accurate}"
ocr="${DOCLING_OCR:-auto}"
export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"

if [[ ! -e "$input_path" ]]; then
  echo "Error: input_path does not exist: $input_path" >&2
  exit 1
fi

is_executable_command() {
  command -v "$1" >/dev/null 2>&1
}

find_repo_local_docling() {
  local start_dir="$1"
  local current_dir="$start_dir"

  while [[ "$current_dir" != "/" ]]; do
    if [[ -x "$current_dir/.venv-docling/bin/docling" ]]; then
      printf '%s\n' "$current_dir/.venv-docling/bin/docling"
      return 0
    fi
    current_dir="$(dirname "$current_dir")"
  done

  return 1
}

docling_bin="${DOCLING_BIN:-}"

if [[ -n "$docling_bin" ]]; then
  if ! is_executable_command "$docling_bin"; then
    echo "Error: DOCLING_BIN is set but not executable: $docling_bin" >&2
    exit 1
  fi
elif is_executable_command docling; then
  docling_bin="docling"
elif docling_bin="$(find_repo_local_docling "$PWD")"; then
  :
elif docling_bin="$(find_repo_local_docling "$script_dir")"; then
  :
else
  cat >&2 <<'EOF_HELP'
Error: Docling CLI not found.

Install Docling in a Python 3.10-3.13 environment, then retry. Example:

  uv venv --python 3.11 .venv-docling
  source .venv-docling/bin/activate
  uv pip install -U docling
  docling --version

If Docling is installed under a non-standard command name or path, set:

  DOCLING_BIN=/path/to/docling scripts/run_docling_parse.sh <input_path> <output_dir>

EOF_HELP
  exit 1
fi

mkdir -p "$output_dir"

cmd=("$docling_bin" "$input_path" --output "$output_dir" --pipeline "$pipeline" --table-mode "$table_mode")

IFS=',' read -r -a format_array <<< "$formats"
for format in "${format_array[@]}"; do
  if [[ -n "$format" ]]; then
    cmd+=(--to "$format")
  fi
done

case "$ocr" in
  auto) ;;
  true|on|yes|1) cmd+=(--ocr) ;;
  false|off|no|0) cmd+=(--no-ocr) ;;
  *) echo "Error: DOCLING_OCR must be auto, true, or false; got: $ocr" >&2; exit 1 ;;
esac

printf 'Using Docling: %s\n' "$docling_bin" >&2
printf 'Docling formats: %s; pipeline: %s; table mode: %s; OCR: %s; HF endpoint: %s\n' "$formats" "$pipeline" "$table_mode" "$ocr" "$HF_ENDPOINT" >&2

"${cmd[@]}"
