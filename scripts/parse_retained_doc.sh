#!/usr/bin/env bash

set -euo pipefail

if [[ $# -lt 2 || $# -gt 3 ]]; then
  echo "Usage: $0 <input_path> <output_dir> [parser]" >&2
  echo "Parser: auto|mineru|docling|both" >&2
  echo "Environment: LITBOOT_PARSER, LITBOOT_COMPARE, MINERU_BACKEND, MINERU_METHOD, DOCLING_FORMATS, DOCLING_PIPELINE" >&2
  exit 1
fi

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
input_path="$1"
output_dir="$2"
parser="${3:-${LITBOOT_PARSER:-auto}}"
compare_mode="${LITBOOT_COMPARE:-auto}"

if [[ ! -e "$input_path" ]]; then
  echo "Error: input_path does not exist: $input_path" >&2
  exit 1
fi

extension="${input_path##*.}"
extension="$(printf '%s' "$extension" | tr '[:upper:]' '[:lower:]')"

choose_auto_parser() {
  case "$extension" in
    pdf|png|jpg|jpeg|tif|tiff|bmp|webp)
      printf '%s\n' "mineru"
      ;;
    html|htm|md|markdown|adoc|asciidoc|tex|latex|csv|xml|json|docx|pptx|xlsx|wav|mp3|mp4|m4a|vtt)
      printf '%s\n' "docling"
      ;;
    *)
      printf '%s\n' "docling"
      ;;
  esac
}

run_mineru() {
  local target_dir="$output_dir/mineru"
  "$script_dir/run_mineru_parse.sh" "$input_path" "$target_dir" "${MINERU_BACKEND:-pipeline}" "${MINERU_METHOD:-auto}"
}

run_docling() {
  local target_dir="$output_dir/docling"
  "$script_dir/run_docling_parse.sh" "$input_path" "$target_dir" "${DOCLING_FORMATS:-md,json}" "${DOCLING_PIPELINE:-standard}"
}

write_comparison_if_needed() {
  case "$compare_mode" in
    always) ;;
    auto)
      if [[ ! -d "$output_dir/mineru" || ! -d "$output_dir/docling" ]]; then
        return 0
      fi
      ;;
    never|false|no|0)
      return 0
      ;;
    *)
      echo "Error: LITBOOT_COMPARE must be auto, always, or never; got: $compare_mode" >&2
      exit 1
      ;;
  esac

  if [[ -x "$script_dir/compare_parser_outputs.sh" ]]; then
    "$script_dir/compare_parser_outputs.sh" "$output_dir" > "$output_dir/parser_comparison.md"
    echo "Wrote parser comparison: $output_dir/parser_comparison.md" >&2
  fi
}

write_manifest_if_possible() {
  if [[ -x "$script_dir/write_parser_manifest.py" ]]; then
    "$script_dir/write_parser_manifest.py" "$output_dir" "$input_path" "$parser" "$compare_mode" >&2
  fi
}

mkdir -p "$output_dir"

case "$parser" in
  mineru)
    run_mineru
    ;;
  docling)
    run_docling
    ;;
  both)
    mineru_status=0
    docling_status=0
    run_mineru || mineru_status=$?
    run_docling || docling_status=$?
    if [[ "$mineru_status" -ne 0 || "$docling_status" -ne 0 ]]; then
      echo "Error: parser failure(s): mineru=$mineru_status docling=$docling_status" >&2
      exit 1
    fi
    ;;
  auto)
    selected_parser="$(choose_auto_parser)"
    echo "Auto-selected parser: $selected_parser" >&2
    if [[ "$selected_parser" == "mineru" ]]; then
      if ! run_mineru; then
        echo "MinerU failed in auto mode; trying Docling fallback." >&2
        run_docling
      fi
    else
      if ! run_docling; then
        echo "Docling failed in auto mode; trying MinerU fallback." >&2
        run_mineru
      fi
    fi
    ;;
  *)
    echo "Error: unsupported parser: $parser" >&2
    echo "Parser must be one of: auto, mineru, docling, both" >&2
    exit 1
    ;;
esac

write_comparison_if_needed
write_manifest_if_possible
