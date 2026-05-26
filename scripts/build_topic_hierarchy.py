#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path


SECTION_TITLES = {
    "route": "Route Evidence",
    "benchmark": "Benchmark Evidence",
    "metric": "Metric Evidence",
    "baseline": "Baseline Evidence",
    "failure_mode": "Failure-Mode Evidence",
    "claim_boundary": "Claim-Boundary Evidence",
}


def parse_question_tree(path: Path) -> list[dict[str, str]]:
    questions: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue
        if stripped.startswith("- question_id:"):
            if current:
                questions.append(current)
            current = {"question_id": stripped.split(":", 1)[1].strip()}
            continue
        if current is not None and ":" in stripped:
            key, value = stripped.split(":", 1)
            current[key.strip()] = value.strip()
    if current:
        questions.append(current)
    return questions


def load_registry(path: Path) -> list[dict[str, object]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise SystemExit(f"evidence_registry.json must be a list: {path}")
    return [item for item in payload if isinstance(item, dict)]


def section_name_for_bucket(bucket: str) -> str:
    return SECTION_TITLES.get(bucket, f"{bucket.title()} Evidence")


def build_topic_graph(questions: list[dict[str, str]]) -> dict[str, object]:
    sections = []
    by_bucket: dict[str, list[dict[str, str]]] = defaultdict(list)
    for question in questions:
        by_bucket[question.get("bucket", "unknown")].append(question)
    for bucket in sorted(by_bucket):
        section_id = f"section_{bucket}"
        section_questions = by_bucket[bucket]
        sections.append(
            {
                "section_id": section_id,
                "section_title": section_name_for_bucket(bucket),
                "bucket": bucket,
                "question_ids": [item["question_id"] for item in section_questions],
                "must_answer_question_ids": [
                    item["question_id"] for item in section_questions if item.get("must_answer_for_downstream") == "yes"
                ],
            }
        )
    return {"schema_version": 1, "sections": sections}


def build_question_to_section_map(topic_graph: dict[str, object]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for section in topic_graph.get("sections", []):
        if not isinstance(section, dict):
            continue
        for question_id in section.get("question_ids", []):
            mapping[str(question_id)] = str(section["section_id"])
    return mapping


def build_evidence_to_section_map(
    registry: list[dict[str, object]],
    question_to_section: dict[str, str],
) -> dict[str, list[str]]:
    mapping: dict[str, list[str]] = {}
    for entry in registry:
        paper_id = str(entry.get("paper_id", ""))
        section_ids = []
        for question_id in entry.get("question_ids", []):
            if str(question_id) in question_to_section:
                section_ids.append(question_to_section[str(question_id)])
        mapping[paper_id] = sorted(set(section_ids))
    return mapping


def render_section_map(
    topic_graph: dict[str, object],
    questions: list[dict[str, str]],
    registry: list[dict[str, object]],
    evidence_to_section: dict[str, list[str]],
) -> str:
    question_lookup = {item["question_id"]: item for item in questions}
    section_to_evidence: dict[str, list[str]] = defaultdict(list)
    for paper_id, section_ids in evidence_to_section.items():
        for section_id in section_ids:
            section_to_evidence[section_id].append(paper_id)

    lines = ["# Section Map", ""]
    for section in topic_graph.get("sections", []):
        if not isinstance(section, dict):
            continue
        section_id = str(section["section_id"])
        lines.extend([f"## {section['section_title']}", "", f"- section_id: `{section_id}`", f"- bucket: `{section['bucket']}`", ""])
        lines.append("### Questions")
        lines.append("")
        for question_id in section.get("question_ids", []):
            question = question_lookup.get(str(question_id), {})
            lines.append(
                f"- `{question_id}`: {question.get('question_text', '')} "
                f"(decision_target: {question.get('decision_target', '')}; must_answer: {question.get('must_answer_for_downstream', '')})"
            )
        lines.append("")
        lines.append("### Linked Evidence")
        lines.append("")
        linked = sorted(section_to_evidence.get(section_id, []))
        if not linked:
            lines.append("- none")
        else:
            for paper_id in linked:
                evidence = next((entry for entry in registry if str(entry.get("paper_id")) == paper_id), {})
                lines.append(f"- `{paper_id}`: {evidence.get('core_finding', '')}")
        lines.append("")
    return "\n".join(lines)


def write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build topic hierarchy artifacts from question_tree and evidence_registry.")
    parser.add_argument("task_root", type=Path)
    args = parser.parse_args()

    task_root = args.task_root
    question_tree_path = task_root / "question_tree.md"
    registry_path = task_root / "evidence_registry.json"
    for path in [question_tree_path, registry_path]:
        if not path.is_file():
            raise SystemExit(f"Missing required artifact: {path}")

    questions = parse_question_tree(question_tree_path)
    registry = load_registry(registry_path)
    topic_graph = build_topic_graph(questions)
    question_to_section = build_question_to_section_map(topic_graph)
    evidence_to_section = build_evidence_to_section_map(registry, question_to_section)

    write_json(task_root / "topic_graph.json", topic_graph)
    write_json(task_root / "question_to_section_map.json", question_to_section)
    write_json(task_root / "evidence_to_section_map.json", evidence_to_section)
    (task_root / "section_map.md").write_text(
        render_section_map(topic_graph, questions, registry, evidence_to_section),
        encoding="utf-8",
    )
    print(f"Wrote: {task_root / 'topic_graph.json'}")
    print(f"Wrote: {task_root / 'section_map.md'}")
    print(f"Wrote: {task_root / 'question_to_section_map.json'}")
    print(f"Wrote: {task_root / 'evidence_to_section_map.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
