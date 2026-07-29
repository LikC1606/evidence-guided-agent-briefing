"""Launch one frozen fixed-prior cell through the local Codex stack."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import scripts.run_fixed_prior_agent_round as fixed_runner
import scripts.run_fixed_prior_campaign as fixed_campaign
from scripts.generate_fixed_prior_arms import SUPPORTED_ARMS
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    run_fixed_cell,
)


def _deepscientist_prompt_contract_sha256(deepscientist_src: Path) -> str:
    root = deepscientist_src.expanduser().resolve()
    paths = [root / "deepscientist" / "prompts" / "builder.py"]
    prompt_root = root / "prompts"
    if prompt_root.is_dir():
        paths.extend(sorted(path for path in prompt_root.rglob("*") if path.is_file()))
    if not paths[0].is_file() or len(paths) == 1:
        raise FileNotFoundError("DeepScientist prompt source tree is incomplete")
    records = [
        {
            "path": path.relative_to(root).as_posix(),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
        for path in paths
    ]
    encoded = json.dumps(
        records, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def build_cell_and_resources(
    *,
    experiment_root: Path,
    task_id: str,
    framework: str,
    arm: str,
    seed: int,
    rounds: int,
    phase: str,
    counted: bool,
    codex_binary: Path,
    execution_codex_home: Path,
    python: Path,
    deepscientist_src: Path,
    deepscientist_home_root: Path,
    deepscientist_home_template: Path,
    autoresearch_root: Path,
    remote_experiment_root: str | None,
    agent_timeout_seconds: int,
    remote_timeout_seconds: int,
    attempt: int,
    stage_cooldown_seconds: float = 0.0,
    round_cooldown_seconds: float = 0.0,
) -> tuple[FixedPriorCell, FixedPriorCampaignResources]:
    root = experiment_root.expanduser().resolve()
    execution = _load_json(root / "execution_manifest.json")
    expected_runner_hash = execution.get("runner_code_sha256")
    expected_prompt_hash = execution.get("prompt_template_sha256")
    if expected_runner_hash is not None and (
        expected_runner_hash != fixed_campaign._runner_code_sha256()
    ):
        raise ValueError("fixed-prior runner code hash mismatch")
    if expected_prompt_hash is not None and (
        expected_prompt_hash != fixed_campaign._prompt_template_sha256()
    ):
        raise ValueError("fixed-prior prompt template hash mismatch")
    expected_open_proposal_skill = execution.get("open_proposal_skill_sha256")
    if expected_open_proposal_skill is not None and (
        expected_open_proposal_skill != fixed_runner.OPEN_PROPOSAL_SKILL_SHA256
    ):
        raise ValueError("EGAB open proposal skill hash mismatch")
    protocol_id = str(execution.get("protocol_id") or "")
    if protocol_id.endswith("-v12"):
        for field, expected, label in (
            (
                "invalid_candidate_policy",
                fixed_runner.INVALID_CANDIDATE_POLICY,
                "invalid candidate",
            ),
            (
                "agent_process_failure_policy",
                fixed_runner.AGENT_PROCESS_FAILURE_POLICY,
                "agent process failure",
            ),
        ):
            if execution.get(field) != expected:
                raise ValueError(f"fixed-prior {label} policy mismatch")
    if framework == "deepscientist":
        expected_prompt_contract_hash = execution.get(
            "deepscientist_prompt_contract_sha256"
        )
        if expected_prompt_contract_hash is not None and (
            _deepscientist_prompt_contract_sha256(deepscientist_src)
            != expected_prompt_contract_hash
        ):
            raise ValueError("DeepScientist prompt contract hash mismatch")
        for skill_id, manifest_key in (
            ("experiment", "deepscientist_experiment_skill_sha256"),
            ("science", "deepscientist_science_skill_sha256"),
        ):
            expected_skill_hash = execution.get(manifest_key)
            if expected_skill_hash is None:
                continue
            skill_path = (
                deepscientist_src.expanduser().resolve()
                / "skills"
                / skill_id
                / "SKILL.md"
            )
            actual_skill_hash = (
                hashlib.sha256(skill_path.read_bytes()).hexdigest()
                if skill_path.is_file()
                else None
            )
            if actual_skill_hash != expected_skill_hash:
                raise ValueError(f"DeepScientist {skill_id} skill hash mismatch")
    task_ids = execution.get("task_ids")
    if not isinstance(task_ids, list) or task_id not in task_ids:
        raise ValueError(f"task is not frozen in the execution manifest: {task_id}")
    frozen_arms = execution.get("arms")
    if not isinstance(frozen_arms, list) or arm not in frozen_arms:
        raise ValueError(f"arm is not frozen in the execution manifest: {arm}")
    frozen_frameworks = execution.get("frameworks")
    if isinstance(frozen_frameworks, list) and framework not in frozen_frameworks:
        raise ValueError(f"framework is not frozen in the execution manifest: {framework}")
    contract = _load_json(
        root / "tasks" / task_id / "workspace_seed" / "task_contract.json"
    )
    allowed = contract.get("allowed_edit_surface")
    if not isinstance(allowed, list) or not all(
        isinstance(value, str) for value in allowed
    ):
        raise ValueError("task contract requires allowed_edit_surface")
    metric_key = contract.get("metric_key")
    if not isinstance(metric_key, str) or not metric_key:
        raise ValueError("task contract requires metric_key")
    baseline = execution.get("baseline_metric")
    if baseline is None:
        baseline = execution.get("baseline_rmse")
    evaluator = execution.get("evaluator_sha256")
    if not isinstance(baseline, dict) or task_id not in baseline:
        raise ValueError("execution manifest is missing the task baseline")
    if not isinstance(evaluator, dict) or task_id not in evaluator:
        raise ValueError("execution manifest is missing the evaluator hash")
    if attempt < 1:
        raise ValueError("attempt must be positive")
    protocol_id = execution.get("protocol_id", "v3")
    if (
        not isinstance(protocol_id, str)
        or not protocol_id.strip()
        or "|" in protocol_id
    ):
        raise ValueError("execution manifest protocol_id must be a non-empty cell ID segment")
    replicate_field = (
        "replicate_id"
        if protocol_id.endswith(
            (
                "-v6",
                "-v7",
                "-v8",
                "-v8.1",
                "-v9",
                "-v10",
                "-v11",
                "-v12",
                "-v13",
            )
        )
        else "seed"
    )
    cell_id = (
        f"{protocol_id}|{phase}|counted={str(counted).lower()}|{task_id}|{framework}|"
        f"{arm}|{replicate_field}={seed}|rounds={rounds}|attempt={attempt}"
    )
    cell = FixedPriorCell(
        cell_id=cell_id,
        task_id=task_id,
        framework=framework,
        arm=arm,
        seed=seed,
        rounds=rounds,
        phase=phase,
        allowed_edit_surface=tuple(allowed),
        metric_key=metric_key,
        baseline_metric=float(baseline[task_id]),
        evaluator_sha256=str(evaluator[task_id]),
        counted=counted,
        model=str(
            execution.get("execution_model")
            or fixed_runner.FIXED_PRIOR_EXECUTION_MODEL
        ),
        reasoning_effort=str(
            execution.get("execution_reasoning_effort")
            or fixed_runner.FIXED_PRIOR_REASONING_EFFORT
        ),
    )
    resources = FixedPriorCampaignResources(
        campaign_root=root / "campaigns" / phase,
        workspace_seed=root / "tasks" / task_id / "workspace_seed",
        arm_bundle=root / "arms" / task_id / arm,
        codex_binary=codex_binary.expanduser().resolve(),
        execution_codex_home=execution_codex_home.expanduser().resolve(),
        python=python.expanduser().resolve(),
        deepscientist_src=deepscientist_src.expanduser().resolve(),
        deepscientist_home_root=deepscientist_home_root.expanduser().resolve(),
        deepscientist_home_template=deepscientist_home_template.expanduser().resolve(),
        autoresearch_root=autoresearch_root.expanduser().resolve(),
        remote_experiment_root=(
            remote_experiment_root
            or str(execution.get("remote_experiment_root") or "")
        ),
        agent_timeout_seconds=agent_timeout_seconds,
        remote_timeout_seconds=remote_timeout_seconds,
        controller_public_validation=bool(
            execution.get("controller_public_validation", False)
        ),
        agent_public_evaluation_budget=int(
            execution.get("agent_public_evaluation_budget", 2)
        ),
        stage_cooldown_seconds=stage_cooldown_seconds,
        round_cooldown_seconds=round_cooldown_seconds,
    )
    if not resources.remote_experiment_root.startswith("/"):
        raise ValueError("remote experiment root must be absolute")
    return cell, resources


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", required=True, type=Path)
    parser.add_argument("--task-id", required=True)
    parser.add_argument(
        "--framework", required=True, choices=["deepscientist", "autoresearch"]
    )
    parser.add_argument("--arm", required=True, choices=SUPPORTED_ARMS)
    parser.add_argument(
        "--replicate-id",
        "--seed",
        dest="replicate_id",
        required=True,
        type=int,
        help="Independent invocation label; this is not a model sampling seed.",
    )
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument(
        "--phase",
        choices=["smoke", "development", "confirmatory"],
        default="smoke",
    )
    parser.add_argument("--counted", action="store_true")
    parser.add_argument("--codex-binary", required=True, type=Path)
    parser.add_argument("--execution-codex-home", required=True, type=Path)
    parser.add_argument("--python", required=True, type=Path)
    parser.add_argument("--deepscientist-src", required=True, type=Path)
    parser.add_argument("--deepscientist-home-root", required=True, type=Path)
    parser.add_argument("--deepscientist-home-template", required=True, type=Path)
    parser.add_argument("--autoresearch-root", required=True, type=Path)
    parser.add_argument("--remote-experiment-root")
    parser.add_argument("--agent-timeout-seconds", type=int, default=900)
    parser.add_argument("--remote-timeout-seconds", type=int, default=180)
    parser.add_argument("--stage-cooldown-seconds", type=float, default=0.0)
    parser.add_argument("--round-cooldown-seconds", type=float, default=0.0)
    parser.add_argument("--max-new-rounds", type=int)
    parser.add_argument("--attempt", type=int, default=1)
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    cell, resources = build_cell_and_resources(
        experiment_root=args.experiment_root,
        task_id=args.task_id,
        framework=args.framework,
        arm=args.arm,
        seed=args.replicate_id,
        rounds=args.rounds,
        phase=args.phase,
        counted=args.counted,
        codex_binary=args.codex_binary,
        execution_codex_home=args.execution_codex_home,
        python=args.python,
        deepscientist_src=args.deepscientist_src,
        deepscientist_home_root=args.deepscientist_home_root,
        deepscientist_home_template=args.deepscientist_home_template,
        autoresearch_root=args.autoresearch_root,
        remote_experiment_root=args.remote_experiment_root,
        agent_timeout_seconds=args.agent_timeout_seconds,
        remote_timeout_seconds=args.remote_timeout_seconds,
        attempt=args.attempt,
        stage_cooldown_seconds=args.stage_cooldown_seconds,
        round_cooldown_seconds=args.round_cooldown_seconds,
    )
    if args.dry_run:
        print(
            json.dumps(
                {
                    "status": "dry_run",
                    "cell": asdict(cell),
                    "resources": asdict(resources),
                },
                ensure_ascii=True,
                indent=2,
                default=str,
            )
        )
        return 0
    report = run_fixed_cell(cell, resources, max_new_rounds=args.max_new_rounds)
    print(json.dumps(report, ensure_ascii=True, indent=2, default=str))
    return 0 if report.get("status") in {"running", "complete"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
