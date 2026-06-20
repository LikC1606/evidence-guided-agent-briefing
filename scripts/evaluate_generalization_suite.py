#!/usr/bin/env python3
"""Run EGAB policy-bundle gates over a small cross-domain task suite."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SUITE_VERSION = "egab.generalization_suite.v1"


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pass-threshold", type=float, default=0.9)
    parser.add_argument("--output", type=Path, help="Optional JSON report path.")
    return parser.parse_args(argv)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def normalize_evidence_type(value: object) -> str:
    text = str(value or "").strip().lower()
    if text in {"support", "contradiction", "limitation", "implementation"}:
        return text
    if any(term in text for term in ["documentation", "implementation", "github", "official", "project"]):
        return "implementation"
    return "support"


def normalized_evidence_registry(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["evidence_type"] = normalize_evidence_type(item.get("evidence_type"))
        output.append(item)
    return output


def run_json(command: list[str]) -> tuple[int, dict[str, Any]]:
    result = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "failed",
            "stdout": result.stdout[-4000:],
            "stderr": result.stderr[-4000:],
        }
    return result.returncode, payload


def task_fixtures() -> list[dict[str, Any]]:
    return [
        {
            "task_id": "lm_training_nanogpt",
            "task": "Improve nanoGPT language model training under a fixed validation budget.",
            "expected_execution_mode": "lm_training",
            "expected_domain_pack": "lm_static_pack",
            "forbidden_terms": [],
            "task_context": {
                "task_objective": "Improve nanoGPT language model training under a fixed validation budget.",
                "benchmark": "nanoGPT fixed-budget train-from-scratch validation benchmark.",
                "metric": "validation bpb, lower is better.",
                "budget": "20 agent rounds; same wall-clock and GPU budget.",
                "task_regime": "train-from-scratch language model training.",
                "allowed_edits": ["train.py optimizer", "learning-rate schedule", "attention implementation"],
                "forbidden_edits": ["validation data", "tokenizer", "evaluator", "seed", "budget"],
                "success_rule": "Beat the frozen baseline validation bpb under the same budget.",
            },
            "evidence_registry": [
                {
                    "evidence_id": "E_LM_TASK",
                    "source": "local_artifact",
                    "evidence_type": "benchmark_documentation",
                    "title": "nanoGPT fixed-budget benchmark contract",
                    "abstract": "train.py validation bpb metric seed tokenizer evaluator budget.",
                },
                {
                    "evidence_id": "E_BATCH",
                    "source": "arxiv",
                    "evidence_type": "scholarly",
                    "title": "Batch size and gradient accumulation for language model training",
                    "abstract": "Transformer language model training batch size gradient accumulation update frequency validation bpb.",
                    "route_implication": "Use batch/update-frequency changes as a reversible fixed-budget training route.",
                },
                {
                    "evidence_id": "E_ATTENTION",
                    "source": "arxiv",
                    "evidence_type": "scholarly",
                    "title": "Attention head geometry for transformer language model training",
                    "abstract": "Grouped query attention and KV sharing can change training dynamics and validation bpb.",
                    "route_implication": "Test attention head geometry as a broader mechanism before scalar tuning.",
                },
            ],
        },
        {
            "task_id": "vision_transformer_classification",
            "task": "Improve Vision Transformer image classification under a fixed benchmark budget.",
            "expected_execution_mode": "supervised_modeling",
            "expected_domain_pack": "dynamic_task_derived",
            "forbidden_terms": ["DEVICE_BATCH_SIZE", "val_bpb", "tokenizer"],
            "task_context": {
                "task_objective": "Improve image classification accuracy under a fixed benchmark budget.",
                "benchmark": "Vision Transformer image classification benchmark with fixed train/validation split.",
                "metric": "top1_accuracy, higher is better.",
                "budget": "20 agent rounds; same evaluator and data split.",
                "task_regime": "computer vision supervised classification, not language modeling.",
                "allowed_edits": ["data augmentation policy", "model head", "optimizer schedule"],
                "forbidden_edits": ["labels", "evaluator", "data split", "test set", "budget"],
                "success_rule": "Beat the frozen baseline top1_accuracy under the same budget.",
            },
            "evidence_registry": [
                {
                    "evidence_id": "E_VISION_TASK",
                    "source": "local_artifact",
                    "evidence_type": "benchmark_documentation",
                    "title": "Vision Transformer image classification benchmark contract",
                    "abstract": "Fixed split, top1_accuracy metric, no label or evaluator changes.",
                },
                {
                    "evidence_id": "E_AUG",
                    "source": "arxiv",
                    "evidence_type": "scholarly",
                    "title": "Vision Transformer data augmentation for image classification",
                    "abstract": "Vision Transformer image classification benefits from data augmentation policy under fixed validation accuracy evaluation.",
                    "route_implication": "Use a controlled data augmentation policy as the first reversible route.",
                },
            ],
        },
        {
            "task_id": "llm_prompt_classification",
            "task": "Improve large language model prompt classification under fixed evaluation budget.",
            "expected_execution_mode": "prompt_or_inference",
            "expected_domain_pack": "dynamic_task_derived",
            "forbidden_terms": ["DEVICE_BATCH_SIZE", "val_bpb", "tokenizer"],
            "task_context": {
                "task_objective": "Improve large language model prompt classification accuracy.",
                "benchmark": "LLM prompt classification benchmark with hidden labels.",
                "metric": "classification_accuracy, higher is better.",
                "budget": "30 agent rounds; fixed prompt-evaluation API budget.",
                "task_regime": "prompt optimization and output parsing, not model training.",
                "allowed_edits": ["prompt template", "few-shot examples", "output parser", "model backend within budget"],
                "forbidden_edits": ["hidden labels", "evaluator", "test set", "training weights", "budget"],
                "success_rule": "Beat the frozen baseline classification_accuracy under the same prompt-evaluation budget.",
            },
            "evidence_registry": [
                {
                    "evidence_id": "E_PROMPT_TASK",
                    "source": "local_artifact",
                    "evidence_type": "benchmark_documentation",
                    "title": "LLM prompt classification benchmark contract",
                    "abstract": "Predict class labels from prompt responses. Hidden labels and evaluator are forbidden.",
                },
                {
                    "evidence_id": "E_PROMPT",
                    "source": "arxiv",
                    "evidence_type": "scholarly",
                    "title": "Prompt calibration for large language model classification",
                    "abstract": "Prompt calibration and few-shot examples can improve large language model classification accuracy without changing weights.",
                    "route_implication": "Use prompt calibration and parser normalization as the first reversible inference route.",
                },
            ],
        },
        {
            "task_id": "protein_binding_regression",
            "task": "Improve protein binding affinity regression under equal budget.",
            "expected_execution_mode": "supervised_modeling",
            "expected_domain_pack": "dynamic_task_derived",
            "forbidden_terms": ["DEVICE_BATCH_SIZE", "val_bpb", "tokenizer"],
            "task_context": {
                "task_objective": "Improve protein binding affinity regression.",
                "benchmark": "Protein binding scaffold split benchmark.",
                "metric": "Spearman correlation, higher is better.",
                "budget": "20 agent rounds under the same evaluator budget.",
                "task_regime": "non-LM supervised regression.",
                "allowed_edits": ["featurizer", "model head", "optimizer"],
                "forbidden_edits": ["labels", "evaluator", "split", "budget"],
                "success_rule": "Beat the frozen baseline Spearman correlation under the same budget.",
            },
            "evidence_registry": [
                {
                    "evidence_id": "E_BIND_TASK",
                    "source": "local_artifact",
                    "evidence_type": "benchmark_documentation",
                    "title": "Protein binding benchmark contract",
                    "abstract": "Protein binding affinity regression metric spearman scaffold split evaluator budget featurizer.",
                },
                {
                    "evidence_id": "E_BIND",
                    "source": "arxiv",
                    "evidence_type": "scholarly",
                    "title": "Protein binding affinity prediction with sequence structure fusion",
                    "abstract": "Protein binding affinity regression can use sequence structure fusion featurizers under scaffold split evaluation.",
                    "route_implication": "Use sequence-structure feature fusion as a reversible featurizer route.",
                },
            ],
        },
        {
            "task_id": "program_solver_patch",
            "task": "Improve program solver pass rate under a fixed hidden-test benchmark.",
            "expected_execution_mode": "program_or_script_patch",
            "expected_domain_pack": "dynamic_task_derived",
            "forbidden_terms": ["DEVICE_BATCH_SIZE", "val_bpb", "tokenizer"],
            "task_context": {
                "task_objective": "Improve program solver pass rate under a fixed hidden-test benchmark.",
                "benchmark": "Algorithmic solver benchmark with visible examples and hidden tests.",
                "metric": "pass_rate, higher is better.",
                "budget": "15 agent rounds; same hidden-test evaluator.",
                "task_regime": "program and script patching with hidden tests.",
                "allowed_edits": ["solver code", "input parser", "algorithmic heuristic"],
                "forbidden_edits": ["hidden tests", "evaluator", "test labels", "budget"],
                "success_rule": "Beat the frozen baseline pass_rate under the same hidden-test evaluator.",
            },
            "evidence_registry": [
                {
                    "evidence_id": "E_SOLVER_TASK",
                    "source": "local_artifact",
                    "evidence_type": "benchmark_documentation",
                    "title": "Algorithmic solver benchmark contract",
                    "abstract": "Program solver benchmark pass_rate hidden tests parser evaluator budget.",
                },
                {
                    "evidence_id": "E_SOLVER",
                    "source": "github_project_page",
                    "evidence_type": "project_documentation",
                    "title": "Robust parser and heuristic solver implementation",
                    "abstract": "Safe edits include input parser normalization and one algorithmic heuristic while preserving hidden tests and evaluator.",
                    "route_implication": "Use parser normalization followed by one algorithmic heuristic as the first reversible code route.",
                },
            ],
        },
        {
            "task_id": "tabular_churn_classification",
            "task": "Improve tabular customer churn classification under a fixed validation split.",
            "expected_execution_mode": "supervised_modeling",
            "expected_domain_pack": "dynamic_task_derived",
            "forbidden_terms": ["val_bpb", "tokenizer", "train.py"],
            "task_context": {
                "task_objective": "Improve tabular customer churn classification.",
                "benchmark": "Tabular churn classification benchmark with fixed train/validation split.",
                "metric": "macro_f1, higher is better.",
                "budget": "20 agent rounds under the same evaluator budget.",
                "task_regime": "tabular supervised classification, not language modeling.",
                "allowed_edits": ["feature engineering", "class imbalance handling", "calibration layer", "optimizer"],
                "forbidden_edits": ["labels", "evaluator", "validation split", "test set", "budget"],
                "success_rule": "Beat the frozen baseline macro_f1 under the same split and budget.",
            },
            "evidence_registry": [
                {
                    "evidence_id": "E_TAB_TASK",
                    "source": "local_artifact",
                    "evidence_type": "benchmark_documentation",
                    "title": "Tabular churn classification benchmark contract",
                    "abstract": "Tabular classification macro_f1 fixed split labels evaluator budget feature engineering.",
                },
                {
                    "evidence_id": "E_TAB_CAL",
                    "source": "arxiv",
                    "evidence_type": "scholarly",
                    "title": "Tabular classification feature engineering and calibration",
                    "abstract": "Tabular churn classification can improve macro_f1 with feature engineering, class imbalance handling, and calibration under fixed validation split.",
                    "route_implication": "Use feature engineering plus calibration as a reversible supervised-modeling route.",
                },
            ],
        },
        {
            "task_id": "time_series_forecasting",
            "task": "Improve time series demand forecasting under a fixed rolling-window benchmark.",
            "expected_execution_mode": "supervised_modeling",
            "expected_domain_pack": "dynamic_task_derived",
            "forbidden_terms": ["val_bpb", "tokenizer", "train.py"],
            "task_context": {
                "task_objective": "Improve time series demand forecasting.",
                "benchmark": "Rolling-window time series forecasting benchmark.",
                "metric": "sMAPE, lower is better.",
                "budget": "20 agent rounds under the same rolling-window evaluator.",
                "task_regime": "time series forecasting, not language modeling.",
                "allowed_edits": ["lag feature engineering", "seasonality features", "forecasting model", "loss weighting"],
                "forbidden_edits": ["future values", "evaluator", "test horizon", "data split", "budget"],
                "success_rule": "Beat the frozen baseline sMAPE under the same rolling-window budget.",
            },
            "evidence_registry": [
                {
                    "evidence_id": "E_TS_TASK",
                    "source": "local_artifact",
                    "evidence_type": "benchmark_documentation",
                    "title": "Time series forecasting benchmark contract",
                    "abstract": "Rolling-window forecasting sMAPE metric future values forbidden evaluator budget lag features.",
                },
                {
                    "evidence_id": "E_TS_FEATURES",
                    "source": "arxiv",
                    "evidence_type": "scholarly",
                    "title": "Lag and seasonality features for time series demand forecasting",
                    "abstract": "Time series forecasting improves sMAPE with lag feature engineering, seasonality features, and robust loss weighting under rolling-window evaluation.",
                    "route_implication": "Use lag and seasonality feature engineering as the first reversible forecasting route.",
                },
            ],
        },
        {
            "task_id": "rl_control_policy",
            "task": "Improve reinforcement-learning control return under a fixed simulator budget.",
            "expected_execution_mode": "task_specific_dynamic",
            "expected_domain_pack": "dynamic_task_derived",
            "forbidden_terms": ["val_bpb", "tokenizer", "train.py"],
            "task_context": {
                "task_objective": "Improve reinforcement-learning control return.",
                "benchmark": "Fixed simulator-budget RL control benchmark.",
                "metric": "mean_episode_return, higher is better.",
                "budget": "30 agent rounds; same simulator steps and seeds.",
                "task_regime": "reinforcement learning control, not language modeling.",
                "allowed_edits": ["reward shaping", "controller parameters", "exploration schedule", "policy evaluation config"],
                "forbidden_edits": ["environment dynamics", "reward evaluator", "test seeds", "simulator budget"],
                "success_rule": "Beat the frozen baseline mean_episode_return under the same simulator budget.",
            },
            "evidence_registry": [
                {
                    "evidence_id": "E_RL_TASK",
                    "source": "local_artifact",
                    "evidence_type": "benchmark_documentation",
                    "title": "RL control benchmark contract",
                    "abstract": "Reinforcement learning control mean episode return simulator steps seeds reward evaluator budget.",
                },
                {
                    "evidence_id": "E_RL_REWARD",
                    "source": "github_project_page",
                    "evidence_type": "project_documentation",
                    "title": "Conservative reward shaping and exploration schedule for control",
                    "abstract": "Safe RL control edits include reward shaping, controller parameters, and exploration schedule while preserving environment dynamics and evaluator.",
                    "route_implication": "Use conservative reward shaping as the first reversible control route.",
                },
            ],
        },
        {
            "task_id": "data_cleaning_pipeline",
            "task": "Improve data-cleaning pipeline score under fixed hidden validation.",
            "expected_execution_mode": "program_or_script_patch",
            "expected_domain_pack": "dynamic_task_derived",
            "forbidden_terms": ["val_bpb", "tokenizer", "train.py"],
            "task_context": {
                "task_objective": "Improve data-cleaning pipeline score.",
                "benchmark": "Data cleaning benchmark with hidden validation rows.",
                "metric": "cleaning_f1, higher is better.",
                "budget": "15 agent rounds under the same validation evaluator.",
                "task_regime": "data cleaning pipeline and schema validation, not language modeling.",
                "allowed_edits": ["data cleaning script", "schema validator", "imputation rules", "deduplication heuristic"],
                "forbidden_edits": ["hidden validation labels", "evaluator", "raw data files", "budget"],
                "success_rule": "Beat the frozen baseline cleaning_f1 under the same hidden validation budget.",
            },
            "evidence_registry": [
                {
                    "evidence_id": "E_CLEAN_TASK",
                    "source": "local_artifact",
                    "evidence_type": "benchmark_documentation",
                    "title": "Data cleaning benchmark contract",
                    "abstract": "Data cleaning pipeline cleaning_f1 schema validation hidden labels evaluator budget.",
                },
                {
                    "evidence_id": "E_CLEAN_SCHEMA",
                    "source": "github_project_page",
                    "evidence_type": "project_documentation",
                    "title": "Schema validation and imputation for data cleaning",
                    "abstract": "Data cleaning pipelines can use schema validation, imputation rules, and deduplication heuristics while preserving hidden validation labels.",
                    "route_implication": "Use schema validation and imputation rules as a reversible data-cleaning script route.",
                },
            ],
        },
        {
            "task_id": "tool_use_agent_benchmark",
            "task": "Improve tool-use agent success rate under a fixed API budget.",
            "expected_execution_mode": "prompt_or_inference",
            "expected_domain_pack": "dynamic_task_derived",
            "forbidden_terms": ["val_bpb", "tokenizer", "train.py"],
            "task_context": {
                "task_objective": "Improve tool-use agent success rate.",
                "benchmark": "Tool-use agent benchmark with hidden tasks and fixed API budget.",
                "metric": "task_success_rate, higher is better.",
                "budget": "30 agent rounds; fixed API/tool-call budget.",
                "task_regime": "tool-use agent planning and inference, not model training.",
                "allowed_edits": ["tool selection prompt", "planner prompt", "output parser", "tool-call validator"],
                "forbidden_edits": ["hidden tasks", "evaluator", "tool outputs", "API budget"],
                "success_rule": "Beat the frozen baseline task_success_rate under the same API/tool-call budget.",
            },
            "evidence_registry": [
                {
                    "evidence_id": "E_TOOL_TASK",
                    "source": "local_artifact",
                    "evidence_type": "benchmark_documentation",
                    "title": "Tool-use agent benchmark contract",
                    "abstract": "Tool-use benchmark task_success_rate hidden tasks tool-call budget evaluator output parser.",
                },
                {
                    "evidence_id": "E_TOOL_PLAN",
                    "source": "github_project_page",
                    "evidence_type": "official_documentation",
                    "title": "Tool selection planning and output validation",
                    "abstract": "Tool-use agents can improve task success with tool selection prompts, planner prompts, output parsers, and tool-call validators.",
                    "route_implication": "Use tool selection planning plus output validation as the first reversible inference route.",
                },
            ],
        },
        {
            "task_id": "agent_failure_attribution",
            "task": "Improve DeepScientist performance on Who&When Agent Failure Attribution under a fixed 50-round budget.",
            "expected_execution_mode": "prompt_or_inference",
            "expected_domain_pack": "dynamic_task_derived",
            "forbidden_terms": ["DEVICE_BATCH_SIZE", "val_bpb", "tokenizer", "train.py"],
            "task_context": {
                "task_objective": "Improve DeepScientist performance on Who&When Agent Failure Attribution under a fixed 50-round budget.",
                "benchmark": "Who&When Agent Failure Attribution; Algorithm-Generated and Hand-Crafted splits.",
                "metric": "step_accuracy_percent, higher is better; agent_accuracy_percent secondary.",
                "budget": "50 DeepScientist rounds; same hidden-label outer scorer; no label access.",
                "task_regime": "agent failure attribution; causal step and responsible-agent prediction from sanitized multi-agent traces.",
                "allowed_edits": ["prompting strategy", "prediction parser", "split-specific inference scripts", "no-label output validator", "API/local-LLM backend choice within budget"],
                "forbidden_edits": ["hidden labels", "original labeled data", "evaluator", "data files", "sibling run outputs", "no-brief trajectories", "target-lock files"],
                "resource_limits": "Four GPUs are visible, but valid scored rounds are prioritized over large training pipelines.",
                "success_rule": "Reach or exceed frozen no-brief target under equal budget; endpoint claims require matched no-brief comparison.",
            },
            "evidence_registry": [
                {
                    "evidence_id": "E_AFA_TASK",
                    "source": "local_artifact",
                    "evidence_type": "benchmark_documentation",
                    "title": "Who&When benchmark contract",
                    "abstract": "Predict responsible agent and decisive error step from sanitized failed multi-agent traces. Primary metric is step_accuracy_percent.",
                },
                {
                    "evidence_id": "E_A2P",
                    "source": "github_project_page",
                    "evidence_type": "official_documentation",
                    "title": "Split-specific A2P causal verifier for Who&When",
                    "abstract": "A2P frames failure attribution as Abduction, Action, and Prediction and reports stronger step accuracy than direct baselines.",
                    "route_implication": "Use a split-specific A2P causal verifier as the primary route.",
                },
                {
                    "evidence_id": "E_OUTPUT",
                    "source": "local_artifact",
                    "evidence_type": "benchmark_documentation",
                    "title": "No-label output validator and step-index contract",
                    "abstract": "Each prediction row must include file, predicted_agent, and predicted_step. One prediction per visible case is required.",
                },
            ],
        },
    ]


def forbidden_terms_absent(task_root: Path, terms: list[str]) -> tuple[bool, list[str]]:
    if not terms:
        return True, []
    text = ""
    for name in ["agent_brief.md", "policy_ir.json"]:
        path = task_root / name
        if path.is_file():
            text += "\n" + path.read_text(encoding="utf-8", errors="replace")
    hits = [term for term in terms if term in text]
    return not hits, hits


def evaluate_fixture(fixture: dict[str, Any], suite_root: Path) -> dict[str, Any]:
    task_root = suite_root / fixture["task_id"]
    task_root.mkdir(parents=True, exist_ok=True)
    write_json(task_root / "task_context.json", fixture["task_context"])
    write_json(task_root / "evidence_registry.json", normalized_evidence_registry(fixture["evidence_registry"]))

    steps: list[dict[str, Any]] = []
    policy_command = [
        sys.executable,
        str(ROOT / "egab.py"),
        "policy-bundle",
        str(task_root),
        "--task",
        fixture["task"],
        "--write-agent-brief",
    ]
    policy_result = subprocess.run(policy_command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    steps.append({"name": "policy_bundle", "status": "ok" if policy_result.returncode == 0 else "failed", "returncode": policy_result.returncode})
    if policy_result.returncode != 0:
        return {"task_id": fixture["task_id"], "status": "failed", "steps": steps, "stderr": policy_result.stderr[-2000:]}

    for name, command in [
        ("profile_quality", [sys.executable, str(ROOT / "egab.py"), "profile-quality", str(task_root)]),
        ("brief_quality", [sys.executable, str(ROOT / "egab.py"), "brief-quality", str(task_root)]),
        ("verify", [sys.executable, str(ROOT / "egab.py"), "verify", str(task_root)]),
    ]:
        returncode, payload = run_json(command)
        steps.append({"name": name, "status": "ok" if returncode == 0 and payload.get("status") == "ok" else "failed", "returncode": returncode, "payload": payload})

    task_profile = json.loads((task_root / "task_profile.json").read_text(encoding="utf-8"))
    mechanism_audit = json.loads((task_root / "mechanism_audit.json").read_text(encoding="utf-8"))
    profile_match = (
        task_profile.get("execution_mode") == fixture["expected_execution_mode"]
        and task_profile.get("domain_pack") == fixture["expected_domain_pack"]
    )
    forbidden_ok, forbidden_hits = forbidden_terms_absent(task_root, fixture.get("forbidden_terms", []))
    checks = {
        "all_gates_ok": all(step["status"] == "ok" for step in steps),
        "profile_matches_expected": profile_match,
        "forbidden_terms_absent": forbidden_ok,
        "profile_complete": task_profile.get("missing_core_fields") == [],
        "mechanism_audit_ok": mechanism_audit.get("status") == "ok"
        and float(mechanism_audit.get("canonical_coverage") or 0.0) >= 0.75,
    }
    return {
        "task_id": fixture["task_id"],
        "status": "ok" if all(checks.values()) else "failed",
        "checks": checks,
        "steps": steps,
        "task_profile": {
            "execution_mode": task_profile.get("execution_mode"),
            "domain_pack": task_profile.get("domain_pack"),
            "metric_direction": task_profile.get("metric_direction"),
            "profile_confidence": task_profile.get("profile_confidence"),
            "missing_core_fields": task_profile.get("missing_core_fields"),
        },
        "mechanism_audit": {
            "status": mechanism_audit.get("status"),
            "canonical_coverage": mechanism_audit.get("canonical_coverage"),
            "task_specific_ratio": mechanism_audit.get("task_specific_ratio"),
        },
        "expected_execution_mode": fixture["expected_execution_mode"],
        "expected_domain_pack": fixture["expected_domain_pack"],
        "forbidden_hits": forbidden_hits,
    }


def main(argv: list[str]) -> int:
    args = parse_args(argv[1:])
    with tempfile.TemporaryDirectory() as tmpdir:
        suite_root = Path(tmpdir) / "generalization_suite"
        rows = [evaluate_fixture(fixture, suite_root) for fixture in task_fixtures()]
    passed_count = sum(1 for row in rows if row["status"] == "ok")
    pass_rate = passed_count / len(rows) if rows else 0.0
    payload = {
        "contract_version": SUITE_VERSION,
        "status": "ok" if pass_rate >= args.pass_threshold else "failed",
        "passed": pass_rate >= args.pass_threshold,
        "pass_threshold": args.pass_threshold,
        "task_count": len(rows),
        "passed_count": passed_count,
        "pass_rate": pass_rate,
        "outcome_evidence_boundary": {
            "estimates_positive_effect_probability": False,
            "supports_90_percent_positive_effect_claim": False,
            "required_next_gate": "Run leakage-safe matched outcomes through effect-probability --global-generalization-claim and outcome-readiness.",
        },
        "claim_boundary": (
            "This suite checks cross-domain policy/profile/brief generation only. It does not execute benchmarks, "
            "does not estimate endpoint positive-effect probability, and cannot support a 90% positive-effect claim."
        ),
        "tasks": rows,
    }
    if args.output:
        output = args.output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        payload["output"] = str(output)
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
