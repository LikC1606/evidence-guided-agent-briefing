#!/usr/bin/env python3

from __future__ import annotations

import sys
import json
import subprocess
import tempfile
from pathlib import Path

from scripts.score_and_balance_evidence import is_local_contract_entry, policy_evidence_card_type_fields


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "score_and_balance_evidence.py"
QUALITY_SCRIPT = SKILL_ROOT / "scripts" / "evaluate_agent_brief_quality.py"
PROFILE_QUALITY_SCRIPT = SKILL_ROOT / "scripts" / "evaluate_task_profile_quality.py"


def run_brief(registry: list[dict[str, object]]) -> tuple[str, dict[str, object]]:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "evidence_registry.json").write_text(
            json.dumps(registry, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                str(root),
                "--task",
                "Improve nanoGPT train.py under equal budget.",
                "--write-agent-brief",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        return (
            (root / "agent_brief.md").read_text(encoding="utf-8"),
            json.loads((root / "route_family_coverage.json").read_text(encoding="utf-8")),
        )


def run_brief_with_task_context(registry: list[dict[str, object]], task_context: dict[str, object]) -> tuple[str, dict[str, object]]:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "evidence_registry.json").write_text(
            json.dumps(registry, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (root / "task_context.json").write_text(
            json.dumps(task_context, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                str(root),
                "--task",
                "Improve nanoGPT train.py under equal budget.",
                "--write-agent-brief",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        return (
            (root / "agent_brief.md").read_text(encoding="utf-8"),
            json.loads((root / "route_family_coverage.json").read_text(encoding="utf-8")),
        )


def test_strong_route_requires_executable_evidence() -> None:
    brief, coverage = run_brief(
        [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "nanoGPT benchmark contract",
                "abstract": "train.py validation bpb metric seed tokenizer evaluator budget.",
            },
            {
                "evidence_id": "E_BATCH",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Batch size and gradient accumulation for language model training",
                "abstract": "Transformer language model training batch size gradient accumulation update frequency validation loss.",
            },
        ]
    )
    assert "## Strong route plan" in brief
    assert "### Primary route" in brief
    assert "Batch / update frequency" in brief
    assert "Evidence IDs: E_BATCH" in brief
    assert "`no_strong_route_available`" not in brief
    assert coverage["selected_family_counts"]["batch_update_frequency"] >= 1


def test_score_and_balance_writes_policy_ir_contract() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        registry = [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "nanoGPT benchmark contract",
                "abstract": "train.py validation bpb metric seed tokenizer evaluator budget.",
            },
            {
                "evidence_id": "E_BATCH",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Batch size and gradient accumulation for language model training",
                "abstract": "Transformer language model training batch size gradient accumulation update frequency validation loss.",
            },
        ]
        (root / "evidence_registry.json").write_text(
            json.dumps(registry, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                str(root),
                "--task",
                "Improve nanoGPT train.py under equal budget.",
                "--write-agent-brief",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        task_profile = json.loads((root / "task_profile.json").read_text(encoding="utf-8"))
        task_contract = json.loads((root / "task_contract.json").read_text(encoding="utf-8"))
        task_context_repair = json.loads((root / "task_context_repair.json").read_text(encoding="utf-8"))
        evidence_mechanism_cards = json.loads((root / "evidence_mechanism_cards.json").read_text(encoding="utf-8"))
        assert policy_ir["contract_version"] == "egab.policy_ir.v1"
        assert policy_ir["task"] == "Improve nanoGPT train.py under equal budget."
        assert policy_ir["task_profile"]["execution_mode"] == "lm_training"
        assert policy_ir["task_contract"] == task_contract
        assert policy_ir["evidence_mechanism_cards"] == evidence_mechanism_cards
        assert evidence_mechanism_cards
        assert evidence_mechanism_cards[0]["contract_version"] == "egab.evidence_mechanism_card.v1"
        assert evidence_mechanism_cards[0]["mechanisms"]
        assert evidence_mechanism_cards[0]["applicability_conditions"]
        assert evidence_mechanism_cards[0]["failure_conditions"]
        brief_text = (root / "agent_brief.md").read_text(encoding="utf-8")
        audit_text = (root / "agent_brief_audit.md").read_text(encoding="utf-8")
        assert "## Evidence mechanism cards" not in brief_text
        assert "Metric hypothesis:" not in brief_text
        assert "Failure condition:" not in brief_text
        assert "## Evidence mechanism cards" in audit_text
        assert "Metric hypothesis:" in audit_text
        assert "Failure condition:" in audit_text
        assert task_contract["contract_version"] == "egab.task_contract.v1"
        assert task_contract["status"] == "needs_context_repair"
        assert "must_report_invalid_runs" in task_contract["valid_run_contract"]
        assert task_profile["domain_pack"] == "lm_static_pack"
        assert task_profile["execution_mode"] == "lm_training"
        assert set(task_profile["missing_core_fields"]) == {"benchmark", "metric", "budget", "allowed_edits", "forbidden_edits"}
        assert len(task_profile["repair_actions"]) == 5
        assert task_context_repair["status"] == "needs_context_repair"
        assert set(task_context_repair["missing_core_fields"]) == set(task_profile["missing_core_fields"])
        assert policy_ir["task_context_repair"] == task_context_repair
        assert policy_ir["abstention"]["no_strong_route_available"] is False
        profile_quality = subprocess.run(
            [sys.executable, str(PROFILE_QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert profile_quality.returncode == 1
        profile_quality_payload = json.loads(profile_quality.stdout)
        assert profile_quality_payload["status"] == "failed"
        assert "repair_status_ok_for_verified_policy" in profile_quality_payload["mandatory_missing_checks"]
        assert policy_ir["route_clusters"][0]["family"] == "batch_update_frequency"
        assert policy_ir["route_clusters"][0]["supporting_evidence_ids"] == ["E_BATCH"]
        assert policy_ir["evidence_cards"][0]["evidence_id"] in {"E_BATCH", "E_LOCAL"}
        assert policy_ir["review_actions"]["sources"] == []
        assert "Evidence supports route priority only" in " ".join(policy_ir["claim_boundaries"])
        assert policy_ir["generated_artifacts"]["agent_brief"] == "agent_brief.md"
        assert policy_ir["generated_artifacts"]["agent_brief_audit"] == "agent_brief_audit.md"
        assert policy_ir["generated_artifacts"]["evidence_mechanism_cards"] == "evidence_mechanism_cards.json"


def test_policy_bundle_defaults_to_task_context_objective() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        objective = "Improve DeepScientist performance on Who&When Agent Failure Attribution under a fixed 50-round budget."
        (root / "task_context.json").write_text(
            json.dumps(
                {
                    "task_objective": objective,
                    "benchmark": "Who&When Agent Failure Attribution; Algorithm-Generated and Hand-Crafted splits.",
                    "metric": "step_accuracy_percent, higher is better; agent_accuracy_percent secondary.",
                    "budget": "50 DeepScientist rounds",
                    "allowed_edits": ["prompting strategy", "prediction parser"],
                    "forbidden_edits": ["hidden labels", "evaluator", "data files"],
                    "task_regime": "agent failure attribution from sanitized multi-agent traces.",
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (root / "evidence_registry.json").write_text(
            json.dumps(
                [
                    {
                        "evidence_id": "E_AFA_TASK",
                        "source": "local_artifact",
                        "evidence_type": "benchmark_documentation",
                        "title": "Who&When benchmark contract",
                        "abstract": "Who&When Agent Failure Attribution requires responsible agent and decisive error step prediction.",
                    },
                    {
                        "evidence_id": "E_A2P",
                        "source": "github_project_page",
                        "evidence_type": "official_documentation",
                        "title": "A2P causal verifier route",
                        "abstract": "A2P uses causal reasoning, prompt strategy, output validation, and step alignment for agent failure attribution.",
                    },
                ],
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

        subprocess.run(
            [sys.executable, str(SCRIPT), str(root), "--write-agent-brief"],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        brief = (root / "agent_brief.md").read_text(encoding="utf-8")
        policy = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        assert f"Task: {objective}" in brief
        assert policy["task"] == objective


def test_policy_bundle_renders_operational_first_patch_from_evidence_contract() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        objective = "Improve DeepScientist performance on Who&When Agent Failure Attribution under a fixed 50-round budget."
        (root / "task_context.json").write_text(
            json.dumps(
                {
                    "task_objective": objective,
                    "benchmark": "Who&When Agent Failure Attribution; Algorithm-Generated and Hand-Crafted splits.",
                    "metric": "step_accuracy_percent, higher is better; agent_accuracy_percent secondary.",
                    "budget": "50 DeepScientist rounds; same hidden-label outer scorer; no label access.",
                    "allowed_edits": [
                        "prompting strategy",
                        "prediction parser",
                        "split-specific inference scripts",
                        "no-label output validator",
                    ],
                    "forbidden_edits": ["hidden labels", "evaluator", "data files"],
                    "task_regime": "agent failure attribution from sanitized multi-agent traces.",
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (root / "evidence_registry.json").write_text(
            json.dumps(
                [
                    {
                        "evidence_id": "E_AFA_TASK",
                        "source": "local_artifact",
                        "evidence_type": "benchmark_documentation",
                        "title": "Who&When benchmark contract",
                        "abstract": "Given a failed multi-agent episode JSON file, predict the responsible agent and decisive error step. Algorithm-Generated has 126 cases and Hand-Crafted has 58 cases. The primary metric is step_accuracy_percent and the secondary metric is agent_accuracy_percent.",
                        "route_implication": "The downstream route must optimize step localization first, produce one prediction per visible case, and keep Algorithm-Generated and Hand-Crafted split behavior auditable.",
                    },
                    {
                        "evidence_id": "E_A2P_README",
                        "source": "github_project_page",
                        "evidence_type": "official_documentation",
                        "title": "Split-specific A2P causal verifier for Who&When",
                        "abstract": "A2P frames failure attribution as structured causal inference with Abduction, Action, and Prediction.",
                        "route_implication": "Use a split-specific A2P causal verifier as the primary route: infer hidden root cause, define minimal corrective action, and predict whether correction prevents the failure before selecting the responsible step.",
                    },
                    {
                        "evidence_id": "E_A2P_CODE",
                        "source": "local_artifact",
                        "evidence_type": "project_documentation",
                        "title": "Official A2P implementation surface",
                        "abstract": "The implementation surface supports prompt strategy, parser normalization, split-specific scripts, and validation.",
                        "route_implication": "Translate the primary route into small reversible changes to prompts, parser normalization, split-specific scripts, and validation without changing benchmark files.",
                    },
                    {
                        "evidence_id": "E_OUTPUT_CONTRACT",
                        "source": "local_artifact",
                        "evidence_type": "benchmark_documentation",
                        "title": "No-label output validator and step-index contract",
                        "abstract": "Each prediction row must include file, predicted_agent, and predicted_step. Step values must correspond to actual visible case step indices. One prediction per visible case is required.",
                        "route_implication": "Every route must include a no-label output validator before scoring; invalid rows, malformed step values, or missing cases waste rounds.",
                    },
                ],
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

        subprocess.run(
            [sys.executable, str(SCRIPT), str(root), "--write-agent-brief"],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        brief = (root / "agent_brief.md").read_text(encoding="utf-8")
        policy = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        assert policy["review_status"]["status"] == "missing_review"
        assert policy["review_status"]["verified_policy_ready"] is False
        strict_quality = subprocess.run(
            [sys.executable, str(QUALITY_SCRIPT), str(root), "--require-review-bridge"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert strict_quality.returncode == 1
        strict_payload = json.loads(strict_quality.stdout)
        assert "review_bridge" in strict_payload["mandatory_missing_checks"]
        operational_plan = policy["operational_first_patch"]
        assert operational_plan["contract_version"] == "egab.operational_first_patch.v1"
        assert operational_plan["route_family"] == "specific_a2p_causal_verifier_who_when"
        assert operational_plan["prediction_fields"] == ["file", "predicted_agent", "predicted_step"]
        assert operational_plan["split_names"] == ["Algorithm-Generated", "Hand-Crafted"]
        assert "Infer hidden root cause." in operational_plan["recipe_steps"]
        assert "## Operational first patch" in brief
        assert "### Evidence-derived actions" in brief
        assert "### Round-1 execution recipe" in brief
        assert "Build an ordered visible step table" in brief
        assert "infer hidden root cause" in brief
        assert "minimal corrective action" in brief
        assert "prevents the failure" in brief
        assert "prediction parser" in brief
        assert "no-label output validator" in brief
        assert "Algorithm-Generated" in brief
        assert "Hand-Crafted" in brief
        assert "Use a; if scores diverge" not in brief
        assert "file" in brief
        assert "predicted_agent" in brief
        assert "predicted_step" in brief


def test_policy_ir_evidence_card_types_are_verifier_safe_with_legacy_inputs() -> None:
    assert policy_evidence_card_type_fields({"evidence_type": "benchmark_documentation"}) == {
        "evidence_type": "support",
        "evidence_subtype": "benchmark_documentation",
    }
    assert policy_evidence_card_type_fields({"evidence_type": "project_documentation"}) == {
        "evidence_type": "implementation",
        "evidence_subtype": "project_documentation",
    }
    assert policy_evidence_card_type_fields({"evidence_type": "scholarly"}) == {
        "evidence_type": "support",
        "evidence_subtype": "scholarly",
    }
    assert policy_evidence_card_type_fields({"evidence_type": "limitation"}) == {"evidence_type": "limitation"}


def test_local_contract_detection_accepts_normalized_evidence_subtype() -> None:
    assert is_local_contract_entry(
        {
            "source": "local_artifact",
            "evidence_type": "support",
            "evidence_subtype": "benchmark_documentation",
        }
    )
    assert is_local_contract_entry(
        {
            "source": "registry",
            "evidence_type": "support",
            "evidence_subtype": "benchmark_documentation",
        }
    )


def test_non_lm_task_records_dynamic_taxonomy_mode_without_lm_route_pack() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        registry = [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "Protein binding benchmark contract",
                "abstract": "protein binding affinity regression metric spearman split scaffold evaluator budget featurizer.",
            },
            {
                "evidence_id": "E_BIND",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Protein binding affinity prediction with sequence structure fusion",
                "abstract": "Protein binding affinity regression sequence structure fusion featurizer scaffold split spearman metric.",
            },
        ]
        (root / "evidence_registry.json").write_text(
            json.dumps(registry, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (root / "task_context.json").write_text(
            json.dumps(
                {
                    "task_objective": "Improve protein binding affinity regression.",
                    "benchmark": "protein binding scaffold split",
                    "metric": "Spearman correlation, higher is better",
                    "budget": "20 agent rounds under the same evaluator budget",
                    "task_regime": "non-LM supervised regression",
                    "allowed_edits": ["featurizer", "model head", "optimizer"],
                    "forbidden_edits": ["labels", "evaluator", "split", "budget"],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

        subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                str(root),
                "--task",
                "Improve protein binding affinity regression under equal budget.",
                "--write-agent-brief",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        coverage = json.loads((root / "route_family_coverage.json").read_text(encoding="utf-8"))
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        task_profile = json.loads((root / "task_profile.json").read_text(encoding="utf-8"))
        task_context_repair = json.loads((root / "task_context_repair.json").read_text(encoding="utf-8"))
        assert coverage["taxonomy_mode"] == "dynamic_task_derived"
        assert coverage["lm_domain_pack_used"] is False
        assert task_profile["execution_mode"] == "supervised_modeling"
        assert task_profile["domain_pack"] == "dynamic_task_derived"
        assert task_profile["missing_core_fields"] == []
        assert task_context_repair["status"] == "ok"
        assert task_context_repair["missing_core_fields"] == []
        assert task_profile["field_sources"]["execution_mode"] == "derived_from_task_profile_surfaces"
        assert policy_ir["task_profile"]["execution_mode"] == "supervised_modeling"
        assert not {"attention_kv", "batch_update_frequency", "optimizer_schedule"} & set(coverage["route_families"])
        assert policy_ir["coverage"]["taxonomy_mode"] == "dynamic_task_derived"
        assert policy_ir["route_taxonomy"]["mode"] == "dynamic_task_derived"
        assert policy_ir["route_taxonomy"]["lm_domain_pack_used"] is False
        assert policy_ir["mechanism_audit"]["status"] == "ok"
        assert policy_ir["mechanism_audit"]["canonical_coverage"] >= 0.75
        assert policy_ir["route_clusters"][0]["mechanism_evidence"]
        assert policy_ir["route_clusters"][0]["mechanisms"]


def test_transformer_non_lm_task_uses_dynamic_taxonomy_not_lm_pack() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "task_context.json").write_text(
            json.dumps(
                {
                    "task_objective": "Improve image classification accuracy under a fixed benchmark budget.",
                    "benchmark": "Vision Transformer image classification benchmark with fixed train/validation split.",
                    "metric": "top1_accuracy, higher is better.",
                    "budget": "20 agent rounds; same evaluator and data split.",
                    "task_regime": "computer vision supervised classification, not language modeling.",
                    "allowed_edits": ["data augmentation policy", "model head", "optimizer schedule"],
                    "forbidden_edits": ["labels", "evaluator", "data split", "test set", "budget"],
                    "success_rule": "Beat the frozen baseline top1_accuracy under the same budget.",
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (root / "evidence_registry.json").write_text(
            json.dumps(
                [
                    {
                        "evidence_id": "E_VISION_TASK",
                        "source": "local_artifact",
                        "evidence_type": "benchmark_documentation",
                        "title": "Vision Transformer image classification benchmark contract",
                        "abstract": "Fixed train validation split, top1_accuracy metric, no label or evaluator changes.",
                    },
                    {
                        "evidence_id": "E_AUG",
                        "source": "arxiv",
                        "evidence_type": "scholarly",
                        "title": "Vision Transformer data augmentation for image classification",
                        "abstract": "Vision Transformer image classification benefits from data augmentation policy and optimizer schedule under fixed validation accuracy evaluation.",
                    },
                    {
                        "evidence_id": "E_HEAD",
                        "source": "github_project_page",
                        "evidence_type": "project_documentation",
                        "title": "Image classification model head implementation surface",
                        "abstract": "Safe implementation edits include classification head, optimizer schedule, and augmentation policy while preserving labels and evaluator.",
                    },
                ],
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

        subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                str(root),
                "--task",
                "Improve Vision Transformer image classification under a fixed benchmark budget.",
                "--write-agent-brief",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        brief = (root / "agent_brief.md").read_text(encoding="utf-8")
        coverage = json.loads((root / "route_family_coverage.json").read_text(encoding="utf-8"))
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        task_profile = json.loads((root / "task_profile.json").read_text(encoding="utf-8"))
        task_context_repair = json.loads((root / "task_context_repair.json").read_text(encoding="utf-8"))
        assert coverage["taxonomy_mode"] == "dynamic_task_derived"
        assert coverage["lm_domain_pack_used"] is False
        assert task_profile["execution_mode"] == "supervised_modeling"
        assert task_profile["domain_pack"] == "dynamic_task_derived"
        assert task_profile["missing_core_fields"] == []
        assert task_context_repair["status"] == "ok"
        assert task_profile["field_sources"]["domain_pack"] == "derived_from_execution_mode"
        assert policy_ir["task_profile"]["execution_mode"] == "supervised_modeling"
        assert not {"attention_kv", "batch_update_frequency", "optimizer_schedule", "value_embedding_optimizer"} & set(coverage["route_families"])
        assert any("vision" in family or "image" in family for family in coverage["route_families"])
        assert "Vision Transformer" in brief
        assert "DEVICE_BATCH_SIZE" not in brief
        assert "val_bpb" not in brief
        assert "tokenizer" not in brief
        assert "DEVICE_BATCH_SIZE" not in " ".join(policy_ir["avoid_list"])

        quality = subprocess.run(
            [sys.executable, str(QUALITY_SCRIPT), str(root)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert json.loads(quality.stdout)["status"] == "ok"
        profile_quality = subprocess.run(
            [sys.executable, str(PROFILE_QUALITY_SCRIPT), str(root)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert json.loads(profile_quality.stdout)["status"] == "ok"


def test_llm_prompt_task_uses_dynamic_taxonomy_not_training_pack() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "task_context.json").write_text(
            json.dumps(
                {
                    "task_objective": "Improve large language model prompt classification accuracy.",
                    "benchmark": "LLM prompt classification benchmark with hidden labels.",
                    "metric": "classification_accuracy, higher is better.",
                    "budget": "30 agent rounds; fixed prompt-evaluation API budget.",
                    "task_regime": "prompt optimization and output parsing, not model training.",
                    "allowed_edits": ["prompt template", "few-shot examples", "output parser", "model backend within budget"],
                    "forbidden_edits": ["hidden labels", "evaluator", "test set", "training weights", "budget"],
                    "success_rule": "Beat the frozen baseline classification_accuracy under the same prompt-evaluation budget.",
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (root / "evidence_registry.json").write_text(
            json.dumps(
                [
                    {
                        "evidence_id": "E_PROMPT_TASK",
                        "source": "local_artifact",
                        "evidence_type": "benchmark_documentation",
                        "title": "LLM prompt classification benchmark contract",
                        "abstract": "Predict class labels from prompt responses. Hidden labels, evaluator, and test set are forbidden.",
                    },
                    {
                        "evidence_id": "E_PROMPT",
                        "source": "arxiv",
                        "evidence_type": "scholarly",
                        "title": "Prompt calibration for large language model classification",
                        "abstract": "Prompt calibration and few-shot examples can improve large language model classification accuracy without changing model weights.",
                    },
                    {
                        "evidence_id": "E_PARSE",
                        "source": "github_project_page",
                        "evidence_type": "project_documentation",
                        "title": "Robust output parser for prompt classification",
                        "abstract": "Safe implementation edits include parser normalization, prompt template changes, and backend selection within API budget.",
                    },
                ],
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

        subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                str(root),
                "--task",
                "Improve large language model prompt classification under fixed evaluation budget.",
                "--write-agent-brief",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        brief = (root / "agent_brief.md").read_text(encoding="utf-8")
        coverage = json.loads((root / "route_family_coverage.json").read_text(encoding="utf-8"))
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        task_profile = json.loads((root / "task_profile.json").read_text(encoding="utf-8"))
        task_context_repair = json.loads((root / "task_context_repair.json").read_text(encoding="utf-8"))
        assert coverage["taxonomy_mode"] == "dynamic_task_derived"
        assert coverage["lm_domain_pack_used"] is False
        assert task_profile["execution_mode"] == "prompt_or_inference"
        assert task_profile["domain_pack"] == "dynamic_task_derived"
        assert task_profile["missing_core_fields"] == []
        assert task_context_repair["status"] == "ok"
        assert task_profile["field_sources"]["execution_mode"] == "derived_from_task_profile_surfaces"
        assert policy_ir["task_profile"]["execution_mode"] == "prompt_or_inference"
        assert not {"attention_kv", "batch_update_frequency", "optimizer_schedule", "value_embedding_optimizer"} & set(coverage["route_families"])
        assert "Prompt" in brief or "prompt" in brief
        assert "DEVICE_BATCH_SIZE" not in brief
        assert "val_bpb" not in brief
        assert "tokenizer" not in brief
        assert "training weights" in " ".join(policy_ir["avoid_list"]) or "training weights" in brief

        quality = subprocess.run(
            [sys.executable, str(QUALITY_SCRIPT), str(root)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert json.loads(quality.stdout)["status"] == "ok"
        profile_quality = subprocess.run(
            [sys.executable, str(PROFILE_QUALITY_SCRIPT), str(root)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert json.loads(profile_quality.stdout)["status"] == "ok"


def test_agent_failure_attribution_generates_quality_passed_dynamic_policy() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "task_context.json").write_text(
            json.dumps(
                {
                    "task_objective": "Improve DeepScientist performance on Who&When Agent Failure Attribution.",
                    "benchmark": "Who&When Agent Failure Attribution; Algorithm-Generated and Hand-Crafted splits.",
                    "metric": "step_accuracy_percent, higher is better; agent_accuracy_percent secondary.",
                    "budget": "50 DeepScientist rounds; same hidden-label outer scorer; no label access.",
                    "task_regime": "agent failure attribution; causal step and responsible-agent prediction from sanitized multi-agent traces.",
                    "allowed_edits": [
                        "prompting strategy",
                        "prediction parser",
                        "split-specific inference scripts",
                        "no-label output validator",
                    ],
                    "forbidden_edits": [
                        "hidden labels",
                        "original labeled data",
                        "evaluator",
                        "data files",
                        "sibling run outputs",
                        "no-brief trajectories",
                        "target-lock files",
                    ],
                    "resource_limits": "Four GPUs are visible, but valid scored rounds are prioritized over large training pipelines.",
                    "success_rule": "Reach or exceed frozen no-brief target under equal budget; endpoint claims require matched no-brief comparison.",
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (root / "evidence_registry.json").write_text(
            json.dumps(
                [
                    {
                        "evidence_id": "E_AFA_TASK",
                        "source": "local_artifact",
                        "evidence_type": "benchmark_documentation",
                        "title": "Who&When benchmark contract",
                        "abstract": "Predict responsible agent and decisive error step from sanitized failed multi-agent traces. Primary metric is step_accuracy_percent.",
                    },
                    {
                        "evidence_id": "E_A2P_README",
                        "source": "github_project_page",
                        "evidence_type": "official_documentation",
                        "title": "A2P official README performance and method",
                        "abstract": "A2P frames failure attribution as Abduction, Action, and Prediction and reports stronger step accuracy than all-at-once or step-by-step baselines.",
                    },
                    {
                        "evidence_id": "E_A2P_CODE",
                        "source": "local_artifact",
                        "evidence_type": "project_documentation",
                        "title": "Official A2P implementation surface",
                        "abstract": "Safe edit surfaces include prompt construction, parser normalization, split-specific prediction scripts, and no-label output validation.",
                    },
                    {
                        "evidence_id": "E_OUTPUT_CONTRACT",
                        "source": "local_artifact",
                        "evidence_type": "benchmark_documentation",
                        "title": "Prediction output contract",
                        "abstract": "Each prediction row must include file, predicted_agent, and predicted_step. One prediction per visible case is required.",
                    },
                ],
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

        generated = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                str(root),
                "--task",
                "Improve DeepScientist performance on Who&When Agent Failure Attribution under a fixed 50-round budget.",
                "--write-agent-brief",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert generated.returncode == 0

        coverage = json.loads((root / "route_family_coverage.json").read_text(encoding="utf-8"))
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        brief = (root / "agent_brief.md").read_text(encoding="utf-8")
        assert coverage["taxonomy_mode"] == "dynamic_task_derived"
        assert coverage["lm_domain_pack_used"] is False
        assert policy_ir["route_clusters"]
        assert policy_ir["abstention"]["no_strong_route_available"] is False
        assert "DEVICE_BATCH_SIZE" not in brief
        assert "attention/window" not in brief
        assert "scalar-only" not in brief
        assert "train.py" not in brief
        assert "tokenizer" not in brief
        assert "DEVICE_BATCH_SIZE" not in " ".join(policy_ir["avoid_list"])
        assert "tokenizer" not in " ".join(policy_ir["avoid_list"])

        quality = subprocess.run(
            [sys.executable, str(QUALITY_SCRIPT), str(root)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        payload = json.loads(quality.stdout)
        assert payload["status"] == "ok"
        assert payload["first_route_contract_complete"] is True


def test_no_strong_route_when_only_local_constraints_survive() -> None:
    brief, coverage = run_brief(
        [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "benchmark README",
                "abstract": "train.py validation bpb metric seed tokenizer evaluator budget.",
            },
            {
                "evidence_id": "E_NOISE",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Quantum protein robotics benchmark",
                "abstract": "quantum protein robotics diffusion vision transformer unrelated system.",
            },
        ]
    )
    assert "## Strong route plan" in brief
    assert "`no_strong_route_available`" in brief
    assert "Batch / update frequency (`batch_update_frequency`" not in brief
    assert coverage["rejected_count"] >= 1


def test_macro_mechanism_precedes_batch_and_scalar_tuning() -> None:
    brief, coverage = run_brief(
        [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "nanoGPT benchmark contract",
                "abstract": "train.py validation bpb metric seed tokenizer evaluator budget attention batch schedule.",
            },
            {
                "evidence_id": "E_ATTENTION",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Attention head geometry and sliding window transformer language model training",
                "abstract": "Transformer language model training attention head geometry grouped query attention kv sharing sliding window validation loss bpb.",
            },
            {
                "evidence_id": "E_BATCH",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Batch size and gradient accumulation for language model training",
                "abstract": "Transformer language model training batch size gradient accumulation update frequency validation loss.",
            },
            {
                "evidence_id": "E_SCHEDULE",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Learning rate floor and warmdown schedule for language model training",
                "abstract": "Transformer language model training learning rate warmdown final lr floor optimizer schedule validation loss.",
            },
        ]
    )
    primary_start = brief.index("### Primary route")
    secondary_start = brief.index("### Secondary routes")
    primary_section = brief[primary_start:secondary_start]
    assert "Attention / KV sharing" in primary_section
    assert "Batch / update frequency" not in primary_section
    assert "Search order contract" in brief
    assert "at least three route families in the first 10 valid rounds" in brief
    assert "Avoid increasing `DEVICE_BATCH_SIZE`" in brief
    assert "do not run a scalar-only local search for more than two consecutive valid rounds" in brief
    assert coverage["selected_family_counts"]["attention_kv"] >= 1


def test_brief_is_a_control_input_not_a_survey() -> None:
    brief, _ = run_brief(
        [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "nanoGPT benchmark contract",
                "abstract": "train.py validation bpb metric seed tokenizer evaluator budget.",
            },
            {
                "evidence_id": "E_ATTENTION",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Attention head geometry and sliding window transformer language model training",
                "abstract": "Transformer language model training attention head geometry grouped query attention kv sharing sliding window validation loss bpb.",
            },
        ]
    )
    assert "## Brief input contract" in brief
    assert "control input, not a survey" in brief
    assert "Keep it short enough that the downstream agent can act without rereading the full memo." in brief
    assert "Separate macro routes from scalar fine-tuning." in brief
    assert "If the brief does not say what to do first, when to pivot, and when to stop, it is too weak." in brief


def test_local_feedback_override_prevents_fixed_route_lock_in() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        registry = [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "nanoGPT benchmark contract",
                "abstract": "train.py validation bpb metric seed tokenizer evaluator budget attention batch schedule.",
            },
            {
                "evidence_id": "E_ATTENTION",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Attention head geometry and grouped query attention for transformer language model training",
                "abstract": "Transformer language model training attention head geometry grouped query attention kv sharing validation loss bpb.",
            },
            {
                "evidence_id": "E_VALUE",
                "source": "github_project_page",
                "evidence_type": "project_documentation",
                "title": "Value embedding optimizer parameter groups",
                "abstract": "nanoGPT train.py value embedding optimizer parameter group AdamW Muon matrix optimizer validation bpb.",
            },
        ]
        (root / "evidence_registry.json").write_text(
            json.dumps(registry, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (root / "local_feedback.json").write_text(
            json.dumps(
                    {
                        "schema_version": 1,
                        "leakage_safe": True,
                        "provenance": "prior pilot before current ablation",
                        "summary": "Prior pilot showed generic half-KV GQA was weak, while deeper attention geometry and value-embedding optimizer variants were stronger.",
                    "route_family_feedback": [
                        {
                            "family": "attention_kv",
                            "variant": "generic half-KV GQA",
                            "outcome": "mixed_or_negative",
                            "instruction": "Do not repeat generic half-KV or MQA as a fixed sequence; if revisiting attention, test materially different head geometry.",
                        },
                        {
                            "family": "value_embedding_optimizer",
                            "variant": "separate value embedding LR",
                            "outcome": "positive",
                            "instruction": "Keep value-embedding optimizer changes as an early fallback when attention feedback is weak.",
                        },
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                str(root),
                "--task",
                "Improve nanoGPT train.py under equal budget.",
                "--write-agent-brief",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        brief = (root / "agent_brief.md").read_text(encoding="utf-8")
        assert "## Local feedback override" in brief
        assert "history beats prior" in brief.lower()
        assert "Do not repeat generic half-KV" in brief
        assert "After every valid round, choose the next candidate from measured benchmark deltas" in brief
        primary_section = brief[brief.index("### Primary route") : brief.index("### Secondary routes")]
        assert "Value / embedding optimizer" in primary_section
        assert "Attention / KV sharing" not in primary_section


def test_local_feedback_requires_matched_metric_judgment_before_failure_label() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        registry = [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "nanoGPT benchmark contract",
                "abstract": "train.py validation bpb metric seed tokenizer evaluator budget optimizer schedule value embedding.",
            },
            {
                "evidence_id": "E_VALUE",
                "source": "github_project_page",
                "evidence_type": "project_documentation",
                "title": "Value embedding optimizer parameter groups",
                "abstract": "nanoGPT train.py value embedding optimizer parameter group AdamW Muon matrix optimizer validation bpb.",
            },
            {
                "evidence_id": "E_SCHEDULE",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Learning rate warmdown for language model training",
                "abstract": "Transformer language model training learning rate warmdown final lr floor optimizer schedule validation loss.",
            },
        ]
        (root / "evidence_registry.json").write_text(
            json.dumps(registry, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (root / "task_context.json").write_text(
            json.dumps(
                {
                    "benchmark": "Matched no-brief vs brief train-from-scratch benchmark",
                    "metric": "val_bpb, lower is better",
                    "budget": "300s per candidate under equal budget",
                    "task_regime": "short train-from-scratch",
                    "allowed_edits": ["train.py only"],
                    "forbidden_edits": ["data", "evaluator", "tokenizer", "seed", "budget"],
                    "success_rule": "best treatment val_bpb must beat matched no-brief control under the same budget",
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (root / "local_feedback.json").write_text(
            json.dumps(
                    {
                        "schema_version": 1,
                        "leakage_safe": True,
                        "provenance": "prior pilot before current ablation",
                        "summary": "Round 1 treatment val_bpb=1.1035, matched control val_bpb=1.1096; lower is better. The gain is modest but treatment is best-so-far and beats matched control.",
                    "route_family_feedback": [
                        {
                            "family": "value_embedding_optimizer",
                            "variant": "separate value embedding LR",
                            "outcome": "best_so_far_and_beats_matched_control",
                            "instruction": "Do not call this candidate weak merely because the absolute gain is small; refine one concrete mechanism or compare against a distinct secondary route.",
                        }
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                str(root),
                "--task",
                "Improve nanoGPT train.py under equal budget.",
                "--write-agent-brief",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        brief = (root / "agent_brief.md").read_text(encoding="utf-8")
        assert "metric direction and matched comparison contract" in brief
        assert "prior treatment best and matched control" in brief
        assert "Do not call a valid candidate weak if it improves over the prior treatment best or beats the matched no-brief control" in brief
        assert "do not revert it solely because the absolute gain looks small" in brief
        assert "Do not call this candidate weak merely because the absolute gain is small" in brief


def test_task_context_adds_project_fit_without_hardcoded_reranking() -> None:
    brief, _ = run_brief_with_task_context(
        [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "Local benchmark contract",
                "abstract": "project metric seed evaluator budget attention batch schedule.",
            },
            {
                "evidence_id": "E_ATTENTION",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Attention head geometry for transformer language model training",
                "abstract": "Transformer language model training attention head geometry grouped query attention kv sharing validation loss.",
            },
            {
                "evidence_id": "E_BATCH",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Batch size and gradient accumulation for language model training",
                "abstract": "Transformer language model training batch size gradient accumulation update frequency validation loss.",
            },
            {
                "evidence_id": "E_SCHEDULE",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Learning rate warmdown for language model training",
                "abstract": "Transformer language model training learning rate warmdown final lr floor optimizer schedule validation loss.",
            },
        ],
        {
            "benchmark": "A fixed-budget transformer training benchmark",
            "metric": "validation loss, lower is better",
            "budget": "fixed wall-clock time per candidate",
            "task_regime": "short train-from-scratch rather than inference-only",
            "allowed_edits": ["model/training configuration file"],
            "forbidden_edits": ["data", "evaluator", "tokenizer", "runner", "seed", "budget"],
            "known_baseline": "baseline is stable but not necessarily optimal",
            "prior_results": "an earlier architecture-efficiency branch failed under the local resource budget",
            "failure_modes": ["OOM when increasing depth", "non-comparable if evaluator changes"],
            "risk_policy": "resource-sensitive changes require a small reversible feasibility probe",
            "resource_limits": "single accelerator memory limit and fixed runtime",
            "success_rule": "candidate must improve validation loss under comparable budget",
        },
    )
    assert "## Task context override" in brief
    assert "project-understanding contract" in brief
    assert "benchmark regime, metric, budget, allowed edit surface, and local constraints" in brief
    assert "known_baseline" in brief
    assert "prior_results" in brief
    assert "failure_modes" in brief
    assert "resource_limits" in brief
    primary_section = brief[brief.index("### Primary route") : brief.index("### Secondary routes")]
    assert "Before using this route, check that its evidence assumptions match the task context" in primary_section
    assert "If task-context constraints indicate a mismatch" in primary_section
    assert "safe, reversible first test" in brief
    assert "refine, repair, pivot, or abandon" in brief
    assert "allowed surface: model/training configuration file" in brief
    assert "inside `train.py`" not in brief


def test_short_fixed_budget_context_blocks_capacity_increase_misread() -> None:
    brief, _ = run_brief_with_task_context(
        [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "Local fixed-budget language-model training contract",
                "abstract": "train.py validation bpb metric seed tokenizer evaluator budget attention batch schedule default configuration.",
            },
            {
                "evidence_id": "E_ATTENTION",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Attention head geometry for transformer language model training",
                "abstract": "Transformer language model training attention head geometry grouped query attention kv sharing validation loss.",
            },
            {
                "evidence_id": "E_SCHEDULE",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Learning rate warmdown for language model training",
                "abstract": "Transformer language model training learning rate warmdown final lr floor optimizer schedule validation loss.",
            },
        ],
        {
            "benchmark": "Fixed-budget language-model training benchmark",
            "metric": "validation bpb, lower is better",
            "budget": "300s wall-clock timeout per candidate under equal budget",
            "task_regime": "short train-from-scratch",
            "allowed_edits": ["training/model configuration file only"],
            "forbidden_edits": ["data", "evaluator", "tokenizer", "runner", "seed", "budget"],
            "known_baseline": {
                "meaning": "current default/reference configuration anchor",
                "DEPTH": 10,
            },
            "prior_results": "larger/deeper branches have not shown a same-budget win",
            "failure_modes": ["OOM or timeout when increasing DEPTH/model size"],
            "risk_policy": "prefer small reversible probes and preserve default architecture comparability",
            "resource_limits": "single accelerator fixed runtime and memory limit",
            "success_rule": "improve validation bpb under comparable fixed budget",
        },
    )
    assert "Default configuration anchor" in brief
    assert "not increasing model size beyond" in brief
    assert "Do not increase `DEPTH`, width, parameter count, or model size in early rounds" in brief
    assert "capacity recovery means reverting that reduction toward the default architecture" in brief
    assert "baseline or capacity recovery as a license to increase depth" in brief
    forbidden_positive_capacity_phrases = [
        "increase `DEPTH` to",
        "increase DEPTH to",
        "increase model size to",
        "larger model should be first",
        "capacity recovery means increasing",
    ]
    assert not any(phrase in brief for phrase in forbidden_positive_capacity_phrases)


def test_generic_task_context_does_not_leak_train_py_surface() -> None:
    brief, _ = run_brief_with_task_context(
        [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "Generic fixed-budget transformer training contract",
                "abstract": "validation loss metric evaluator seed tokenizer budget attention optimizer schedule",
            },
            {
                "evidence_id": "E_ATTENTION",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Attention head geometry for transformer language model training",
                "abstract": "Transformer language model training attention head geometry grouped query attention kv sharing validation loss.",
            },
        ],
        {
            "benchmark": "Generic fixed-budget training benchmark",
            "metric": "validation loss, lower is better",
            "budget": "300s wall-clock per candidate",
            "task_regime": "short train-from-scratch",
            "allowed_edits": ["model architecture", "optimizer", "training schedule"],
            "forbidden_edits": ["dataset", "tokenizer", "evaluator", "seed", "runtime budget"],
            "failure_modes": ["OOM when increasing model depth"],
            "resource_limits": "one accelerator",
            "success_rule": "lower validation loss under comparable budget",
        },
    )
    assert "allowed surface: model architecture, optimizer, training schedule" in brief
    assert "inside `train.py`" not in brief
    assert "train.py-only benchmark contract" not in brief
    assert "Feasible action surface" in brief


def test_review_actionability_can_promote_batch_update_route() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        registry = [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "AutoResearch nanoGPT benchmark contract",
                "abstract": "train.py validation bpb metric seed tokenizer evaluator budget batch schedule attention optimizer.",
            },
            {
                "evidence_id": "E_ATTENTION",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Grouped query attention for transformer language model training",
                "abstract": "Transformer language model training attention head geometry grouped query attention kv sharing validation loss bpb.",
            },
            {
                "evidence_id": "E_VALUE",
                "source": "github_project_page",
                "evidence_type": "project_documentation",
                "title": "Value embedding optimizer parameter groups",
                "abstract": "nanoGPT train.py value embedding optimizer parameter group AdamW Muon matrix optimizer validation bpb.",
            },
            {
                "evidence_id": "E_BATCH",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Batch size and gradient accumulation in fixed-budget language model training",
                "abstract": "Transformer language model training batch size gradient accumulation update frequency validation loss.",
            },
            {
                "evidence_id": "E_SCHEDULE",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Learning rate warmdown schedule for language model training",
                "abstract": "Transformer language model training learning rate warmdown final lr floor optimizer schedule validation loss.",
            },
        ]
        (root / "evidence_registry.json").write_text(
            json.dumps(registry, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (root / "task_context.json").write_text(
            json.dumps(
                {
                    "benchmark": "AutoResearch nanoGPT original default protocol",
                    "metric": "val_bpb, lower is better",
                    "budget": "300s per candidate, 100 rounds target",
                    "task_regime": "short train-from-scratch",
                    "allowed_edits": ["train.py only"],
                    "forbidden_edits": ["data", "evaluator", "tokenizer", "seed", "budget"],
                    "success_rule": "best treatment val_bpb must beat matched no-brief control",
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (root / "proxy_review_response.json").write_text(
            json.dumps(
                {
                    "reviewer_type": "gpt5.5_proxy_reviewer",
                    "required_edits": [
                        "Prefer one strong primary route over an unranked route menu.",
                    ],
                    "review_comments": [
                        "Batch/update-frequency and LR schedule are the most actionable first routes because they are small train.py edits under the fixed benchmark.",
                        "Architecture and optimizer rewrites are higher-risk and should require local benchmark feedback before escalation.",
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                str(root),
                "--task",
                "Improve AutoResearch nanoGPT train.py under equal budget.",
                "--write-agent-brief",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        brief = (root / "agent_brief.md").read_text(encoding="utf-8")
        primary_section = brief[brief.index("### Primary route") : brief.index("### Secondary routes")]
        assert "Batch / update frequency" in primary_section
        assert "Attention / KV sharing" not in primary_section
        assert "If review constraints identify small benchmark-valid routes as most actionable" in brief
        assert "- `budget`: 300s per candidate, 100 rounds target" in brief


def test_low_relevance_high_rank_source_cannot_drive_primary_route() -> None:
    brief, coverage = run_brief(
        [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "nanoGPT benchmark contract",
                "abstract": "train.py validation bpb metric seed tokenizer evaluator budget schedule optimizer.",
            },
            {
                "evidence_id": "E_BAD",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Highly cited robotics protein benchmark",
                "abstract": "robotics protein graph diffusion benchmark with many citations and unrelated experimental setting.",
                "retention_score": 100,
            },
            {
                "evidence_id": "E_SCHEDULE",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Learning rate warmdown schedule for transformer language model training",
                "abstract": "Transformer language model training learning rate warmdown final lr floor optimizer schedule validation loss.",
            },
        ]
    )
    assert "E_BAD" not in brief
    assert coverage["rejected_count"] >= 1
    primary_section = brief[brief.index("### Primary route") : brief.index("### Secondary routes")]
    assert "Optimizer / schedule" in primary_section
    assert "Highly cited robotics protein benchmark" not in primary_section
    assert "highest combined route score after relevance filtering" in brief


def test_current_ablation_feedback_is_blocked_from_route_ranking() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        registry = [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "nanoGPT benchmark contract",
                "abstract": "train.py validation bpb metric seed tokenizer evaluator budget attention batch schedule optimizer.",
            },
            {
                "evidence_id": "E_ATTENTION",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Attention head geometry for transformer language model training",
                "abstract": "Transformer language model training attention head geometry grouped query attention kv sharing validation loss bpb.",
            },
            {
                "evidence_id": "E_BATCH",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Batch size and update frequency for language model training",
                "abstract": "Transformer language model training batch size gradient accumulation update frequency validation loss.",
            },
        ]
        (root / "evidence_registry.json").write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (root / "task_context.json").write_text(
            json.dumps(
                {
                    "benchmark": "Fixed-budget transformer training benchmark",
                    "metric": "validation bpb, lower is better",
                    "budget": "300s wall-clock per candidate",
                    "task_regime": "short train-from-scratch",
                    "allowed_edits": ["train.py only"],
                    "forbidden_edits": ["data", "evaluator", "tokenizer", "seed", "budget"],
                    "success_rule": "lower validation bpb under comparable fixed budget",
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        (root / "local_feedback.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "scope": "current ablation matched control and treatment seed60 results",
                    "summary": "Control arm found batch route is best; treatment underperforms.",
                    "route_family_feedback": [
                        {
                            "family": "batch_update_frequency",
                            "variant": "control best route",
                            "outcome": "strong_win",
                            "instruction": "Prioritize batch because current control won.",
                        }
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                str(root),
                "--task",
                "Improve train.py under equal budget.",
                "--write-agent-brief",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        brief = (root / "agent_brief.md").read_text(encoding="utf-8")
        assert "not marked leakage-safe" in brief
        assert "Control arm found batch route is best" not in brief
        assert "current control won" not in brief
        assert "current ablation endpoint results are post-hoc analysis only" in brief
        assert "follow local feedback for the next candidate" not in brief
        assert "without using the ignored local feedback" in brief
        assert "First-10-round portfolio" in brief


def test_short_fixed_budget_static_context_promotes_portfolio_without_control_feedback() -> None:
    brief, _ = run_brief_with_task_context(
        [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "nanoGPT benchmark contract",
                "abstract": "train.py validation bpb metric seed tokenizer evaluator budget attention batch schedule optimizer.",
            },
            {
                "evidence_id": "E_ATTENTION",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Attention head geometry for transformer language model training",
                "abstract": "Transformer language model training attention head geometry grouped query attention kv sharing validation loss bpb.",
            },
            {
                "evidence_id": "E_BATCH",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Batch size and update frequency for fixed-budget language model training",
                "abstract": "Transformer language model training batch size gradient accumulation update frequency validation loss.",
            },
            {
                "evidence_id": "E_SCHEDULE",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Learning rate warmdown for language model training",
                "abstract": "Transformer language model training learning rate warmdown final lr floor optimizer schedule validation loss.",
            },
        ],
        {
            "benchmark": "Fixed-budget transformer training benchmark",
            "metric": "validation bpb, lower is better",
            "budget": "300s wall-clock per candidate",
            "task_regime": "short train-from-scratch",
            "allowed_edits": ["train.py only"],
            "forbidden_edits": ["data", "evaluator", "tokenizer", "seed", "budget"],
            "resource_limits": "single accelerator fixed runtime",
            "success_rule": "lower validation bpb under comparable fixed budget",
        },
    )
    assert "First-10-round portfolio" in brief
    assert "leakage-free plan" in brief
    assert "Batch / update frequency" in brief
    assert "static_context_adjustment" not in brief
    primary_section = brief[brief.index("### Primary route") : brief.index("### Secondary routes")]
    assert "Batch / update frequency" in primary_section or "Attention / KV sharing" in primary_section


if __name__ == "__main__":
    test_strong_route_requires_executable_evidence()
    test_no_strong_route_when_only_local_constraints_survive()
    test_macro_mechanism_precedes_batch_and_scalar_tuning()
    test_brief_is_a_control_input_not_a_survey()
    test_local_feedback_override_prevents_fixed_route_lock_in()
    test_local_feedback_requires_matched_metric_judgment_before_failure_label()
    test_task_context_adds_project_fit_without_hardcoded_reranking()
    test_short_fixed_budget_context_blocks_capacity_increase_misread()
    test_generic_task_context_does_not_leak_train_py_surface()
    print("strong route brief tests passed")


def test_short_fixed_budget_batch_route_requires_memory_safe_probe_not_default_microbatch() -> None:
    brief, _ = run_brief_with_task_context(
        [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "nanoGPT fixed-budget train.py benchmark contract",
                "abstract": "train.py validation bpb metric seed tokenizer evaluator budget batch schedule optimizer gpu memory.",
            },
            {
                "evidence_id": "E_BATCH",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Batch size and gradient accumulation for fixed-budget language model training",
                "abstract": "Transformer language model training batch size gradient accumulation update frequency validation loss fixed budget gpu memory.",
            },
            {
                "evidence_id": "E_SCHEDULE",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Learning rate warmdown for transformer language model training",
                "abstract": "Transformer language model training learning rate warmdown final lr floor optimizer schedule validation loss.",
            },
        ],
        {
            "benchmark": "Fixed-budget nanoGPT train-from-scratch benchmark",
            "metric": "validation bpb, lower is better",
            "budget": "300s wall-clock per candidate",
            "task_regime": "short train-from-scratch",
            "allowed_edits": ["train.py only"],
            "forbidden_edits": ["data", "evaluator", "tokenizer", "seed", "budget"],
            "resource_limits": "single GPU with possible memory pressure; avoid OOM-invalid rounds",
            "failure_modes": ["OOM-invalid candidates waste the search budget"],
            "success_rule": "lower validation bpb under comparable fixed budget",
        },
    )
    assert "Memory-safe first-patch rule" in brief
    assert "OOM-invalid candidates count as wasted search budget" in brief
    assert "Do not set or retain `DEVICE_BATCH_SIZE=128` for a batch/update route unless" in brief
    assert "prefer a lower-memory microbatch such as 64 or smaller" in brief
    primary_section = brief[brief.index("### Primary route") : brief.index("### Secondary routes")]
    if "Batch / update frequency" in primary_section:
        assert "Do not set or retain `DEVICE_BATCH_SIZE=128`" in primary_section


def test_non_lm_task_uses_context_derived_route_families_without_lm_leakage() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        registry = [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "Molecule classification benchmark contract",
                "abstract": "BACE molecular classification ROC AUC scaffold split training budget evaluator seed graph fingerprints.",
            },
            {
                "evidence_id": "E_GNN",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Graph neural network message passing for molecular property prediction",
                "abstract": "Molecular property prediction graph neural network message passing atom bond features scaffold split ROC AUC.",
            },
            {
                "evidence_id": "E_FP",
                "source": "github_project_page",
                "evidence_type": "project_documentation",
                "title": "Morgan fingerprint gradient boosting molecular classifier",
                "abstract": "Molecule classification Morgan fingerprints gradient boosting random forest ROC AUC scaffold split implementation.",
            },
        ]
        (root / "evidence_registry.json").write_text(
            json.dumps(registry, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        (root / "task_context.json").write_text(
            json.dumps(
                {
                    "benchmark": "BACE molecular classification",
                    "metric": "ROC AUC, higher is better",
                    "task_regime": "supervised molecular property prediction",
                    "allowed_edits": ["model architecture", "molecular featurization", "training recipe"],
                    "forbidden_edits": ["test labels", "split protocol", "evaluator"],
                    "success_rule": "higher ROC AUC under the same split and budget",
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                str(root),
                "--task",
                "Improve BACE molecular classification ROC AUC under a fixed budget.",
                "--write-agent-brief",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        brief = (root / "agent_brief.md").read_text(encoding="utf-8")
        coverage = json.loads((root / "route_family_coverage.json").read_text(encoding="utf-8"))
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))

    assert "Graph neural network message passing" in brief
    assert "Morgan fingerprint gradient boosting" in brief
    assert "Attention / KV sharing" not in brief
    assert "Batch / update frequency" not in brief
    assert "Optimizer / schedule" not in brief
    assert "train.py" not in brief
    assert "graph_neural_network_message_passing" in coverage["selected_family_counts"]
    assert "morgan_fingerprint_gradient_boosting" in coverage["selected_family_counts"]
    families = {cluster["family"] for cluster in policy_ir["route_clusters"]}
    assert "graph_neural_network_message_passing" in families
    assert "morgan_fingerprint_gradient_boosting" in families
    assert "attention_kv" not in families


def test_non_lm_task_with_lm_noise_still_uses_context_derived_routes() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        registry = [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "benchmark_documentation",
                "title": "BACE benchmark contract with scaffold split and ROC-AUC",
                "abstract": "MoleculeNet BACE beta-secretase inhibitors binary molecular classification. Use fixed scaffold split, fixed labels, ROC-AUC metric, no test leakage and no external labels.",
            },
            {
                "evidence_id": "E_FP",
                "source": "semantic_scholar",
                "evidence_type": "scholarly",
                "title": "Morgan fingerprints and random forest baseline for molecular property prediction",
                "abstract": "Molecular property prediction on BACE and MoleculeNet often uses Morgan ECFP fingerprints with random forest, SVM, logistic regression or gradient boosted trees as strong baselines for small datasets.",
            },
            {
                "evidence_id": "E_GNN",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Graph neural networks for MoleculeNet molecular property prediction",
                "abstract": "Graph neural networks, message passing neural networks and graph convolution improve molecular property prediction on MoleculeNet tasks including BACE, but small labels require validation and regularization.",
            },
            {
                "evidence_id": "E_BAD_LM",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "FlashAttention for GPT text generation",
                "abstract": "Transformer language model attention KV cache grouped query attention text generation benchmark unrelated to BACE molecular scaffold split ROC-AUC.",
            },
        ]
        (root / "evidence_registry.json").write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (root / "task_context.json").write_text(
            json.dumps(
                {
                    "benchmark": "MoleculeNet BACE binary classification",
                    "metric": "ROC-AUC, higher is better",
                    "task_regime": "small molecular property prediction with limited labels",
                    "allowed_edits": ["feature representation", "class imbalance handling", "classifier hyperparameters"],
                    "forbidden_edits": ["label changes", "test leakage", "split changes", "external labels"],
                    "success_rule": "higher ROC-AUC under the same split and budget",
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                str(root),
                "--task",
                "Improve BACE molecular classification under fixed split and ROC-AUC metric.",
                "--write-agent-brief",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        brief = (root / "agent_brief.md").read_text(encoding="utf-8")
        coverage = json.loads((root / "route_family_coverage.json").read_text(encoding="utf-8"))
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        rejected = json.loads((root / "rejected_sources.json").read_text(encoding="utf-8"))

    assert "Morgan fingerprints and random forest" in brief
    assert "Graph neural networks" in brief
    assert "Attention / KV sharing" not in brief
    assert "Batch / update frequency" not in brief
    assert "E_BAD_LM" not in brief
    assert "morgan_fingerprints_random_forest" in coverage["selected_family_counts"]
    assert "graph_neural_networks_moleculenet" in coverage["selected_family_counts"]
    families = {cluster["family"] for cluster in policy_ir["route_clusters"]}
    assert "morgan_fingerprints_random_forest" in families
    assert "graph_neural_networks_moleculenet" in families
    assert "attention_kv" not in families
    assert any(item["evidence_id"] == "E_BAD_LM" for item in rejected)


def test_generic_code_task_rejects_off_domain_molecular_source() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        registry = [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "benchmark_documentation",
                "title": "Local benchmark contract for Python array aggregation",
                "abstract": "Python module computes grouped aggregation on arrays. Must preserve pytest correctness, input data generator, benchmark harness and timeout. Metric is median runtime lower is better.",
            },
            {
                "evidence_id": "E_VEC",
                "source": "official_documentation",
                "evidence_type": "technical_documentation",
                "title": "Vectorized NumPy aggregation for array processing",
                "abstract": "NumPy vectorization, bincount, argsort, unique and reduceat can replace Python loops for grouped array aggregation while preserving numerical correctness.",
            },
            {
                "evidence_id": "E_ALGO",
                "source": "github_project_page",
                "evidence_type": "implementation_feasibility",
                "title": "Algorithmic complexity reduction for repeated grouping",
                "abstract": "Implementation examples show precomputing group indices and avoiding repeated dictionary lookups can reduce runtime in Python data-processing functions under fixed correctness tests.",
            },
            {
                "evidence_id": "E_BAD_MOL",
                "source": "semantic_scholar",
                "evidence_type": "scholarly",
                "title": "MoleculeNet BACE graph neural network ROC-AUC",
                "abstract": "Molecular graph neural networks for beta-secretase inhibitors BACE ROC-AUC unrelated to Python array aggregation runtime tests.",
            },
        ]
        (root / "evidence_registry.json").write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (root / "task_context.json").write_text(
            json.dumps(
                {
                    "benchmark": "local pytest correctness plus median runtime",
                    "metric": "runtime milliseconds, lower is better, with all tests passing",
                    "task_regime": "code optimization with correctness constraint",
                    "allowed_edits": ["single Python module implementation"],
                    "forbidden_edits": ["tests", "benchmark harness", "input data generator"],
                    "success_rule": "all tests pass and runtime improves over matched no-brief control",
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                str(root),
                "--task",
                "Improve a Python data-processing function under fixed unit tests and runtime benchmark.",
                "--write-agent-brief",
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        brief = (root / "agent_brief.md").read_text(encoding="utf-8")
        coverage = json.loads((root / "route_family_coverage.json").read_text(encoding="utf-8"))
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        rejected = json.loads((root / "rejected_sources.json").read_text(encoding="utf-8"))

    assert "Vectorized NumPy aggregation" in brief
    assert "Algorithmic complexity reduction" in brief
    assert "MoleculeNet BACE graph neural network" not in brief
    assert "moleculenet_bace_graph_neural_network" not in coverage["selected_family_counts"]
    families = {cluster["family"] for cluster in policy_ir["route_clusters"]}
    assert "moleculenet_bace_graph_neural_network" not in families
    assert any(item["evidence_id"] == "E_BAD_MOL" for item in rejected)


def test_relevant_route_survives_contrast_noise_without_title_anchor() -> None:
    brief, coverage = run_brief(
        [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "nanoGPT benchmark contract",
                "abstract": "train.py validation bpb metric seed tokenizer evaluator budget attention schedule optimizer.",
            },
            {
                "evidence_id": "E_STRONG",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Efficient sequence mechanisms",
                "abstract": (
                    "Transformer language model training attention head geometry grouped query attention "
                    "kv sharing validation loss bpb. This route is unrelated to vision transformer image "
                    "classification and should be judged for train-from-scratch language modeling."
                ),
            },
        ]
    )
    assert "Efficient sequence mechanisms" in brief
    assert "Attention / KV sharing" in brief
    assert coverage["selected_family_counts"]["attention_kv"] >= 1


def test_explicit_task_mismatch_still_rejected_despite_anchor_overlap() -> None:
    brief, coverage = run_brief(
        [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "nanoGPT benchmark contract",
                "abstract": "train.py validation bpb metric seed tokenizer evaluator budget attention schedule optimizer.",
            },
            {
                "evidence_id": "E_BAD",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Vision model attention cache",
                "abstract": (
                    "This result is unrelated to nanoGPT train.py validation bpb and is irrelevant to "
                    "the language model training benchmark. It studies vision transformer image classification."
                ),
                "retention_score": 100,
            },
            {
                "evidence_id": "E_SCHEDULE",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Learning rate warmdown for transformer language model training",
                "abstract": "Transformer language model training learning rate warmdown optimizer schedule validation loss bpb.",
            },
        ]
    )
    assert "Vision model attention cache" not in brief
    assert coverage["rejected_count"] >= 1
