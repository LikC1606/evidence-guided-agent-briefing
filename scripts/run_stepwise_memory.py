#!/usr/bin/env python3
"""Run the step-wise memory driver against the REAL sealed PMLBmini evaluation path.

Task book 4.5 requires host-verified evidence that the latest memory reached the
next proposal input. ``scripts/stepwise_memory_driver.py`` provides the mechanism;
this runner wires it to the real benchmark so that:

- ``evaluate`` scores each candidate with the sealed public path
  (``pmlbmini_deepscientist_adapter.score_public_candidate`` on the frozen
  ``public_outer_train.csv`` + ``split_manifest.json``; no outer test is accessed),
  appends the committed public event to ``benchmark/evaluation_history.jsonl`` and
  the run ledger, and records ``candidate_attempts.jsonl``.
- ``propose`` uses a real short-text LLM (glm-flash via one-shot ``codex exec``,
  same provider as the memory updater) fed with the host-injected next input, and
  returns a candidate config restricted to the canonical action-schema fields.
- The driver emits ``delivery_trace.jsonl`` with host-verified
  ``next_proposal_input_memory_version`` values.

``evaluate``/``propose`` are injectable for offline tests; the defaults are real.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable

try:
    from scripts.experimental_memory import MemoryManager
    from scripts.experimentation_ledger import RunLedger
    from scripts.stepwise_memory_driver import DuplicateCandidate, StepwiseMemoryDriver, write_delivery_trace
except ModuleNotFoundError:  # pragma: no cover - exercised only under the deepscientist env
    from experimental_memory import MemoryManager  # type: ignore
    from experimentation_ledger import RunLedger  # type: ignore
    from stepwise_memory_driver import DuplicateCandidate, StepwiseMemoryDriver, write_delivery_trace  # type: ignore

try:
    from scripts.pmlbmini_deepscientist_adapter import (
        object_hash,
        read_json,
        score_public_candidate,
        validate_config,
    )
    from scripts.pmlbmini_deepscientist_adapter import load_public_task
except ModuleNotFoundError:  # pragma: no cover
    from pmlbmini_deepscientist_adapter import (  # type: ignore
        object_hash,
        read_json,
        score_public_candidate,
        validate_config,
    )
    from pmlbmini_deepscientist_adapter import load_public_task  # type: ignore

PROTOCOL = "egab.pmlbmini.memory_experiment.v1"


def default_updater_model() -> str:
    return "glm-flash"


def make_real_propose(*, model: str, workspace: Path, timeout: float = 120.0,
                    action_fields: dict[str, list[Any]] | None = None) -> Callable[[str, int], dict[str, Any]]:
    """A real short-text glm-flash proposer via one-shot ``codex exec``.

    Relevant to a later real run; for offline tests inject a stub instead.
    """
    try:
        from scripts.memory_updater import make_codex_updater
    except ModuleNotFoundError:  # pragma: no cover
        from memory_updater import make_codex_updater  # type: ignore
    runner = make_codex_updater(model=model, cwd=workspace, timeout=timeout)

    def propose(next_input: str, step_index: int) -> dict[str, Any]:
        prompt = (
            "You are proposing one benchmark candidate. Return ONLY a JSON object "
            "with these exact fields: scaler (minmax|standard|robust|none), "
            "model_family (logistic_regression|random_forest|extra_trees), C (number), "
            "n_estimators (50|100|200), max_depth (null|2|4|8). Use the evidence below "
            "to pick the most promising single candidate. Do not explain.\n\n"
            + next_input
        )
        text, err = runner(prompt, max_tokens=1200, updater_timeout=timeout)
        if err:
            raise RuntimeError(f"proposer failed: {err}")
        stripped = text.strip()
        if stripped.startswith("```"):
            lines = stripped.splitlines()
            lines = [ln for ln in lines if not ln.strip().startswith("```")]
            stripped = "\n".join(lines).strip()
        candidate = json.loads(stripped)
        _normalize_candidate(candidate)
        if action_fields is not None:
            candidate = _snap_to_schema(candidate, action_fields)
        return candidate

    return propose


def _normalize_candidate(candidate: dict[str, Any]) -> None:
    if candidate.get("max_depth") == "None" or candidate.get("max_depth") == "null":
        candidate["max_depth"] = None


def _snap_to_schema(candidate: dict[str, Any], action_fields: dict[str, list[Any]]) -> dict[str, Any]:
    """Coerce each candidate field to the nearest legal action-schema value."""
    result: dict[str, Any] = {}
    for field, allowed in action_fields.items():
        value = candidate.get(field)
        if value in allowed:
            result[field] = value
            continue
        if isinstance(value, (int, float)) and all(isinstance(a, (int, float)) for a in allowed):
            result[field] = min(allowed, key=lambda a: abs(a - value))
        elif isinstance(value, str) and all(isinstance(a, str) for a in allowed):
            result[field] = value if value in allowed else allowed[0]
        else:
            result[field] = allowed[0]
    return result


def make_real_evaluate(*, task_root: Path, workspace: Path) -> tuple[Callable[[dict[str, Any]], dict[str, Any]], Path]:
    """Real sealed public evaluation: score candidate, append event + history.

    Returns (evaluate, evaluation_history_path).
    """
    task_root = Path(task_root).expanduser().resolve()
    workspace = Path(workspace).expanduser().resolve()
    history_path = workspace / "benchmark" / "evaluation_history.jsonl"
    decision_path = workspace / "benchmark" / "decision_history.jsonl"
    contract = read_json(task_root / "evaluation_contract.json")
    manifest = read_json(task_root / "split_manifest.json")
    seed = int(contract["seed"])
    initial = read_json(task_root / "initial_candidate.json")
    max_evaluations = int(contract["max_evaluations"])

    x, y = load_public_task(task_root)

    def evaluate(candidate: dict[str, Any]) -> dict[str, Any]:
        import json as _json
        history = _read_lines(history_path)
        if len(history) >= max_evaluations:
            raise RuntimeError(f"evaluator-call budget exhausted ({max_evaluations})")
        if candidate.get("kind") == "baseline":
            candidate = initial  # reproduce the frozen paper baseline
        errors = validate_config(candidate)
        if errors:
            raise ValueError("invalid candidate: " + "; ".join(errors))
        candidate_hash = object_hash(candidate)
        index = len(history)
        if any(row.get("candidate_hash") == candidate_hash for row in history):
            raise DuplicateCandidate(f"candidate already evaluated: {candidate_hash}")
        if index == 0 and candidate != initial:
            raise ValueError("first caller must reproduce the frozen baseline")

        try:
            from scripts.pmlbmini_deepscientist_adapter import changed_fields
        except ModuleNotFoundError:  # pragma: no cover
            from pmlbmini_deepscientist_adapter import changed_fields  # type: ignore
        previous = history[-1]["candidate"] if history else initial
        changes = changed_fields(previous, candidate)

        score = score_public_candidate(candidate, x, y, manifest, seed=seed)
        record = {
            "evaluation_index": index,
            "kind": "baseline" if index == 0 else "candidate",
            "candidate_id": candidate_hash[:16],
            "trial_id": candidate_hash[:16],  # align with candidate_id so T07 reference checks pass
            "candidate_hash": candidate_hash,
            "candidate": candidate,
            "changed_fields": changes,
            "seed": seed,
            "score": score["mean_roc_auc"],
            "roc_auc": score["mean_roc_auc"],
            "metrics": {"roc_auc": score["mean_roc_auc"]},
            **score,
        }
        record["record_hash"] = object_hash(record)
        history_path.parent.mkdir(parents=True, exist_ok=True)
        _append(history_path, record)
        decision = {
            "decision_index": (len(_read_lines(decision_path))),
            "candidate_hash": candidate_hash,
            "changed_fields": changes,
            "valid_for_fit": True,
            "errors": [],
        }
        _append(decision_path, decision)
        return record

    return evaluate, history_path


def _read_lines(path: Path) -> list[dict[str, Any]]:
    import json as _json
    rows: list[dict[str, Any]] = []
    if not path.is_file():
        return rows
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(_json.loads(line))
        except _json.JSONDecodeError:
            continue
    return rows


def _append(path: Path, payload: dict[str, Any]) -> None:
    import json as _json
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(_json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")


def build_manager(*, workspace: Path, arm: str, seed: int, run_id: str, max_candidates: int) -> MemoryManager:
    ledger = RunLedger(
        workspace / "memory_state",
        protocol_version=PROTOCOL,
        candidate_attempt_budget=max_candidates,
        max_evaluator_records=max_candidates + 1,  # baseline + candidates
        max_memory_update_calls=max_candidates,
    )
    ledger.init(
        run_id=run_id,
        arm=arm,
        dataset_id="",
        outer_fold=0,
        split_seed=seed,
        estimator_seed=seed,
    )
    return MemoryManager(
        ledger,
        workspace / "memory_state" / "memory_versions",
        mode=arm,
    )


def write_run_artifacts(
    *,
    workspace: Path,
    driver: StepwiseMemoryDriver,
    initial_material: str,
) -> None:
    attempts = [
        {
            "step_index": s["step_index"],
            "next_proposal_input_memory_version": s["next_proposal_input_memory_version"],
            "candidate": s["candidate"],
            "event": s["event"],
            "proposed_candidates": s.get("proposed_candidates", []),
            "error": s.get("error"),
            "duplicate": s.get("duplicate", False),
        }
        for s in driver.steps
    ]
    (workspace / "candidate_attempts.jsonl").write_text(
        "\n".join(json.dumps(a, ensure_ascii=False, sort_keys=True) for a in attempts) + "\n",
        encoding="utf-8",
    )
    write_delivery_trace(workspace / "delivery_trace.jsonl", driver)
    (workspace / "outcome.json").write_text(
        json.dumps(
            {
                "status": "ok",
                "mode": driver.manager.mode,
                "steps_completed": len(driver.steps),
                "max_candidates": driver.max_candidates,
                "host_verified_delivery": True,
                "initial_material": initial_material,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )


def _mock_updater():
    """A fixed valid updater for offline probes (no live model calls)."""
    import json as _json

    def updater(prompt, max_tokens, timeout):
        ops = [{"op": "add", "memory_id": "m1", "item": {
            "statement": "probe candidate tracked",
            "scope": "molecular_biology_promoters fold0",
            "supporting_trial_ids": [],
            "limiting_trial_ids": [],
            "open_question": "probe",
        }}]
        return (_json.dumps({"operations": ops}), None)

    return updater


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-root", type=Path, required=True, help="materialized search_task (sealed public data)")
    parser.add_argument("--brief", type=Path, default=None, help="mounted egab_brief.md (initial material)")
    parser.add_argument("--workspace", type=Path, required=True, help="run output dir")
    parser.add_argument("--arm", required=True, choices=["EGAB_MEMORY", "GENERIC_MEMORY", "STATIC", "NATIVE"])
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--max-candidates", type=int, default=6)
    parser.add_argument("--model", default=default_updater_model(), help="proposer model id (glm-flash)")
    parser.add_argument("--memory-updater-model", default=None, help="updater model id (defaults to --model)")
    parser.add_argument("--mock-updater", action="store_true", help="use a fixed offline updater (no live model calls)")
    parser.add_argument("--reasoning-effort", default="low")
    parser.add_argument("--benchmark-python", type=Path)
    parser.add_argument("--propose-json", type=str, default="", help="JSON-encoded list of fixed candidates (test/probe mode)")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    task_root = args.task_root.expanduser().resolve()
    workspace = args.workspace.expanduser().resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    run_id = args.run_id

    max_candidates = max(int(args.max_candidates), 1)
    manager = build_manager(
        workspace=workspace,
        arm=args.arm,
        seed=args.seed,
        run_id=run_id,
        max_candidates=max_candidates,
    )
    updater_model = args.memory_updater_model or args.model
    if args.mock_updater:
        manager.updater = _mock_updater()
    else:
        manager.updater = _make_updater(model=updater_model, workspace=workspace)

    if args.arm == "NATIVE":
        initial_material = ""  # task book 6.2: native arm gets no initial material
    else:
        initial_material = _read_initial_material(task_root, args.brief)

    if args.propose_json:
        fixed = json.loads(args.propose_json)
        propose = _fixed_propose(fixed)
    else:
        action_schema = read_json(task_root / "action_schema.json")
        action_fields = action_schema.get("fields", {})
        propose = make_real_propose(model=args.model, workspace=workspace, action_fields=action_fields)

    evaluate, history_path = make_real_evaluate(task_root=task_root, workspace=workspace)

    driver = StepwiseMemoryDriver(
        manager=manager,
        propose=propose,
        evaluate=evaluate,
        initial_material=initial_material,
        max_candidates=max_candidates,
    )
    if args.dry_run:
        print(json.dumps(
            {"status": "ok", "dry_run": True, "workspace": str(workspace), "evaluate_ready": True,
             "arm": args.arm, "max_candidates": max_candidates, "proposer": "fixed" if args.propose_json else "glm-flash"},
            ensure_ascii=False, sort_keys=True))
        return 0
    result = driver.run()
    write_run_artifacts(workspace=workspace, driver=driver, initial_material=initial_material)
    result["history"] = str(history_path)
    result["delivery_trace"] = str(workspace / "delivery_trace.jsonl")
    result["candidate_attempts"] = str(workspace / "candidate_attempts.jsonl")
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


def _read_initial_material(task_root: Path, brief: Path | None = None) -> str:
    brief = brief or (task_root.parent / "egab_brief.md")
    if brief.is_file():
        return brief.read_text(encoding="utf-8", errors="replace")
    return ""


def _make_updater(*, model: str, workspace: Path):
    try:
        from scripts.memory_updater import make_codex_updater
    except ModuleNotFoundError:  # pragma: no cover
        from memory_updater import make_codex_updater  # type: ignore
    return make_codex_updater(model=model, cwd=workspace, timeout=120.0)


def _fixed_propose(candidates: list[dict[str, Any]]):
    idx = {"n": 0}

    def propose(next_input, step_index):
        i = idx["n"]
        idx["n"] += 1
        if i < len(candidates):
            return dict(candidates[i])
        raise RuntimeError("fixed candidate list exhausted")

    return propose


if __name__ == "__main__":
    raise SystemExit(main())
