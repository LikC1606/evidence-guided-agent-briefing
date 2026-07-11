from argparse import Namespace
import json
from pathlib import Path

from scripts.generate_experiment_protocol import build_protocol


ROOT = Path(__file__).resolve().parents[1]


def test_symbolic_protocol_records_model_split_and_frameworks() -> None:
    args = Namespace(
        diagnostic_arms="",
        experiment_name="external-symbolic-policy",
        objective="Test verified policy structure on hidden symbolic discovery.",
        agent="same downstream research agent",
        model_backend="gpt-5.4",
        control_model="gpt-5.6",
        control_reasoning="xhigh",
        execution_model="gpt-5.4",
        execution_reasoning="default",
        frameworks=["deepscientist", "autoresearch"],
        task="external symbolic discovery",
        seeds=[0, 1, 2],
        budget="4 rounds",
        evaluator="frozen symbolic scorer",
        metric="auc4_solved_count",
        allowed_edit_surface="strategy.json",
    )

    protocol = build_protocol(args)

    assert protocol["primary_comparison"] == {
        "control_arm": "FREE_TEXT_BRIEF",
        "treatment_arm": "VERIFIED_POLICY_BRIEF",
        "rationale": "Isolate verified policy structure beyond equivalent prose evidence context.",
    }
    assert protocol["model_contract"]["control"] == {
        "model": "gpt-5.6",
        "reasoning_effort": "xhigh",
        "responsibilities": [
            "policy_compilation",
            "experiment_control",
            "promotion_gate",
            "statistical_analysis",
            "leakage_audit",
        ],
    }
    assert protocol["model_contract"]["execution"] == {
        "model": "gpt-5.4",
        "reasoning_effort": "default",
        "responsibilities": ["downstream_research_agent"],
    }
    assert protocol["model_contract"]["fallback_model_allowed"] is False
    assert protocol["frameworks"] == ["deepscientist", "autoresearch"]


def test_frozen_symbolic_experiment_config_has_source_safe_paper_contract() -> None:
    path = ROOT / "configs" / "external_symbolic_policy_experiment.json"
    config = json.loads(path.read_text(encoding="utf-8"))

    assert config["arms"] == ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"]
    assert config["primary_comparison"] == {
        "control_arm": "FREE_TEXT_BRIEF",
        "treatment_arm": "VERIFIED_POLICY_BRIEF",
        "metric": "auc4_solved_count",
    }
    assert config["model_contract"]["control"] == {
        "model": "gpt-5.6",
        "reasoning_effort": "xhigh",
    }
    assert config["model_contract"]["execution"] == {
        "model": "gpt-5.4",
        "reasoning_effort": "medium",
    }
    assert config["matrices"]["smoke"]["cell_count"] == 12
    assert config["matrices"]["pilot"]["job_count"] == 8
    assert config["matrices"]["pilot"]["semantic_split"] == "development"
    assert config["matrices"]["pilot"]["cli_suite"] == "pilot"
    assert config["matrices"]["pilot"]["arms"] == [
        "FREE_TEXT_BRIEF",
        "VERIFIED_POLICY_BRIEF",
    ]
    assert config["matrices"]["paper"]["job_count"] == 72
    assert config["matrices"]["paper"]["semantic_split"] == "evaluation"
    assert config["matrices"]["paper"]["cli_suite"] == "paper"
    serialized = json.dumps(config)
    assert "D:\\\\" not in serialized
    assert "/workspace/" not in serialized
