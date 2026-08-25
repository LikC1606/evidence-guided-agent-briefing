#!/usr/bin/env python3
"""Materialize frozen DeepScientist prompt/program pilot tasks for experiments B-E."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import types
from pathlib import Path
from typing import Any, Iterable

import joblib
import pandas as pd
from sklearn.datasets import load_iris
from sklearn.model_selection import train_test_split

try:
    from scripts.bootstrap_outcome_arm_sources import build_source_bundle
    from scripts.five_paper_prompt_adapter import answer_hash, canonical_json, normalize_answer, write_json
    from scripts.validate_egab_contracts import validate_policy_ir
except ModuleNotFoundError:
    from bootstrap_outcome_arm_sources import build_source_bundle
    from five_paper_prompt_adapter import answer_hash, canonical_json, normalize_answer, write_json
    from validate_egab_contracts import validate_policy_ir


CONTRACT_VERSION = "egab.five_paper_prompt_pilots.v1"
DEFAULT_SEEDS = [230824, 230825, 230826]
SOURCE_COMMITS = {
    "reflexion": "218cf0ef1df84b05ce379dd4a8e47f17766733a0",
    "protegi": "4f2a9deb5f08e459fd44c2e4792344d78ca89fc3",
    "agentoptimizer": "c631b34e212f5fe2fc74218d60470e83c805fd07",
    "tabmwp": "5a1a52214521590b075f545b76a4f5ce666345e3",
    "dspy": "4ed377ee9110e912d4f5e1be43b317b87455053c",
}
TASK_ROUTE_POLICIES = {
    "reflexion_hotpotqa": {
        "family": "react_evidence_strategy",
        "label": "ReAct evidence and answer strategy",
        "mechanisms": ["prompt_reasoning_strategy", "output_parsing_validation"],
        "evidence": [
            "Use question-focused retrieval before multi-hop reasoning over the supplied distractor context.",
            "Resolve entity aliases across evidence and keep the final answer to the shortest exact phrase.",
        ],
        "first_action": "First test one evidence-selection or alias-resolution instruction; keep answer formatting frozen.",
        "pivot": "If exact match is neutral or worse, pivot once between retrieval/evidence selection and answer composition.",
    },
    "protegi_liar": {
        "family": "classification_boundary_prompt",
        "label": "Classification boundary and output constraint",
        "mechanisms": ["prompt_reasoning_strategy", "output_parsing_validation"],
        "evidence": [
            "Prompt optimization can target the decision boundary separately from the output format.",
            "For Liar, preserve the declared mapping: label 1 is lie and label 0 is not a lie.",
        ],
        "first_action": "First clarify one decision-boundary ambiguity while keeping label mapping and output parser fixed.",
        "pivot": "Use the public confusion matrix to pivot between false-positive and false-negative boundary repairs.",
    },
    "agentoptimizer_tabmwp": {
        "family": "table_math_function_set",
        "label": "Table parsing and arithmetic function set",
        "mechanisms": ["algorithm_or_heuristic", "output_parsing_validation"],
        "evidence": [
            "AgentOptimizer changes an agent function list from execution feedback; TabMWP requires table lookup plus arithmetic.",
            "Reusable functions should validate selected cells and normalize numeric, percentage, and unit-bearing answers.",
        ],
        "first_action": "First revise one function-set or tool-selection field to separate table lookup from arithmetic execution.",
        "pivot": "If accuracy does not improve, pivot between cell extraction, arithmetic operation selection, and answer normalization.",
    },
    "mipro_iris": {
        "family": "demo_aware_lm_program",
        "label": "Demonstration-aware Iris LM program",
        "mechanisms": ["prompt_reasoning_strategy", "feature_representation", "output_parsing_validation"],
        "evidence": [
            "MIPRO jointly searches instructions and demonstrations while preserving the LM program graph.",
            "For Iris, petal measurements are the primary discriminative evidence; parser labels must remain exact.",
        ],
        "first_action": "First change one module instruction or demonstration-selection policy, leaving parser labels fixed.",
        "pivot": "If public accuracy is neutral, pivot between feature-comparison instruction and demonstration policy.",
    },
    "mipro_hotpotqa": {
        "family": "multi_module_qa_program",
        "label": "Multi-module HotPotQA program",
        "mechanisms": ["prompt_reasoning_strategy", "output_parsing_validation"],
        "evidence": [
            "MIPRO optimizes module instructions and demonstrations under a frozen program and metric.",
            "HotPotQA benefits from separating evidence ranking, multi-hop composition, and exact answer formatting.",
        ],
        "first_action": "First replace one retrieval or reasoning module instruction; do not change two modules together.",
        "pivot": "If exact match is neutral or worse, pivot to the next module rather than layering another change on the same module.",
    },
}


def sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def stable_key(seed: int, value: object) -> str:
    return hashlib.sha256(f"{seed}\0{value}".encode("utf-8")).hexdigest()


def select_rows(rows: Iterable[dict[str, Any]], count: int, seed: int) -> list[dict[str, Any]]:
    ordered = sorted(rows, key=lambda row: stable_key(seed, row["id"]))
    if len(ordered) < count:
        raise ValueError(f"requested {count} rows from only {len(ordered)}")
    return ordered[:count]


def stratified_select(rows: list[dict[str, Any]], count: int, seed: int, label_key: str = "label") -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(str(row[label_key]), []).append(row)
    labels = sorted(groups)
    base, remainder = divmod(count, len(labels))
    selected: list[dict[str, Any]] = []
    for index, label in enumerate(labels):
        selected.extend(select_rows(groups[label], base + int(index < remainder), seed))
    return sorted(selected, key=lambda row: stable_key(seed, row["id"]))


def install_old_pandas_pickle_aliases() -> None:
    module = types.ModuleType("pandas.core.indexes.numeric")
    module.Int64Index = pd.Index
    module.UInt64Index = pd.Index
    module.Float64Index = pd.Index
    sys.modules[module.__name__] = module


def token_set(value: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", value.lower()))


def reflexion_rows(source_repo: Path) -> list[dict[str, Any]]:
    install_old_pandas_pickle_aliases()
    source = source_repo / "hotpotqa_runs" / "data" / "hotpot-qa-distractor-sample.joblib"
    frame = joblib.load(source)
    rows: list[dict[str, Any]] = []
    for _, item in frame.iterrows():
        question = str(item["question"])
        qtokens = token_set(question)
        context = item["context"]
        scored: list[tuple[int, str, list[str]]] = []
        for title, sentences in zip(context["title"], context["sentences"]):
            sentence_list = [str(sentence) for sentence in sentences]
            overlap = len(qtokens & token_set(str(title) + " " + " ".join(sentence_list)))
            scored.append((overlap, str(title), sentence_list))
        selected_contexts = sorted(scored, key=lambda row: (-row[0], row[1]))[:3]
        rows.append(
            {
                "id": str(item["id"]),
                "question": question,
                "evidence": [
                    {"title": title, "sentences": sentences}
                    for _, title, sentences in selected_contexts
                ],
                "answer": str(item["answer"]),
                "type": str(item["type"]),
                "level": str(item["level"]),
            }
        )
    return rows


def prompt_qa_examples(rows: list[dict[str, Any]], salt: str) -> list[dict[str, Any]]:
    return [
        {
            "id": row["id"],
            "question": row["question"],
            "evidence": row["evidence"],
            "type": row["type"],
            "level": row["level"],
            "answer_hashes": [answer_hash(row["answer"], salt)],
        }
        for row in rows
    ]


def jsonl_rows(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        raw = json.loads(line)
        text = str(raw["text"])
        rows.append({"id": hashlib.sha256(text.encode("utf-8")).hexdigest()[:24], "text": text, "label": str(raw["label"])})
    return rows


def tabmwp_rows(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows: list[dict[str, Any]] = []
    for item_id, raw in payload.items():
        answer = str(raw["answer"])
        variants = {answer, normalize_answer(answer)}
        unit = str(raw.get("unit") or "").strip()
        if unit:
            variants.add(f"{answer} {unit}")
        rows.append(
            {
                "id": str(item_id),
                "question": str(raw["question"]),
                "table_title": str(raw.get("table_title") or ""),
                "table": str(raw.get("table") or ""),
                "choices": raw.get("choices"),
                "unit": unit,
                "answer_variants": sorted(variants),
                "grade": raw.get("grade"),
            }
        )
    return rows


def prompt_math_examples(rows: list[dict[str, Any]], salt: str) -> list[dict[str, Any]]:
    return [
        {
            "id": row["id"],
            "question": row["question"],
            "table_title": row["table_title"],
            "table": row["table"],
            "choices": row["choices"],
            "unit": row["unit"],
            "grade": row["grade"],
            "answer_hashes": [answer_hash(value, salt) for value in row["answer_variants"]],
        }
        for row in rows
    ]


def iris_splits(seed: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    data = load_iris()
    indices = list(range(len(data.data)))
    train_ids, test_ids = train_test_split(indices, train_size=75, test_size=75, stratify=data.target, random_state=seed)
    demo_ids, public_ids = train_test_split(
        train_ids,
        train_size=50,
        test_size=25,
        stratify=[int(data.target[index]) for index in train_ids],
        random_state=seed,
    )
    labels = [str(name) for name in data.target_names]

    def row(index: int, include_label: bool) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": f"iris-{index:03d}",
            "features": {
                name: float(value)
                for name, value in zip(data.feature_names, data.data[index])
            },
        }
        if include_label:
            payload["label_name"] = labels[int(data.target[index])]
        else:
            # Keep generated answer hashes aligned with materialize_task's task-spec salt.
            salt = f"mipro_iris-{seed}"
            payload["answer_hashes"] = [answer_hash(labels[int(data.target[index])], salt)]
        return payload

    demos = [row(index, True) for index in sorted(demo_ids)]
    public = [row(index, False) for index in sorted(public_ids)]
    endpoint = [row(index, False) for index in sorted(test_ids)]
    return demos, public, endpoint


def task_context(task_id: str, objective: str, metric: str, source_label: str) -> dict[str, Any]:
    return {
        "task": task_id,
        "task_slug": task_id,
        "task_objective": objective,
        "benchmark": source_label,
        "metric": metric,
        "metric_direction": "higher_is_better",
        "budget": "one frozen baseline plus two atomic candidate evaluations",
        "success_rule": f"maximize public {metric} under exactly three evaluator calls",
        "allowed_edits": ["candidate.json"],
        "forbidden_edits": [
            "evaluate.py",
            "five_paper_prompt_adapter.py",
            "task_spec.json",
            "public_examples.json",
            "initial_candidate.json",
        ],
        "resource_limits": "three evaluator calls; one fixed task-model request per evaluation",
        "claim_boundary": "Adapter pilot only; sealed endpoint and matched arms are required before treatment claims.",
    }


def task_specific_policy(task_id: str, paper_name: str, paper_url: str, metric: str) -> dict[str, Any]:
    route = TASK_ROUTE_POLICIES[task_id]
    evidence_id = f"E_{task_id.upper()}_PAPER_PROTOCOL"
    route_id = f"{route['family']}_0"
    mechanisms = list(route["mechanisms"])
    mechanism_evidence = [
        {
            "mechanism": mechanism,
            "support_level": "explicit_route_family_spec",
            "evidence": list(route["evidence"]),
        }
        for mechanism in mechanisms
    ]
    execution_contract = {
        "contract_version": "egab.route_execution_contract.v1",
        "required_execution_mode": "artifact_backed_experiment",
        "required_artifacts": ["request.txt", "response.json", "actor_audit.json", "prediction_audit.json"],
        "downgrade_policy": {
            "allowed_without_review": False,
            "requires_new_route_label": True,
            "required_record_fields": ["original_required_execution_mode", "proxy_execution_mode", "downgrade_reason"],
        },
        "forbidden_shortcuts": [
            "Do not change evaluator, task model, data, metric parser, budget, or endpoint access rules.",
            "Do not claim a route was executed without raw request, response, and prediction audit artifacts.",
        ],
    }
    return {
        "contract_version": "egab.policy_ir.v1",
        "task": f"Improve the frozen {paper_name} protocol-reuse task program.",
        "evidence_cards": [{"evidence_id": evidence_id}],
        "evidence_mechanism_cards": [
            {
                "contract_version": "egab.evidence_mechanism_card.v1",
                "evidence_id": evidence_id,
                "evidence_type": "support",
                "source": paper_url,
                "title": f"{paper_name} reusable experimental mechanism",
                "source_kind": "paper_and_official_repository",
                "route_families": [route["family"]],
                "mechanisms": mechanisms,
                "mechanism_evidence": mechanism_evidence,
                "applicability_conditions": [
                    "The dataset, metric, task model, evaluator-call budget, and candidate schema remain frozen across arms."
                ],
                "metric_hypothesis": f"Test whether the route changes public {metric} under the matched three-call budget.",
                "edit_surface_hint": "candidate.json",
                "failure_conditions": [route["pivot"]],
                "claim_boundary": "Paper mechanisms support a pre-run route prior, not endpoint superiority.",
            }
        ],
        "route_evidence_mechanism_bindings": [
            {
                "contract_version": "egab.route_evidence_mechanism_binding.v1",
                "route_id": route_id,
                "rank": 1,
                "family": route["family"],
                "label": route["label"],
                "supporting_evidence_ids": [evidence_id],
                "route_mechanisms": mechanisms,
                "linked_mechanisms": mechanisms,
                "evidence_links": [
                    {
                        "evidence_id": evidence_id,
                        "status": "linked",
                        "mechanisms": mechanisms,
                        "matched_route_mechanisms": mechanisms,
                        "metric_hypothesis": f"Test a one-field route change against public {metric}.",
                        "failure_conditions": [route["pivot"]],
                    }
                ],
                "status": "ok",
                "claim_boundary": "The binding explains route fit only, not treatment effect.",
            }
        ],
        "route_clusters": [
            {
                "route_id": route_id,
                "rank": 1,
                "family": route["family"],
                "label": route["label"],
                "supporting_evidence_ids": [evidence_id],
                "mechanisms": mechanisms,
                "mechanism_evidence": mechanism_evidence,
                "execution_contract": execution_contract,
            }
        ],
        "review_actions": {
            "review_type": "protocol_specific_pre_run_review",
            "review_surface": "paper mechanism, task schema, metric, edit surface, and leakage boundary",
            "status": "reviewed",
        },
        "route_taxonomy": {
            "mode": "dynamic_task_derived",
            "lm_domain_pack_used": False,
            "route_families": {route["family"]: route["label"]},
        },
        "pivot_rules": [route["pivot"]],
        "avoid_list": [
            "Do not alter more than one candidate field per evaluator call.",
            "Do not read endpoint examples or reuse another arm's outputs.",
            "Do not change the fixed Actor, evaluator, metric, or budget.",
        ],
        "claim_boundaries": [
            "This policy is a frozen startup intervention; positive or negative effects require matched sealed endpoint scoring."
        ],
        "abstention": {"no_strong_route_available": False, "reason": ""},
        "generated_artifacts": {"agent_brief": "agent_brief.md", "policy_ir": "policy_ir.json"},
    }


def write_task_specific_arm_artifacts(source_root: Path, task_id: str, paper_name: str, paper_url: str, metric: str) -> None:
    route = TASK_ROUTE_POLICIES[task_id]
    evidence_lines = "\n".join(f"- {line}" for line in route["evidence"])
    free_text = "\n".join(
        [
            "# Free-Text Evidence Brief",
            "",
            f"Source context: {paper_name} ({paper_url}).",
            "",
            "## Evidence",
            "",
            evidence_lines,
            "",
            "## Boundary",
            "",
            "This prose is background evidence only. It provides no route ranking, action order, pivot rule, or endpoint result.",
            "Keep the fixed Actor, data, metric, evaluator, budget, and one-field edit contract unchanged.",
            "",
        ]
    )
    verified = "\n".join(
        [
            "# Verified EGAB Agent Brief",
            "",
            f"Task: improve the frozen {paper_name} protocol-reuse program on public {metric}.",
            "This is a pre-run route policy, not endpoint evidence.",
            "",
            "## Reviewed Evidence",
            "",
            evidence_lines,
            "",
            "## Ranked Route",
            "",
            f"1. {route['label']} (`{route['family']}`).",
            f"2. {route['first_action']}",
            f"3. {route['pivot']}",
            "",
            "## Execution Guards",
            "",
            "- Establish the untouched initial candidate as evaluation 0.",
            "- Change exactly one candidate string field per later evaluation; duplicates are invalid.",
            "- Public metric feedback overrides this static route prior after the first valid score.",
            "- Do not inspect endpoint examples, sibling arms, evaluator internals, or hidden answers.",
            "- Preserve raw task-model request/response and prediction audits.",
            "",
        ]
    )
    policy = task_specific_policy(task_id, paper_name, paper_url, metric)
    write_json(source_root / "policy_ir.json", policy)
    (source_root / "agent_brief.md").write_text(verified, encoding="utf-8")
    arm_root = source_root / "arm_artifacts"
    (arm_root / "FREE_TEXT_BRIEF").mkdir(parents=True, exist_ok=True)
    (arm_root / "VERIFIED_POLICY_BRIEF").mkdir(parents=True, exist_ok=True)
    (arm_root / "FREE_TEXT_BRIEF" / "free_text_brief.md").write_text(free_text, encoding="utf-8")
    (arm_root / "VERIFIED_POLICY_BRIEF" / "agent_brief.md").write_text(verified, encoding="utf-8")
    write_json(arm_root / "VERIFIED_POLICY_BRIEF" / "policy_ir.json", policy)
    _, errors = validate_policy_ir(source_root / "policy_ir.json")
    if errors:
        raise ValueError("task-specific policy contract failed: " + "; ".join(errors))


def materialize_task(
    *,
    root: Path,
    task_id: str,
    paper_name: str,
    paper_url: str,
    source_commits: dict[str, str],
    task_kind: str,
    metric: str,
    seed: int,
    initial_candidate: dict[str, str],
    public_examples: list[dict[str, Any]],
    endpoint_examples: list[dict[str, Any]],
    adapter_script: Path,
    actor_context: object | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    task_root = root / task_id / f"seed{seed}" / "search_task"
    endpoint_root = root / task_id / f"seed{seed}" / "sealed_endpoint"
    source_root = root / task_id / f"seed{seed}" / "egab_source"
    if task_root.exists() or endpoint_root.exists() or source_root.exists():
        if not overwrite:
            raise FileExistsError(f"pilot task already exists: {task_root.parent}")
        for path in [task_root, endpoint_root, source_root]:
            if path.exists():
                shutil.rmtree(path)
    task_root.mkdir(parents=True)
    endpoint_root.mkdir(parents=True)
    shutil.copy2(adapter_script, task_root / "five_paper_prompt_adapter.py")
    (task_root / "evaluate.py").write_text(
        "#!/usr/bin/env python3\nfrom pathlib import Path\nfrom five_paper_prompt_adapter import main\nraise SystemExit(main(['evaluate', '--task-root', str(Path(__file__).resolve().parent)]))\n",
        encoding="utf-8",
    )
    (task_root / "README.md").write_text(
        "\n".join(
            [
                f"# {paper_name} protocol-reuse DeepScientist pilot",
                "",
                "Run `python evaluate.py` from this directory. The first call must use the frozen initial candidate.",
                "Each later call must change exactly one candidate field. Do not inspect or alter evaluator/data artifacts.",
                f"The fixed Actor is `{task_id}`'s declared task model; the paper source is {paper_url}.",
                "The EGAB treatment changes only what DeepScientist reads before choosing candidate edits.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    salt = f"{task_id}-{seed}"
    spec = {
        "contract_version": CONTRACT_VERSION,
        "task_id": task_id,
        "paper_name": paper_name,
        "paper_url": paper_url,
        "task_kind": task_kind,
        "metric": metric,
        "metric_direction": "higher_is_better",
        "agent_seed": seed,
        "max_evaluations": 3,
        "actor_model": "gpt-5.6-luna",
        "actor_reasoning_effort": "low",
        "actor_timeout_seconds": 900,
        "answer_hash_salt": salt,
        "max_candidate_field_chars": 4000,
        "actor_context": actor_context,
        "source_commits": source_commits,
        "public_example_count": len(public_examples),
        "endpoint_example_count": len(endpoint_examples),
    }
    write_json(task_root / "task_spec.json", spec)
    write_json(task_root / "task_context.json", task_context(task_id, f"Improve the frozen {paper_name} protocol-reuse task program.", metric, paper_name))
    write_json(task_root / "initial_candidate.json", initial_candidate)
    write_json(task_root / "candidate.json", initial_candidate)
    write_json(task_root / "public_examples.json", public_examples)
    write_json(
        task_root / "action_schema.json",
        {
            "contract_version": CONTRACT_VERSION,
            "allowed_action": "replace exactly one candidate string field",
            "candidate_fields": sorted(initial_candidate),
            "duplicate_candidates_forbidden": True,
        },
    )
    write_json(
        task_root / "source_registry.json",
        {
            "paper": paper_url,
            "source_commits": source_commits,
            "selection_uses_arm_or_endpoint_outcomes": False,
        },
    )
    write_json(endpoint_root / "examples.json", endpoint_examples)
    write_json(
        endpoint_root / "endpoint_manifest.json",
        {
            "contract_version": CONTRACT_VERSION,
            "task_id": task_id,
            "seed": seed,
            "example_count": len(endpoint_examples),
            "opened": False,
            "claim_boundary": "Do not open until every core arm has a valid normalized search outcome.",
        },
    )
    source_result = build_source_bundle(
        task_root=task_root,
        source_root=source_root,
        overwrite=False,
        max_files=8,
        max_snippet_chars=4000,
    )
    bootstrap_warnings = list(source_result.get("errors", []))
    write_task_specific_arm_artifacts(source_root, task_id, paper_name, paper_url, metric)
    source_result["status"] = "ok"
    source_result["errors"] = []
    source_result["warnings"] = bootstrap_warnings
    result = {
        "contract_version": CONTRACT_VERSION,
        "task_id": task_id,
        "seed": seed,
        "task_root": str(task_root.resolve()),
        "endpoint_root": str(endpoint_root.resolve()),
        "egab_source": str(source_root.resolve()),
        "arm_artifacts": str((source_root / "arm_artifacts").resolve()),
        "public_example_count": len(public_examples),
        "endpoint_example_count": len(endpoint_examples),
        "public_examples_sha256": sha256_file(task_root / "public_examples.json"),
        "endpoint_examples_sha256": sha256_file(endpoint_root / "examples.json"),
        "initial_candidate_sha256": hashlib.sha256(canonical_json(initial_candidate).encode("utf-8")).hexdigest(),
        "egab_source_status": source_result["status"],
        "egab_source_warnings": source_result.get("warnings", []),
        "status": "ok" if source_result["status"] == "ok" else "failed",
        "errors": source_result.get("errors", []),
    }
    write_json(task_root.parent / "materialization_result.json", result)
    return result


def build_all(args: argparse.Namespace) -> list[dict[str, Any]]:
    root = args.output_root.resolve()
    adapter = Path(__file__).resolve().parent / "five_paper_prompt_adapter.py"
    reflexion = reflexion_rows(args.reflexion_repo.resolve())
    liar_train = jsonl_rows(args.lmops_repo.resolve() / "prompt_optimization" / "data" / "liar" / "train.jsonl")
    liar_test = jsonl_rows(args.lmops_repo.resolve() / "prompt_optimization" / "data" / "liar" / "test.jsonl")
    tab_train = tabmwp_rows(args.promptpg_repo.resolve() / "data" / "tabmwp" / "problems_train.json")
    tab_test = tabmwp_rows(args.promptpg_repo.resolve() / "data" / "tabmwp" / "problems_test.json")
    results: list[dict[str, Any]] = []
    for seed in args.seeds:
        b_public_raw = select_rows(reflexion, 20, seed)
        b_endpoint_raw = select_rows([row for row in reflexion if row not in b_public_raw], 20, seed + 1)
        b_salt = f"reflexion_hotpotqa-{seed}"
        results.append(
            materialize_task(
                root=root,
                task_id="reflexion_hotpotqa",
                paper_name="Reflexion / HotPotQA",
                paper_url="https://arxiv.org/abs/2303.11366",
                source_commits={"reflexion": SOURCE_COMMITS["reflexion"]},
                task_kind="qa",
                metric="exact_match",
                seed=seed,
                initial_candidate={
                    "retrieval_instruction": "Select the most question-relevant supplied evidence before reasoning.",
                    "reasoning_instruction": "Resolve the multi-hop question by connecting named entities across evidence.",
                    "answer_instruction": "Return a concise answer phrase with no explanation.",
                },
                public_examples=prompt_qa_examples(b_public_raw, b_salt),
                endpoint_examples=prompt_qa_examples(b_endpoint_raw, b_salt),
                adapter_script=adapter,
                overwrite=args.overwrite,
            )
        )

        c_public = stratified_select(liar_train, 50, seed)
        c_endpoint = stratified_select(liar_test, 150, seed)
        results.append(
            materialize_task(
                root=root,
                task_id="protegi_liar",
                paper_name="ProTeGi / Liar",
                paper_url="https://arxiv.org/abs/2305.03495",
                source_commits={"lmops": SOURCE_COMMITS["protegi"]},
                task_kind="classification",
                metric="binary_f1",
                seed=seed,
                initial_candidate={
                    "task_instruction": "Determine whether the statement is a lie from the supplied statement metadata and context.",
                    "decision_boundary": "Use label 1 for a lie and label 0 for not a lie; do not infer truth from party identity alone.",
                    "output_constraint": "Return exactly one numeric label, 0 or 1, for every item.",
                },
                public_examples=c_public,
                endpoint_examples=c_endpoint,
                adapter_script=adapter,
                overwrite=args.overwrite,
            )
        )

        d_public_raw = select_rows(tab_train, 10, seed)
        d_endpoint_raw = select_rows(tab_test, 100, seed)
        d_salt = f"agentoptimizer_tabmwp-{seed}"
        results.append(
            materialize_task(
                root=root,
                task_id="agentoptimizer_tabmwp",
                paper_name="AgentOptimizer / TabMWP",
                paper_url="https://arxiv.org/abs/2402.11359",
                source_commits={"autogen": SOURCE_COMMITS["agentoptimizer"], "tabmwp": SOURCE_COMMITS["tabmwp"]},
                task_kind="math",
                metric="exact_match_accuracy",
                seed=seed,
                initial_candidate={
                    "function_set": "python_calculator(expression): evaluate one arithmetic expression after extracting the required table cells.",
                    "tool_selection_instruction": "Use table lookup first, then one explicit arithmetic calculation, then normalize the result.",
                    "answer_instruction": "Return only the final value; preserve percent or decimal semantics and omit explanatory prose.",
                },
                public_examples=prompt_math_examples(d_public_raw, d_salt),
                endpoint_examples=prompt_math_examples(d_endpoint_raw, d_salt),
                adapter_script=adapter,
                overwrite=args.overwrite,
            )
        )

        iris_demos, iris_public, iris_endpoint = iris_splits(seed)
        results.append(
            materialize_task(
                root=root,
                task_id="mipro_iris",
                paper_name="MIPRO / Iris",
                paper_url="https://arxiv.org/abs/2406.11695",
                source_commits={"dspy": SOURCE_COMMITS["dspy"]},
                task_kind="iris",
                metric="classification_accuracy",
                seed=seed,
                initial_candidate={
                    "module_instruction": "Classify each Iris measurement into setosa, versicolor, or virginica using the frozen demonstrations.",
                    "demonstration_policy": "Compare petal dimensions first and use sepal dimensions only to resolve overlap.",
                    "parser_constraint": "Return the lowercase species name exactly: setosa, versicolor, or virginica.",
                },
                public_examples=iris_public,
                endpoint_examples=iris_endpoint,
                adapter_script=adapter,
                actor_context={"frozen_training_demonstrations": iris_demos},
                overwrite=args.overwrite,
            )
        )

        e_public_raw = select_rows(reflexion, 20, seed + 100)
        e_endpoint_raw = select_rows([row for row in reflexion if row not in e_public_raw], 20, seed + 101)
        e_salt = f"mipro_hotpotqa-{seed}"
        results.append(
            materialize_task(
                root=root,
                task_id="mipro_hotpotqa",
                paper_name="MIPRO / HotPotQA",
                paper_url="https://arxiv.org/abs/2406.11695",
                source_commits={"dspy": SOURCE_COMMITS["dspy"], "reflexion_data": SOURCE_COMMITS["reflexion"]},
                task_kind="qa",
                metric="exact_match",
                seed=seed,
                initial_candidate={
                    "retrieval_module_instruction": "Rank supplied evidence by lexical and entity overlap with the question.",
                    "reasoning_module_instruction": "Compose a two-hop chain only from supplied evidence and resolve aliases explicitly.",
                    "answer_module_instruction": "Return the shortest exact answer span without citations or explanation.",
                },
                public_examples=prompt_qa_examples(e_public_raw, e_salt),
                endpoint_examples=prompt_qa_examples(e_endpoint_raw, e_salt),
                adapter_script=adapter,
                overwrite=args.overwrite,
            )
        )
    return results


def parse_seeds(value: str) -> list[int]:
    seeds = [int(item.strip()) for item in value.split(",") if item.strip()]
    if not seeds or len(seeds) != len(set(seeds)):
        raise argparse.ArgumentTypeError("seeds must be a non-empty unique comma-separated list")
    return seeds


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, default=root / "artifacts" / "five-paper-reuse" / "prompt-pilots-v1")
    parser.add_argument("--reflexion-repo", type=Path, default=root / "artifacts" / "external" / "reflexion")
    parser.add_argument("--lmops-repo", type=Path, default=root / "artifacts" / "external" / "LMOps")
    parser.add_argument("--promptpg-repo", type=Path, default=root / "artifacts" / "external" / "PromptPG")
    parser.add_argument("--seeds", type=parse_seeds, default=DEFAULT_SEEDS)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        results = build_all(args)
    except (FileExistsError, FileNotFoundError, OSError, ValueError, json.JSONDecodeError) as error:
        print(json.dumps({"status": "failed", "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1
    report = {
        "contract_version": CONTRACT_VERSION,
        "status": "ok" if results and all(row["status"] == "ok" for row in results) else "failed",
        "task_count": len(results),
        "results": results,
    }
    write_json(args.output_root.resolve() / "materialization_report.json", report)
    print(json.dumps({"status": report["status"], "task_count": len(results)}, ensure_ascii=False, sort_keys=True))
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
