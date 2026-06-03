#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "score_and_balance_evidence.py"


def run_brief(registry: list[dict[str, object]]) -> tuple[str, dict[str, object]]:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "evidence_registry.json").write_text(
            json.dumps(registry, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        subprocess.run(
            [
                "python3",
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
                "python3",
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
                "python3",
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
        assert policy_ir["contract_version"] == "egab.policy_ir.v1"
        assert policy_ir["task"] == "Improve nanoGPT train.py under equal budget."
        assert policy_ir["abstention"]["no_strong_route_available"] is False
        assert policy_ir["route_clusters"][0]["family"] == "batch_update_frequency"
        assert policy_ir["route_clusters"][0]["supporting_evidence_ids"] == ["E_BATCH"]
        assert policy_ir["evidence_cards"][0]["evidence_id"] in {"E_BATCH", "E_LOCAL"}
        assert policy_ir["review_actions"]["sources"] == []
        assert "Evidence supports route priority only" in " ".join(policy_ir["claim_boundaries"])
        assert policy_ir["generated_artifacts"]["agent_brief"] == "agent_brief.md"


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
                "python3",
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
        assert coverage["taxonomy_mode"] == "dynamic_task_derived"
        assert coverage["lm_domain_pack_used"] is False
        assert not {"attention_kv", "batch_update_frequency", "optimizer_schedule"} & set(coverage["route_families"])
        assert policy_ir["coverage"]["taxonomy_mode"] == "dynamic_task_derived"
        assert policy_ir["route_taxonomy"]["mode"] == "dynamic_task_derived"
        assert policy_ir["route_taxonomy"]["lm_domain_pack_used"] is False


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
                "python3",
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
                "python3",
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
                "python3",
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
                "python3",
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
                "python3",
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
                "python3",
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
                "python3",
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
