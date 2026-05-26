#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from pathlib import Path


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


def parse_markdown_table(path: Path) -> list[dict[str, str]]:
    lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    table_lines = [line for line in lines if line.startswith("|")]
    if len(table_lines) < 3:
        return []
    headers = [cell.strip() for cell in table_lines[0].strip("|").split("|")]
    rows: list[dict[str, str]] = []
    for line in table_lines[2:]:
        values = [cell.strip() for cell in line.strip("|").split("|")]
        if len(values) == len(headers):
            rows.append(dict(zip(headers, values)))
    return rows


def read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def confidence_score(value: str) -> int:
    return {"high": 9, "medium": 6, "low": 3}.get(str(value).lower(), 0)


def recency_score(value: str) -> int:
    return 15 if str(value).lower() == "recent" else 0


def match_level_score(value: str) -> int:
    return {"direct": 4, "partial": 2}.get(str(value).lower(), 0)


def transfer_score(value: str) -> int:
    return {"low": 2, "medium": 1}.get(str(value).lower(), 0)


def as_list(value: object) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value]
    if value in {None, ""}:
        return []
    return [str(value)]


def base_metadata(entry: dict[str, object]) -> dict[str, object]:
    return {
        "paper_id": str(entry.get("paper_id", "")),
        "citation": str(entry.get("citation", "")),
        "primary_bucket": str(entry.get("primary_bucket", "")),
        "secondary_buckets": as_list(entry.get("secondary_buckets", [])),
        "question_ids": as_list(entry.get("question_ids", [])),
        "benchmark": str(entry.get("benchmark", "")),
        "metric": str(entry.get("metric", "")),
        "recency_flag": str(entry.get("recency_flag", "")),
        "confidence": str(entry.get("confidence", "")),
        "transfer_risk": str(entry.get("transfer_risk", "")),
    }


def question_match_type(entry: dict[str, object], question_id: str, bucket: str) -> str | None:
    question_ids = as_list(entry.get("question_ids", []))
    if question_id in question_ids:
        return "direct_question_link"
    primary_bucket = str(entry.get("primary_bucket", ""))
    secondary_buckets = as_list(entry.get("secondary_buckets", []))
    if bucket == primary_bucket or bucket in secondary_buckets:
        return "bucket_fallback"
    return None


def section_match_type(entry: dict[str, object], section_id: str, evidence_to_section: dict[str, list[str]]) -> str | None:
    section_ids = evidence_to_section.get(str(entry.get("paper_id", "")), [])
    if section_id in section_ids:
        return "direct_section_link"
    return None


def question_score(entry: dict[str, object], match_type: str) -> int:
    return (
        (100 if match_type == "direct_question_link" else 60)
        + recency_score(str(entry.get("recency_flag", "")))
        + confidence_score(str(entry.get("confidence", "")))
        + match_level_score(str(entry.get("benchmark_match_level", "")))
        + match_level_score(str(entry.get("metric_match_level", "")))
        + transfer_score(str(entry.get("transfer_risk", "")))
    )


def section_score(entry: dict[str, object]) -> int:
    return (
        100
        + recency_score(str(entry.get("recency_flag", "")))
        + confidence_score(str(entry.get("confidence", "")))
        + match_level_score(str(entry.get("benchmark_match_level", "")))
        + match_level_score(str(entry.get("metric_match_level", "")))
        + transfer_score(str(entry.get("transfer_risk", "")))
    )


def topic_score(entry: dict[str, object], evidence_to_section: dict[str, list[str]]) -> int:
    return (
        20 * len(as_list(entry.get("question_ids", [])))
        + 8 * len(evidence_to_section.get(str(entry.get("paper_id", "")), []))
        + recency_score(str(entry.get("recency_flag", "")))
        + confidence_score(str(entry.get("confidence", "")))
        + match_level_score(str(entry.get("benchmark_match_level", "")))
        + match_level_score(str(entry.get("metric_match_level", "")))
        + transfer_score(str(entry.get("transfer_risk", "")))
    )


def build_question_pool(
    questions: list[dict[str, str]],
    coverage_rows: dict[str, dict[str, str]],
    registry: list[dict[str, object]],
    question_to_section: dict[str, str],
) -> dict[str, object]:
    payload_questions: list[dict[str, object]] = []
    zero_candidate_question_ids: list[str] = []
    for question in questions:
        question_id = question.get("question_id", "")
        bucket = question.get("bucket", "")
        candidates: list[dict[str, object]] = []
        for entry in registry:
            match_type = question_match_type(entry, question_id, bucket)
            if match_type is None:
                continue
            candidate = base_metadata(entry)
            candidate["match_type"] = match_type
            candidate["score"] = question_score(entry, match_type)
            candidates.append(candidate)
        candidates.sort(key=lambda item: (-int(item["score"]), str(item["paper_id"])))
        for index, candidate in enumerate(candidates, start=1):
            candidate["rank"] = index

        coverage = coverage_rows.get(question_id, {})
        if not candidates:
            zero_candidate_question_ids.append(question_id)
        payload_questions.append(
            {
                "question_id": question_id,
                "bucket": bucket,
                "question_text": question.get("question_text", ""),
                "section_id": question_to_section.get(question_id),
                "must_answer_for_downstream": question.get("must_answer_for_downstream", ""),
                "closure_status": coverage.get("closure_status", "unknown"),
                "repair_action": coverage.get("repair_action", "unknown"),
                "candidate_count": len(candidates),
                "candidates": candidates,
            }
        )
    return {
        "schema_version": 1,
        "summary": {
            "question_count": len(payload_questions),
            "questions_with_candidates": sum(1 for item in payload_questions if item["candidate_count"] > 0),
            "zero_candidate_question_ids": zero_candidate_question_ids,
        },
        "questions": payload_questions,
    }


def build_section_pool(
    sections: list[dict[str, object]],
    registry: list[dict[str, object]],
    evidence_to_section: dict[str, list[str]],
) -> dict[str, object]:
    payload_sections: list[dict[str, object]] = []
    for section in sections:
        section_id = str(section.get("section_id", ""))
        candidates: list[dict[str, object]] = []
        for entry in registry:
            match_type = section_match_type(entry, section_id, evidence_to_section)
            if match_type is None:
                continue
            candidate = base_metadata(entry)
            candidate["match_type"] = match_type
            candidate["score"] = section_score(entry)
            candidates.append(candidate)
        candidates.sort(key=lambda item: (-int(item["score"]), str(item["paper_id"])))
        for index, candidate in enumerate(candidates, start=1):
            candidate["rank"] = index
        payload_sections.append(
            {
                "section_id": section_id,
                "section_title": str(section.get("section_title", "")),
                "bucket": str(section.get("bucket", "")),
                "question_ids": as_list(section.get("question_ids", [])),
                "must_answer_question_ids": as_list(section.get("must_answer_question_ids", [])),
                "candidate_count": len(candidates),
                "candidates": candidates,
            }
        )
    return {
        "schema_version": 1,
        "summary": {
            "section_count": len(payload_sections),
            "sections_with_candidates": sum(1 for item in payload_sections if item["candidate_count"] > 0),
        },
        "sections": payload_sections,
    }


def build_topic_pool(registry: list[dict[str, object]], evidence_to_section: dict[str, list[str]]) -> dict[str, object]:
    candidates: list[dict[str, object]] = []
    for entry in registry:
        candidate = base_metadata(entry)
        candidate["section_ids"] = evidence_to_section.get(str(entry.get("paper_id", "")), [])
        candidate["score"] = topic_score(entry, evidence_to_section)
        candidates.append(candidate)
    candidates.sort(key=lambda item: (-int(item["score"]), str(item["paper_id"])))
    for index, candidate in enumerate(candidates, start=1):
        candidate["rank"] = index
    return {
        "schema_version": 1,
        "summary": {
            "candidate_count": len(candidates),
            "buckets_present": sorted({str(item.get("primary_bucket", "")) for item in candidates if item.get("primary_bucket")}),
        },
        "candidates": candidates,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build deterministic topic/section/question candidate pools from local bootstrap artifacts.")
    parser.add_argument("task_root", type=Path)
    args = parser.parse_args()

    task_root = args.task_root.resolve()
    required = [
        task_root / "question_tree.md",
        task_root / "evidence_registry.json",
        task_root / "coverage_matrix.md",
        task_root / "topic_graph.json",
        task_root / "question_to_section_map.json",
        task_root / "evidence_to_section_map.json",
    ]
    for path in required:
        if not path.is_file():
            raise SystemExit(f"Missing required artifact: {path}")

    questions = parse_question_tree(task_root / "question_tree.md")
    registry_payload = read_json(task_root / "evidence_registry.json")
    if not isinstance(registry_payload, list):
        raise SystemExit("evidence_registry.json must be a list")
    registry = [item for item in registry_payload if isinstance(item, dict)]
    coverage_rows = {
        row.get("question_id", ""): row
        for row in parse_markdown_table(task_root / "coverage_matrix.md")
        if row.get("question_id")
    }
    topic_graph = read_json(task_root / "topic_graph.json")
    if not isinstance(topic_graph, dict):
        raise SystemExit("topic_graph.json must be an object")
    sections = topic_graph.get("sections", [])
    if not isinstance(sections, list):
        raise SystemExit("topic_graph.json sections must be a list")
    question_to_section = read_json(task_root / "question_to_section_map.json")
    evidence_to_section = read_json(task_root / "evidence_to_section_map.json")
    if not isinstance(question_to_section, dict):
        raise SystemExit("question_to_section_map.json must be an object")
    if not isinstance(evidence_to_section, dict):
        raise SystemExit("evidence_to_section_map.json must be an object")
    normalized_evidence_to_section = {
        str(key): [str(item) for item in value] if isinstance(value, list) else [str(value)]
        for key, value in evidence_to_section.items()
    }

    question_pool = build_question_pool(questions, coverage_rows, registry, {str(k): str(v) for k, v in question_to_section.items()})
    section_pool = build_section_pool(
        [item for item in sections if isinstance(item, dict)],
        registry,
        normalized_evidence_to_section,
    )
    topic_pool = build_topic_pool(registry, normalized_evidence_to_section)

    for payload in [topic_pool, section_pool, question_pool]:
        payload["task_root"] = str(task_root)
        payload["source_mode"] = "v2.1_local_candidate_pool"
        payload["source_artifacts"] = {
            "question_tree_md": str(task_root / "question_tree.md"),
            "evidence_registry_json": str(task_root / "evidence_registry.json"),
            "coverage_matrix_md": str(task_root / "coverage_matrix.md"),
            "topic_graph_json": str(task_root / "topic_graph.json"),
            "question_to_section_map_json": str(task_root / "question_to_section_map.json"),
            "evidence_to_section_map_json": str(task_root / "evidence_to_section_map.json"),
        }

    write_json(task_root / "topic_candidate_pool.json", topic_pool)
    write_json(task_root / "section_candidate_pool.json", section_pool)
    write_json(task_root / "question_candidate_pool.json", question_pool)
    print(json.dumps({"status": "ok", "task_root": str(task_root)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
