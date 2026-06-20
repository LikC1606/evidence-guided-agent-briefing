#!/usr/bin/env python3
"""Generate auditable candidate task bindings for an outcome collection plan."""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any

try:
    from scripts.audit_task_root_hygiene import hygiene_blockers
except ModuleNotFoundError:
    from audit_task_root_hygiene import hygiene_blockers


CONTRACT_VERSION = "egab.outcome_binding_candidates.v1"
ROOT = Path(__file__).resolve().parents[1]
TASK_BINDING_FIELDS = [
    "profile_bucket",
    "profile_slug",
    "outcome_slot",
    "required_matched_seeds",
    "required_arms",
    "benchmark",
    "task",
    "task_root",
    "binding_status",
    "notes",
]
CANDIDATE_FIELDS = [
    "profile_bucket",
    "profile_slug",
    "outcome_slot",
    "candidate_rank",
    "candidate_id",
    "benchmark",
    "task",
    "task_root",
    "task_family",
    "source_type",
    "direct_asset_status",
    "profile_score",
    "matched_profile_fields",
    "missing_profile_fields",
    "mismatched_profile_fields",
    "candidate_status",
    "notes",
]
PROFILE_KEYS = ["execution_mode", "domain_pack", "metric_direction"]
LOWER_ALIASES = {"lower", "min", "minimize", "smaller_is_better", "decrease"}
HIGHER_ALIASES = {"higher", "max", "maximize", "larger_is_better", "increase"}
PLACEHOLDER_VALUES = {
    "",
    "fill_before_execution",
    "fill_after_direct_or_explicit_proxy_asset_is_installed",
    "fill_after_direct_or_explicit_detector_proxy_asset_is_installed",
}
BLOCKING_ASSET_VALUES = {
    "blocked-no-code",
    "blocked_no_code",
    "restore_needed",
    "not_installed",
    "unavailable_without_direct_asset",
    "missing_executable",
    "source_snapshot_incomplete",
}


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(ROOT))
    except ValueError:
        return str(resolved)


def slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "task"


def parse_profile_bucket(value: str) -> dict[str, str]:
    profile: dict[str, str] = {}
    for item in str(value or "").split("|"):
        if "=" not in item:
            continue
        key, raw = item.split("=", 1)
        key = key.strip()
        raw = normalize_profile_value(key, raw)
        if key and raw:
            profile[key] = raw
    return profile


def normalize_profile_value(key: str, value: Any) -> str:
    text = str(value or "").strip()
    lowered = text.lower()
    if lowered in PLACEHOLDER_VALUES:
        return ""
    if key == "metric_direction":
        if lowered in LOWER_ALIASES:
            return "lower"
        if lowered in HIGHER_ALIASES:
            return "higher"
    return lowered


def source_type_for(path: Path) -> str:
    parts = {part.lower() for part in path.resolve().parts}
    if "templates" in parts:
        return "template"
    if "examples" in parts:
        return "example"
    return "task_root"


def normalized_source_type(path: Path, declared_source_type: Any = "") -> str:
    path_type = source_type_for(path)
    if path_type in {"template", "example"}:
        return path_type
    return str(declared_source_type or "catalog").strip() or "catalog"


def truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value or "").strip().lower() in {"1", "true", "yes", "y"}


def parse_int(value: Any) -> int:
    if value in (None, ""):
        return 0
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def normalize_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def execution_blockers(context: dict[str, Any], task_root: Path | None = None) -> list[str]:
    blockers: list[str] = []
    for key in ["direct_asset_status", "snapshot_status", "execution_status", "asset_status", "static_code_audit_status"]:
        value = str(context.get(key) or "").strip()
        if value and value.lower() in BLOCKING_ASSET_VALUES:
            blockers.append(f"{key}={value}")
    for flag in normalize_list(context.get("risk_flags")):
        if flag.lower() in BLOCKING_ASSET_VALUES:
            blockers.append(f"risk_flag={flag}")
    if task_root is not None and task_root.expanduser().is_dir():
        blockers.extend(hygiene_blockers(task_root))
    return blockers


def nested_profile_sources(context: dict[str, Any]) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for key in ["task_profile", "profile_key", "route_profile", "profile"]:
        value = context.get(key)
        if isinstance(value, dict):
            output.append(value)
    output.append(context)
    return output


def profile_from_context(context: dict[str, Any]) -> dict[str, str]:
    profile: dict[str, str] = {}
    for source in nested_profile_sources(context):
        for key in PROFILE_KEYS:
            value = normalize_profile_value(key, source.get(key))
            if value:
                profile[key] = value
    return profile


def candidate_id_for(root: Path, context: dict[str, Any]) -> str:
    benchmark = slugify(str(context.get("benchmark") or "benchmark"))
    task = slugify(str(context.get("task_slug") or context.get("task") or context.get("task_family") or root.name))
    return f"{benchmark}__{task}"


def is_placeholder_context(context: dict[str, Any]) -> bool:
    for key in ["benchmark", "metric", "metric_direction", "budget_rounds"]:
        value = normalize_profile_value(key, context.get(key))
        if value == "":
            return True
    return False


def load_task_context_root(path: Path) -> dict[str, Any] | None:
    root = path.expanduser().resolve()
    context_path = root if root.name == "task_context.json" else root / "task_context.json"
    if not context_path.is_file():
        return None
    payload = read_json(context_path)
    if not isinstance(payload, dict):
        return None
    task_root = context_path.parent
    benchmark = str(payload.get("benchmark") or "").strip()
    task = str(payload.get("task_slug") or payload.get("task") or payload.get("task_family") or task_root.name).strip()
    blockers = execution_blockers(payload, task_root=task_root)
    candidate = {
        "candidate_id": candidate_id_for(task_root, payload),
        "benchmark": benchmark,
        "task": task,
        "task_root": str(task_root),
        "task_root_exists": task_root.exists(),
        "task_root_is_dir": task_root.is_dir(),
        "execution_ready": not blockers,
        "execution_blockers": blockers,
        "task_family": str(payload.get("task_family") or "").strip(),
        "source_path": str(context_path),
        "source_type": source_type_for(task_root),
        "direct_asset_status": str(payload.get("direct_asset_status") or "").strip(),
        "paper_claim_scope": str(payload.get("paper_claim_scope") or "").strip(),
        "profile": profile_from_context(payload),
        "placeholder_context": is_placeholder_context(payload),
    }
    return candidate


def load_catalog_json(path: Path) -> list[dict[str, Any]]:
    payload = read_json(path.expanduser().resolve())
    if isinstance(payload, dict):
        raw_rows = payload.get("tasks") or payload.get("candidates") or payload.get("benchmarks") or []
    elif isinstance(payload, list):
        raw_rows = payload
    else:
        raw_rows = []
    candidates: list[dict[str, Any]] = []
    for index, row in enumerate(raw_rows, start=1):
        if not isinstance(row, dict):
            continue
        root = Path(str(row.get("task_root") or row.get("root") or f"catalog_task_{index}")).expanduser()
        root_exists = truthy(row.get("task_root_exists")) if "task_root_exists" in row else root.exists()
        root_is_dir = truthy(row.get("task_root_is_dir")) if "task_root_is_dir" in row else root.is_dir()
        blockers = execution_blockers(row, task_root=root)
        execution_ready = truthy(row.get("execution_ready")) if "execution_ready" in row else not blockers
        profile = profile_from_context(row)
        source_type = normalized_source_type(root, row.get("source_type"))
        candidate = {
            "candidate_id": str(row.get("candidate_id") or candidate_id_for(root, row)),
            "benchmark": str(row.get("benchmark") or row.get("name") or "").strip(),
            "task": str(row.get("task") or row.get("task_slug") or row.get("task_family") or root.name).strip(),
            "task_root": str(root),
            "task_root_exists": root_exists,
            "task_root_is_dir": root_is_dir,
            "execution_ready": execution_ready,
            "execution_blockers": row.get("execution_blockers") if isinstance(row.get("execution_blockers"), list) else blockers,
            "task_family": str(row.get("task_family") or "").strip(),
            "source_path": str(path),
            "source_type": source_type,
            "direct_asset_status": str(row.get("direct_asset_status") or "").strip(),
            "paper_claim_scope": str(row.get("paper_claim_scope") or "").strip(),
            "profile": profile,
            "placeholder_context": is_placeholder_context(row),
        }
        candidates.append(candidate)
    return candidates


def discover_candidates(task_roots: list[Path], search_roots: list[Path], catalog_jsons: list[Path]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    paths: list[Path] = []
    paths.extend(task_roots)
    for search_root in search_roots:
        root = search_root.expanduser().resolve()
        if root.is_file() and root.name == "task_context.json":
            paths.append(root)
        elif root.is_dir():
            paths.extend(sorted(root.rglob("task_context.json")))
    for path in paths:
        candidate = load_task_context_root(path)
        if not candidate:
            continue
        key = (candidate["candidate_id"], str(Path(candidate["task_root"]).resolve()))
        if key in seen:
            continue
        seen.add(key)
        candidates.append(candidate)
    for catalog_path in catalog_jsons:
        for candidate in load_catalog_json(catalog_path):
            key = (candidate["candidate_id"], str(candidate["task_root"]))
            if key in seen:
                continue
            seen.add(key)
            candidates.append(candidate)
    return sorted(candidates, key=lambda item: (item["source_type"], item["benchmark"], item["task"]))


def score_candidate(slot_profile: dict[str, str], candidate: dict[str, Any]) -> dict[str, Any]:
    candidate_profile = candidate.get("profile") if isinstance(candidate.get("profile"), dict) else {}
    matched: list[str] = []
    missing: list[str] = []
    mismatched: list[str] = []
    for key, expected in sorted(slot_profile.items()):
        observed = normalize_profile_value(key, candidate_profile.get(key))
        if not observed:
            missing.append(key)
        elif observed == expected:
            matched.append(key)
        else:
            mismatched.append(f"{key}:{observed}!={expected}")
    denominator = max(1, len(slot_profile))
    score = (len(matched) - len(mismatched) * 2) / denominator
    source_penalty = 0.20 if candidate.get("source_type") in {"template", "example"} else 0.0
    placeholder_penalty = 0.15 if candidate.get("placeholder_context") else 0.0
    adjusted_score = round(score - source_penalty - placeholder_penalty, 4)
    if not matched and missing and not mismatched:
        status = "unprofiled_candidate"
    elif mismatched:
        status = "profile_mismatch_candidate"
    elif missing:
        status = "partial_profile_candidate"
    else:
        status = "exact_profile_candidate"
    if candidate.get("source_type") in {"template", "example"}:
        status = f"{status}_from_{candidate['source_type']}"
    return {
        "profile_score": adjusted_score,
        "matched_profile_fields": matched,
        "missing_profile_fields": missing,
        "mismatched_profile_fields": mismatched,
        "candidate_status": status,
    }


def ranked_candidates(slot_profile: dict[str, str], candidates: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    scored: list[dict[str, Any]] = []
    for candidate in candidates:
        match = score_candidate(slot_profile, candidate)
        scored.append({**candidate, **match})
    scored.sort(
        key=lambda item: (
            len(item["mismatched_profile_fields"]),
            -len(item["matched_profile_fields"]),
            len(item["missing_profile_fields"]),
            item.get("execution_ready") is False,
            item.get("task_root_is_dir") is False,
            item.get("source_type") in {"template", "example"},
            -float(item["profile_score"]),
            item["candidate_id"],
        )
    )
    return scored[: max(1, limit)]


def candidate_is_binding_candidate(
    candidate: dict[str, Any] | None,
    min_matched_profile_fields: int,
    allow_profile_mismatches: bool,
    allow_template_bindings: bool,
) -> bool:
    if not candidate:
        return False
    if candidate.get("source_type") in {"template", "example"} and not allow_template_bindings:
        return False
    if candidate.get("task_root_is_dir") is False:
        return False
    if candidate.get("execution_ready") is False:
        return False
    matched = candidate.get("matched_profile_fields")
    mismatched = candidate.get("mismatched_profile_fields")
    if not isinstance(matched, list) or len(matched) < max(0, min_matched_profile_fields):
        return False
    if mismatched and not allow_profile_mismatches:
        return False
    return True


def normalized_task_root(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    return str(Path(text).expanduser().resolve(strict=False))


def task_diversity_required(slot: dict[str, Any]) -> bool:
    return "task_diversity_required" in str(slot.get("notes") or "")


def profile_task_cross_coverage_required(slot: dict[str, Any]) -> bool:
    return "profile_task_cross_coverage_required" in str(slot.get("notes") or "")


def task_diversity_requirement(plan: dict[str, Any]) -> tuple[int, int, set[str]]:
    requirements = plan.get("requirements") if isinstance(plan.get("requirements"), dict) else {}
    current = plan.get("current") if isinstance(plan.get("current"), dict) else {}
    task_coverage = current.get("task_coverage") if isinstance(current.get("task_coverage"), dict) else {}
    task_counts = task_coverage.get("task_counts") if isinstance(task_coverage.get("task_counts"), dict) else {}
    min_outcomes_per_task = max(1, parse_int(requirements.get("min_outcomes_per_task")))
    min_distinct_tasks = max(0, parse_int(requirements.get("min_distinct_tasks")))
    existing_roots = {normalized_task_root(root) for root in task_counts if normalized_task_root(root)}
    existing_qualified = sum(1 for count in task_counts.values() if parse_int(count) >= min_outcomes_per_task)
    return max(0, min_distinct_tasks - existing_qualified), min_outcomes_per_task, existing_roots


def expected_slots(plan: dict[str, Any]) -> list[dict[str, Any]]:
    rows = plan.get("task_binding_slots")
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict)]


def csv_join(values: list[str]) -> str:
    return ";".join(values)


def candidate_notes(candidate: dict[str, Any]) -> str:
    pieces: list[str] = []
    if candidate.get("source_type") in {"template", "example"}:
        pieces.append(f"{candidate['source_type']}_source_not_evidence")
    if candidate.get("placeholder_context"):
        pieces.append("placeholder_context")
    if candidate.get("paper_claim_scope"):
        pieces.append(str(candidate["paper_claim_scope"]))
    return " | ".join(pieces)


def build_binding_row(
    slot: dict[str, Any],
    top: dict[str, Any] | None,
    *,
    min_matched_profile_fields: int,
    allow_profile_mismatches: bool,
    allow_template_bindings: bool,
) -> dict[str, Any]:
    row = {field: slot.get(field, "") for field in TASK_BINDING_FIELDS}
    if not candidate_is_binding_candidate(top, min_matched_profile_fields, allow_profile_mismatches, allow_template_bindings):
        row["binding_status"] = "unbound"
        if top:
            row["notes"] = (
                f"top_candidate_below_binding_threshold; candidate_id={top['candidate_id']}; "
                f"status={top['candidate_status']}; score={top['profile_score']}; "
                f"matched={csv_join(top['matched_profile_fields']) or '-'}; "
                f"missing={csv_join(top['missing_profile_fields']) or '-'}; "
                f"mismatch={csv_join(top['mismatched_profile_fields']) or '-'}"
            )
        else:
            row["notes"] = "no_candidate_available"
        return row
    row.update(
        {
            "benchmark": top.get("benchmark", ""),
            "task": top.get("task", ""),
            "task_root": top.get("task_root", ""),
            "binding_status": "candidate",
            "notes": (
                f"candidate_id={top['candidate_id']}; status={top['candidate_status']}; "
                f"score={top['profile_score']}; matched={csv_join(top['matched_profile_fields']) or '-'}; "
                f"missing={csv_join(top['missing_profile_fields']) or '-'}; "
                f"mismatch={csv_join(top['mismatched_profile_fields']) or '-'}"
            ),
        }
    )
    return row


def diversity_unbound_row(slot: dict[str, Any], *, required_new_roots: int, available_new_roots: int) -> dict[str, Any]:
    row = {field: slot.get(field, "") for field in TASK_BINDING_FIELDS}
    row["binding_status"] = "unbound"
    row["notes"] = (
        "insufficient_distinct_task_candidates_for_task_diversity; "
        f"requires_new_task_roots={required_new_roots}; available_new_task_roots={available_new_roots}"
    )
    return row


def cross_coverage_unbound_row(slot: dict[str, Any], *, required_new_roots: int, available_new_roots: int) -> dict[str, Any]:
    row = {field: slot.get(field, "") for field in TASK_BINDING_FIELDS}
    row["binding_status"] = "unbound"
    row["notes"] = (
        "insufficient_distinct_task_candidates_for_profile_task_cross_coverage; "
        f"requires_new_task_roots={required_new_roots}; available_new_task_roots={available_new_roots}"
    )
    return row


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fieldnames})


def candidate_csv_row(slot: dict[str, Any], candidate: dict[str, Any], rank: int) -> dict[str, Any]:
    return {
        "profile_bucket": slot.get("profile_bucket", ""),
        "profile_slug": slot.get("profile_slug", ""),
        "outcome_slot": slot.get("outcome_slot", ""),
        "candidate_rank": rank,
        "candidate_id": candidate.get("candidate_id", ""),
        "benchmark": candidate.get("benchmark", ""),
        "task": candidate.get("task", ""),
        "task_root": candidate.get("task_root", ""),
        "task_family": candidate.get("task_family", ""),
        "source_type": candidate.get("source_type", ""),
        "direct_asset_status": candidate.get("direct_asset_status", ""),
        "profile_score": candidate.get("profile_score", ""),
        "matched_profile_fields": csv_join(candidate.get("matched_profile_fields", [])),
        "missing_profile_fields": csv_join(candidate.get("missing_profile_fields", [])),
        "mismatched_profile_fields": csv_join(candidate.get("mismatched_profile_fields", [])),
        "candidate_status": candidate.get("candidate_status", ""),
        "notes": candidate_notes(candidate),
    }


def render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Outcome Binding Candidates",
        "",
        f"- Plan: `{payload['plan_json']}`",
        f"- Slots: `{payload['slot_count']}`",
        f"- Candidate task sources: `{payload['candidate_source_count']}`",
        f"- Filled candidate rows: `{payload['candidate_binding_count']}`",
        "",
        "| profile | outcome | top candidate | score | status |",
        "| --- | --- | --- | ---: | --- |",
    ]
    for slot in payload["slots"]:
        top = slot.get("top_candidate") or {}
        lines.append(
            "| {profile} | {outcome} | {candidate} | {score} | {status} |".format(
                profile=slot["profile_bucket"],
                outcome=slot["outcome_slot"],
                candidate=top.get("candidate_id", "-"),
                score=top.get("profile_score", "-"),
                status=top.get("candidate_status", "unbound"),
            )
        )
    lines.extend(
        [
            "",
            payload["claim_boundary"],
            "",
        ]
    )
    return "\n".join(lines)


def build_candidates(
    *,
    plan_path: Path,
    output_dir: Path,
    task_roots: list[Path],
    search_roots: list[Path],
    catalog_jsons: list[Path],
    max_candidates_per_slot: int,
    min_matched_profile_fields: int,
    allow_profile_mismatches: bool,
    allow_template_bindings: bool,
) -> dict[str, Any]:
    plan = read_json(plan_path)
    if not isinstance(plan, dict):
        raise ValueError(f"Expected plan JSON object: {plan_path}")
    slots = expected_slots(plan)
    candidates = discover_candidates(task_roots, search_roots, catalog_jsons)
    required_new_roots, min_outcomes_per_task, existing_roots = task_diversity_requirement(plan)
    ranked_by_slot: list[tuple[dict[str, Any], dict[str, str], list[dict[str, Any]]]] = []
    available_diversity_roots: list[str] = []
    seen_diversity_roots: set[str] = set()
    available_cross_coverage_roots: list[str] = []
    seen_cross_coverage_roots: set[str] = set()
    cross_coverage_slot_count = 0
    for slot in slots:
        slot_profile = parse_profile_bucket(str(slot.get("profile_bucket") or ""))
        ranked = ranked_candidates(slot_profile, candidates, max_candidates_per_slot) if candidates else []
        ranked_by_slot.append((slot, slot_profile, ranked))
        if profile_task_cross_coverage_required(slot):
            cross_coverage_slot_count += 1
        for candidate in ranked:
            if not candidate_is_binding_candidate(
                candidate,
                min_matched_profile_fields,
                allow_profile_mismatches,
                allow_template_bindings,
            ):
                continue
            root = normalized_task_root(candidate.get("task_root"))
            if not root or root in existing_roots:
                continue
            if task_diversity_required(slot) and root not in seen_diversity_roots:
                seen_diversity_roots.add(root)
                available_diversity_roots.append(root)
            if profile_task_cross_coverage_required(slot) and root not in seen_cross_coverage_roots:
                seen_cross_coverage_roots.add(root)
                available_cross_coverage_roots.append(root)
    diversity_candidate_shortfall = max(0, required_new_roots - len(available_diversity_roots))
    required_cross_coverage_roots = 1 if cross_coverage_slot_count > 0 else 0
    cross_coverage_candidate_shortfall = max(0, required_cross_coverage_roots - len(available_cross_coverage_roots))
    candidate_rows: list[dict[str, Any]] = []
    binding_rows: list[dict[str, Any]] = []
    slot_payloads: list[dict[str, Any]] = []
    diversity_slot_index = 0
    cross_coverage_slot_index = 0
    for slot, slot_profile, ranked in ranked_by_slot:
        top = ranked[0] if ranked else None
        if task_diversity_required(slot) and required_new_roots > 0 and diversity_candidate_shortfall > 0:
            binding_row = diversity_unbound_row(
                slot,
                required_new_roots=required_new_roots,
                available_new_roots=len(available_diversity_roots),
            )
        elif profile_task_cross_coverage_required(slot) and cross_coverage_candidate_shortfall > 0:
            binding_row = cross_coverage_unbound_row(
                slot,
                required_new_roots=required_cross_coverage_roots,
                available_new_roots=len(available_cross_coverage_roots),
            )
        else:
            if task_diversity_required(slot) and required_new_roots > 0 and available_diversity_roots:
                target_root = available_diversity_roots[
                    min(required_new_roots - 1, diversity_slot_index // min_outcomes_per_task)
                ]
                top = next((candidate for candidate in ranked if normalized_task_root(candidate.get("task_root")) == target_root), top)
                diversity_slot_index += 1
            elif profile_task_cross_coverage_required(slot) and available_cross_coverage_roots:
                target_root = available_cross_coverage_roots[
                    min(len(available_cross_coverage_roots) - 1, cross_coverage_slot_index // min_outcomes_per_task)
                ]
                top = next((candidate for candidate in ranked if normalized_task_root(candidate.get("task_root")) == target_root), top)
                cross_coverage_slot_index += 1
            binding_row = build_binding_row(
                slot,
                top,
                min_matched_profile_fields=min_matched_profile_fields,
                allow_profile_mismatches=allow_profile_mismatches,
                allow_template_bindings=allow_template_bindings,
            )
        binding_rows.append(binding_row)
        for rank, candidate in enumerate(ranked, start=1):
            candidate_rows.append(candidate_csv_row(slot, candidate, rank))
        slot_payloads.append(
            {
                "profile_bucket": slot.get("profile_bucket", ""),
                "profile_slug": slot.get("profile_slug", ""),
                "outcome_slot": slot.get("outcome_slot", ""),
                "required_matched_seeds": slot.get("required_matched_seeds", ""),
                "required_arms": slot.get("required_arms", ""),
                "target_profile": slot_profile,
                "top_candidate": top,
                "candidate_count": len(ranked),
                "binding_status": binding_row["binding_status"],
                "binding_notes": binding_row["notes"],
            }
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "contract_version": CONTRACT_VERSION,
        "status": "ok",
        "plan_json": display_path(plan_path),
        "slot_count": len(slots),
        "candidate_source_count": len(candidates),
        "candidate_binding_count": sum(1 for row in binding_rows if row["binding_status"] == "candidate"),
        "unbound_candidate_slot_count": sum(1 for row in binding_rows if row["binding_status"] == "unbound"),
        "task_diversity_candidate_check": {
            "required_new_task_roots": required_new_roots,
            "min_outcomes_per_task": min_outcomes_per_task,
            "available_new_task_roots": len(available_diversity_roots),
            "shortfall": diversity_candidate_shortfall,
        },
        "profile_task_cross_coverage_candidate_check": {
            "required_new_task_roots": required_cross_coverage_roots,
            "min_outcomes_per_task": min_outcomes_per_task,
            "available_new_task_roots": len(available_cross_coverage_roots),
            "shortfall": cross_coverage_candidate_shortfall,
        },
        "max_candidates_per_slot": max(1, max_candidates_per_slot),
        "binding_threshold": {
            "min_matched_profile_fields": max(0, min_matched_profile_fields),
            "allow_profile_mismatches": allow_profile_mismatches,
            "allow_template_bindings": allow_template_bindings,
        },
        "candidate_sources": candidates,
        "slots": slot_payloads,
        "claim_boundary": (
            "These rows are candidate bindings only. They are not completed outcomes, not evidence of positive effect, "
            "and are intentionally written with binding_status=candidate so outcome-bindings-validate will reject them "
            "until concrete benchmark roots are reviewed and marked bound or ready."
        ),
    }
    json_path = output_dir / "outcome_binding_candidates.json"
    candidates_csv = output_dir / "outcome_binding_candidates.csv"
    candidate_bindings_csv = output_dir / "candidate_task_bindings.csv"
    md_path = output_dir / "outcome_binding_candidates.md"
    payload["outcome_binding_candidates_json"] = str(json_path.resolve())
    payload["outcome_binding_candidates_csv"] = str(candidates_csv.resolve())
    payload["candidate_task_bindings_csv"] = str(candidate_bindings_csv.resolve())
    payload["outcome_binding_candidates_md"] = str(md_path.resolve())
    write_json(json_path, payload)
    write_csv(candidates_csv, CANDIDATE_FIELDS, candidate_rows)
    write_csv(candidate_bindings_csv, TASK_BINDING_FIELDS, binding_rows)
    md_path.write_text(render_markdown(payload), encoding="utf-8")
    return {
        "status": "ok",
        "outcome_binding_candidates_json": str(json_path.resolve()),
        "outcome_binding_candidates_csv": str(candidates_csv.resolve()),
        "candidate_task_bindings_csv": str(candidate_bindings_csv.resolve()),
        "outcome_binding_candidates_md": str(md_path.resolve()),
        "slot_count": len(slots),
        "candidate_source_count": len(candidates),
        "candidate_binding_count": payload["candidate_binding_count"],
        "unbound_candidate_slot_count": payload["unbound_candidate_slot_count"],
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan-json", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--task-root", action="append", type=Path, default=[], help="Task root containing task_context.json. Repeatable.")
    parser.add_argument("--search-root", action="append", type=Path, default=[], help="Directory to search recursively for task_context.json. Repeatable.")
    parser.add_argument("--catalog-json", action="append", type=Path, default=[], help="JSON catalog with tasks/candidates. Repeatable.")
    parser.add_argument("--max-candidates-per-slot", type=int, default=3)
    parser.add_argument(
        "--min-matched-profile-fields",
        type=int,
        default=2,
        help="Minimum exact profile fields required before writing a row into candidate_task_bindings.csv.",
    )
    parser.add_argument(
        "--allow-profile-mismatches",
        action="store_true",
        help="Allow candidate_task_bindings.csv rows even when matched candidates have profile mismatches.",
    )
    parser.add_argument(
        "--allow-template-bindings",
        action="store_true",
        help="Allow template/example sources to be copied into candidate_task_bindings.csv. Intended only for development fixtures.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    result = build_candidates(
        plan_path=args.plan_json.expanduser().resolve(),
        output_dir=args.output_dir.expanduser().resolve(),
        task_roots=args.task_root,
        search_roots=args.search_root,
        catalog_jsons=args.catalog_json,
        max_candidates_per_slot=args.max_candidates_per_slot,
        min_matched_profile_fields=args.min_matched_profile_fields,
        allow_profile_mismatches=args.allow_profile_mismatches,
        allow_template_bindings=args.allow_template_bindings,
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
