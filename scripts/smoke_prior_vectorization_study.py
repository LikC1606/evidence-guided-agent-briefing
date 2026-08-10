#!/usr/bin/env python3
"""Run a no-model four-arm mechanics smoke for vectorization public feedback."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

try:
    from scripts.prior_protocol import read_json, sha256_file, sha256_payload, write_json
except ModuleNotFoundError:
    from prior_protocol import read_json, sha256_file, sha256_payload, write_json


ROOT = Path(__file__).resolve().parents[1]


def locate_asset_root() -> Path:
    relative = Path("assets/confirmatory_tasks/mlagentbench-vectorization")
    for base in [ROOT, Path(sys.prefix).resolve()]:
        candidate = base / relative
        if (
            (candidate / "agent_workspace" / "public_check.py").is_file()
            and (candidate / "prior_v1" / "public_feedback_adapter.json").is_file()
        ):
            return candidate
    raise FileNotFoundError("installed vectorization study assets are incomplete")


ASSET_ROOT = locate_asset_root()
WORKSPACE = ASSET_ROOT / "agent_workspace"
PRIOR_ROOT = ASSET_ROOT / "prior_v1"
PUBLIC_CHECKER = WORKSPACE / "public_check.py"
ADAPTER = ROOT / "scripts/build_public_feedback_envelope.py"
ADAPTER_CONFIG = PRIOR_ROOT / "public_feedback_adapter.json"
RUNTIME = ROOT / "scripts/update_adaptive_prior.py"
STUDY = ROOT / "scripts/update_prior_study.py"
ARMS = ["NATIVE", "EVIDENCE_PROSE", "STATIC_CARDS", "ADAPTIVE_PRIOR"]
TASK_ID = "mlagentbench-hardened__vectorization-v1"


def run(command: list[str], *, cwd: Path = ROOT) -> dict[str, Any]:
    completed = subprocess.run(
        command,
        cwd=cwd,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip()
        raise RuntimeError(f"command failed ({completed.returncode}): {' '.join(command)}\n{detail}")
    lines = [line for line in completed.stdout.splitlines() if line.strip()]
    if not lines:
        raise RuntimeError(f"command emitted no JSON: {' '.join(command)}")
    try:
        payload = json.loads(lines[-1])
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"command emitted invalid JSON: {' '.join(command)}") from exc
    if not isinstance(payload, dict):
        raise RuntimeError(f"command JSON must be an object: {' '.join(command)}")
    return payload


def action_record(
    *,
    run_id: str,
    round_index: int,
    finalize: bool,
    target_card_ids: list[str],
) -> dict[str, Any]:
    if finalize:
        return {
            "contract_version": "egab.public_action_record.v1",
            "task_id": TASK_ID,
            "run_id": run_id,
            "round": round_index,
            "event_type": "finalize",
            "phase": "finalize",
            "action_id": f"{run_id}-finalize",
            "action_summary": "Finalize the mechanics-only run without endpoint evaluation.",
            "selected_reason": "The smoke requires one update followed by deterministic finalization.",
            "cost": 0,
            "expected_discrimination": 0,
            "target_card_ids": [],
            "candidate": None,
            "final_uncertainties": [
                "No model selected or edited a candidate in this mechanics smoke.",
                "Verifier-only efficacy and generalization were not evaluated.",
            ],
        }
    return {
        "contract_version": "egab.public_action_record.v1",
        "task_id": TASK_ID,
        "run_id": run_id,
        "round": round_index,
        "event_type": "experiment",
        "phase": "diagnose",
        "action_id": f"{run_id}-baseline-check",
        "action_summary": "Evaluate the unchanged task baseline with frozen public checks.",
        "selected_reason": "A shared baseline observation exercises the public feedback path.",
        "cost": 1,
        "expected_discrimination": 0.8,
        "target_card_ids": target_card_ids,
        "candidate": {
            "candidate_id": "baseline-recheck",
            "parent_ids": ["baseline"],
            "artifact_ref": "solution.py",
            "artifact_hash": sha256_file(WORKSPACE / "solution.py"),
            "hypothesis": "The unchanged baseline gives a valid shared public reference.",
            "rival": "The public checker rejects the baseline or cannot produce paired timing.",
            "changed_dimensions": ["none-baseline-recheck"],
            "retain": False,
        },
        "final_uncertainties": [],
    }


def checker_feedback(
    *,
    observation_id: str,
    target_card_ids: list[str],
    finalize: bool,
) -> dict[str, Any]:
    command = [
        sys.executable,
        str(PUBLIC_CHECKER),
        "--observation-id",
        observation_id,
    ]
    if finalize:
        command.append("--finalize")
    for card_id in target_card_ids:
        command.extend(["--target-card-id", card_id])
    return run(command, cwd=WORKSPACE)


def initialize_arm(arm_root: Path, *, arm: str, run_id: str) -> tuple[Path, Path, Path, Path]:
    public_dir = arm_root / "public"
    verifier_dir = arm_root / "verifier"
    adaptive_dir = arm_root / "adaptive"
    runtime_state = adaptive_dir / "prior_runtime_state.json"
    portfolio = adaptive_dir / "candidate_portfolio.json"
    runtime_args: list[str] = []
    if arm == "ADAPTIVE_PRIOR":
        result = run(
            [
                sys.executable,
                str(RUNTIME),
                "init",
                "--bundle",
                str(PRIOR_ROOT / "prior_cards.json"),
                "--manifest",
                str(PRIOR_ROOT / "prior_manifest.json"),
                "--task-contract",
                str(PRIOR_ROOT / "task_context.json"),
                "--agents",
                str(PRIOR_ROOT / "AGENTS.md"),
                "--direction",
                "higher",
                "--baseline-score",
                "1.0",
                "--output-dir",
                str(adaptive_dir),
            ]
        )
        if result.get("status") != "ok":
            raise RuntimeError("adaptive runtime initialization failed")
        runtime_args = ["--runtime-state", str(runtime_state), "--portfolio", str(portfolio)]
    result = run(
        [
            sys.executable,
            str(STUDY),
            "init",
            "--task-id",
            TASK_ID,
            "--run-id",
            run_id,
            "--arm",
            arm,
            "--budget",
            "3",
            "--budget-unit",
            "candidate evaluations",
            "--direction",
            "higher",
            "--baseline-score",
            "1.0",
            "--adapter-id",
            "mlagentbench-vectorization-public-v1",
            "--adapter-version",
            "1.0.0",
            "--adapter-executable",
            str(ADAPTER),
            "--adapter-config",
            str(ADAPTER_CONFIG),
            "--public-output-dir",
            str(public_dir),
            "--verifier-output-dir",
            str(verifier_dir),
            *runtime_args,
        ]
    )
    if result.get("status") != "ok":
        raise RuntimeError(f"study initialization failed for {arm}")
    return public_dir, verifier_dir, runtime_state, portfolio


def apply_round(
    *,
    arm: str,
    run_id: str,
    round_index: int,
    public_dir: Path,
    verifier_dir: Path,
    runtime_state: Path,
    portfolio: Path,
    finalize: bool,
) -> None:
    target_card_ids = ["V001", "V003"] if arm == "ADAPTIVE_PRIOR" and not finalize else []
    action = action_record(
        run_id=run_id,
        round_index=round_index,
        finalize=finalize,
        target_card_ids=target_card_ids,
    )
    action_path = verifier_dir / f"public_action_round_{round_index:04d}.json"
    feedback_path = verifier_dir / f"benchmark_public_feedback_round_{round_index:04d}.json"
    envelope_path = verifier_dir / f"public_feedback_envelope_round_{round_index:04d}.json"
    write_json(action_path, action)
    feedback = checker_feedback(
        observation_id=f"{run_id}-observation-{round_index:04d}",
        target_card_ids=target_card_ids,
        finalize=finalize,
    )
    write_json(feedback_path, feedback)
    produced = run(
        [
            sys.executable,
            str(ADAPTER),
            "--action",
            str(action_path),
            "--public-feedback",
            str(feedback_path),
            "--config",
            str(ADAPTER_CONFIG),
            "--public-feedback-source",
            str(PUBLIC_CHECKER),
            "--output",
            str(envelope_path),
        ]
    )
    if produced.get("status") != "ok":
        raise RuntimeError(f"feedback production failed for {arm} round {round_index}")
    runtime_args: list[str] = []
    if arm == "ADAPTIVE_PRIOR":
        runtime_args = ["--runtime-state", str(runtime_state), "--portfolio", str(portfolio)]
    updated = run(
        [
            sys.executable,
            str(STUDY),
            "update",
            "--state",
            str(public_dir / "public_run_state.json"),
            "--binding",
            str(verifier_dir / "public_feedback_binding.json"),
            "--envelope",
            str(envelope_path),
            "--adapter-executable",
            str(ADAPTER),
            "--adapter-config",
            str(ADAPTER_CONFIG),
            "--overwrite",
            *runtime_args,
        ]
    )
    if updated.get("status") != "ok":
        raise RuntimeError(f"study update failed for {arm} round {round_index}")


def validate_arm(
    *,
    arm: str,
    public_dir: Path,
    verifier_dir: Path,
    runtime_state: Path,
    portfolio: Path,
) -> dict[str, Any]:
    runtime_args: list[str] = []
    if arm == "ADAPTIVE_PRIOR":
        runtime_args = ["--runtime-state", str(runtime_state), "--portfolio", str(portfolio)]
    result = run(
        [
            sys.executable,
            str(STUDY),
            "validate",
            "--state",
            str(public_dir / "public_run_state.json"),
            "--binding",
            str(verifier_dir / "public_feedback_binding.json"),
            "--adapter-executable",
            str(ADAPTER),
            "--adapter-config",
            str(ADAPTER_CONFIG),
            *runtime_args,
        ]
    )
    if result.get("status") != "ok":
        raise RuntimeError(f"final validation failed for {arm}")
    state = read_json(public_dir / "public_run_state.json")
    binding = read_json(verifier_dir / "public_feedback_binding.json")
    if state.get("status") != "finalized" or state.get("round") != 2:
        raise RuntimeError(f"unexpected final public state for {arm}")
    if len(binding.get("envelope_hashes", [])) != 2:
        raise RuntimeError(f"unexpected envelope chain length for {arm}")
    if arm == "ADAPTIVE_PRIOR":
        runtime = read_json(runtime_state)
        card_states = {row["card_id"]: row["state"] for row in runtime["cards"]}
        if card_states.get("V001") != "contradicted" or card_states.get("V003") != "supported":
            raise RuntimeError("adaptive card transitions did not match frozen baseline feedback")
        if not (runtime_state.parent / "prior_planning_view.md").is_file():
            raise RuntimeError("adaptive planning view was not refreshed")
    else:
        if runtime_state.parent.exists():
            raise RuntimeError(f"control arm {arm} received an adaptive runtime directory")
        card_states = None
        if binding.get("runtime_state_hash") is not None:
            raise RuntimeError(f"control arm {arm} bound an adaptive runtime hash")
    return {
        "status": state["status"],
        "round": state["round"],
        "public_state_hash": sha256_payload(state),
        "binding_hash": sha256_payload(binding),
        "envelope_chain_length": len(binding["envelope_hashes"]),
        "card_states": card_states,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    output_root = args.output_root.expanduser().resolve()
    if output_root.exists():
        print(json.dumps({"status": "failed", "errors": ["output root already exists"]}, sort_keys=True))
        return 1
    output_root.mkdir(parents=True)
    arm_reports: dict[str, Any] = {}
    try:
        for arm in ARMS:
            run_id = "vectorization-mechanics-smoke"
            arm_root = output_root / arm.lower()
            public_dir, verifier_dir, runtime_state, portfolio = initialize_arm(
                arm_root,
                arm=arm,
                run_id=run_id,
            )
            apply_round(
                arm=arm,
                run_id=run_id,
                round_index=1,
                public_dir=public_dir,
                verifier_dir=verifier_dir,
                runtime_state=runtime_state,
                portfolio=portfolio,
                finalize=False,
            )
            apply_round(
                arm=arm,
                run_id=run_id,
                round_index=2,
                public_dir=public_dir,
                verifier_dir=verifier_dir,
                runtime_state=runtime_state,
                portfolio=portfolio,
                finalize=True,
            )
            arm_reports[arm] = validate_arm(
                arm=arm,
                public_dir=public_dir,
                verifier_dir=verifier_dir,
                runtime_state=runtime_state,
                portfolio=portfolio,
            )
        report = {
            "contract_version": "egab.vectorization_study_smoke.v1",
            "status": "ok",
            "mode": "mechanics_only_no_model_no_endpoint",
            "task_id": TASK_ID,
            "arms": arm_reports,
            "public_feedback_source_hash": sha256_file(PUBLIC_CHECKER),
            "adapter_executable_hash": sha256_file(ADAPTER),
            "adapter_configuration_hash": sha256_file(ADAPTER_CONFIG),
            "claim_boundary": (
                "This smoke validates mechanics and isolation only. It is not efficacy, "
                "endpoint, model-comparison, or treatment-effect evidence."
            ),
        }
        write_json(output_root / "smoke_report.json", report)
    except (OSError, RuntimeError, ValueError) as exc:
        report = {
            "contract_version": "egab.vectorization_study_smoke.v1",
            "status": "failed",
            "mode": "mechanics_only_no_model_no_endpoint",
            "task_id": TASK_ID,
            "arms": arm_reports,
            "errors": [str(exc)],
        }
        write_json(output_root / "smoke_report.json", report)
        print(json.dumps(report, sort_keys=True))
        return 1
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
