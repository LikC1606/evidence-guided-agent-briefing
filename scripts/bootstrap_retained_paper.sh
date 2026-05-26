#!/usr/bin/env bash

set -euo pipefail

if [[ $# -lt 3 || $# -gt 8 ]]; then
  echo "Usage: $0 <task_slug> <paper_id> <source_doc_path> [citation] [base_dir] [parser] [backend] [method]" >&2
  exit 1
fi

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

task_slug="$1"
paper_id="$2"
source_doc_path="$3"
citation="${4:-<url or bib entry>}"
base_dir="${5:-literature/task-bootstrap}"
parser="${6:-${LITBOOT_PARSER:-auto}}"
backend="${7:-${MINERU_BACKEND:-pipeline}}"
method="${8:-${MINERU_METHOD:-auto}}"

if [[ ! -f "$source_doc_path" ]]; then
  echo "Error: source_doc_path does not exist: $source_doc_path" >&2
  exit 1
fi

if [[ ! "$paper_id" =~ ^[A-Za-z0-9._-]+$ ]]; then
  echo "Error: paper_id must use letters, digits, dot, underscore, or hyphen only." >&2
  exit 1
fi

"$script_dir/init_task_bootstrap.sh" "$task_slug" "$base_dir"

task_root="${base_dir%/}/${task_slug}"
source_docs_dir="$task_root/source_docs"
parsed_doc_dir="$task_root/parsed_docs/$paper_id"
paper_notes_dir="$task_root/paper_notes"

mkdir -p "$source_docs_dir"

source_basename="$(basename "$source_doc_path")"
managed_source_path="$source_docs_dir/$source_basename"

if [[ ! -e "$managed_source_path" ]]; then
  cp "$source_doc_path" "$managed_source_path"
fi

MINERU_BACKEND="$backend" MINERU_METHOD="$method" "$script_dir/parse_retained_doc.sh" "$managed_source_path" "$parsed_doc_dir" "$parser"
comparison_path="$parsed_doc_dir/parser_comparison.md"
manifest_path="$parsed_doc_dir/parser_manifest.json"
"$script_dir/generate_paper_note_draft.sh" "$paper_id" "$parsed_doc_dir" "$paper_notes_dir" "$citation"

echo "Bootstrapped retained paper:"
echo "- task root: $task_root"
echo "- source doc: $managed_source_path"
echo "- parsed doc dir: $parsed_doc_dir"
echo "- parser: $parser"
echo "- mineru backend: $backend"
echo "- mineru method: $method"
if [[ -f "$comparison_path" ]]; then
  echo "- parser comparison: $comparison_path"
fi
if [[ -f "$manifest_path" ]]; then
  echo "- parser manifest: $manifest_path"
fi
echo "- paper note: $paper_notes_dir/$paper_id.md"
