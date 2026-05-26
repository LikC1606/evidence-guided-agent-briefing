#!/usr/bin/env bash

set -euo pipefail

if [[ $# -lt 3 || $# -gt 4 ]]; then
  echo "Usage: $0 <paper_id> <parsed_doc_dir> <paper_notes_dir> [citation]" >&2
  exit 1
fi

paper_id="$1"
parsed_doc_dir="$2"
paper_notes_dir="$3"
citation="${4:-<url or bib entry>}"

if [[ ! -d "$parsed_doc_dir" ]]; then
  echo "Error: parsed_doc_dir does not exist: $parsed_doc_dir" >&2
  exit 1
fi

mkdir -p "$paper_notes_dir"
note_path="${paper_notes_dir%/}/${paper_id}.md"

if [[ -e "$note_path" ]]; then
  echo "Error: note already exists: $note_path" >&2
  exit 1
fi

primary_text_file=""
for candidate_root in "$parsed_doc_dir/mineru" "$parsed_doc_dir/docling" "$parsed_doc_dir"; do
  if [[ -d "$candidate_root" ]]; then
    primary_text_file="$(
      find "$candidate_root" -type f \( -iname '*.md' -o -iname '*.mmd' -o -iname '*.txt' \) | sort | head -n 1
    )"
    if [[ -n "$primary_text_file" ]]; then
      break
    fi
  fi
done

parser_outputs=""
for parser_dir in mineru docling; do
  if [[ -d "$parsed_doc_dir/$parser_dir" ]]; then
    parser_outputs+="- \`$parser_dir\`"$'\n'
  fi
done

comparison_file="$parsed_doc_dir/parser_comparison.md"
manifest_file="$parsed_doc_dir/parser_manifest.json"
comparison_entry="- <not generated>"
manifest_entry="- <not generated>"
if [[ -f "$comparison_file" ]]; then
  comparison_entry="- \`$comparison_file\`"
fi
if [[ -f "$manifest_file" ]]; then
  manifest_entry="- \`$manifest_file\`"
fi

if [[ -z "$parser_outputs" ]]; then
  parser_outputs="- <unknown parser layout>"$'\n'
fi

if [[ -z "$primary_text_file" ]]; then
  echo "Error: no markdown or text file found under: $parsed_doc_dir" >&2
  exit 1
fi

title="$(
  awk '
    /^[[:space:]]*#+[[:space:]]+/ {
      sub(/^[[:space:]]*#+[[:space:]]+/, "", $0)
      print
      exit
    }
  ' "$primary_text_file"
)"

if [[ -z "$title" ]]; then
  title="$paper_id"
fi

heading_preview="$(
  awk '
    /^[[:space:]]*#+[[:space:]]+/ {
      line=$0
      sub(/^[[:space:]]*#+[[:space:]]+/, "", line)
      if (line != "") {
        print "- " line
        count++
        if (count >= 12) exit
      }
    }
  ' "$primary_text_file"
)"

parsed_file_list=""
while IFS= read -r parsed_file; do
  relative_path="${parsed_file#"$parsed_doc_dir"/}"
  if [[ "$relative_path" == "$parsed_file" ]]; then
    relative_path="$(basename "$parsed_file")"
  fi
  parsed_file_list+="- \`$relative_path\`"$'\n'
done < <(find "$parsed_doc_dir" -type f | sort)

if [[ -z "$parsed_file_list" ]]; then
  parsed_file_list="- `<no parsed files listed>`"
fi

if [[ -z "$heading_preview" ]]; then
  heading_preview="- <inspect the parsed output manually and add relevant sections>"
fi

extract_section_excerpt() {
  local label="$1"
  local pattern="$2"
  local max_lines="${3:-12}"

  awk -v pattern="$pattern" -v max_lines="$max_lines" '
    BEGIN {
      IGNORECASE = 1
      in_section = 0
      count = 0
      section_heading = ""
    }

    /^[[:space:]]*#+[[:space:]]+/ {
      heading = $0
      sub(/^[[:space:]]*#+[[:space:]]+/, "", heading)
      heading_lc = tolower(heading)

      if (in_section == 1) {
        exit
      }

      if (heading_lc ~ pattern) {
        in_section = 1
        section_heading = heading
        next
      }
    }

    in_section == 1 {
      line = $0
      sub(/[[:space:]]+$/, "", line)

      if (line == "") {
        if (count > 0) {
          print ""
          count++
        }
      } else {
        print line
        count++
      }

      if (count >= max_lines) {
        exit
      }
    }
  ' "$primary_text_file"
}

build_excerpt_block() {
  local label="$1"
  local pattern="$2"
  local excerpt

  excerpt="$(extract_section_excerpt "$label" "$pattern")"
  if [[ -z "$excerpt" ]]; then
    return 0
  fi

  printf '### %s\n\n' "$label"
  printf '> Unverified parsed excerpt. Check against the source document before using.\n\n'
  printf '```\n%s\n```\n\n' "$excerpt"
}

excerpt_block="$(
  {
    build_excerpt_block "Abstract Candidate" "abstract|summary"
    build_excerpt_block "Method Candidate" "method|approach|model"
    build_excerpt_block "Experiments Candidate" "experiment|evaluation|results"
    build_excerpt_block "Limitations Candidate" "limitation|limitations|discussion|threats"
  }
)"

if [[ -z "$excerpt_block" ]]; then
  excerpt_block='- <no candidate sections auto-extracted; inspect the parsed output manually>'
fi

cat >"$note_path" <<EOF
# $title

- Citation: $citation
- Role: \`baseline|comparison|inspiration|negative-evidence|low-priority\`
- Task relevance: <1-3 lines>
- Parsed source dir: \`$parsed_doc_dir\`
- Parser outputs:
$parser_outputs- Parser manifest:
$manifest_entry
- Parser comparison:
$comparison_entry
- Primary parsed text: \`$primary_text_file\`

## Parsed evidence sources

$parsed_file_list

## Suggested sections to inspect

$heading_preview

## Evidence card extraction scaffold

Use this section to normalize the paper into one later \`evidence_cards/*.md\` record.
Do not finalize these fields until verified against the source document.

- \`paper_id\`: $paper_id
- \`citation\`: $citation
- \`question_ids\`: \`[q_route_1]\`
- \`primary_bucket\`: \`route|benchmark|metric|baseline|failure_mode|claim_boundary\`
- \`secondary_buckets\`: \`[optional_bucket]\`
- \`question\`: <which concrete review question does this paper answer?>
- \`core_finding\`: <short faithful finding tied to the source>
- \`benchmark\`: <dataset / task / benchmark context>
- \`metric\`: <metric supporting the finding>
- \`route_implication\`: <how this changes route choice>
- \`failure_implication\`: <failure mode, caveat, or negative evidence>
- \`claim_implication\`: <what claim is supported or restricted>
- \`supports_claims\`: \`[normalized_claim_key]\`
- \`contradicts_claims\`: \`[normalized_claim_key]\`
- \`benchmark_match_level\`: \`direct|partial|indirect|mismatch\`
- \`metric_match_level\`: \`direct|partial|indirect|mismatch\`
- \`transfer_risk\`: \`low|medium|high\` with <short reason>
- \`recency_flag\`: \`recent|stale|unknown\`
- \`source_type\`: \`method_paper|benchmark_paper|negative_result|survey|other\`
- \`confidence\`: \`low|medium|high\`

## Candidate parsed excerpts

$excerpt_block

## Method summary

<brief factual summary verified against the source document>

## Evidence of effectiveness

<verified evidence>

## Strengths

- <point>

## Weaknesses

- <point>

## Assumptions

- <point>

## Transfer risk

- <point>

## Notes for current task

<how this should affect decisions>

## Card-ready evidence snippets

- Core finding sentence: <copy one verified sentence or paraphrase>
- Benchmark and metric sentence: <copy one verified sentence or paraphrase>
- Limitation / failure sentence: <copy one verified sentence or paraphrase>

## Verification checklist

- [ ] checked title, abstract, and method against the original document
- [ ] checked key tables or metrics against the original document
- [ ] checked any critical formula or appendix claim against the original document
EOF

echo "Generated paper note draft: $note_path"
