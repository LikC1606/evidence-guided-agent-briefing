#!/usr/bin/env python3
"""Build a frozen task-local evidence package and selected prior contract."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import stat
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO, Callable, Iterator, cast

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.acquire_task_prior_sources import acquire_sources
from scripts.audit_task_belief_claims import audit_task_belief_claims
from scripts.audit_task_prior_evidence import audit_evidence_candidates
from scripts.compile_task_beliefs import compile_task_beliefs, initial_belief_state
from scripts.compile_soft_prior import (
    compile_bayesian_prior,
    compile_soft_prior,
    compile_theory_aligned_prior,
    render_prior_markdown,
)
from scripts.discover_task_prior_sources import (
    audit_retrieval_coverage,
    discover_candidates,
    production_provider_searchers,
    write_discovery_artifacts,
)
from scripts.freeze_task_prior import freeze_task_prior
from scripts.generate_prior_arm_artifacts import (
    generate_bayesian_prior_arms,
    generate_prior_arms,
    generate_theory_aligned_prior_arms,
)
from scripts.generate_fixed_prior_arms import generate_fixed_prior_arms
from scripts.fixed_prior_decision import build_factor_decision_bridge
from scripts.latent_scientific_prior import (
    LATENT_PRIOR_CANDIDATE_CONTRACT,
    compile_latent_scientific_prior,
)
from scripts.local_evidence_store import build_local_evidence_store
from scripts.parse_task_prior_sources import parse_sources
from scripts.prior_compiler_prompts import (
    evidence_and_prior_prompt,
    query_generation_prompt,
    source_selection_prompt,
)
from scripts.prior_source_robustness import compile_prior_source_robustness
from scripts.run_prior_compiler_codex import hash_input_paths, run_prior_compiler_stage
from scripts.select_task_prior_sources import (
    audit_selection_decisions,
    normalize_selection,
)
from scripts.task_prior_contracts import (
    atomic_write_json,
    evidence_snapshot_sha256,
    validate_prior_compiler_task_contract,
    validate_query_plan,
    validate_task_contract,
)


PIPELINE_STAGES = (
    "task_contract_validated",
    "search_queries_compiled",
    "search_candidates_discovered",
    "source_selection_complete",
    "sources_acquired",
    "sources_parsed",
    "evidence_audited",
    "prior_compiled",
    "package_frozen",
    "arms_generated",
)


def run_staged_pipeline(
    state_path: Path,
    handlers: dict[str, Callable[[], dict[str, object]]],
) -> dict[str, object]:
    missing = [stage for stage in PIPELINE_STAGES if stage not in handlers]
    if missing:
        raise ValueError(f"missing pipeline handlers: {missing}")
    state: dict[str, object] = {
        "contract_version": "egab.task_prior_pipeline_state.v1",
        "status": "running",
        "completed_stages": [],
        "stage_reports": {},
        "automatic_retries": 0,
    }
    atomic_write_json(state_path, state)
    for stage in PIPELINE_STAGES:
        try:
            report = handlers[stage]()
            if report.get("status") != "ok":
                raise ValueError(f"stage returned non-ok status: {report.get('status')}")
        except Exception as exc:
            state.update(
                {
                    "status": "failed",
                    "failed_stage": stage,
                    "error": str(exc),
                    "error_class": type(exc).__name__,
                }
            )
            atomic_write_json(state_path, state)
            return state
        cast(list[str], state["completed_stages"]).append(stage)
        cast(dict[str, object], state["stage_reports"])[stage] = report
        atomic_write_json(state_path, state)
    state["status"] = "ok"
    atomic_write_json(state_path, state)
    return state


def _load_json(path: Path, expected_type: type = dict) -> object:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, expected_type):
        raise ValueError(f"unexpected JSON type in {path}")
    return payload


def _make_writable(root: Path) -> None:
    if not root.exists():
        return
    for path in root.rglob("*"):
        if path.is_file():
            path.chmod(stat.S_IWRITE)


def _prepare_output(output: Path, overwrite: bool) -> None:
    if output.exists():
        if not overwrite:
            raise FileExistsError(f"output already exists: {output}")
        _make_writable(output)
        shutil.rmtree(output)
    output.mkdir(parents=True)


def _lock_file(handle: BinaryIO) -> None:
    handle.seek(0)
    if os.name == "nt":
        import msvcrt

        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock_file(handle: BinaryIO) -> None:
    handle.seek(0)
    if os.name == "nt":
        import msvcrt

        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


@contextmanager
def _pipeline_output_lock(output: Path) -> Iterator[Path]:
    """Prevent concurrent compilers from mutating the same package root."""
    output.parent.mkdir(parents=True, exist_ok=True)
    lock_path = output.parent / f".{output.name}.pipeline.lock"
    handle = lock_path.open("a+b")
    if lock_path.stat().st_size == 0:
        handle.write(b"\0")
        handle.flush()
    try:
        _lock_file(handle)
    except OSError as exc:
        handle.close()
        raise RuntimeError(f"task-prior output is already locked: {output}") from exc
    try:
        handle.seek(0)
        handle.truncate()
        handle.write(
            json.dumps(
                {"pid": os.getpid(), "output": str(output)},
                sort_keys=True,
            ).encode("utf-8")
        )
        handle.flush()
        yield lock_path
    finally:
        _unlock_file(handle)
        handle.close()


def _selection_or_raise(
    candidates: list[dict[str, object]], proposal: object, max_sources: int
) -> list[dict[str, object]]:
    result = normalize_selection(candidates, proposal, max_sources=max_sources)
    if result and isinstance(result[0], str):
        raise ValueError("; ".join(str(item) for item in result))
    return cast(list[dict[str, object]], result)


def _merge_claim_assessments(
    rows: list[dict[str, object]], assessments: list[dict[str, object]]
) -> list[dict[str, object]]:
    merged_rows: list[dict[str, object]] = []
    for row in rows:
        claim_id = row.get("claim_id")
        evidence_ids = row.get("evidence_ids")
        if not isinstance(evidence_ids, list):
            raise ValueError(f"claim {claim_id} evidence_ids must be a list")
        expected_ids = {str(item) for item in evidence_ids}
        merged_assessments = [
            {key: value for key, value in assessment.items() if key != "claim_id"}
            for assessment in assessments
            if assessment.get("claim_id") == claim_id
            and str(assessment.get("evidence_id")) in expected_ids
        ]
        actual_ids = {str(item.get("evidence_id")) for item in merged_assessments}
        if actual_ids != expected_ids:
            raise ValueError(f"claim {claim_id} assessment evidence IDs mismatch")
        merged_rows.append(
            {key: value for key, value in row.items() if key != "evidence_ids"}
            | {"evidence_assessments": merged_assessments}
        )
    return merged_rows


def _merge_property_assessments(
    rows: list[dict[str, object]], assessments: list[dict[str, object]]
) -> list[dict[str, object]]:
    merged_rows: list[dict[str, object]] = []
    for row in rows:
        property_id = row.get("property_id")
        evidence_ids = row.get("evidence_ids")
        if not isinstance(evidence_ids, list):
            raise ValueError(f"property {property_id} evidence_ids must be a list")
        expected_ids = {str(item) for item in evidence_ids}
        merged_assessments = [
            {key: value for key, value in assessment.items() if key != "property_id"}
            for assessment in assessments
            if assessment.get("property_id") == property_id
            and str(assessment.get("evidence_id")) in expected_ids
        ]
        actual_ids = {str(item.get("evidence_id")) for item in merged_assessments}
        if actual_ids != expected_ids:
            raise ValueError(f"property {property_id} assessment evidence IDs mismatch")
        merged_rows.append(
            {key: value for key, value in row.items() if key != "evidence_ids"}
            | {"evidence_assessments": merged_assessments}
        )
    return merged_rows


def _compiler_replay_dir(root: Path | None, stage: str) -> Path | None:
    if root is None:
        return None
    candidate = root / stage
    status = candidate / "prior_compiler_stage_status.json"
    return candidate if candidate.is_dir() and status.is_file() else None


def _provider_mapping(provider: str, *, per_query: int, timeout: int, mailto: str):
    mapping = production_provider_searchers(
        per_query=per_query,
        timeout=timeout,
        mailto=mailto,
    )
    if provider == "full":
        return mapping
    return {provider: mapping[provider]}


def build_pipeline_handlers(args: argparse.Namespace) -> dict[str, Callable[[], dict[str, object]]]:
    output: Path = args.output
    context: dict[str, object] = {}
    compiler_root = output / ".compiler"
    defaults = _load_json(Path(__file__).resolve().parents[1] / "configs" / "task_prior_defaults.json")
    assert isinstance(defaults, dict)

    def validate_contract_stage() -> dict[str, object]:
        contract = _load_json(args.task_contract)
        assert isinstance(contract, dict)
        errors = (
            validate_prior_compiler_task_contract(contract)
            if args.prior_mode == "decision-separating-prior"
            else validate_task_contract(contract)
        )
        if args.prior_mode in {
            "latent-scientific-prior",
            "decision-separating-prior",
        } and (
            not isinstance(contract.get("task_id"), str)
            or not str(contract["task_id"]).strip()
        ):
            errors.append(f"{args.prior_mode} requires task_id")
        if errors:
            raise ValueError("; ".join(errors))
        atomic_write_json(output / "task_contract.json", contract)
        context["task_contract"] = contract
        return {"status": "ok", "artifact": "task_contract.json"}

    def compile_queries_stage() -> dict[str, object]:
        workspace = compiler_root / "query-generation"
        status = run_prior_compiler_stage(
            stage="query-generation",
            workspace=workspace,
            model=args.model,
            reasoning=args.reasoning,
            prompt=query_generation_prompt(output / "task_contract.json"),
            replay_dir=_compiler_replay_dir(args.compiler_replay_dir, "query-generation"),
            codex_binary=args.codex_binary,
            codex_home=args.codex_home,
            timeout_seconds=args.compiler_timeout,
            input_sha256=hash_input_paths(
                {"task_contract": output / "task_contract.json"}
            ),
        )
        queries = _load_json(workspace / "queries.json")
        assert isinstance(queries, dict)
        errors = validate_query_plan(queries)
        if errors:
            raise ValueError("; ".join(errors))
        atomic_write_json(output / "search" / "queries.json", queries)
        context["queries"] = queries
        return {"status": "ok", "compiler": status, "artifact": "search/queries.json"}

    def discover_candidates_stage() -> dict[str, object]:
        queries = cast(dict[str, object], context["queries"])
        coverage: dict[str, object]
        if args.candidates is not None:
            imported = _load_json(args.candidates, list)
            assert isinstance(imported, list)
            if not all(isinstance(row, dict) for row in imported):
                raise ValueError("imported candidates must be objects")
            candidates = cast(list[dict[str, object]], imported)
            if len(candidates) > int(defaults["max_screened_candidates"]):
                raise ValueError("imported candidate count exceeds configured maximum")
            log = [
                {
                    "discovery_mode": "imported",
                    "status": "ok",
                    "result_count": len(candidates),
                    "source_path": str(args.candidates.resolve()),
                }
            ]
            coverage = {
                "contract_version": "egab.task_prior_retrieval_coverage.v1",
                "mode": "imported_candidates",
                "status": "not_auditable",
                "usable_for_exploratory_prior": bool(candidates),
                "confirmatory_ready": False,
                "reason": "live_provider_attempt_coverage_is_unavailable",
                "candidate_count": len(candidates),
            }
        else:
            provider_searchers = _provider_mapping(
                args.provider,
                per_query=args.per_query,
                timeout=args.provider_timeout,
                mailto=args.mailto,
            )
            candidates, log = discover_candidates(
                queries,
                provider_searchers=provider_searchers,
                max_candidates=int(defaults["max_screened_candidates"]),
            )
            coverage = audit_retrieval_coverage(
                queries,
                candidates,
                log,
                expected_providers=list(provider_searchers),
            )
        write_discovery_artifacts(output, queries, candidates, log)
        atomic_write_json(output / "search" / "retrieval_coverage.json", coverage)
        if args.require_complete_retrieval and coverage.get("confirmatory_ready") is not True:
            raise ValueError(
                "retrieval coverage is not complete enough for confirmatory prior construction"
            )
        context["candidates"] = candidates
        return {
            "status": "ok",
            "discovery_mode": "imported" if args.candidates is not None else "providers",
            "candidate_count": len(candidates),
            "retrieval_attempt_count": len(log),
            "retrieval_coverage_status": coverage["status"],
            "confirmatory_retrieval_ready": coverage["confirmatory_ready"],
        }

    def select_sources_stage() -> dict[str, object]:
        workspace = compiler_root / "source-selection"
        status = run_prior_compiler_stage(
            stage="source-selection",
            workspace=workspace,
            model=args.model,
            reasoning=args.reasoning,
            prompt=source_selection_prompt(
                output / "task_contract.json",
                output / "search" / "candidates.json",
                output / "search" / "queries.json",
            ),
            replay_dir=_compiler_replay_dir(args.compiler_replay_dir, "source-selection"),
            codex_binary=args.codex_binary,
            codex_home=args.codex_home,
            timeout_seconds=args.compiler_timeout,
            input_sha256=hash_input_paths(
                {
                    "task_contract": output / "task_contract.json",
                    "candidates": output / "search" / "candidates.json",
                    "queries": output / "search" / "queries.json",
                }
            ),
        )
        proposal = _load_json(workspace / "source_selection.json")
        selected = _selection_or_raise(
            cast(list[dict[str, object]], context["candidates"]),
            proposal,
            int(defaults["max_retained_sources"]),
        )
        selection_audit = audit_selection_decisions(
            cast(list[dict[str, object]], context["candidates"]),
            proposal,
            selected,
        )
        atomic_write_json(output / "search" / "source_selection.json", {"selected": selected})
        atomic_write_json(
            output / "search" / "source_selection_audit.json",
            selection_audit,
        )
        if (
            args.require_complete_retrieval
            and selection_audit["status"] != "complete"
        ):
            raise ValueError(
                "confirmatory retrieval requires an explicit retain/reject reason "
                "for every screened candidate"
            )
        context["selected"] = selected
        return {
            "status": "ok",
            "compiler": status,
            "selected_source_count": len(selected),
            "selection_decision_status": selection_audit["status"],
        }

    def acquire_stage() -> dict[str, object]:
        records = acquire_sources(
            cast(list[dict[str, object]], context["selected"]),
            output,
            max_repository_bytes=int(defaults["max_repository_bytes"]),
            oa_contact_email=args.mailto,
            download_timeout=args.provider_timeout,
        )
        context["source_records"] = records
        return {
            "status": "ok",
            "source_count": len(records),
            "retained_count": sum(row.get("status") == "retained" for row in records),
        }

    def parse_stage() -> dict[str, object]:
        records = parse_sources(
            output,
            cast(list[dict[str, object]], context["source_records"]),
        )
        context["source_records"] = records
        return {
            "status": "ok",
            "source_count": len(records),
            "parse_failed_count": sum(row.get("status") == "parse_failed" for row in records),
        }

    def audit_stage() -> dict[str, object]:
        compiler_stage = {
            "dynamic-task-belief": "evidence-belief",
            "latent-scientific-prior": "evidence-latent",
            "decision-separating-prior": "evidence-decision",
        }.get(args.prior_mode, "evidence-prior")
        workspace = compiler_root / compiler_stage
        status = run_prior_compiler_stage(
            stage=compiler_stage,
            workspace=workspace,
            model=args.model,
            reasoning=args.reasoning,
            prompt=evidence_and_prior_prompt(
                output / "task_contract.json",
                output / "sources",
                prior_mode=args.prior_mode,
            ),
            replay_dir=_compiler_replay_dir(args.compiler_replay_dir, compiler_stage),
            codex_binary=args.codex_binary,
            codex_home=args.codex_home,
            timeout_seconds=args.compiler_timeout,
            input_sha256=hash_input_paths(
                {
                    "task_contract": output / "task_contract.json",
                    "sources": output / "sources",
                }
            ),
        )
        payload = _load_json(workspace / "evidence_candidates.json")
        assert isinstance(payload, dict)
        candidates = payload.get("evidence")
        if not isinstance(candidates, list) or not all(isinstance(row, dict) for row in candidates):
            raise ValueError("evidence_candidates.json requires evidence object list")
        report, snapshot = audit_evidence_candidates(
            output, cast(list[dict[str, object]], candidates)
        )
        atomic_write_json(output / "evidence_audit.json", report)
        if report["status"] != "ok":
            raise ValueError(
                "evidence audit failed: "
                + ", ".join(str(code) for code in report["violation_codes"])
            )
        atomic_write_json(output / "evidence.json", snapshot)
        context["evidence"] = snapshot
        context["evidence_compiler_status"] = status
        return {
            "status": "ok",
            "compiler": status,
            "accepted_evidence_count": len(snapshot["evidence"]),
        }

    def compile_prior_stage() -> dict[str, object]:
        if args.prior_mode in {
            "latent-scientific-prior",
            "decision-separating-prior",
        }:
            workspace = compiler_root / (
                "evidence-decision"
                if args.prior_mode == "decision-separating-prior"
                else "evidence-latent"
            )
            property_candidates = _load_json(workspace / "property_candidates.json")
            property_assessments = _load_json(workspace / "property_assessments.json")
            assert isinstance(property_candidates, dict)
            assert isinstance(property_assessments, dict)
            rows = property_candidates.get("properties")
            assessments = property_assessments.get("assessments")
            if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
                raise ValueError("property_candidates.json requires property object list")
            if not isinstance(assessments, list) or not all(
                isinstance(row, dict) for row in assessments
            ):
                raise ValueError("property_assessments.json requires assessment object list")
            decision_rows: list[dict[str, object]] | None = None
            if args.prior_mode == "decision-separating-prior":
                decision_fields = {
                    "property_id",
                    "utility_if_true",
                    "utility_if_false",
                    "discriminating_observation",
                }
                decision_rows = [
                    {field: row[field] for field in decision_fields}
                    for row in rows
                ]
                bridge_only_fields = decision_fields - {"property_id"}
                rows = [
                    {
                        key: value
                        for key, value in row.items()
                        if key not in bridge_only_fields
                    }
                    for row in rows
                ]
            candidate = {
                "contract_version": LATENT_PRIOR_CANDIDATE_CONTRACT,
                "properties": _merge_property_assessments(
                    cast(list[dict[str, object]], rows),
                    cast(list[dict[str, object]], assessments),
                ),
            }
            evidence = cast(dict[str, object], context["evidence"])
            latent_prior = compile_latent_scientific_prior(
                cast(dict[str, object], context["task_contract"]),
                evidence,
                candidate,
            )
            evidence_store = build_local_evidence_store(output, evidence)
            robustness = compile_prior_source_robustness(latent_prior)
            atomic_write_json(output / "latent_prior.json", latent_prior)
            atomic_write_json(output / "evidence_store.json", evidence_store)
            atomic_write_json(output / "prior_robustness.json", robustness)
            if decision_rows:
                decision_bridge = build_factor_decision_bridge(
                    latent_prior, decision_rows
                )
                atomic_write_json(
                    output / "factor_decision_bridge.json", decision_bridge
                )
                context["decision_bridge"] = decision_bridge
            context["latent_prior"] = latent_prior
            context["evidence_store"] = evidence_store
            context["prior_robustness"] = robustness
            return {
                "status": "ok",
                "property_count": latent_prior["property_count"],
                "prior_contract_version": latent_prior["contract_version"],
                "evidence_store_document_count": evidence_store["document_count"],
                "hypothesis_space": "open",
                "prior_timing": "startup_frozen",
                "robustness_status": robustness["status"],
                "robust_factor_count": len(robustness["robust_factor_ids"]),
                "prior_readiness": latent_prior["prior_readiness"],
                "decision_bridge": bool(decision_rows),
            }

        if args.prior_mode == "dynamic-task-belief":
            workspace = compiler_root / "evidence-belief"
            claim_candidates = _load_json(workspace / "claim_candidates.json")
            claim_assessments = _load_json(workspace / "claims_assessments.json")
            assert isinstance(claim_candidates, dict)
            assert isinstance(claim_assessments, dict)
            rows = claim_candidates.get("claims")
            assessments = claim_assessments.get("assessments")
            if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
                raise ValueError("claim_candidates.json requires claims object list")
            if not isinstance(assessments, list) or not all(
                isinstance(row, dict) for row in assessments
            ):
                raise ValueError("claims_assessments.json requires assessments object list")
            merged_rows = _merge_claim_assessments(
                cast(list[dict[str, object]], rows),
                cast(list[dict[str, object]], assessments),
            )
            candidate = {
                "contract_version": "egab.task_belief_candidate.v1",
                "claims": merged_rows,
            }
            claims = compile_task_beliefs(
                cast(dict[str, object], context["task_contract"]),
                cast(dict[str, object], context["evidence"]),
                candidate,
            )
            audit = audit_task_belief_claims(
                claims,
                cast(dict[str, object], context["evidence"]),
                output,
            )
            atomic_write_json(output / "claim_audit.json", audit)
            if audit["status"] != "ok":
                raise ValueError(
                    "claim audit failed: "
                    + ", ".join(str(code) for code in audit["violation_codes"])
                )
            state = initial_belief_state(claims)
            atomic_write_json(output / "claims.json", claims)
            atomic_write_json(output / "belief_states" / "round_000.json", state)
            context["claims"] = claims
            return {
                "status": "ok",
                "claim_count": claims["claim_count"],
                "claims_contract_version": claims["contract_version"],
                "belief_state_contract_version": state["contract_version"],
            }

        candidate = _load_json(compiler_root / "evidence-prior" / "prior_candidate.json")
        assert isinstance(candidate, dict)
        compiler = {
            "soft-prior": compile_soft_prior,
            "bayesian-prior": compile_bayesian_prior,
            "theory-aligned-prior": compile_theory_aligned_prior,
        }[args.prior_mode]
        prior = compiler(
            cast(dict[str, object], context["task_contract"]),
            cast(dict[str, object], context["evidence"]),
            candidate,
        )
        atomic_write_json(output / "prior.json", prior)
        markdown = render_prior_markdown(prior, cast(dict[str, object], context["evidence"]))
        (output / "prior.md").write_text(markdown, encoding="utf-8")
        context["prior"] = prior
        return {
            "status": "ok",
            "route_count": len(prior["routes"]),
            "prior_contract_version": prior["contract_version"],
            "prior_kind": prior.get("prior_kind", "advisory_soft_prior"),
            "prior_transform": prior.get("prior_transform", {}).get("name", ""),
        }

    def freeze_stage() -> dict[str, object]:
        manifest = freeze_task_prior(output)
        context["manifest"] = manifest
        return {"status": "ok", "file_count": len(manifest["files"])}

    def arms_stage() -> dict[str, object]:
        if args.prior_mode == "latent-scientific-prior":
            latent_prior = cast(dict[str, object], context["latent_prior"])
            if latent_prior.get("prior_readiness") == "abstain":
                return {
                    "status": "ok",
                    "arms": [],
                    "treatment_generation_blocked": True,
                    "reason": "prior_abstain",
                }
            arms = generate_fixed_prior_arms(
                output,
                output / "arm_artifacts",
                include_permuted=True,
                robustness_report=cast(
                    dict[str, object], context["prior_robustness"]
                ),
            )
            return {
                "status": "ok",
                "arms": list(arms),
                "prior_use_policy": "soft_full_vector_no_global_map",
            }
        if args.prior_mode == "decision-separating-prior":
            return {
                "status": "ok",
                "arms": [],
                "deferred_to": "fixed_prior_admission",
                "treatment_generation_blocked": True,
            }
        if args.prior_mode == "dynamic-task-belief":
            return {
                "status": "ok",
                "arms": [],
                "deferred_to": "generate_task_belief_arms",
            }
        if args.prior_mode == "theory-aligned-prior":
            arms = generate_theory_aligned_prior_arms(
                output,
                output / "arm_artifacts",
                permutation_seed=args.permutation_seed,
            )
            return {"status": "ok", "arms": list(arms)}
        generator = (
            generate_bayesian_prior_arms
            if args.prior_mode in {"bayesian-prior", "theory-aligned-prior"}
            else generate_prior_arms
        )
        arms = generator(output, output / "arm_artifacts")
        return {"status": "ok", "arms": list(arms)}

    return dict(
        zip(
            PIPELINE_STAGES,
            (
                validate_contract_stage,
                compile_queries_stage,
                discover_candidates_stage,
                select_sources_stage,
                acquire_stage,
                parse_stage,
                audit_stage,
                compile_prior_stage,
                freeze_stage,
                arms_stage,
            ),
            strict=True,
        )
    )


def parse_args(
    argv: list[str] | None = None,
    *,
    fixed_prior_mode: str | None = None,
) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-contract", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--candidates", type=Path)
    parser.add_argument("--compiler-replay-dir", type=Path)
    parser.add_argument(
        "--provider",
        choices=["openalex", "crossref", "arxiv", "semantic-scholar", "github", "full"],
        default="full",
    )
    parser.add_argument("--per-query", type=int, default=8)
    parser.add_argument("--provider-timeout", type=int, default=30)
    parser.add_argument("--require-complete-retrieval", action="store_true")
    parser.add_argument("--mailto", default="")
    parser.add_argument("--codex-binary", type=Path, default=Path("codex"))
    parser.add_argument(
        "--codex-home", type=Path, default=Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    )
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning", default="xhigh")
    parser.add_argument("--compiler-timeout", type=int, default=1800)
    prior_modes = [
        "soft-prior",
        "bayesian-prior",
        "theory-aligned-prior",
        "dynamic-task-belief",
        "latent-scientific-prior",
        "decision-separating-prior",
    ]
    if fixed_prior_mode is None:
        parser.add_argument(
            "--prior-mode",
            choices=prior_modes,
            default="soft-prior",
        )
    elif fixed_prior_mode not in prior_modes:
        raise ValueError(f"unsupported fixed prior mode: {fixed_prior_mode}")
    else:
        parser.set_defaults(prior_mode=fixed_prior_mode)
    parser.add_argument("--permutation-seed", type=int, default=0)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def main(
    argv: list[str] | None = None,
    *,
    fixed_prior_mode: str | None = None,
) -> int:
    args = parse_args(argv, fixed_prior_mode=fixed_prior_mode)
    args.task_contract = args.task_contract.expanduser().resolve()
    args.output = args.output.expanduser().resolve()
    if args.candidates is not None:
        args.candidates = args.candidates.expanduser().resolve()
    if args.compiler_replay_dir is not None:
        args.compiler_replay_dir = args.compiler_replay_dir.expanduser().resolve()
    with _pipeline_output_lock(args.output):
        _prepare_output(args.output, args.overwrite)
        state = run_staged_pipeline(
            args.output / ".pipeline" / "pipeline_state.json",
            build_pipeline_handlers(args),
        )
    summary = {
        **state,
        "output_root": str(args.output),
    }
    if state["status"] == "ok":
        manifest = cast(dict[str, object], _load_json(args.output / "manifest.json"))
        summary["evidence_snapshot_sha256"] = manifest["evidence_snapshot_sha256"]
        if args.prior_mode == "dynamic-task-belief":
            summary["claims_sha256"] = hashlib.sha256(
                (args.output / "claims.json").read_bytes()
            ).hexdigest()
            summary["initial_belief_state_sha256"] = hashlib.sha256(
                (args.output / "belief_states" / "round_000.json").read_bytes()
            ).hexdigest()
        elif args.prior_mode in {
            "latent-scientific-prior",
            "decision-separating-prior",
        }:
            summary["latent_prior_sha256"] = hashlib.sha256(
                (args.output / "latent_prior.json").read_bytes()
            ).hexdigest()
            summary["evidence_store_sha256"] = hashlib.sha256(
                (args.output / "evidence_store.json").read_bytes()
            ).hexdigest()
            if args.prior_mode == "decision-separating-prior":
                bridge_path = args.output / "factor_decision_bridge.json"
                if bridge_path.is_file():
                    summary["factor_decision_bridge_sha256"] = hashlib.sha256(
                        bridge_path.read_bytes()
                    ).hexdigest()
        else:
            summary["prior_sha256"] = hashlib.sha256(
                (args.output / "prior.json").read_bytes()
            ).hexdigest()
        reports = cast(dict[str, dict[str, object]], state["stage_reports"])
        summary["model_invocations"] = sum(
            int(cast(dict[str, object], report.get("compiler", {})).get("model_invocations", 0))
            for report in reports.values()
        )
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))
    return 0 if state["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
