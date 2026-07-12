#!/usr/bin/env python3
"""Curate valid EGAB ablation runs before paper-facing claims."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from statistics import mean
from typing import Any


OUTPUT_FIELDS = [
    "claim_tier",
    "include_reason",
    "run_root",
    "run_dir",
    "task_id",
    "framework",
    "arm",
    "seed_base",
    "status",
    "candidate_runs",
    "max_runs",
    "best_score",
    "best_val_bpb",
    "route_rounds",
    "route_invalid_proposal_rate",
    "route_repeat_failure_rate",
    "route_entropy",
    "route_time_to_best_round",
    "context_contract_ok",
    "policy_ir_verified",
    "mounted_artifacts",
    "expected_artifact_hash",
    "mounted_artifact_hash",
    "arm_artifact_contract_checked",
    "arm_artifact_contract_ok",
    "arm_artifact_contract_errors",
    "evidence_snapshot_sha256",
    "prior_use_trace_status",
]

VALID_RUN_VERSION = "egab.valid_run_curation.v1"

EXCLUDED_FIELDS = [
    "run_root",
    "run_dir",
    "task_id",
    "framework",
    "arm",
    "seed_base",
    "status",
    "candidate_runs",
    "max_runs",
    "route_rounds",
    "arm_artifact_contract_checked",
    "arm_artifact_contract_ok",
    "arm_artifact_contract_errors",
    "evidence_snapshot_sha256",
    "prior_use_trace_status",
    "exclude_reason",
]

SUMMARY_METRICS = [
    "best_score",
    "best_val_bpb",
    "route_invalid_proposal_rate",
    "route_repeat_failure_rate",
    "route_entropy",
    "route_time_to_best_round",
]
STANDARD_ARM_CONTRACTS = {
    "NO_BRIEF": {
        "required": [],
        "forbidden": [
            "agent_brief.md",
            "policy_ir.json",
            "evidence_registry.json",
            "memo_for_review.md",
            "reviewed_memo_v2.md",
            "free_text_brief.md",
        ],
    },
    "FREE_TEXT_BRIEF": {
        "required": ["free_text_brief.md"],
        "forbidden": [
            "agent_brief.md",
            "policy_ir.json",
            "evidence_registry.json",
            "memo_for_review.md",
            "reviewed_memo_v2.md",
        ],
    },
    "VERIFIED_POLICY_BRIEF": {
        "required": ["agent_brief.md", "policy_ir.json"],
        "forbidden": [
            "free_text_brief.md",
            "evidence_registry.json",
            "memo_for_review.md",
            "reviewed_memo_v2.md",
        ],
    },
}
DIAGNOSTIC_ARM_CONTRACTS = {
    "IRRELEVANT_BRIEF": {
        "required": ["irrelevant_brief.md"],
        "forbidden": [
            "agent_brief.md",
            "policy_ir.json",
            "evidence_registry.json",
            "memo_for_review.md",
            "reviewed_memo_v2.md",
            "search_only_brief.md",
        ],
    },
    "SEARCH_ONLY": {
        "required": ["search_only_brief.md"],
        "forbidden": [
            "agent_brief.md",
            "policy_ir.json",
            "evidence_registry.json",
            "memo_for_review.md",
            "reviewed_memo_v2.md",
            "irrelevant_brief.md",
        ],
    },
}
SOFT_PRIOR_ARM_CONTRACTS = {
    "NO_PRIOR": {
        "required": [],
        "forbidden": ["evidence.json", "prior.md", "prior.json", "sources"],
    },
    "EVIDENCE_ONLY": {
        "required": ["evidence.json", "sources"],
        "forbidden": ["prior.md", "prior.json"],
    },
    "SOFT_PRIOR": {
        "required": ["evidence.json", "sources", "prior.md", "prior.json"],
        "forbidden": [],
    },
}
BAYESIAN_PRIOR_ARM_CONTRACTS = {
    "UNIFORM_PRIOR": {
        "required": ["evidence.json", "sources", "prior.md", "prior.json"],
        "forbidden": [],
    },
    "EGAB_PRIOR": {
        "required": ["evidence.json", "sources", "prior.md", "prior.json"],
        "forbidden": [],
    },
    "PERMUTED_PRIOR": {
        "required": ["evidence.json", "sources", "prior.md", "prior.json"],
        "forbidden": [],
    },
}
ARM_CONTRACTS = {
    **STANDARD_ARM_CONTRACTS,
    **DIAGNOSTIC_ARM_CONTRACTS,
    **SOFT_PRIOR_ARM_CONTRACTS,
    **BAYESIAN_PRIOR_ARM_CONTRACTS,
}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fields})


def parse_int(value: object) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def parse_float(value: object) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def as_bool(value: object) -> bool:
    return str(value).strip().lower() in {"true", "1", "yes", "ok"}


def split_artifacts(value: object) -> list[str]:
    text = str(value or "").strip()
    if not text or text.upper() in {"NONE", "NO_ARTIFACTS", "NULL"}:
        return []
    return [item.strip() for item in text.replace(",", ";").split(";") if item.strip()]


def artifact_basename(value: str) -> str:
    return Path(value).name


def artifact_contract_checked(row: dict[str, Any], require_contract: bool) -> bool:
    if require_contract and str(row.get("arm", "")) in ARM_CONTRACTS:
        return True
    return any(
        str(row.get(field, "")).strip()
        for field in (
            "mounted_artifacts",
            "expected_artifact_hash",
            "mounted_artifact_hash",
        )
    )


def artifact_contract_errors(row: dict[str, Any], require_contract: bool) -> list[str]:
    arm = str(row.get("arm", ""))
    checked = artifact_contract_checked(row, require_contract)
    if not checked:
        return []
    errors: list[str] = []
    mounted = [
        artifact_basename(item)
        for item in split_artifacts(row.get("mounted_artifacts"))
    ]
    contract = ARM_CONTRACTS.get(arm)
    if contract:
        if require_contract and not str(row.get("mounted_artifacts", "")).strip():
            errors.append("mounted artifacts missing")
        for name in contract["required"]:
            if name not in mounted:
                errors.append(f"required mounted artifact missing: {name}")
        for name in contract["forbidden"]:
            if name in mounted:
                errors.append(f"forbidden mounted artifact: {name}")
    expected_hash = str(row.get("expected_artifact_hash", "")).strip()
    mounted_hash = str(row.get("mounted_artifact_hash", "")).strip()
    if require_contract and arm in ARM_CONTRACTS:
        if not expected_hash:
            errors.append("expected artifact hash missing")
        if not mounted_hash:
            errors.append("mounted artifact hash missing")
    if expected_hash and mounted_hash and expected_hash != mounted_hash:
        errors.append("artifact hash mismatch")
    return errors


def annotate_artifact_contract(
    row: dict[str, Any], require_contract: bool
) -> dict[str, Any]:
    checked = artifact_contract_checked(row, require_contract)
    errors = artifact_contract_errors(row, require_contract)
    return {
        **row,
        "arm_artifact_contract_checked": "true" if checked else "false",
        "arm_artifact_contract_ok": "true"
        if checked and not errors
        else ("false" if checked else ""),
        "arm_artifact_contract_errors": ";".join(errors),
    }


def load_preflight_report(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {}
    if not path.is_file():
        return {"status": "missing", "path": str(path.expanduser().resolve())}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return {
            "status": "invalid_json",
            "path": str(path.expanduser().resolve()),
            "error": str(exc),
        }
    if not isinstance(payload, dict):
        return {"status": "invalid", "path": str(path.expanduser().resolve())}
    payload = dict(payload)
    payload.setdefault("path", str(path.expanduser().resolve()))
    return payload


def preflight_verified(report: dict[str, Any]) -> bool:
    if not report:
        return True
    control = report.get("control") if isinstance(report.get("control"), dict) else {}
    treatment = (
        report.get("treatment") if isinstance(report.get("treatment"), dict) else {}
    )
    return (
        report.get("status") == "ok"
        and control.get("status") == "ok"
        and treatment.get("status") == "ok"
    )


def root_name(row: dict[str, Any]) -> str:
    return Path(str(row.get("run_root", ""))).name


def is_policy_required_for_arm(arm: str, policy_required_arms: set[str]) -> bool:
    return arm in policy_required_arms


def exclusion_reasons(
    row: dict[str, Any],
    allowed_root: str,
    allowed_arms: set[str],
    policy_required_arms: set[str],
    preflight_ok: bool,
) -> list[str]:
    reasons: list[str] = []
    candidate_runs = parse_int(row.get("candidate_runs"))
    max_runs = parse_int(row.get("max_runs"))
    route_rounds = parse_int(row.get("route_rounds"))
    arm = str(row.get("arm", ""))
    if root_name(row) != allowed_root:
        reasons.append("root_not_allowed")
    if arm not in allowed_arms:
        reasons.append("arm_not_allowed")
    if str(row.get("status", "")) != "complete":
        reasons.append("not_complete")
    if candidate_runs is None or max_runs is None or candidate_runs != max_runs:
        reasons.append("candidate_runs_not_equal_max_runs")
    if (
        route_rounds is not None
        and candidate_runs is not None
        and route_rounds != candidate_runs
    ):
        reasons.append("route_rounds_not_equal_candidate_runs")
    if not as_bool(row.get("context_contract_ok")):
        reasons.append("context_contract_not_ok")
    if str(row.get("arm_artifact_contract_ok", "")).lower() == "false":
        reasons.append("arm_artifact_contract_not_ok")
    if is_policy_required_for_arm(arm, policy_required_arms) and not as_bool(
        row.get("policy_ir_verified")
    ):
        reasons.append("policy_ir_not_verified")
    if is_policy_required_for_arm(arm, policy_required_arms) and not preflight_ok:
        reasons.append("preflight_not_verified")
    lowered = " ".join(
        [root_name(row).lower(), Path(str(row.get("run_dir", ""))).name.lower()]
    )
    if any(
        token in lowered
        for token in ["debug", "smoke", "stale", "retry", "probe", "tmp"]
    ):
        reasons.append("debug_or_stale_run")
    return reasons


def _block_key(row: dict[str, Any]) -> tuple[str, str, str]:
    return tuple(
        str(row.get(field, "")) for field in ("task_id", "framework", "seed_base")
    )


def curate(
    rows: list[dict[str, Any]],
    *,
    table_name: str,
    allowed_root: str,
    arms: list[str],
    claim_tier: str,
    policy_required_arms: set[str],
    preflight_ok: bool = True,
    require_arm_artifact_contract: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    allowed_arms = set(arms)
    bayesian_arms = {"NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"}
    soft_prior_arms = {"NO_PRIOR", "EVIDENCE_ONLY", "SOFT_PRIOR"}
    is_task_prior_curation = bayesian_arms.issubset(
        allowed_arms
    ) or soft_prior_arms.issubset(allowed_arms)
    prelim: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    for row in rows:
        row = annotate_artifact_contract(row, require_arm_artifact_contract)
        reasons = exclusion_reasons(
            row, allowed_root, allowed_arms, policy_required_arms, preflight_ok
        )
        if is_task_prior_curation and any(
            not str(row.get(field, "")).strip() for field in ("task_id", "framework")
        ):
            reasons.append("missing_block_identity")
        if reasons:
            excluded.append({**row, "exclude_reason": ";".join(reasons)})
        else:
            prelim.append(row)

    arm_key_counts = Counter(
        (*_block_key(row), str(row.get("arm", ""))) for row in prelim
    )
    duplicate_keys = {key for key, count in arm_key_counts.items() if count > 1}
    if duplicate_keys:
        retained = []
        for row in prelim:
            key = (*_block_key(row), str(row.get("arm", "")))
            if key in duplicate_keys:
                excluded.append({**row, "exclude_reason": "duplicate_arm_in_block"})
            else:
                retained.append(row)
        prelim = retained

    bayesian_snapshot_arms = {"EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"}
    snapshot_arms = (
        bayesian_snapshot_arms
        if bayesian_snapshot_arms.issubset(allowed_arms)
        else {"EVIDENCE_ONLY", "SOFT_PRIOR"}
    )
    if snapshot_arms.issubset(allowed_arms):
        rows_by_block: dict[tuple[str, str, str], dict[str, dict[str, Any]]] = {}
        for row in prelim:
            rows_by_block.setdefault(_block_key(row), {})[str(row.get("arm", ""))] = row
        mismatched_rows: set[int] = set()
        for block_rows in rows_by_block.values():
            if not snapshot_arms.issubset(block_rows):
                continue
            hashes = {
                str(block_rows[arm].get("evidence_snapshot_sha256", "")).strip()
                for arm in snapshot_arms
            }
            if "" not in hashes and len(hashes) > 1:
                mismatched_rows.update(id(block_rows[arm]) for arm in snapshot_arms)
        if mismatched_rows:
            retained: list[dict[str, Any]] = []
            for row in prelim:
                if id(row) in mismatched_rows:
                    excluded.append(
                        {**row, "exclude_reason": "evidence_snapshot_mismatch"}
                    )
                else:
                    retained.append(row)
            prelim = retained

    by_block: dict[tuple[str, str, str], dict[str, dict[str, Any]]] = {}
    for row in prelim:
        by_block.setdefault(_block_key(row), {})[str(row.get("arm", ""))] = row

    valid: list[dict[str, Any]] = []
    completeness_arms = (
        [arm for arm in arms if arm != "PERMUTED_PRIOR"]
        if "PERMUTED_PRIOR" in arms
        else arms
    )
    matched_blocks = {
        block
        for block, block_rows in by_block.items()
        if all(arm in block_rows for arm in completeness_arms)
    }
    for row in prelim:
        if _block_key(row) not in matched_blocks:
            excluded.append({**row, "exclude_reason": "unmatched_seed"})
            continue
        valid.append(
            {
                **row,
                "claim_tier": claim_tier,
                "include_reason": f"matched_complete_{table_name}",
            }
        )
    valid.sort(
        key=lambda row: (
            *_block_key(row),
            arms.index(str(row.get("arm"))) if str(row.get("arm")) in arms else 999,
        )
    )
    return valid, excluded


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_arm: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_arm.setdefault(str(row.get("arm", "")), []).append(row)
    output: dict[str, Any] = {}
    for arm, arm_rows in sorted(by_arm.items()):
        arm_summary: dict[str, Any] = {"n": len(arm_rows)}
        for metric in SUMMARY_METRICS:
            values = [parse_float(row.get(metric)) for row in arm_rows]
            clean = [value for value in values if value is not None]
            arm_summary[f"{metric}_mean"] = mean(clean) if clean else None
        output[arm] = arm_summary
    return output


def fmt(value: Any) -> str:
    if value is None:
        return ""
    try:
        return f"{float(value):.4f}"
    except (TypeError, ValueError):
        return str(value)


def write_markdown(
    path: Path,
    table_name: str,
    valid_rows: list[dict[str, Any]],
    summary: dict[str, Any],
    excluded_count: int,
) -> None:
    seeds = sorted({str(row.get("seed_base", "")) for row in valid_rows})
    arms = sorted({str(row.get("arm", "")) for row in valid_rows})
    lines = [
        "# EGAB Valid-Run Summary",
        "",
        f"## {table_name}",
        "",
        f"- Included rows: {len(valid_rows)}",
        f"- Excluded rows: {excluded_count}",
        f"- Matched seeds: {', '.join(seeds) if seeds else 'none'}",
        f"- Arms: {', '.join(arms) if arms else 'none'}",
        "",
        "| arm | n | best score mean | best val bpb mean | invalid proposal mean | repeated failed-route mean | route entropy mean |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for arm, row in summary.items():
        lines.append(
            "| {arm} | {n} | {best_score} | {best_val} | {invalid} | {repeat} | {entropy} |".format(
                arm=arm,
                n=row.get("n", 0),
                best_score=fmt(row.get("best_score_mean")),
                best_val=fmt(row.get("best_val_bpb_mean")),
                invalid=fmt(row.get("route_invalid_proposal_rate_mean")),
                repeat=fmt(row.get("route_repeat_failure_rate_mean")),
                entropy=fmt(row.get("route_entropy_mean")),
            )
        )
    lines.extend(
        [
            "",
            "## Claim Boundary",
            "",
            "- Primary claims require matched seeds, complete runs, equal budgets, and passing context/artifact contracts.",
            "- Exploratory component tables must be labeled exploratory.",
            "- Post-run curation cannot be used to recompile the treatment brief for the same ablation.",
            "- GPT proxy review is not independent human validation.",
        ]
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_outputs(
    *,
    input_csv: Path,
    output_dir: Path,
    table_name: str,
    allowed_root: str,
    arms: list[str],
    claim_tier: str,
    policy_required_arms: set[str],
    preflight_report: Path | None = None,
    require_arm_artifact_contract: bool = False,
) -> dict[str, Path]:
    rows = read_csv(input_csv)
    preflight = load_preflight_report(preflight_report)
    preflight_ok = preflight_verified(preflight)
    valid, excluded = curate(
        rows,
        table_name=table_name,
        allowed_root=allowed_root,
        arms=arms,
        claim_tier=claim_tier,
        policy_required_arms=policy_required_arms,
        preflight_ok=preflight_ok,
        require_arm_artifact_contract=require_arm_artifact_contract,
    )
    summary = {table_name: summarize(valid)}
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "valid_csv": output_dir / f"{table_name}_valid_runs.csv",
        "excluded_csv": output_dir / "excluded_runs_audit.csv",
        "summary_json": output_dir / "valid_run_summary.json",
        "summary_md": output_dir / "valid_run_summary.md",
    }
    write_csv(paths["valid_csv"], valid, OUTPUT_FIELDS)
    write_csv(paths["excluded_csv"], excluded, EXCLUDED_FIELDS)
    summary_payload = {
        "contract_version": VALID_RUN_VERSION,
        "tables": {
            table_name: {
                "claim_tier": claim_tier,
                "included_rows": len(valid),
                "excluded_rows": len(excluded),
                "matched_seeds": sorted(
                    {str(row.get("seed_base", "")) for row in valid}
                ),
                "arms": arms,
                "preflight_report": str(preflight_report.expanduser().resolve())
                if preflight_report
                else "",
                "preflight_verified": preflight_ok,
                "arm_artifact_contract_required": require_arm_artifact_contract,
                "arm_summary": summary[table_name],
            }
        },
    }
    paths["summary_json"].write_text(
        json.dumps(summary_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    write_markdown(
        paths["summary_md"], table_name, valid, summary[table_name], len(excluded)
    )
    return paths


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-csv", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--table-name", required=True)
    parser.add_argument("--allowed-root", required=True)
    parser.add_argument(
        "--arms",
        required=True,
        help="Comma-separated arm names that must be present per matched seed.",
    )
    parser.add_argument("--claim-tier", default="primary_matched")
    parser.add_argument(
        "--policy-required-arms",
        default="",
        help="Comma-separated arms that require policy_ir_verified=true.",
    )
    parser.add_argument(
        "--preflight-report",
        type=Path,
        help="Optional pre-execution isolation report generated by `egab preflight --output`.",
    )
    parser.add_argument(
        "--require-arm-artifact-contract",
        action="store_true",
        help="Require standard arms to report valid mounted artifacts and matching artifact hashes.",
    )
    args = parser.parse_args()
    arms = [item.strip() for item in args.arms.split(",") if item.strip()]
    policy_required = {
        item.strip() for item in args.policy_required_arms.split(",") if item.strip()
    }
    paths = write_outputs(
        input_csv=args.input_csv,
        output_dir=args.output_dir,
        table_name=args.table_name,
        allowed_root=args.allowed_root,
        arms=arms,
        claim_tier=args.claim_tier,
        policy_required_arms=policy_required,
        preflight_report=args.preflight_report,
        require_arm_artifact_contract=args.require_arm_artifact_contract,
    )
    print(
        json.dumps(
            {key: str(path) for key, path in paths.items()},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
