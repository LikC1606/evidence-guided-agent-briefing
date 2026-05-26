#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path


CANONICAL_BUCKETS = [
    "route",
    "benchmark",
    "metric",
    "baseline",
    "failure_mode",
    "claim_boundary",
]

DETERMINISTIC_ENV = {
    "PYTHONHASHSEED": "0",
    "TZ": "UTC",
}
DETERMINISTIC_SEED = "0"


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def bucket_prompt(bucket: str, storm_text: str) -> str:
    pattern = rf"^##\s+{re.escape(bucket)}\s*$"
    lines = storm_text.splitlines()
    capture = False
    captured: list[str] = []
    for line in lines:
        if re.match(pattern, line.strip(), re.I):
            capture = True
            continue
        if capture and line.strip().startswith("## "):
            break
        if capture and "Decision question:" in line:
            captured.append(line.split(":", 1)[1].strip())
    if captured:
        return captured[0]
    defaults = {
        "route": "Which route or workflow family should be preferred?",
        "benchmark": "Which benchmark or dataset should anchor evaluation?",
        "metric": "Which metric should be primary for downstream decisions?",
        "baseline": "Which baseline family is the required comparison set?",
        "failure_mode": "Which failure modes or brittleness patterns matter most?",
        "claim_boundary": "What claims are supported and where must they stop?",
    }
    return defaults[bucket]


def mandatory_value(bucket: str) -> str:
    return "yes" if bucket in {"route", "benchmark", "metric"} else "no"


def sufficiency_rule(bucket: str) -> str:
    if bucket in {"route", "benchmark", "metric"}:
        return "one recent direct source"
    return "one retained source"


def render_question_tree(storm_text: str) -> str:
    lines = [
        "# Question Tree",
        "",
        "Use this file to define the decision-question structure before targeted retrieval.",
        "Questions here are the authoritative v2.1 control surface for downstream literature work.",
        "",
        "## Questions",
        "",
    ]
    for bucket in CANONICAL_BUCKETS:
        question_id = f"q_{bucket}_1"
        lines.extend(
            [
                f"- question_id: {question_id}",
                f"  bucket: {bucket}",
                f"  decision_target: {bucket.replace('_', ' ')} decision",
                f"  question_text: {bucket_prompt(bucket, storm_text)}",
                f"  must_answer_for_downstream: {mandatory_value(bucket)}",
                f"  evidence_sufficiency_rule: {sufficiency_rule(bucket)}",
                "  notes: generated from storm/question_tree.md or canonical defaults",
            ]
        )
    lines.append("")
    return "\n".join(lines)


def run_pipeline_step(command: list[str]) -> dict[str, object]:
    env = os.environ.copy()
    env.update(DETERMINISTIC_ENV)
    result = subprocess.run(
        command,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode != 0:
        message = result.stderr.strip() or result.stdout.strip() or "pipeline step failed"
        raise SystemExit(message)
    return json.loads(result.stdout)


def run_multi_draft(task_root: Path, num_candidates: int) -> dict[str, object]:
    script_dir = Path(__file__).resolve().parent
    generate_payload = run_pipeline_step(
        [
            sys.executable,
            str(script_dir / "generate_question_tree_candidates.py"),
            str(task_root),
            "--num-candidates",
            str(num_candidates),
            "--deterministic-seed",
            DETERMINISTIC_SEED,
        ]
    )
    score_payload = run_pipeline_step(
        [
            sys.executable,
            str(script_dir / "score_question_tree_candidates.py"),
            str(task_root),
            "--deterministic-seed",
            DETERMINISTIC_SEED,
        ]
    )
    merge_payload = run_pipeline_step(
        [
            sys.executable,
            str(script_dir / "merge_question_tree_candidates.py"),
            str(task_root),
            "--deterministic-seed",
            DETERMINISTIC_SEED,
        ]
    )

    merged_path = task_root / "question_tree_merged.md"
    final_path = task_root / "question_tree.md"
    validate_payload = run_pipeline_step(
        [
            sys.executable,
            str(script_dir / "validate_question_tree.py"),
            str(merged_path),
        ]
    )
    final_path.write_text(merged_path.read_text(encoding="utf-8"), encoding="utf-8")
    return {
        "status": "ok",
        "mode": "multi-draft",
        "question_tree": str(final_path),
        "question_tree_merged": str(merged_path),
        "candidate_scores": str(task_root / "question_tree_candidates" / "candidate_scores.json"),
        "candidate_count": generate_payload["candidate_count"],
        "validator": validate_payload,
        "pipeline": {
            "generate": generate_payload,
            "score": score_payload,
            "merge": merge_payload,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Initialize a v2.1 question_tree.md from STORM context or canonical defaults.")
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--multi-draft", action="store_true")
    parser.add_argument("--num-candidates", type=int, default=3)
    args = parser.parse_args()

    task_root = args.task_root
    if not task_root.is_dir():
        raise SystemExit(f"task_root not found: {task_root}")
    if not args.multi_draft and args.num_candidates != 3:
        raise SystemExit("--num-candidates requires --multi-draft")
    if args.num_candidates < 1:
        raise SystemExit("--num-candidates must be >= 1")

    if args.multi_draft:
        print(json.dumps(run_multi_draft(task_root, args.num_candidates)))
        return 0

    storm_text = read_text(task_root / "storm" / "question_tree.md")
    output_path = task_root / "question_tree.md"
    output_path.write_text(render_question_tree(storm_text), encoding="utf-8")
    print(json.dumps({"status": "ok", "mode": "single-draft", "question_tree": str(output_path)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
