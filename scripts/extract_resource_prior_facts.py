#!/usr/bin/env python3
"""Extract auditable contract facts from pre-run EGAB resource-prior sources."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


CONTRACT_VERSION = "egab.resource_prior_facts.v1"
DEFAULT_OUTPUT = "resource_prior_facts.json"
DEFAULT_MARKDOWN = "resource_prior_facts.md"
MAX_TEXT_CHARS = 40000
MAX_FACTS_PER_SOURCE_TYPE = 12
LOCAL_SUFFIXES = {".md", ".txt", ".json", ".jsonl", ".csv", ".tsv", ".yaml", ".yml"}
FACT_PATTERNS = {
    "metric_contract": [
        "metric",
        "accuracy",
        "loss",
        "score",
        "auc",
        "f1",
        "rmse",
        "mae",
        "higher is better",
        "lower is better",
    ],
    "output_contract": [
        "output",
        "submission",
        "schema",
        "format",
        "prediction",
        "column",
        "field",
        "json",
        "csv",
        "parser",
        "answer",
        "valid",
        "valid value",
        "valid pair",
        "step-agent",
        "agent",
        "name",
        "role",
        "0-based",
        "zero-based",
        "1-based",
        "one-based",
        "history_index",
        "step index",
        "visible step",
    ],
    "baseline_contract": [
        "baseline",
        "starter",
        "reference implementation",
        "run command",
        "command",
        "score",
    ],
    "split_or_subpopulation": [
        "split",
        "train",
        "validation",
        "valid",
        "dev",
        "test",
        "public",
        "private",
        "fold",
        "group",
        "subpopulation",
    ],
    "resource_or_database": [
        "database",
        "download",
        "resource",
        "manifest",
        "license",
        "version",
        "api",
        "index",
    ],
}
OUTPUT_CONTRACT_TERMS = {
    "submission",
    "prediction",
    "pred",
    "answer",
    "output",
    "format",
    "parser",
    "field",
    "schema",
    "valid value",
    "valid pair",
    "step-agent",
    "history_index",
}
BASELINE_CONTRACT_TERMS = {"baseline", "starter", "reference implementation", "run command"}
SPLIT_CONTRACT_TERMS = {"split", "validation", "valid", "dev", "test", "fold"}
RESOURCE_CONTRACT_TERMS = {"database", "download", "resource", "manifest", "license", "version", "api"}
FORBIDDEN_FRAGMENTS = [
    "hidden",
    "gold",
    "target_lock",
    "baseline_trajectory",
    "no_brief_results",
    "sibling",
    "endpoint_score",
    "scores_",
    "debug.log",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def stable_id(prefix: str, *parts: str) -> str:
    payload = "\n".join(parts)
    return f"{prefix}_{hashlib.sha256(payload.encode('utf-8')).hexdigest()[:12]}"


def risky_fragments(value: str) -> list[str]:
    lowered = value.lower()
    return [fragment for fragment in FORBIDDEN_FRAGMENTS if fragment in lowered]


def compact_text(value: object, limit: int = 260) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip(" ,;:") + "..."


def normalize_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def resolve_path(task_root: Path, value: str) -> Path | None:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = task_root / path
    try:
        resolved = path.resolve()
    except OSError:
        return None
    try:
        resolved.relative_to(task_root)
    except ValueError:
        # Allow collector absolute stored_path only when it exists; it was already copied pre-run.
        if not resolved.is_file():
            return None
    return resolved if resolved.is_file() else None


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[:MAX_TEXT_CHARS]
    except OSError:
        return ""


def fact(
    *,
    fact_type: str,
    source_id: str,
    source_path: str,
    source_role: str,
    evidence_span: str,
    normalized: dict[str, Any] | None = None,
    confidence: float = 0.65,
    method: str = "keyword_span",
    requirement_id: str = "",
    evidence_to_extract: list[str] | None = None,
    contamination_guard: str = "",
) -> dict[str, Any]:
    span = compact_text(evidence_span, 500)
    return {
        "fact_id": stable_id("fact", fact_type, source_id, source_path, span),
        "fact_type": fact_type,
        "source_id": source_id,
        "source_path": source_path,
        "source_role": source_role,
        "requirement_id": requirement_id,
        "evidence_to_extract": evidence_to_extract or [],
        "contamination_guard": contamination_guard,
        "evidence_span": span,
        "normalized": normalized or {},
        "confidence": round(confidence, 3),
        "extraction_method": method,
        "claim_boundary": "Extracted fact is a pre-run source-derived contract hint, not endpoint evidence.",
    }


def task_context_facts(task_root: Path) -> list[dict[str, Any]]:
    payload = read_json(task_root / "task_context.json")
    if not isinstance(payload, dict):
        return []
    rows: list[dict[str, Any]] = []
    for key, fact_type in [
        ("metric", "metric_contract"),
        ("success_rule", "metric_contract"),
        ("benchmark", "benchmark_contract"),
        ("budget", "budget_contract"),
        ("allowed_edits", "edit_surface_contract"),
        ("forbidden_edits", "edit_surface_contract"),
        ("resource_limits", "resource_or_database"),
    ]:
        value = payload.get(key)
        values = normalize_list(value)
        if not values and isinstance(value, dict):
            values = [json.dumps(value, ensure_ascii=False, sort_keys=True)]
        if not values:
            continue
        rows.append(
            fact(
                fact_type=fact_type,
                source_id="task_context",
                source_path="task_context.json",
                source_role="task_contract",
                evidence_span=f"{key}: {'; '.join(values)}",
                normalized={key: value},
                confidence=0.9,
                method="task_context_field",
            )
        )
    return rows


def policy_ir_facts(task_root: Path) -> list[dict[str, Any]]:
    payload = read_json(task_root / "policy_ir.json")
    if not isinstance(payload, dict):
        return []
    rows: list[dict[str, Any]] = []
    task_profile = payload.get("task_profile")
    diagnostic = payload.get("diagnostic_prior")
    if isinstance(diagnostic, dict) and not isinstance(task_profile, dict):
        candidate = diagnostic.get("task_profile")
        task_profile = candidate if isinstance(candidate, dict) else None
    if isinstance(task_profile, dict):
        for key, fact_type in [
            ("metric_direction", "metric_contract"),
            ("output_contract_hints", "output_contract"),
            ("data_split_hints", "split_or_subpopulation"),
            ("resource_hints", "resource_or_database"),
            ("present_core_fields", "task_profile_contract"),
            ("missing_core_fields", "task_profile_contract"),
        ]:
            value = task_profile.get(key)
            values = normalize_list(value)
            if not values:
                continue
            rows.append(
                fact(
                    fact_type=fact_type,
                    source_id="policy_ir_task_profile",
                    source_path="policy_ir.json",
                    source_role="task_profile",
                    evidence_span=f"{key}: {'; '.join(values)}",
                    normalized={key: value},
                    confidence=0.82,
                    method="policy_ir_task_profile",
                )
            )
    if isinstance(diagnostic, dict) and isinstance(diagnostic.get("source_requirements"), list):
        for item in diagnostic["source_requirements"]:
            if not isinstance(item, dict):
                continue
            requirement_id = str(item.get("requirement_id") or stable_id("req", json.dumps(item, sort_keys=True)))
            evidence_to_extract = normalize_list(item.get("evidence_to_extract"))
            span = "; ".join(
                part
                for part in [
                    f"role={item.get('role', '')}",
                    f"query_seed={item.get('query_seed', '')}",
                    f"evidence_to_extract={', '.join(evidence_to_extract)}",
                    f"contamination_guard={item.get('contamination_guard', '')}",
                ]
                if part and not part.endswith("=")
            )
            rows.append(
                fact(
                    fact_type="source_requirement_contract",
                    source_id=f"policy_ir_{requirement_id}",
                    source_path="policy_ir.json",
                    source_role=str(item.get("role") or "source_requirement"),
                    evidence_span=span,
                    normalized=item,
                    confidence=0.78,
                    method="policy_ir_source_requirement",
                    requirement_id=requirement_id,
                    evidence_to_extract=evidence_to_extract,
                    contamination_guard=str(item.get("contamination_guard") or ""),
                )
            )
    return rows


def source_spec_rows(task_root: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    spec = read_json(task_root / "resource_prior_sources.json")
    if isinstance(spec, dict) and isinstance(spec.get("sources"), list):
        rows.extend(item for item in spec["sources"] if isinstance(item, dict))
    manifest = read_json(task_root / "resource_prior_download_manifest.json")
    if isinstance(manifest, dict) and isinstance(manifest.get("sources"), list):
        rows.extend(item for item in manifest["sources"] if isinstance(item, dict))
    return rows


def source_file_entries(task_root: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    seen: set[tuple[Path, str, str]] = set()
    for row in source_spec_rows(task_root):
        source_id = str(row.get("source_id") or stable_id("source", json.dumps(row, sort_keys=True)))
        role = str(row.get("role") or "resource_prior_source")
        requirement_id = str(row.get("requirement_id") or "")
        candidates = [
            str(row.get("stored_path") or ""),
            str(row.get("stored_relative_path") or ""),
            str(row.get("path") or ""),
        ]
        for candidate in candidates:
            if not candidate or risky_fragments(candidate):
                continue
            path = resolve_path(task_root, candidate)
            seen_key = (path, requirement_id, source_id) if path else None
            if path and path.suffix.lower() in LOCAL_SUFFIXES and seen_key not in seen:
                seen.add(seen_key)
                try:
                    relative_path = str(path.relative_to(task_root))
                except ValueError:
                    relative_path = str(path)
                entries.append(
                    {
                        "source_id": source_id,
                        "source_role": role,
                        "path": path,
                        "relative_path": relative_path,
                        "metadata": row,
                    }
                )
    for dirname in ["source_docs", "parsed_docs", "public_assets"]:
        directory = task_root / dirname
        if not directory.is_dir():
            continue
        for path in sorted(directory.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in LOCAL_SUFFIXES:
                continue
            if any(path == seen_path for seen_path, _, _ in seen):
                continue
            relative = str(path.relative_to(task_root))
            if risky_fragments(relative):
                continue
            seen_key = (path, "", stable_id("local", relative))
            if seen_key in seen:
                continue
            seen.add(seen_key)
            entries.append(
                {
                    "source_id": stable_id("local", relative),
                    "source_role": dirname,
                    "path": path,
                    "relative_path": relative,
                    "metadata": {},
                }
            )
    return entries


def source_requirement_metadata(entry: dict[str, Any]) -> dict[str, Any]:
    metadata = entry.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}
    return {
        "requirement_id": str(metadata.get("requirement_id") or ""),
        "evidence_to_extract": normalize_list(metadata.get("evidence_to_extract")),
        "contamination_guard": str(metadata.get("contamination_guard") or ""),
    }


def infer_table_fact_type(entry: dict[str, Any], columns_or_shape: Iterable[str]) -> str:
    metadata = entry.get("metadata") if isinstance(entry.get("metadata"), dict) else {}
    text = " ".join(
        [
            str(entry.get("relative_path") or ""),
            str(entry.get("source_role") or ""),
            str(metadata.get("role") or ""),
            str(metadata.get("title") or ""),
            " ".join(normalize_list(metadata.get("evidence_to_extract"))),
            " ".join(columns_or_shape),
        ]
    ).lower()
    if any(term in text for term in BASELINE_CONTRACT_TERMS):
        return "baseline_contract"
    if any(term in text for term in OUTPUT_CONTRACT_TERMS):
        return "output_contract"
    if any(term in text for term in SPLIT_CONTRACT_TERMS):
        return "split_or_subpopulation"
    if any(term in text for term in RESOURCE_CONTRACT_TERMS):
        return "resource_or_database"
    return "public_data_schema"


def csv_facts(entry: dict[str, Any]) -> list[dict[str, Any]]:
    path = entry["path"]
    delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
    try:
        with path.open("r", encoding="utf-8", errors="replace", newline="") as handle:
            reader = csv.reader(handle, delimiter=delimiter)
            header = next(reader, [])
            first_row = next(reader, [])
    except (OSError, csv.Error, StopIteration):
        return []
    header = [item.strip() for item in header if item.strip()]
    if not header:
        return []
    span = f"columns: {', '.join(header)}"
    if first_row:
        span += f"; first row fields: {', '.join(first_row[: min(len(first_row), 6)])}"
    metadata = source_requirement_metadata(entry)
    fact_type = infer_table_fact_type(entry, header)
    return [
        fact(
            fact_type=fact_type,
            source_id=str(entry["source_id"]),
            source_path=str(entry["relative_path"]),
            source_role=str(entry["source_role"]),
            evidence_span=span,
            normalized={"columns": header, "sample_field_count": len(first_row), **metadata},
            confidence=0.85,
            method="csv_header",
            **metadata,
        )
    ]


def json_shape(value: Any, depth: int = 0) -> Any:
    if depth >= 2:
        return type(value).__name__
    if isinstance(value, dict):
        return {str(key): json_shape(nested, depth + 1) for key, nested in list(value.items())[:20]}
    if isinstance(value, list):
        return [json_shape(value[0], depth + 1)] if value else []
    return type(value).__name__


def json_facts(entry: dict[str, Any]) -> list[dict[str, Any]]:
    payload = read_json(entry["path"])
    if payload is None:
        return []
    shape = json_shape(payload)
    shape_terms = re.findall(r"[A-Za-z][A-Za-z0-9_-]{1,}", json.dumps(shape, ensure_ascii=False))
    metadata = source_requirement_metadata(entry)
    return [
        fact(
            fact_type=infer_table_fact_type(entry, shape_terms),
            source_id=str(entry["source_id"]),
            source_path=str(entry["relative_path"]),
            source_role=str(entry["source_role"]),
            evidence_span=json.dumps(shape, ensure_ascii=False, sort_keys=True),
            normalized={"json_shape": shape, **metadata},
            confidence=0.8,
            method="json_shape",
            **metadata,
        )
    ]


def text_facts(entry: dict[str, Any]) -> list[dict[str, Any]]:
    text = read_text(entry["path"])
    if not text.strip():
        return []
    rows: list[dict[str, Any]] = []
    per_type_counts: dict[str, int] = {}
    metadata = source_requirement_metadata(entry)
    for raw_line in re.split(r"[\n\r]+|(?<=[.;])\s+", text):
        line = compact_text(raw_line, 420)
        if len(line) < 12:
            continue
        lowered = line.lower()
        for fact_type, patterns in FACT_PATTERNS.items():
            if per_type_counts.get(fact_type, 0) >= MAX_FACTS_PER_SOURCE_TYPE:
                continue
            if not any(pattern in lowered for pattern in patterns):
                continue
            rows.append(
                fact(
                    fact_type=fact_type,
                    source_id=str(entry["source_id"]),
                    source_path=str(entry["relative_path"]),
                    source_role=str(entry["source_role"]),
                    evidence_span=line,
                    normalized={"matched_patterns": [pattern for pattern in patterns if pattern in lowered][:6], **metadata},
                    confidence=0.62,
                    method="keyword_span",
                    **metadata,
                )
            )
            per_type_counts[fact_type] = per_type_counts.get(fact_type, 0) + 1
    return rows


def provenance_facts(task_root: Path) -> list[dict[str, Any]]:
    manifest = read_json(task_root / "resource_prior_download_manifest.json")
    if not isinstance(manifest, dict):
        return []
    rows: list[dict[str, Any]] = []
    for item in manifest.get("sources", []):
        if not isinstance(item, dict):
            continue
        source_id = str(item.get("source_id") or stable_id("source", json.dumps(item, sort_keys=True)))
        span = (
            f"kind={item.get('kind', '')}; role={item.get('role', '')}; "
            f"sha256={item.get('sha256', '')}; stored={item.get('stored_relative_path', '')}; "
            f"license={item.get('license', '')}; requirement_id={item.get('requirement_id', '')}"
        )
        rows.append(
            fact(
                fact_type="resource_provenance",
                source_id=source_id,
                source_path=str(item.get("stored_relative_path") or item.get("source") or ""),
                source_role=str(item.get("role") or "resource_prior_source"),
                evidence_span=span,
                normalized={
                    "kind": item.get("kind", ""),
                    "sha256": item.get("sha256", ""),
                    "license": item.get("license", ""),
                    "requirement_id": item.get("requirement_id", ""),
                    "evidence_to_extract": item.get("evidence_to_extract", []),
                    "contamination_guard": item.get("contamination_guard", ""),
                },
                confidence=0.9,
                method="download_manifest",
                requirement_id=str(item.get("requirement_id") or ""),
                evidence_to_extract=normalize_list(item.get("evidence_to_extract")),
                contamination_guard=str(item.get("contamination_guard") or ""),
            )
        )
    return rows


def dedupe_facts(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    output: list[dict[str, Any]] = []
    for row in rows:
        fact_id = str(row.get("fact_id") or "")
        if not fact_id or fact_id in seen:
            continue
        seen.add(fact_id)
        output.append(row)
    return output


def extract_facts(task_root: Path) -> dict[str, Any]:
    task_root = task_root.expanduser().resolve()
    if not task_root.is_dir():
        raise FileNotFoundError(f"task_root not found: {task_root}")
    rows: list[dict[str, Any]] = []
    rows.extend(task_context_facts(task_root))
    rows.extend(policy_ir_facts(task_root))
    rows.extend(provenance_facts(task_root))
    for entry in source_file_entries(task_root):
        suffix = entry["path"].suffix.lower()
        if suffix in {".csv", ".tsv"}:
            rows.extend(csv_facts(entry))
        elif suffix in {".json"}:
            rows.extend(json_facts(entry))
            rows.extend(text_facts(entry))
        else:
            rows.extend(text_facts(entry))
    facts = dedupe_facts(rows)
    by_type: dict[str, int] = {}
    requirement_coverage: dict[str, dict[str, Any]] = {}
    for row in facts:
        fact_type = str(row.get("fact_type") or "")
        by_type[fact_type] = by_type.get(fact_type, 0) + 1
        requirement_id = str(row.get("requirement_id") or "")
        if requirement_id:
            coverage = requirement_coverage.setdefault(
                requirement_id,
                {"requirement_id": requirement_id, "fact_count": 0, "fact_types": []},
            )
            coverage["fact_count"] += 1
            if fact_type and fact_type not in coverage["fact_types"]:
                coverage["fact_types"].append(fact_type)
    for coverage in requirement_coverage.values():
        coverage["fact_types"] = sorted(coverage["fact_types"])
    return {
        "contract_version": CONTRACT_VERSION,
        "status": "ok" if facts else "empty",
        "generated_at": now_iso(),
        "task_root": str(task_root),
        "fact_count": len(facts),
        "fact_types": by_type,
        "requirement_coverage": sorted(requirement_coverage.values(), key=lambda item: item["requirement_id"]),
        "facts": facts,
        "pre_run_only": True,
        "runtime_refresh_allowed": False,
        "claim_boundary": "Resource-prior facts are extracted from pre-run public/local sources and are not endpoint evidence.",
    }


def render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Resource Prior Facts",
        "",
        f"- Status: `{payload.get('status', '')}`",
        f"- Fact count: `{payload.get('fact_count', 0)}`",
        "- Claim boundary: Resource-prior facts are pre-run source-derived hints, not endpoint evidence.",
        "",
    ]
    facts = payload.get("facts") if isinstance(payload.get("facts"), list) else []
    coverage = payload.get("requirement_coverage") if isinstance(payload.get("requirement_coverage"), list) else []
    if coverage:
        lines.extend(["## Requirement Coverage", ""])
        for row in coverage:
            if not isinstance(row, dict):
                continue
            lines.append(
                f"- `{row.get('requirement_id', '')}`: {row.get('fact_count', 0)} facts; "
                f"types={', '.join(normalize_list(row.get('fact_types')))}"
            )
        lines.append("")
    for row in facts:
        if not isinstance(row, dict):
            continue
        requirement_id = str(row.get("requirement_id") or "")
        evidence_to_extract = normalize_list(row.get("evidence_to_extract"))
        contamination_guard = str(row.get("contamination_guard") or "")
        lines.extend(
            [
                f"## {row.get('fact_type', 'fact')} - {row.get('fact_id', '')}",
                "",
                f"- Source: `{row.get('source_path', '')}`",
                f"- Role: `{row.get('source_role', '')}`",
                f"- Requirement: `{requirement_id or 'none'}`",
                f"- Confidence: `{row.get('confidence', '')}`",
                f"- Evidence to extract: {', '.join(evidence_to_extract) if evidence_to_extract else 'none'}",
                f"- Contamination guard: {contamination_guard or 'none'}",
                f"- Evidence: {row.get('evidence_span', '')}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--output", type=Path, help=f"Defaults to <task_root>/{DEFAULT_OUTPUT}.")
    parser.add_argument("--markdown", type=Path, help=f"Defaults to <task_root>/{DEFAULT_MARKDOWN}.")
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    task_root = args.task_root.expanduser().resolve()
    output = args.output.expanduser().resolve() if args.output else task_root / DEFAULT_OUTPUT
    markdown = args.markdown.expanduser().resolve() if args.markdown else task_root / DEFAULT_MARKDOWN
    if output.exists() and not args.overwrite:
        raise SystemExit(f"Refusing to overwrite {output}; use --overwrite")
    if markdown.exists() and not args.overwrite:
        raise SystemExit(f"Refusing to overwrite {markdown}; use --overwrite")
    try:
        payload = extract_facts(task_root)
        write_json(output, payload)
        markdown.parent.mkdir(parents=True, exist_ok=True)
        markdown.write_text(render_markdown(payload), encoding="utf-8")
        result = {
            "contract_version": CONTRACT_VERSION,
            "status": payload["status"],
            "task_root": str(task_root),
            "fact_count": payload["fact_count"],
            "fact_types": payload["fact_types"],
            "resource_prior_facts": str(output),
            "resource_prior_facts_md": str(markdown),
            "errors": [],
        }
    except Exception as exc:
        result = {
            "contract_version": CONTRACT_VERSION,
            "status": "failed",
            "task_root": str(task_root),
            "fact_count": 0,
            "errors": [str(exc)],
            "resource_prior_facts": str(output),
            "resource_prior_facts_md": str(markdown),
        }
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result.get("status") in {"ok", "empty"} else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
