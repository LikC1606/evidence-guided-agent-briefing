#!/usr/bin/env python3
"""Discover completed EGAB runs and build a route outcome memory bank."""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any

try:
    from scripts.build_route_outcome_memory import build_memory, leakage_safe_provenance, parse_int, read_json, write_json
    from scripts.build_route_outcome_memory_bank import build_bank
except ModuleNotFoundError:
    from build_route_outcome_memory import build_memory, leakage_safe_provenance, parse_int, read_json, write_json
    from build_route_outcome_memory_bank import build_bank


ROOT = Path(__file__).resolve().parents[1]
DISCOVERY_VERSION = "egab.route_outcome_memory_bank_from_runs.v1"
FIXTURE_PATH_PARTS = {"examples", "templates"}
FIXTURE_EXCLUSION_REASON = (
    "comparison is under an examples/templates fixture path; pass --include-examples only for development checks, "
    "not for probability claims"
)


def display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(ROOT))
    except ValueError:
        return str(resolved)


def slug_for_path(path: Path) -> str:
    text = display_path(path)
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_").lower()[:120] or "memory"


def fixture_path_reason(path: Path) -> str:
    resolved = path.resolve()
    try:
        parts = resolved.relative_to(ROOT).parts
    except ValueError:
        parts = resolved.parts
    return FIXTURE_EXCLUSION_REASON if any(part in FIXTURE_PATH_PARTS for part in parts) else ""


def comparison_paths(roots: list[Path]) -> list[Path]:
    paths: set[Path] = set()
    for root in roots:
        root = root.expanduser().resolve()
        if root.is_file() and root.name == "matched_arm_comparison.json":
            paths.add(root)
            continue
        if root.is_dir():
            paths.update(path for path in root.rglob("matched_arm_comparison.json") if path.is_file())
    return sorted(paths)


def candidate_task_roots(comparison_path: Path) -> list[Path]:
    candidates: list[Path] = []

    def add(path: Path) -> None:
        resolved = path.resolve()
        if resolved not in candidates:
            candidates.append(resolved)

    for ancestor in [comparison_path.parent, *comparison_path.parents]:
        if (ancestor / "policy_ir.json").is_file():
            add(ancestor)
        if (ancestor / "task" / "policy_ir.json").is_file():
            add(ancestor / "task")
        if (ancestor.parent / "task" / "policy_ir.json").is_file():
            add(ancestor.parent / "task")
    return candidates


def route_clusters(policy_ir: dict[str, Any]) -> list[dict[str, Any]]:
    rows = policy_ir.get("route_clusters")
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict)]


def profile_is_complete(policy_ir: dict[str, Any]) -> tuple[bool, list[str]]:
    profile = policy_ir.get("task_profile")
    if not isinstance(profile, dict):
        return False, ["policy_ir.task_profile missing"]
    reasons: list[str] = []
    for key in ["execution_mode", "domain_pack", "metric_direction"]:
        value = str(profile.get(key) or "").strip()
        if value in {"", "unknown", "mixed"}:
            reasons.append(f"task_profile.{key} is `{value or 'missing'}`")
    return not reasons, reasons


def route_mechanisms_are_complete(policy_ir: dict[str, Any]) -> tuple[bool, list[str]]:
    clusters = route_clusters(policy_ir)
    if not clusters:
        return False, ["policy_ir.route_clusters missing or empty"]
    reasons: list[str] = []
    for index, row in enumerate(clusters):
        mechanisms = row.get("mechanisms")
        if not isinstance(mechanisms, list) or not any(str(item).strip() for item in mechanisms):
            family = str(row.get("family") or f"route_clusters[{index}]")
            reasons.append(f"{family} lacks mechanism tags")
    return not reasons, reasons


def comparison_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows = payload.get("comparisons")
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict)]


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def resolve_source_valid_run_csv(comparison: dict[str, Any], comparison_path: Path) -> Path | None:
    raw = str(comparison.get("source_valid_run_csv") or "").strip()
    if not raw:
        return None
    path = Path(raw).expanduser()
    if path.is_absolute():
        return path
    candidates = [
        comparison_path.parent / path,
        comparison_path.parent.parent / path,
        ROOT / path,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    return candidates[0].resolve()


def resolve_run_dir(row: dict[str, str], valid_run_csv: Path) -> Path:
    raw = Path(str(row.get("run_dir") or "")).expanduser()
    if raw.is_absolute():
        return raw
    candidates = [valid_run_csv.parent / raw, valid_run_csv.parent.parent / raw]
    root_value = str(row.get("run_root") or "").strip()
    if root_value:
        candidates.append(Path(root_value).expanduser() / raw)
    for candidate in candidates:
        if candidate.exists():
            return candidate.resolve()
    return candidates[0].resolve()


def read_run_contract(run_dir: Path) -> tuple[dict[str, Any] | None, str]:
    candidates = [
        run_dir / "deepscientist_input" / "egab_run_contract.json",
        run_dir / "egab_run_contract.json",
        run_dir / "input" / "egab_run_contract.json",
    ]
    for candidate in candidates:
        if candidate.is_file():
            try:
                payload = read_json(candidate)
            except Exception as exc:
                return None, f"invalid run contract {display_path(candidate)}: {exc}"
            return payload, ""
    return None, f"missing egab_run_contract.json under {display_path(run_dir)}"


def selected_candidate_mount_audit_errors(contract: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    mount_audit = contract.get("mount_audit")
    if not isinstance(mount_audit, dict) or not mount_audit:
        return ["VERIFIED run contract missing mount_audit"]
    selected = mount_audit.get("selected_agent_brief_candidate")
    selected = selected if isinstance(selected, dict) else {}
    if not selected:
        errors.append("mount_audit missing selected_agent_brief_candidate")
        return errors
    if selected.get("status") == "failed":
        audit_errors = selected.get("errors")
        detail = "; ".join(str(item) for item in audit_errors[:5]) if isinstance(audit_errors, list) else "unknown selected-candidate audit failure"
        errors.append(f"selected_agent_brief_candidate audit failed: {detail}")
    repair_audit = selected.get("future_only_repair_spec_audit") if isinstance(selected.get("future_only_repair_spec_audit"), dict) else {}
    action_count = int(repair_audit.get("action_count") or 0)
    if action_count > 0:
        if int(repair_audit.get("spec_count") or 0) < action_count:
            errors.append("selected_agent_brief_candidate audit lacks repair_spec coverage")
        if repair_audit.get("required_fields_present") is not True:
            missing = repair_audit.get("missing_fields")
            detail = ", ".join(str(item) for item in missing[:5]) if isinstance(missing, list) and missing else "unknown missing fields"
            errors.append(f"selected_agent_brief_candidate repair specs incomplete: {detail}")
        gates = repair_audit.get("validation_gates")
        if not isinstance(gates, list) or not gates:
            errors.append("selected_agent_brief_candidate repair specs lack validation gates")
    return errors


def probability_claim_provenance_errors(
    comparison: dict[str, Any],
    comparison_path: Path,
    metric: str,
    min_matched_seeds: int,
) -> list[str]:
    valid_run_csv = resolve_source_valid_run_csv(comparison, comparison_path)
    if valid_run_csv is None:
        return ["matched comparison lacks source_valid_run_csv for probability claim"]
    if not valid_run_csv.is_file():
        return [f"source_valid_run_csv not found for probability claim: {display_path(valid_run_csv)}"]
    try:
        rows = read_csv_rows(valid_run_csv)
    except Exception as exc:
        return [f"cannot read source_valid_run_csv for probability claim: {exc}"]
    pair_rows = [row for row in comparison_rows(comparison) if str(row.get("metric") or "") == metric]
    pair_seeds = {
        str(pair.get("seed_base") or "").strip()
        for row in pair_rows
        for pair in row.get("pairs", [])
        if isinstance(pair, dict)
    }
    verified_rows = [
        row
        for row in rows
        if str(row.get("arm") or "") == "VERIFIED_POLICY_BRIEF"
        and (not pair_seeds or str(row.get("seed_base") or "").strip() in pair_seeds)
    ]
    if len(verified_rows) < min_matched_seeds:
        return [
            "source_valid_run_csv has fewer VERIFIED_POLICY_BRIEF rows than matched seeds "
            f"for probability claim: {len(verified_rows)} < {min_matched_seeds}"
        ]
    errors: list[str] = []
    for row in verified_rows:
        seed = str(row.get("seed_base") or "unknown")
        run_dir = resolve_run_dir(row, valid_run_csv)
        contract, contract_error = read_run_contract(run_dir)
        if contract_error:
            errors.append(f"VERIFIED seed {seed}: {contract_error}")
            continue
        audit_errors = selected_candidate_mount_audit_errors(contract or {})
        errors.extend(f"VERIFIED seed {seed}: {error}" for error in audit_errors)
    return errors


def eligible_metric(comparison: dict[str, Any], metric: str | None, min_matched_seeds: int) -> tuple[str | None, list[str]]:
    rows = comparison_rows(comparison)
    if not rows:
        return None, ["comparison contains no metric rows"]
    if metric:
        rows = [row for row in rows if str(row.get("metric") or "") == metric]
        if not rows:
            return None, [f"metric `{metric}` not found"]
    for row in rows:
        matched = parse_int(row.get("matched_seed_count"))
        metric_name = str(row.get("metric") or "")
        if matched >= min_matched_seeds:
            return metric_name, []
    available = ", ".join(
        f"{row.get('metric')}:{parse_int(row.get('matched_seed_count'))}" for row in rows
    )
    return None, [f"no metric has matched_seed_count >= {min_matched_seeds}; available {available}"]


def eligible_pair(
    comparison_path: Path,
    metric: str | None,
    min_matched_seeds: int,
    *,
    for_probability_claim: bool,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    skipped = {
        "comparison_json": display_path(comparison_path),
        "candidate_task_roots": [display_path(path) for path in candidate_task_roots(comparison_path)],
        "reasons": [],
    }
    try:
        comparison = read_json(comparison_path)
    except Exception as exc:
        skipped["reasons"].append(f"cannot read comparison: {exc}")
        return None, skipped
    selected_metric, metric_reasons = eligible_metric(comparison, metric, min_matched_seeds)
    if metric_reasons:
        skipped["reasons"].extend(metric_reasons)
        return None, skipped
    if for_probability_claim:
        provenance_reasons = probability_claim_provenance_errors(
            comparison,
            comparison_path,
            str(selected_metric),
            min_matched_seeds,
        )
        if provenance_reasons:
            skipped["reasons"].extend(provenance_reasons)
            return None, skipped
    for task_root in candidate_task_roots(comparison_path):
        try:
            policy_ir = read_json(task_root / "policy_ir.json")
        except Exception as exc:
            skipped["reasons"].append(f"{display_path(task_root)} policy_ir unreadable: {exc}")
            continue
        profile_ok, profile_reasons = profile_is_complete(policy_ir)
        mechanisms_ok, mechanism_reasons = route_mechanisms_are_complete(policy_ir)
        if profile_ok and mechanisms_ok:
            return {
                "task_root": task_root,
                "comparison_json": comparison_path,
                "metric": selected_metric,
            }, skipped
        skipped["reasons"].extend(
            f"{display_path(task_root)}: {reason}" for reason in profile_reasons + mechanism_reasons
        )
    if not skipped["candidate_task_roots"]:
        skipped["reasons"].append("no candidate task root with policy_ir.json found")
    return None, skipped


def build_bank_from_runs(
    *,
    roots: list[Path],
    output: Path,
    memory_output_dir: Path,
    metric: str | None,
    provenance: str,
    uses_current_ablation: bool,
    min_matched_seeds: int,
    positive_threshold: float,
    negative_threshold: float,
    allow_empty: bool,
    include_examples: bool,
    for_probability_claim: bool,
) -> dict[str, Any]:
    if for_probability_claim:
        claim_errors: list[str] = []
        if include_examples:
            claim_errors.append("--include-examples is not allowed for probability claims")
        if uses_current_ablation:
            claim_errors.append("--uses-current-ablation is not allowed for probability claims")
        if not leakage_safe_provenance(provenance, uses_current_ablation):
            claim_errors.append("provenance is not leakage-safe for probability claims")
        if claim_errors:
            return {
                "status": "failed",
                "reason": "probability_claim_safety_check_failed",
                "errors": claim_errors,
            }
    eligible: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for comparison_path in comparison_paths(roots):
        fixture_reason = "" if include_examples else fixture_path_reason(comparison_path)
        if fixture_reason:
            skipped.append(
                {
                    "comparison_json": display_path(comparison_path),
                    "candidate_task_roots": [display_path(path) for path in candidate_task_roots(comparison_path)],
                    "reasons": [fixture_reason],
                }
            )
            continue
        pair, skip_record = eligible_pair(
            comparison_path,
            metric,
            min_matched_seeds,
            for_probability_claim=for_probability_claim,
        )
        if pair:
            eligible.append(pair)
        else:
            skipped.append(skip_record)
    if not eligible and not allow_empty:
        return {
            "status": "failed",
            "reason": "no eligible completed run pairs found",
            "discovery": {
                "contract_version": DISCOVERY_VERSION,
                "roots": [display_path(path) for path in roots],
                "comparison_count": len(skipped),
                "eligible_count": 0,
                "skipped_count": len(skipped),
                "skipped": skipped,
                "include_examples": include_examples,
            },
        }

    memory_output_dir.mkdir(parents=True, exist_ok=True)
    memory_paths: list[Path] = []
    eligible_records: list[dict[str, Any]] = []
    for index, pair in enumerate(eligible, start=1):
        comparison_path = Path(pair["comparison_json"])
        memory_path = memory_output_dir / f"{index:03d}_{slug_for_path(comparison_path)}.json"
        memory = build_memory(
            task_roots=[Path(pair["task_root"])],
            comparison_paths=[comparison_path],
            metric=str(pair["metric"]) if pair.get("metric") else metric,
            provenance=provenance,
            uses_current_ablation=uses_current_ablation,
            min_matched_seeds=min_matched_seeds,
            positive_threshold=positive_threshold,
            negative_threshold=negative_threshold,
        )
        write_json(memory_path, memory)
        memory_paths.append(memory_path)
        eligible_records.append(
            {
                "task_root": display_path(Path(pair["task_root"])),
                "comparison_json": display_path(comparison_path),
                "metric": pair.get("metric"),
                "memory": display_path(memory_path),
            }
        )

    bank = build_bank(memory_paths)
    bank["discovery"] = {
        "contract_version": DISCOVERY_VERSION,
        "roots": [display_path(path) for path in roots],
        "comparison_count": len(eligible) + len(skipped),
        "eligible_count": len(eligible),
        "skipped_count": len(skipped),
        "eligible": eligible_records,
        "skipped": skipped,
        "min_matched_seeds": min_matched_seeds,
        "metric": metric or "first_eligible_metric",
        "include_examples": include_examples,
        "for_probability_claim": for_probability_claim,
    }
    write_json(output, bank)
    return {
        "status": "ok",
        "output": str(output.resolve()),
        "memory_count": bank["memory_count"],
        "eligible_count": len(eligible),
        "skipped_count": len(skipped),
        "memory_output_dir": str(memory_output_dir.resolve()),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, action="append", default=[], help="Root to scan for matched_arm_comparison.json. Repeatable; defaults to the current directory.")
    parser.add_argument("--output", type=Path, required=True, help="Write route_outcome_memory_bank.json here.")
    parser.add_argument("--memory-output-dir", type=Path, help="Directory for derived route_outcome_memory.json files. Defaults next to --output.")
    parser.add_argument("--metric", help="Specific metric to use from comparisons. Defaults to first metric meeting --min-matched-seeds.")
    parser.add_argument("--provenance", required=True, help="Historical source label, e.g. `completed pilot before current ablation`.")
    parser.add_argument("--uses-current-ablation", action="store_true", help="Mark generated memories unsafe for treatment-brief compilation.")
    parser.add_argument("--min-matched-seeds", type=int, default=2)
    parser.add_argument("--positive-threshold", type=float, default=0.0)
    parser.add_argument("--negative-threshold", type=float, default=0.0)
    parser.add_argument("--allow-empty", action="store_true", help="Write an empty bank instead of failing when no eligible pairs are found.")
    parser.add_argument("--include-examples", action="store_true", help="Include examples/templates fixture paths. Use for development checks only, not probability claims.")
    parser.add_argument("--for-probability-claim", action="store_true", help="Fail fast unless discovery settings and provenance are safe for probability claims.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    roots = [path.expanduser().resolve() for path in (args.root or [Path(".")])]
    output = args.output.expanduser().resolve()
    memory_output_dir = (
        args.memory_output_dir.expanduser().resolve()
        if args.memory_output_dir
        else output.parent / f"{output.stem}_memories"
    )
    result = build_bank_from_runs(
        roots=roots,
        output=output,
        memory_output_dir=memory_output_dir,
        metric=args.metric,
        provenance=args.provenance,
        uses_current_ablation=args.uses_current_ablation,
        min_matched_seeds=args.min_matched_seeds,
        positive_threshold=args.positive_threshold,
        negative_threshold=args.negative_threshold,
        allow_empty=args.allow_empty,
        include_examples=args.include_examples,
        for_probability_claim=args.for_probability_claim,
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result.get("status") == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
