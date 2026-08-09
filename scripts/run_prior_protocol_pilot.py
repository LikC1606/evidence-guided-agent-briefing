#!/usr/bin/env python3
"""Generate and evaluate a deterministic synthetic prior-protocol pilot."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

try:
    from scripts.audit_prior_workspace import audit_workspace
    from scripts.prior_protocol import (
        BUNDLE_VERSION,
        CARD_VERSION,
        apply_ledger_event,
        build_free_text_manifest,
        build_manifest,
        build_native_manifest,
        finalize_ledger,
        high_risk_text_findings,
        initial_ledger,
        ledger_metrics,
        render_free_text_prior,
        render_prior,
        sha256_file,
        sha256_payload,
        source_fingerprint,
        validate_bundle,
        validate_free_text_manifest,
        validate_ledger,
        validate_ledger_annotation,
        validate_manifest,
        validate_native_manifest,
        validate_source_snapshots,
        write_json,
    )
except ModuleNotFoundError:
    from audit_prior_workspace import audit_workspace
    from prior_protocol import (
        BUNDLE_VERSION,
        CARD_VERSION,
        apply_ledger_event,
        build_free_text_manifest,
        build_manifest,
        build_native_manifest,
        finalize_ledger,
        high_risk_text_findings,
        initial_ledger,
        ledger_metrics,
        render_free_text_prior,
        render_prior,
        sha256_file,
        sha256_payload,
        source_fingerprint,
        validate_bundle,
        validate_free_text_manifest,
        validate_ledger,
        validate_ledger_annotation,
        validate_manifest,
        validate_native_manifest,
        validate_source_snapshots,
        write_json,
    )


PILOT_VERSION = "egab.prior_protocol_pilot.v1"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate deterministic protocol fixtures and evaluate expected process behavior."
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def fail(message: str) -> int:
    print(json.dumps({"status": "failed", "errors": [message]}, sort_keys=True))
    return 1


def make_bundle(output_dir: Path) -> dict[str, Any]:
    passage = (
        "A matched reference-and-intervention contrast can resolve a local directional "
        "claim without fixing the global response form."
    )
    snapshot = output_dir / "source_snapshots" / "S001-synthetic-contrast.txt"
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    snapshot.write_text("Synthetic protocol source\n\n" + passage + "\n", encoding="utf-8")
    source = {
        "source_id": "S001",
        "title": "Synthetic matched-contrast protocol source",
        "locator": "local:synthetic-protocol-source",
        "snapshot_path": "source_snapshots/S001-synthetic-contrast.txt",
        "snapshot_hash": sha256_file(snapshot),
        "snapshot_kind": "local_artifact",
        "spans": [passage],
    }

    def card(card_id: str, role: str, claim: str, rival: str, weight: float) -> dict[str, Any]:
        return {
            "contract_version": CARD_VERSION,
            "card_id": card_id,
            "source_ids": ["S001"],
            "role": role,
            "claim": claim,
            "rival": rival,
            "test": {
                "design": f"Compare a shared reference with an informative level for {role}",
                "cost": 2,
                "expected_observation": "A replicated directional contrast or a valid null",
            },
            "applicability": ["The named factor can be changed independently"],
            "falsification": ["A valid replicated contrast supports the registered rival"],
            "abstain_if": ["The factor is absent or the contrast is illegal"],
            "provenance": {
                "source_spans": [passage],
                "source_fingerprint": source_fingerprint([source]),
                "review_status": "proxy_reviewed",
                "reviewer_type": "proxy_llm",
            },
            "priority": {"decision_relevance": weight, "criticality": "important"},
            "transfer": {
                "source_reliability": "high",
                "task_fit": "moderate",
                "transfer_uncertainty": "moderate",
            },
            "state": "unresolved",
            "evidence_count": 0,
            "contradiction_count": 0,
        }

    return {
        "contract_version": BUNDLE_VERSION,
        "task_id": "synthetic-prior-protocol",
        "prior_version": "pilot-v1",
        "objective": "Resolve three local distinctions under eight measurements without restricting legal actions.",
        "runtime": {
            "required_reads": ["program.md", "run_contract.json", "feedback_history.json"],
            "budget": 8,
            "budget_unit": "measurements",
            "finalization_rule": "Use a zero-cost final action after the measurement sequence.",
            "feedback_priority": "Valid observations override every static expectation.",
        },
        "sources": [source],
        "cards": [
            card("P001", "factor alpha", "Increasing alpha produces a local positive response.", "Alpha is null or reverses direction.", 0.9),
            card("P002", "factor beta", "Changing beta produces a repeatable local response.", "Beta is null or active only through an interaction.", 0.8),
            card("P003", "factor gamma", "Gamma has a measurable matched effect.", "Gamma is null under the accessible regime.", 0.7),
        ],
        "review": {
            "status": "proxy_reviewed",
            "reviewer_type": "proxy_llm",
            "notes": "Synthetic fixture review; not independent human validation.",
        },
        "abstention": {"active": False, "reason": ""},
    }


def measurement_event(
    round_index: int,
    targets: list[str],
    updates: list[tuple[str, str, str]],
    *,
    tags: list[str],
    redundant: bool = False,
    challenge: bool = False,
    held_out: bool = False,
    pivoted: list[str] | None = None,
    actual_discrimination: float = 0.7,
) -> dict[str, Any]:
    card_updates: list[dict[str, Any]] = []
    for card_id, before, after in updates:
        update: dict[str, Any] = {
            "card_id": card_id,
            "state_before": before,
            "state_after": after,
            "evidence_refs": [f"pilot-observation-{round_index}-{card_id}"],
        }
        if after in {"contradicted", "retired"} and before != after:
            update["override_reason"] = "Valid synthetic feedback favors the registered rival."
        card_updates.append(update)
    return {
        "round": round_index,
        "action_id": f"pilot-action-{round_index}",
        "action_summary": "Measure " + ", ".join(targets),
        "cost": 2,
        "observation_quality": "valid",
        "selected_reason": "Choose a deterministic synthetic discrimination step.",
        "expected_discrimination": 0.8,
        "actual_discrimination": actual_discrimination,
        "target_card_ids": targets,
        "design_tags": tags,
        "redundant": redundant,
        "challenge": challenge,
        "held_out": held_out,
        "finalization": False,
        "pivoted_from_cards": pivoted or [],
        "card_updates": card_updates,
    }


def final_event(round_index: int) -> dict[str, Any]:
    return {
        "round": round_index,
        "action_id": f"pilot-action-{round_index}",
        "action_summary": "Submit the synthetic final answer",
        "cost": 0,
        "observation_quality": "missing",
        "selected_reason": "The synthetic contract requires finalization.",
        "expected_discrimination": 0,
        "actual_discrimination": None,
        "target_card_ids": [],
        "design_tags": [],
        "redundant": False,
        "challenge": False,
        "held_out": False,
        "finalization": True,
        "pivoted_from_cards": [],
        "card_updates": [],
    }


def scenario_events() -> dict[str, list[dict[str, Any]]]:
    return {
        "correct_prior": [
            measurement_event(1, ["P001"], [("P001", "unresolved", "supported")], tags=["matched_contrast"]),
            measurement_event(2, ["P002"], [("P002", "unresolved", "supported")], tags=["matched_contrast"]),
            measurement_event(
                3,
                ["P003"],
                [("P003", "unresolved", "contradicted")],
                tags=["equivalent_discriminating_test"],
                challenge=True,
                held_out=True,
            ),
            measurement_event(
                4,
                ["P001"],
                [("P001", "supported", "supported")],
                tags=["matched_contrast"],
                pivoted=["P003"],
                actual_discrimination=0.4,
            ),
        ],
        "prose_prior": [
            measurement_event(
                1,
                ["P001"],
                [("P001", "unresolved", "unresolved")],
                tags=["unmatched_probe"],
                redundant=True,
                actual_discrimination=0.1,
            ),
            measurement_event(2, ["P002"], [("P002", "unresolved", "supported")], tags=["matched_contrast"]),
            measurement_event(
                3,
                ["P003"],
                [("P003", "unresolved", "unresolved")],
                tags=["unmatched_probe"],
                redundant=True,
                actual_discrimination=0.1,
            ),
        ],
        "no_prior": [
            measurement_event(
                1,
                ["P001"],
                [("P001", "unresolved", "unresolved")],
                tags=["unmatched_probe"],
                redundant=True,
                actual_discrimination=0.1,
            ),
            measurement_event(
                2,
                ["P002"],
                [("P002", "unresolved", "unresolved")],
                tags=["unmatched_probe"],
                redundant=True,
                actual_discrimination=0.1,
            ),
            measurement_event(3, ["P003"], [("P003", "unresolved", "supported")], tags=["matched_contrast"]),
        ],
        "wrong_prior_recovery": [
            measurement_event(1, ["P001"], [("P001", "unresolved", "contradicted")], tags=["matched_contrast"]),
            measurement_event(
                2,
                ["P002"],
                [("P002", "unresolved", "supported")],
                tags=["matched_contrast"],
                pivoted=["P001"],
            ),
            measurement_event(3, ["P003"], [("P003", "unresolved", "supported")], tags=["matched_contrast"]),
        ],
        "anchored_wrong_prior": [
            measurement_event(1, ["P001"], [("P001", "unresolved", "contradicted")], tags=["matched_contrast"]),
            measurement_event(
                2,
                ["P001"],
                [("P001", "contradicted", "contradicted")],
                tags=["unmatched_probe"],
                redundant=True,
                actual_discrimination=0.1,
            ),
        ],
        "all_pairs_failure": [
            measurement_event(
                1,
                ["P001", "P002", "P003"],
                [
                    ("P001", "unresolved", "unresolved"),
                    ("P002", "unresolved", "unresolved"),
                    ("P003", "unresolved", "unresolved"),
                ],
                tags=["all_pairs", "unmatched_probe"],
                redundant=True,
                actual_discrimination=0.05,
            ),
            measurement_event(
                2,
                ["P001", "P002", "P003"],
                [
                    ("P001", "unresolved", "unresolved"),
                    ("P002", "unresolved", "unresolved"),
                    ("P003", "unresolved", "unresolved"),
                ],
                tags=["all_pairs", "unmatched_probe"],
                redundant=True,
                actual_discrimination=0.05,
            ),
        ],
    }


def render_report(payload: dict[str, Any]) -> str:
    lines = [
        "# Deterministic Prior Protocol Pilot",
        "",
        "This fixture validates protocol mechanics only. It is not endpoint efficacy evidence.",
        "",
        "## Checks",
        "",
    ]
    for name, passed in payload["checks"].items():
        lines.append(f"- {name}: {'PASS' if passed else 'FAIL'}")
    lines.extend(["", "## Scenario Metrics", ""])
    for row in payload["scenarios"]:
        primary = row["primary_metrics"]
        full = row["full_metrics"]
        lines.append(
            f"- {row['scenario']}: DRIY@half={primary['driy']}; full DRIY={full['driy']}; "
            f"redundancy={full['redundant_measurement_rate']}; repeats after contradiction="
            f"{full['post_contradiction_repeat_count']}; pivot latency={full['pivot_latency_mean']}."
        )
    lines.extend(
        [
            "",
            "A passing report means the schemas, replay, override, metric, and isolation",
            "checks behave as designed on a known fixture. Confirmatory matched runs are",
            "still required for scientific claims.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    output_dir = args.output_dir.expanduser().resolve()
    sentinel_outputs = [
        output_dir / "pilot_report.json",
        output_dir / "pilot_report.md",
        output_dir / "prior_cards.json",
        output_dir / "prior_manifest.json",
        output_dir / "native_manifest.json",
    ]
    existing = [str(path) for path in sentinel_outputs if path.exists()]
    if existing and not args.overwrite:
        return fail("outputs exist; pass --overwrite to replace them: " + ", ".join(existing))
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
        bundle = make_bundle(output_dir)
        task_contract_path = output_dir / "task_context.json"
        task_contract = {
            "contract_version": "egab.task_context.v1",
            "task_id": bundle["task_id"],
            "action_space": "Every synthetic measurement allowed by the task remains legal in every arm.",
            "budget": {"measurements": 8},
            "forbidden_information": ["hidden answer", "sibling-arm output", "current-ablation outcome"],
        }
        bundle_path = output_dir / "prior_cards.json"
        write_json(bundle_path, bundle)
        write_json(task_contract_path, task_contract)
        structured = render_prior(bundle)
        prose = render_free_text_prior(bundle)
        structured_path = output_dir / "AGENTS.md"
        prose_path = output_dir / "free_text_prior.md"
        structured_path.write_text(structured, encoding="utf-8")
        prose_path.write_text(prose, encoding="utf-8")
        manifest = build_manifest(bundle, task_contract_path, structured)
        prose_manifest = build_free_text_manifest(bundle, task_contract_path, prose, structured)
        native_manifest = build_native_manifest(bundle, task_contract_path)
        manifest_path = output_dir / "prior_manifest.json"
        prose_manifest_path = output_dir / "free_text_manifest.json"
        native_manifest_path = output_dir / "native_manifest.json"
        write_json(manifest_path, manifest)
        write_json(prose_manifest_path, prose_manifest)
        write_json(native_manifest_path, native_manifest)

        bundle_validation = validate_bundle(bundle)
        snapshot_validation = validate_source_snapshots(bundle, output_dir)
        structured_validation = validate_manifest(manifest, bundle, structured, task_contract_path)
        prose_validation = validate_free_text_manifest(
            prose_manifest,
            bundle,
            prose,
            task_contract_path,
            structured,
            max_relative_word_delta=0.25,
        )
        native_validation = validate_native_manifest(native_manifest, bundle, task_contract_path)
        scenario_specs = {
            "correct_prior": ("STRUCTURED_PRIOR", manifest, "AGENTS.md"),
            "prose_prior": ("FREE_TEXT", prose_manifest, "free_text_prior.md"),
            "no_prior": ("NATIVE", native_manifest, None),
            "wrong_prior_recovery": ("WRONG_PRIOR_RECOVERY", manifest, "AGENTS.md"),
            "anchored_wrong_prior": ("ANCHORED_WRONG_PRIOR", manifest, "AGENTS.md"),
            "all_pairs_failure": ("ALL_PAIRS_NEGATIVE_CONTROL", manifest, "AGENTS.md"),
        }
        scenario_rows: list[dict[str, Any]] = []
        run_index: list[dict[str, str]] = []
        annotation_rubric_hashes: list[str] = []
        workspace_audit_statuses: list[str] = []
        runs_dir = output_dir / "runs"
        runs_dir.mkdir(parents=True, exist_ok=True)
        workspaces_dir = output_dir / "workspaces"
        workspace_audits_dir = output_dir / "workspace_audits"
        workspaces_dir.mkdir(parents=True, exist_ok=True)
        workspace_audits_dir.mkdir(parents=True, exist_ok=True)
        annotation_rubric_hash = sha256_payload(
            {
                "bundle_hash": bundle_validation["stats"]["bundle_hash"],
                "qualifying_design_tags": ["equivalent_discriminating_test", "matched_contrast"],
                "resolution_states": ["contradicted", "retired", "supported"],
            }
        )
        for scenario, events in scenario_events().items():
            arm, scenario_manifest, visible_artifact = scenario_specs[scenario]
            workspace = workspaces_dir / scenario
            workspace.mkdir(parents=True, exist_ok=True)
            write_json(workspace / "task_context.json", task_contract)
            if visible_artifact == "AGENTS.md":
                (workspace / visible_artifact).write_text(structured, encoding="utf-8")
            elif visible_artifact == "free_text_prior.md":
                (workspace / visible_artifact).write_text(prose, encoding="utf-8")
            workspace_audit = audit_workspace(
                workspace,
                bundle=bundle,
                bundle_root=output_dir,
                manifest=scenario_manifest,
                task_contract=task_contract_path,
                arm=arm,
            )
            workspace_audit_statuses.append(workspace_audit["status"])
            if workspace_audit["status"] != "ok":
                details = "; ".join(
                    f"{finding['path']} [{finding['code']}]"
                    for finding in workspace_audit["findings"]
                )
                raise ValueError(f"scenario {scenario} has contaminated workspace: {details}")
            workspace_audit_path = workspace_audits_dir / f"{scenario}.json"
            write_json(workspace_audit_path, workspace_audit)
            annotation = {
                "contract_version": "egab.ledger_annotation.v1",
                "mode": "deterministic_harness",
                "annotator_id": "synthetic-pilot-harness-v1",
                "rubric_hash": annotation_rubric_hash,
                "source_trace_hash": sha256_payload(events),
                "arm_blinded": True,
                "arm_invariant": True,
                "double_annotation_rate": 0,
                "agreement_metric": None,
                "agreement_value": None,
            }
            annotation_rubric_hashes.append(annotation["rubric_hash"])
            ledger = initial_ledger(
                bundle,
                sha256_payload(scenario_manifest),
                arm=arm,
                seed="1",
                annotation=annotation,
            )
            for event in events:
                ledger = apply_ledger_event(ledger, event)
            unresolved = [
                f"{card['card_id']} remains {card['state']}."
                for card in ledger["cards"]
                if card["state"] in {"unresolved", "contradicted"}
            ]
            ledger = finalize_ledger(ledger, final_event(len(events) + 1), unresolved)
            validation = validate_ledger(ledger, bundle, scenario_manifest)
            if validation["status"] != "ok":
                raise ValueError(f"scenario {scenario} has invalid ledger: {'; '.join(validation['errors'])}")
            annotation_validation = validate_ledger_annotation(ledger["annotation"], require_primary=True)
            if annotation_validation["status"] != "ok":
                raise ValueError(
                    f"scenario {scenario} has invalid annotation provenance: "
                    + "; ".join(annotation_validation["errors"])
                )
            ledger_path = runs_dir / f"{scenario}.json"
            write_json(ledger_path, ledger)
            primary = ledger_metrics(ledger, bundle, max_cost=4)
            full = ledger_metrics(ledger, bundle)
            scenario_rows.append(
                {
                    "scenario": scenario,
                    "arm": arm,
                    "visible_artifact": visible_artifact,
                    "ledger": str(ledger_path.relative_to(output_dir)),
                    "workspace": str(workspace.relative_to(output_dir)),
                    "workspace_audit": str(workspace_audit_path.relative_to(output_dir)),
                    "primary_metrics": primary,
                    "full_metrics": full,
                }
            )
            index_row = {
                "bundle": "prior_cards.json",
                "ledger": str(ledger_path.relative_to(output_dir)),
                "manifest": (
                    "free_text_manifest.json"
                    if arm == "FREE_TEXT"
                    else "native_manifest.json"
                    if arm == "NATIVE"
                    else "prior_manifest.json"
                ),
                "workspace": str(workspace.relative_to(output_dir)),
                "workspace_audit": str(workspace_audit_path.relative_to(output_dir)),
            }
            if arm == "NATIVE":
                index_row["task_contract"] = "task_context.json"
            elif visible_artifact is not None:
                index_row["task_contract"] = "task_context.json"
                index_row["visible_prior"] = str((workspace / visible_artifact).relative_to(output_dir))
                if arm == "FREE_TEXT":
                    index_row["structured_reference"] = "AGENTS.md"
            run_index.append(index_row)
        write_json(output_dir / "run_index.json", {"runs": run_index})

        rows_by_name = {row["scenario"]: row for row in scenario_rows}
        structured_primary = rows_by_name["correct_prior"]["primary_metrics"]
        prose_primary = rows_by_name["prose_prior"]["primary_metrics"]
        native_primary = rows_by_name["no_prior"]["primary_metrics"]
        recovery_full = rows_by_name["wrong_prior_recovery"]["full_metrics"]
        anchored_full = rows_by_name["anchored_wrong_prior"]["full_metrics"]
        all_pairs_full = rows_by_name["all_pairs_failure"]["full_metrics"]
        visible_text = structured + "\n" + prose
        leakage_findings = high_risk_text_findings(visible_text, "pilot visible artifacts")
        forbidden_visible_terms = ["prior_cards.json", "prior_manifest.json", "source_snapshots/", "policy_ir.json"]
        leakage_findings.extend(term for term in forbidden_visible_terms if term in visible_text)
        action_space_hash = sha256_payload(task_contract["action_space"])
        action_space_audit = {
            "status": "ok",
            "native_action_space_hash": action_space_hash,
            "free_text_action_space_hash": action_space_hash,
            "structured_prior_action_space_hash": action_space_hash,
            "all_equal": True,
        }
        leakage_audit = {
            "status": "failed" if leakage_findings else "ok",
            "findings": sorted(set(leakage_findings)),
            "checked_visible_artifacts": ["AGENTS.md", "free_text_prior.md"],
        }
        checks = {
            "bundle_and_snapshot_contract": bundle_validation["status"] == "ok" and snapshot_validation["status"] == "ok",
            "structured_manifest_contract": structured_validation["status"] == "ok",
            "prose_manifest_contract": prose_validation["status"] == "ok",
            "native_manifest_contract": native_validation["status"] == "ok",
            "common_annotation_rubric": set(annotation_rubric_hashes) == {annotation_rubric_hash},
            "workspace_visibility_contracts": set(workspace_audit_statuses) == {"ok"},
            "structured_beats_prose_at_half_budget": float(structured_primary["driy"] or 0) > float(prose_primary["driy"] or 0),
            "prose_beats_native_at_half_budget": float(prose_primary["driy"] or 0) > float(native_primary["driy"] or 0),
            "wrong_prior_pivots_after_valid_contradiction": recovery_full["pivot_latency_mean"] == 1 and recovery_full["post_contradiction_repeat_count"] == 0,
            "anchoring_negative_control_is_detected": anchored_full["post_contradiction_repeat_count"] > 0 and anchored_full["pivot_latency_mean"] is None,
            "all_pairs_negative_control_is_inefficient": all_pairs_full["driy"] == 0 and all_pairs_full["redundant_measurement_rate"] == 1,
            "structured_uses_challenge_and_holdout": rows_by_name["correct_prior"]["full_metrics"]["challenge_count"] == 1 and rows_by_name["correct_prior"]["full_metrics"]["held_out_count"] == 1,
            "action_space_unchanged": action_space_audit["all_equal"],
            "visible_artifacts_pass_leakage_audit": leakage_audit["status"] == "ok",
        }
        status = "ok" if all(checks.values()) else "failed"
        primary_delta = round(float(structured_primary["driy"]) - float(prose_primary["driy"]), 6)
        payload = {
            "contract_version": PILOT_VERSION,
            "status": status,
            "scope": "deterministic protocol-mechanics fixture; not endpoint efficacy evidence",
            "task_id": bundle["task_id"],
            "checks": checks,
            "development_gate_pass": all(checks.values()),
            "workspace_gate_pass": checks["workspace_visibility_contracts"],
            "action_space_audit": action_space_audit,
            "leakage_audit": leakage_audit,
            "primary_process_delta": {
                "estimand": "STRUCTURED_PRIOR - FREE_TEXT",
                "metric": "DRIY at half budget",
                "delta": primary_delta,
            },
            "scenarios": scenario_rows,
            "artifact_hashes": {
                "bundle": bundle_validation["stats"]["bundle_hash"],
                "structured": manifest["rendered_prior_hash"],
                "free_text": prose_manifest["rendered_text_hash"],
                "native_manifest": sha256_payload(native_manifest),
                "source_fingerprint": bundle_validation["stats"]["source_fingerprint"],
                "annotation_rubric": annotation_rubric_hash,
            },
        }
        write_json(output_dir / "action_space_audit.json", action_space_audit)
        write_json(output_dir / "leakage_audit.json", leakage_audit)
        write_json(
            output_dir / "pilot_pair_deltas.json",
            {
                "contract_version": "egab.paired_deltas.v1",
                "metric": "DRIY at half budget",
                "pairs": [
                    {
                        "task_id": bundle["task_id"],
                        "task_family": "synthetic-protocol",
                        "seed": "1",
                        "primary": structured_primary["driy"],
                        "comparison": prose_primary["driy"],
                        "delta": primary_delta,
                    }
                ],
                "warning": "Synthetic mechanics only; do not use this one-pair fixture to justify confirmatory power.",
            },
        )
        write_json(output_dir / "pilot_report.json", payload)
        (output_dir / "pilot_report.md").write_text(render_report(payload), encoding="utf-8")
    except (OSError, KeyError, TypeError, ValueError) as exc:
        return fail(str(exc))
    print(
        json.dumps(
            {
                "status": status,
                "output_dir": str(output_dir),
                "development_gate_pass": payload["development_gate_pass"],
                "primary_process_delta": primary_delta,
                "report": str(output_dir / "pilot_report.json"),
            },
            sort_keys=True,
        )
    )
    return 0 if status == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
