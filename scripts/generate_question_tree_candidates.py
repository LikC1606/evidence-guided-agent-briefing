#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from pathlib import Path


CANONICAL_BUCKETS = [
    "route",
    "benchmark",
    "metric",
    "baseline",
    "failure_mode",
    "claim_boundary",
]

EMPHASIS_PROFILES = [
    {
        "name": "benchmark and metric completeness emphasis",
        "focus_terms": ["benchmark completeness", "metric completeness", "evaluation coverage"],
        "note_hint": "candidate_1 prioritizes benchmark completeness and metric completeness checks",
    },
    {
        "name": "route, baseline, and failure coverage emphasis",
        "focus_terms": ["route coverage", "baseline coverage", "failure coverage"],
        "note_hint": "candidate_2 prioritizes route coverage, baseline coverage, and failure coverage",
    },
    {
        "name": "claim-boundary, contradiction, and transfer-risk emphasis",
        "focus_terms": ["claim boundary", "contradiction handling", "transfer risk"],
        "note_hint": "candidate_3 prioritizes claim boundary, contradiction handling, and transfer risk review",
    },
]

DEFAULT_QUESTIONS = {
    "route": "Which route or workflow family should be preferred?",
    "benchmark": "Which benchmark or dataset should anchor evaluation?",
    "metric": "Which metric should be primary for downstream decisions?",
    "baseline": "Which baseline family is the required comparison set?",
    "failure_mode": "Which failure modes or brittleness patterns matter most?",
    "claim_boundary": "What claims are supported and where must they stop?",
}

DECISION_TARGETS = {
    "route": "route decision",
    "benchmark": "benchmark decision",
    "metric": "metric decision",
    "baseline": "baseline decision",
    "failure_mode": "failure mode decision",
    "claim_boundary": "claim boundary decision",
}


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def extract_storm_questions(storm_text: str) -> dict[str, str]:
    prompts: dict[str, str] = {}
    current_bucket: str | None = None
    for raw_line in storm_text.splitlines():
        line = raw_line.strip()
        if line.startswith("## "):
            bucket = line[3:].strip().lower()
            current_bucket = bucket if bucket in CANONICAL_BUCKETS else None
            continue
        if current_bucket and "Decision question:" in line:
            prompts[current_bucket] = line.split(":", 1)[1].strip()
    return prompts


def parse_bucket_hints(text: str) -> dict[str, list[str]]:
    hints: dict[str, list[str]] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip().lstrip("-").strip()
        if ":" not in line:
            continue
        bucket, value = line.split(":", 1)
        bucket_key = bucket.strip().lower()
        if bucket_key in CANONICAL_BUCKETS:
            hints.setdefault(bucket_key, []).append(value.strip())
    return hints


def collect_optional_hints(task_root: Path) -> dict[str, list[str]]:
    combined: dict[str, list[str]] = {bucket: [] for bucket in CANONICAL_BUCKETS}
    storm_dir = task_root / "storm"
    for name in ["question_bank.md", "perspectives.md", "topic_framing.md"]:
        text = read_text(storm_dir / name)
        parsed = parse_bucket_hints(text)
        for bucket, values in parsed.items():
            combined[bucket].extend(values)

        generic_lines = [line.strip("- ").strip() for line in text.splitlines() if line.strip()]
        for bucket in CANONICAL_BUCKETS:
            bucket_label = bucket.replace("_", " ")
            matches = [line for line in generic_lines if bucket_label in line.lower()]
            combined[bucket].extend(matches)

    return {bucket: values for bucket, values in combined.items() if values}


def mandatory_value(bucket: str) -> str:
    return "yes" if bucket in {"route", "benchmark", "metric"} else "no"


def sufficiency_rule(bucket: str, candidate_index: int) -> str:
    if candidate_index == 1 and bucket in {"benchmark", "metric"}:
        return "two recent direct sources with benchmark-specific evidence"
    if candidate_index == 2 and bucket in {"route", "baseline", "failure_mode"}:
        return "one direct source plus one contrastive comparison source"
    if candidate_index == 3 and bucket in {"claim_boundary", "failure_mode"}:
        return "one supporting source and one contradiction or transfer-risk source"
    if bucket in {"route", "benchmark", "metric"}:
        return "one recent direct source"
    return "one retained source"


def build_question_text(
    bucket: str,
    storm_prompts: dict[str, str],
    optional_hints: dict[str, list[str]],
    profile: dict[str, str | list[str]],
) -> str:
    base = storm_prompts.get(bucket, DEFAULT_QUESTIONS[bucket])
    hints = optional_hints.get(bucket, [])
    hint_text = f" Include: {hints[0]}" if hints else ""
    focus_terms = ", ".join(profile["focus_terms"][:2])
    return f"{base} [{profile['name']}; focus on {focus_terms}.{hint_text}]"


def render_candidate(
    task_root: Path,
    candidate_index: int,
    storm_prompts: dict[str, str],
    optional_hints: dict[str, list[str]],
) -> str:
    profile = EMPHASIS_PROFILES[(candidate_index - 1) % len(EMPHASIS_PROFILES)]
    lines = [
        f"# Question Tree Candidate {candidate_index}",
        "",
        f"Candidate emphasis: {profile['name']}",
        "",
        "Use this candidate to compare alternative planning emphases before committing downstream retrieval.",
        "Questions here remain schema-valid v2.1 entries for deterministic evaluation.",
        "",
        "## Questions",
        "",
    ]

    for bucket in CANONICAL_BUCKETS:
        lines.extend(
            [
                f"- question_id: q_{bucket}_1",
                f"  bucket: {bucket}",
                f"  decision_target: {DECISION_TARGETS[bucket]}",
                f"  question_text: {build_question_text(bucket, storm_prompts, optional_hints, profile)}",
                f"  must_answer_for_downstream: {mandatory_value(bucket)}",
                f"  evidence_sufficiency_rule: {sufficiency_rule(bucket, candidate_index)}",
                f"  notes: {profile['note_hint']}; optional inputs read from storm context when present",
            ]
        )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate deterministic multi-draft v2.1 question-tree candidates.")
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--num-candidates", type=int, default=3)
    parser.add_argument("--deterministic-seed", default=None)
    args = parser.parse_args()

    task_root = args.task_root
    if not task_root.is_dir():
        raise SystemExit(f"task_root not found: {task_root}")
    if args.num_candidates < 1:
        raise SystemExit("--num-candidates must be >= 1")

    storm_prompts = extract_storm_questions(read_text(task_root / "storm" / "question_tree.md"))
    optional_hints = collect_optional_hints(task_root)

    output_dir = task_root / "question_tree_candidates"
    output_dir.mkdir(parents=True, exist_ok=True)
    for stale_path in sorted(output_dir.glob("candidate_*.md")):
        stale_path.unlink()

    candidate_paths: list[str] = []
    for index in range(1, args.num_candidates + 1):
        output_path = output_dir / f"candidate_{index}.md"
        output_path.write_text(
            render_candidate(task_root, index, storm_prompts, optional_hints),
            encoding="utf-8",
        )
        candidate_paths.append(str(output_path))

    print(json.dumps({"status": "ok", "candidate_count": args.num_candidates, "candidates": candidate_paths}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
