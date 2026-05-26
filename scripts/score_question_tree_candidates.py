#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


SCORING_DIMENSIONS = [
    "coverage",
    "specificity",
    "non_redundancy",
    "downstream_readiness",
    "claim_discipline",
]

CANONICAL_BUCKETS = [
    "route",
    "benchmark",
    "metric",
    "baseline",
    "failure_mode",
    "claim_boundary",
]

MANDATORY_BUCKETS = {"route", "benchmark", "metric"}
REQUIRED_FIELDS = [
    "question_id",
    "bucket",
    "decision_target",
    "question_text",
    "must_answer_for_downstream",
    "evidence_sufficiency_rule",
    "notes",
]
WORD_RE = re.compile(r"[a-z0-9_\-]+")


class CandidateValidationError(ValueError):
    pass


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def extract_candidate_id(path: Path) -> str:
    return path.stem


def parse_summary_section(text: str) -> tuple[list[str], dict[str, str]]:
    merge_hints: list[str] = []
    bucket_strengths: dict[str, str] = {}
    current_key: str | None = None
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped == "## Questions":
            break
        if stripped.startswith("- merge_hints:"):
            value = stripped.split(":", 1)[1].strip()
            if value:
                merge_hints.append(value)
            current_key = "merge_hints"
            continue
        if stripped.startswith("- bucket_strengths:"):
            current_key = "bucket_strengths"
            continue
        if current_key == "merge_hints" and stripped.startswith("- "):
            merge_hints.append(stripped[2:].strip())
            continue
        if current_key == "bucket_strengths" and stripped.startswith("- ") and ":" in stripped:
            bucket, value = stripped[2:].split(":", 1)
            bucket_strengths[bucket.strip()] = value.strip()
    return merge_hints, bucket_strengths


def parse_questions(text: str) -> list[dict[str, str]]:
    questions: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    in_questions = False
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped == "## Questions":
            in_questions = True
            continue
        if not in_questions:
            continue
        if stripped.startswith("- question_id:"):
            if current:
                questions.append(current)
            current = {"question_id": stripped.split(":", 1)[1].strip()}
            continue
        if current and ":" in stripped:
            key, value = stripped.split(":", 1)
            current[key.strip()] = value.strip()
    if current:
        questions.append(current)
    return questions


def tokenize(text: str) -> list[str]:
    return WORD_RE.findall(text.lower())


def validate_questions(questions: list[dict[str, str]], path: Path) -> None:
    if not questions:
        raise CandidateValidationError(f"{path.name}: candidate contains no parsed questions")
    for index, question in enumerate(questions, start=1):
        for field in REQUIRED_FIELDS:
            if not question.get(field, "").strip():
                raise CandidateValidationError(
                    f"{path.name}: missing required field '{field}' in question {index}"
                )
        bucket = question["bucket"]
        if bucket not in CANONICAL_BUCKETS:
            raise CandidateValidationError(
                f"{path.name}: invalid bucket '{bucket}' in question {index}"
            )


def score_coverage(questions: list[dict[str, str]]) -> int:
    buckets = {question["bucket"] for question in questions}
    base = len(buckets) * 2
    if all(bucket in buckets for bucket in CANONICAL_BUCKETS):
        base += 4
    return min(base, 18)


def score_specificity(questions: list[dict[str, str]]) -> int:
    strong_terms = {
        "benchmark-specific",
        "contrastive",
        "contradiction",
        "transfer-risk",
        "workflow",
        "threshold",
        "multilingual",
        "coverage",
        "comparison",
        "deployment",
        "robustness",
    }
    score = 0
    for question in questions:
        text = " ".join(
            [
                question["question_text"],
                question["evidence_sufficiency_rule"],
                question["notes"],
            ]
        )
        tokens = set(tokenize(text))
        word_count = len(tokenize(question["question_text"]))
        if word_count >= 8:
            score += 1
        if word_count >= 12:
            score += 1
        score += min(2, len(tokens & strong_terms))
        if any(phrase in text.lower() for phrase in ["which", "what", "where"]):
            score += 1
    return min(score, 18)


def score_non_redundancy(questions: list[dict[str, str]]) -> int:
    buckets = [question["bucket"] for question in questions]
    unique_buckets = len(set(buckets))
    duplicate_penalty = max(0, len(buckets) - unique_buckets) * 3
    pair_penalty = 0
    texts = [set(tokenize(question["question_text"])) for question in questions]
    for index, left in enumerate(texts):
        for right in texts[index + 1 :]:
            if not left or not right:
                continue
            overlap = len(left & right)
            union = len(left | right)
            if union and overlap / union > 0.75:
                pair_penalty += 2
    base = 18 - duplicate_penalty - pair_penalty
    if unique_buckets == len(buckets):
        base += 1
    return max(0, min(base, 18))


def score_downstream_readiness(questions: list[dict[str, str]]) -> int:
    buckets = {question["bucket"] for question in questions if question["must_answer_for_downstream"] == "yes"}
    score = 9 if MANDATORY_BUCKETS.issubset(buckets) else len(MANDATORY_BUCKETS & buckets) * 2
    for question in questions:
        if question["must_answer_for_downstream"] == "yes":
            rule = question["evidence_sufficiency_rule"].lower()
            if "direct" in rule or "recent" in rule:
                score += 1
            if "comparison" in rule or "benchmark-specific" in rule or "threshold" in rule:
                score += 1
    return min(score, 18)


def score_claim_discipline(questions: list[dict[str, str]]) -> int:
    score = 0
    claim_question = next((question for question in questions if question["bucket"] == "claim_boundary"), None)
    if claim_question:
        text = " ".join(
            [
                claim_question["question_text"],
                claim_question["evidence_sufficiency_rule"],
                claim_question["notes"],
            ]
        ).lower()
        for term in ["claim", "boundary", "contradiction", "transfer risk", "transfer-risk", "supported", "stop"]:
            if term in text:
                score += 2
    return min(score, 18)


def score_candidate(text: str, path: Path) -> dict[str, object]:
    merge_hints, bucket_strengths = parse_summary_section(text)
    questions = parse_questions(text)
    validate_questions(questions, path)
    dimension_scores = {
        "coverage": score_coverage(questions),
        "specificity": score_specificity(questions),
        "non_redundancy": score_non_redundancy(questions),
        "downstream_readiness": score_downstream_readiness(questions),
        "claim_discipline": score_claim_discipline(questions),
    }
    return {
        "candidate_id": extract_candidate_id(path),
        "path": str(path),
        "question_count": len(questions),
        "dimension_scores": dimension_scores,
        "total_score": sum(dimension_scores.values()),
        "merge_hints": merge_hints,
        "bucket_strengths": bucket_strengths,
    }


def build_payload(task_root: Path) -> dict[str, object]:
    candidates_dir = task_root / "question_tree_candidates"
    candidate_paths = sorted(candidates_dir.glob("candidate_*.md"))
    if not candidate_paths:
        raise FileNotFoundError(f"missing candidate files in {candidates_dir}")

    candidates = [score_candidate(read_text(path), path) for path in candidate_paths]
    ranking = [
        {"candidate_id": candidate["candidate_id"], "total_score": candidate["total_score"]}
        for candidate in sorted(candidates, key=lambda item: (-int(item["total_score"]), str(item["candidate_id"])))
    ]
    return {
        "task_root": str(task_root),
        "scoring_dimensions": SCORING_DIMENSIONS,
        "candidate_count": len(candidates),
        "candidates": candidates,
        "ranking": ranking,
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Score question tree candidates deterministically.")
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--deterministic-seed", default=None)
    args = parser.parse_args(argv[1:])

    try:
        payload = build_payload(args.task_root)
    except FileNotFoundError as error:
        print(str(error), file=sys.stderr)
        return 2
    except CandidateValidationError as error:
        print(str(error), file=sys.stderr)
        return 1

    output_path = args.task_root / "question_tree_candidates" / "candidate_scores.json"
    output_path.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    print(json.dumps({"status": "ok", "candidate_count": payload["candidate_count"], "output": str(output_path)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
