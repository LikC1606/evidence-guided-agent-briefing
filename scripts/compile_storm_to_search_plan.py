#!/usr/bin/env python3
"""Compile STORM-inspired exploration artifacts into an executable search plan."""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

from compile_project_context_to_storm import build_artifacts as build_project_context_storm_artifacts

BUCKET_PATTERNS = [
    ("direct task match", re.compile(r"direct|task", re.I)),
    ("benchmark or dataset", re.compile(r"benchmark|dataset|data", re.I)),
    ("baseline family", re.compile(r"baseline", re.I)),
    ("method family", re.compile(r"method|approach|model", re.I)),
    ("contradiction or negative evidence", re.compile(r"contradiction|failure|limitation|negative|risk", re.I)),
    ("recency frontier", re.compile(r"recency|recent|frontier|latest", re.I)),
]

DEFAULT_BUCKETS = [
    "direct task match",
    "benchmark or dataset",
    "baseline family",
    "method family",
    "contradiction or negative evidence",
    "recency frontier",
]

PLACEHOLDER_RE = re.compile(r"^<.*>$")
LIST_ITEM_RE = re.compile(r"^(?:[-*+]\s+|\d+[.)]\s+)(?:\[[ xX]\]\s+)?(.+)$")


@dataclass
class StormQuestion:
    bucket: str
    question: str
    source_heading: str


def read_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def is_placeholder(value: str) -> bool:
    value = value.strip()
    return not value or bool(PLACEHOLDER_RE.match(value))


def unique_items(items: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for item in items:
        normalized = re.sub(r"\s+", " ", item).strip()
        if is_placeholder(normalized):
            continue
        key = normalized.casefold()
        if key in seen:
            continue
        seen.add(key)
        unique.append(normalized)
    return unique


def clean_item(line: str) -> str | None:
    line = line.strip()
    match = LIST_ITEM_RE.match(line)
    if not match:
        return None
    item = match.group(1).strip()
    if is_placeholder(item):
        return None
    return item


def clean_table_cell(cell: str) -> str:
    cell = cell.strip()
    cell = re.sub(r"`([^`]+)`", r"\1", cell)
    markdown_link = re.fullmatch(r"\[([^\]]+)\]\(([^)]+)\)", cell)
    if markdown_link:
        return markdown_link.group(1).strip()
    return cell


def clean_seed_value(value: str) -> str:
    value = clean_table_cell(value.strip())
    markdown_link = re.match(r"\[([^\]]+)\]\(([^)]+)\)", value)
    if markdown_link:
        return markdown_link.group(1).strip()
    if ":" in value and not re.match(r"https?://", value, re.I):
        return value.split(":", 1)[0].strip()
    return value


def extract_section_value(text: str, heading_pattern: str) -> str | None:
    in_section = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            heading = stripped.lstrip("#").strip()
            in_section = bool(re.search(heading_pattern, heading, re.I))
            continue
        if not in_section:
            continue
        item = clean_item(stripped)
        candidate = item if item else stripped
        if candidate and not is_placeholder(candidate):
            return candidate
    return None


def parse_task_objective(storm_dir: Path) -> str:
    framing = read_text(storm_dir / "topic_framing.md")
    explicit = extract_section_value(framing, r"task objective|objective|task framing")
    if explicit:
        return re.sub(r"^task\s*:\s*", "", explicit, flags=re.I).strip()
    for line in framing.splitlines():
        match = re.match(r"\s*(?:task|objective)\s*:\s*(.+)$", line, re.I)
        if match and not is_placeholder(match.group(1)):
            return match.group(1).strip()
    return "<one sentence>"


def parse_decision_to_support(storm_dir: Path) -> str:
    for filename in ["topic_framing.md", "storm_report_draft.md"]:
        value = extract_section_value(read_text(storm_dir / filename), r"decision")
        if value:
            return value
    return "<one sentence>"


def bucket_from_heading(heading: str) -> str:
    for bucket, pattern in BUCKET_PATTERNS:
        if pattern.search(heading):
            return bucket
    return "direct task match"


def parse_question_bank(path: Path) -> list[StormQuestion]:
    questions: list[StormQuestion] = []
    current_heading = "Direct task questions"
    for line in read_text(path).splitlines():
        if line.lstrip().startswith("#"):
            current_heading = line.lstrip("#").strip()
            continue
        item = clean_item(line)
        if item:
            questions.append(
                StormQuestion(
                    bucket=bucket_from_heading(current_heading),
                    question=item,
                    source_heading=current_heading,
                )
            )
    return questions


def parse_perspectives(path: Path) -> list[StormQuestion]:
    questions: list[StormQuestion] = []
    current_heading = "Direct task perspective"
    for line in read_text(path).splitlines():
        if line.lstrip().startswith("#"):
            current_heading = line.lstrip("#").strip()
            continue
        item = clean_item(line)
        if item:
            questions.append(
                StormQuestion(
                    bucket=bucket_from_heading(current_heading),
                    question=item,
                    source_heading=current_heading,
                )
            )
    return questions


def parse_source_seeds(path: Path) -> list[str]:
    seeds: list[str] = []
    for line in read_text(path).splitlines():
        stripped = line.strip()
        if stripped.startswith("|"):
            if "---" in stripped or "Source or term" in stripped:
                continue
            cells = [clean_seed_value(cell) for cell in stripped.strip("|").split("|")]
            if cells and not is_placeholder(cells[0]):
                seeds.append(cells[0])
            continue
        item = clean_item(stripped)
        if item:
            seeds.append(clean_seed_value(item))
    return unique_items(seeds)


def parse_limitations(path: Path) -> list[str]:
    return unique_items([item for line in read_text(path).splitlines() if (item := clean_item(line))])


STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "what", "which", "under",
    "after", "before", "give", "idea", "small", "real", "let", "gets", "got",
    "does", "would", "should", "could", "directly", "target", "evidence", "specific",
    "enough", "transfer", "design", "details", "likely", "break", "checks", "keeps",
    "discard", "morning", "sleeping", "eating", "having", "meat", "computers",
    "help", "downstream", "autonomous", "research", "agent", "improve", "while",
    "preserving", "single-gpu", "fixed", "time", "only", "necessary", "interpret",
    "route", "families", "supported", "feasible", "within", "local", "result",
    "pilot", "observation", "override", "generic", "recommendation", "apply", "shows",
}

DOMAIN_TERMS = [
    "autoresearch", "nanogpt", "gpt", "transformer", "language model", "fixed budget",
    "validation loss", "bits per byte", "bpb", "val_bpb", "train.py", "optimizer",
    "architecture", "learning rate", "schedule", "gradient accumulation", "attention",
    "grouped query attention", "sliding window", "throughput", "H100",
]


def compact_query(value: str, max_chars: int = 180, max_terms: int = 12) -> str:
    value = re.sub(r"`([^`]+)`", r"\1", value)
    value = re.sub(r"[^\w\s_.:/+-]+", " ", value)
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9_./+-]{2,}|\d+[A-Za-z0-9_./+-]*", value)
    kept: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        key = token.casefold().strip("._-/+")
        if not key or key in STOPWORDS or len(key) < 3:
            continue
        if key in seen:
            continue
        seen.add(key)
        kept.append(token)
        if len(kept) >= max_terms:
            break
    query = " ".join(kept)
    return re.sub(r"\s+", " ", query).strip()[:max_chars]


def clean_query_terms(question: str) -> str:
    query = question.rstrip("?").strip()
    query = re.sub(r"^(what|which)\s+(papers?|works?|studies|methods?)\s+", "", query, flags=re.I)
    query = re.sub(r"^(what|which|how|why|when|where)\s+", "", query, flags=re.I)
    query = re.sub(r"\b(did|does|do|can|could|would|should|introduced|introduce|compare|against)\b", " ", query, flags=re.I)
    return compact_query(query)


def quote_seed(seed: str) -> str:
    seed = seed.strip()
    if not seed or seed.startswith("<"):
        return ""
    if " " in seed and not seed.startswith('"'):
        return f'"{seed}"'
    return seed


def useful_seed(seed: str) -> bool:
    seed = seed.strip()
    if not seed or seed.startswith("<"):
        return False
    seed_lower = seed.casefold()
    if seed_lower in STOPWORDS:
        return False
    return any(term.casefold() in seed_lower for term in DOMAIN_TERMS)


def build_query(question: str, seeds: list[str]) -> str:
    query = clean_query_terms(question)
    selected_seeds = [seed for seed in seeds if useful_seed(seed)]
    if not selected_seeds:
        selected_seeds = ["autoresearch", "nanoGPT", "val_bpb", "transformer training"]
    seed_terms = " ".join(quote_seed(seed) for seed in selected_seeds[:4])[:100].strip()
    combined = " ".join(part for part in [seed_terms, query] if part).strip()
    if not any(term.casefold() in combined.casefold() for term in ["transformer", "language", "nanogpt", "autoresearch", "validation", "bpb", "optimizer", "attention"]):
        combined = f"transformer language model training {combined}".strip()
    return compact_query(combined, max_chars=180, max_terms=14) if combined else compact_query(question.rstrip("?"))


def build_limitation_query(limitation: str) -> str:
    query = clean_query_terms(limitation)
    combined = " ".join(part for part in ["transformer language model training", query, "failure limitation negative result"] if part)
    return compact_query(combined, max_chars=180, max_terms=14)


def repair_query(query: str, bucket: str, seed_terms: list[str]) -> str:
    cleaned = clean_query_terms(query)
    cleaned = re.sub(r"\b(task|objective|budget|placeholder|fill|improve|question)\b", " ", cleaned, flags=re.I)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    selected_seeds = [seed for seed in seed_terms if useful_seed(seed)] or ["autoresearch", "nanoGPT", "val_bpb", "transformer training"]
    seed_part = " ".join(quote_seed(seed) for seed in selected_seeds[:4])[:100].strip()
    if bucket in {"benchmark or dataset", "direct task match"}:
        suffix = "validation loss benchmark dataset"
    elif bucket == "baseline family":
        suffix = "baseline reference comparison"
    elif bucket == "method family":
        suffix = "method implementation optimizer architecture"
    elif bucket == "contradiction or negative evidence":
        suffix = "failure limitation negative result"
    else:
        suffix = "recent latest frontier"
    parts = [seed_part, cleaned, suffix]
    query = " ".join(part for part in parts if part).strip()
    query = re.sub(r"\s+", " ", query)
    return compact_query(query, max_chars=180, max_terms=14) if query else compact_query(cleaned)


def render_search_plan(
    task_objective: str,
    decision_to_support: str,
    questions: list[StormQuestion],
    seeds: list[str],
    limitations: list[str],
    repair_hints: dict[int, str] | None = None,
) -> str:
    grouped: dict[str, list[StormQuestion]] = {bucket: [] for bucket in DEFAULT_BUCKETS}
    for question in questions:
        grouped.setdefault(question.bucket, []).append(question)

    rounds: list[str] = []
    round_index = 1
    for bucket in DEFAULT_BUCKETS:
        bucket_questions = grouped.get(bucket, [])
        if not bucket_questions:
            continue
        for question in bucket_questions[:4]:
            query = build_query(question.question, seeds)
            if repair_hints and round_index in repair_hints:
                query = repair_query(query, bucket, seeds)
            rounds.append(
                f"### Round {round_index}\n\n"
                f"- Goal: Answer STORM question from `{question.source_heading}`.\n"
                f"- Bucket: {bucket}\n"
                f"- Query: `{query}`\n"
                f"- Source question: {question.question}\n"
                f"- Success signal: find decision-useful papers, benchmarks, or limitations tied to this question.\n"
            )
            round_index += 1

    for limitation in limitations[:6]:
        query = build_limitation_query(limitation)
        rounds.append(
            f"### Round {round_index}\n\n"
            f"- Goal: Probe STORM limitation or missing viewpoint.\n"
            f"- Bucket: contradiction or negative evidence\n"
            f"- Query: `{query}`\n"
            f"- Source question: {limitation}\n"
            f"- Success signal: find failures, caveats, contradictory evidence, or boundary conditions.\n"
        )
        round_index += 1

    if not rounds:
        rounds.append(
            "### Round 1\n\n"
            "- Goal: Fill in STORM question bank before retrieval.\n"
            "- Bucket: direct task match\n"
            "- Query: `<add query after editing storm/question_bank.md>`\n"
            "- Source question: <missing>\n"
            "- Success signal: enough seed papers to begin clustering.\n"
        )

    seed_lines = "\n".join(f"- {seed}" for seed in seeds) if seeds else "- <none captured>"
    limitation_lines = "\n".join(f"- {item}" for item in limitations) if limitations else "- <none captured>"

    return f"""# Search Plan

Generated from STORM-inspired artifacts.

## Task objective

{task_objective}

## Decision to support

{decision_to_support}

## STORM source artifacts

- `storm/topic_framing.md`
- `storm/perspectives.md`
- `storm/question_bank.md`
- `storm/source_seeds.md`
- `storm/storm_limitations.md`

## Search buckets

- direct task match
- benchmark or dataset
- baseline family
- method family
- contradiction or negative evidence
- recency frontier

## Source seeds

{seed_lines}

## STORM limitations to check

{limitation_lines}

## Planned rounds

{chr(10).join(rounds)}
"""


def render_search_log_stub(questions: list[StormQuestion]) -> str:
    return f"""# Search Log

Initialized from STORM-inspired question bank.

## Round 1

- Bucket: <bucket from search_plan.md>
- Query: `<query from search_plan.md>`
- Quality: `not_run`
- Result summary: <fill after retrieval>
- Change for next round: <what changed>
- Why changed: <reason>
- Relevance improved: `unknown`

## STORM compile note

- Questions compiled: {len(questions)}
- Review required: yes
"""


def render_paper_map_stub(seeds: list[str]) -> str:
    seed_lines = "\n".join(f"- {seed}" for seed in seeds) if seeds else "- <none captured>"
    return f"""# Paper Map

Initialized from STORM-inspired source seeds. Seeds are not retained papers until triaged.

## Seed sources and terms

{seed_lines}

## Expected clusters

### Task-match cluster

- <paper>

### Benchmark or dataset cluster

- <paper>

### Baseline cluster

- <paper>

### Method cluster

- <paper>

### Negative evidence or limitation cluster

- <paper>
"""


def has_project_context(task_root: Path) -> bool:
    return (task_root / "project_context.md").exists() or (task_root / "task_context.json").exists()


def project_context_keywords(task_root: Path) -> list[str]:
    texts = [read_text(task_root / "project_context.md")]
    if (task_root / "task_context.json").is_file():
        try:
            texts.append(json.dumps(json.loads(read_text(task_root / "task_context.json")), ensure_ascii=False))
        except json.JSONDecodeError:
            texts.append(read_text(task_root / "task_context.json"))
    joined = " ".join(texts)
    preferred: list[str] = []
    for phrase in [
        "validation loss",
        "fixed budget",
        "fixed-budget",
        "wall-clock",
        "wall clock",
        "OOM",
        "official framework docs",
        "GitHub",
        "tokenizer",
        "evaluator",
    ]:
        if phrase.lower() in joined.lower():
            preferred.append(phrase)
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9_+-]{4,}", joined)
    preferred.extend(token for token in tokens if token.lower() not in STOPWORDS)
    return unique_items(preferred)[:16]


def questions_need_project_context_bootstrap(task_root: Path, questions: list[StormQuestion]) -> bool:
    if not has_project_context(task_root):
        return False
    if not questions:
        return True
    joined_questions = " ".join(question.question for question in questions).lower()
    keywords = [keyword.lower() for keyword in project_context_keywords(task_root)]
    if not keywords:
        return False
    return not any(keyword in joined_questions for keyword in keywords[:8])


def bootstrap_storm_from_project_context(task_root: Path) -> bool:
    if not has_project_context(task_root):
        return False
    outputs = build_project_context_storm_artifacts(task_root)
    for path, content in outputs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    task_root = args.task_root
    storm_dir = task_root / "storm"
    if not storm_dir.is_dir():
        raise SystemExit(f"storm directory not found: {storm_dir}")

    questions = parse_question_bank(storm_dir / "question_bank.md")
    if not questions:
        questions = parse_perspectives(storm_dir / "perspectives.md")
    if questions_need_project_context_bootstrap(task_root, questions) and bootstrap_storm_from_project_context(task_root):
        questions = parse_question_bank(storm_dir / "question_bank.md")
        if not questions:
            questions = parse_perspectives(storm_dir / "perspectives.md")
    seeds = parse_source_seeds(storm_dir / "source_seeds.md")
    limitations = parse_limitations(storm_dir / "storm_limitations.md")
    task_objective = parse_task_objective(storm_dir)
    decision_to_support = parse_decision_to_support(storm_dir)
    repair_hints: dict[int, str] = {}
    quality_path = task_root / "retrieval" / "retrieval_quality_report.json"
    if quality_path.is_file():
        try:
            quality_payload = json.loads(quality_path.read_text(encoding="utf-8"))
            for round_item in quality_payload.get("rounds", []):
                if isinstance(round_item, dict) and round_item.get("status") in {"needs_query_repair", "too_thin"}:
                    round_index = int(round_item.get("round_index", 0))
                    repair_hints[round_index] = str(round_item.get("repair_hint") or "")
        except json.JSONDecodeError:
            repair_hints = {}

    outputs = {
        task_root / "search_plan.md": render_search_plan(
            task_objective,
            decision_to_support,
            questions,
            seeds,
            limitations,
            repair_hints,
        ),
        task_root / "search_log.md": render_search_log_stub(questions),
        task_root / "paper_map.md": render_paper_map_stub(seeds),
    }

    for path, content in outputs.items():
        if path.exists() and not args.overwrite:
            print(f"Skipped existing file: {path}")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        print(f"Wrote: {path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
