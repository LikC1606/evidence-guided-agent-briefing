#!/usr/bin/env bash

set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 <parsed_doc_dir>" >&2
  echo "Expected layout: <parsed_doc_dir>/{mineru,docling}/" >&2
  exit 1
fi

parsed_doc_dir="$1"

if [[ ! -d "$parsed_doc_dir" ]]; then
  echo "Error: parsed_doc_dir does not exist: $parsed_doc_dir" >&2
  exit 1
fi

summarize_parser() {
  local parser_name="$1"
  local parser_dir="$parsed_doc_dir/$parser_name"

  if [[ ! -d "$parser_dir" ]]; then
    printf '| `%s` | missing | 0 | 0 | 0 | 0 | 0 | 0 | 0 |\n' "$parser_name"
    return 0
  fi

  local md_files json_files image_files pdf_files total_files total_bytes primary_md heading_count table_line_count code_fence_count line_count

  total_files="$(find "$parser_dir" -type f | wc -l | tr -d ' ')"
  total_bytes="$(du -sb "$parser_dir" | awk '{print $1}')"
  md_files="$(find "$parser_dir" -type f \( -iname '*.md' -o -iname '*.mmd' -o -iname '*.txt' \) | wc -l | tr -d ' ')"
  json_files="$(find "$parser_dir" -type f -iname '*.json' | wc -l | tr -d ' ')"
  image_files="$(find "$parser_dir" -type f \( -iname '*.png' -o -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.webp' \) | wc -l | tr -d ' ')"
  pdf_files="$(find "$parser_dir" -type f -iname '*.pdf' | wc -l | tr -d ' ')"
  primary_md="$(find "$parser_dir" -type f \( -iname '*.md' -o -iname '*.mmd' -o -iname '*.txt' \) | sort | head -n 1)"

  if [[ -n "$primary_md" ]]; then
    line_count="$(wc -l < "$primary_md" | tr -d ' ')"
    heading_count="$(grep -Ec '^[[:space:]]*#+' "$primary_md" || true)"
    table_line_count="$(grep -Ec '^[[:space:]]*\|' "$primary_md" || true)"
    code_fence_count="$(grep -Ec '^```' "$primary_md" || true)"
  else
    line_count=0
    heading_count=0
    table_line_count=0
    code_fence_count=0
  fi

  printf '| `%s` | present | %s | %s | %s | %s | %s | %s | %s | %s |\n' \
    "$parser_name" "$total_files" "$md_files" "$json_files" "$image_files" "$pdf_files" "$line_count" "$heading_count" "$table_line_count"
}

printf '# Parser Output Comparison\n\n'
printf -- '- Parsed doc dir: `%s`\n\n' "$parsed_doc_dir"
printf '| Parser | Status | Files | Markdown/Text | JSON | Images | PDFs | Primary Lines | Headings | Table Lines |\n'
printf '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n'
summarize_parser mineru
summarize_parser docling

printf '\n## Primary Markdown Files\n\n'
for parser_name in mineru docling; do
  parser_dir="$parsed_doc_dir/$parser_name"
  if [[ -d "$parser_dir" ]]; then
    primary_md="$(find "$parser_dir" -type f \( -iname '*.md' -o -iname '*.mmd' -o -iname '*.txt' \) | sort | head -n 1)"
    if [[ -n "$primary_md" ]]; then
      relative_path="${primary_md#"$parsed_doc_dir"/}"
      printf -- '- `%s`: `%s`\n' "$parser_name" "$relative_path"
    fi
  fi
done

printf '\n## Heading Preview\n\n'
for parser_name in mineru docling; do
  parser_dir="$parsed_doc_dir/$parser_name"
  primary_md=""
  if [[ -d "$parser_dir" ]]; then
    primary_md="$(find "$parser_dir" -type f \( -iname '*.md' -o -iname '*.mmd' -o -iname '*.txt' \) | sort | head -n 1)"
  fi
  printf '### %s\n\n' "$parser_name"
  if [[ -n "$primary_md" ]]; then
    grep -E '^[[:space:]]*#+' "$primary_md" | sed -n '1,20p' | sed 's/^/- /'
  else
    printf -- '- <no primary markdown>\n'
  fi
  printf '\n'
done
