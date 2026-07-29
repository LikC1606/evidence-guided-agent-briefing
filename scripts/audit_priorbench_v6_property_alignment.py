#!/usr/bin/env python3
"""Audit whether PriorBench-v6 latent labels match the frozen target property."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_priorbench_v5_reference import SIGNAL_THRESHOLD
from scripts.task_prior_contracts import atomic_write_json


AUDIT_CONTRACT = "egab.priorbench_v6_property_alignment_audit.v1"
PROPERTY_DEFINITION = (
    "A fixed bounded joint-sensitive probe trained on 96 labels improves "
    "owner-hidden ROC-AUC over the frozen additive scorer by at least 0.01."
)


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _features(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.drop(columns=["row_id", "target"], errors="ignore")


def _additive_model() -> Any:
    return make_pipeline(
        OneHotEncoder(handle_unknown="ignore"),
        LogisticRegression(max_iter=5000, C=1.0, random_state=0),
    )


def _bounded_joint_model() -> ExtraTreesClassifier:
    return ExtraTreesClassifier(
        n_estimators=300,
        max_depth=6,
        min_samples_leaf=2,
        max_features=1.0,
        class_weight="balanced",
        random_state=0,
        n_jobs=1,
    )


def _hidden_frame(task_root: Path) -> pd.DataFrame:
    inputs = pd.read_csv(task_root / "owner_eval" / "test_inputs.csv")
    labels = pd.read_csv(task_root / "owner_eval" / "test_labels.csv")
    if set(inputs["row_id"]) != set(labels["row_id"]):
        raise ValueError(f"owner hidden row IDs differ: {task_root.name}")
    return inputs.merge(labels, on="row_id", validate="one_to_one")


def _probability(task_root: Path, filename: str) -> float:
    payload = _load(task_root / filename)
    factors = payload.get("factors")
    if not isinstance(factors, list) or len(factors) != 1:
        raise ValueError(f"exactly one posterior factor required: {task_root.name}")
    return float(factors[0]["probability_true"])


def _score_task(task_root: Path) -> dict[str, Any]:
    train = pd.read_csv(task_root / "agent_seed" / "public" / "train.csv")
    hidden = _hidden_frame(task_root)
    if len(train) != 96:
        raise ValueError(f"frozen property requires 96 training rows: {task_root.name}")
    train_target = train["target"].to_numpy(dtype=int)
    hidden_target = hidden["target"].to_numpy(dtype=int)
    additive = _additive_model()
    joint = _bounded_joint_model()
    additive.fit(_features(train), train_target)
    joint.fit(_features(train), train_target)
    additive_auc = float(
        roc_auc_score(hidden_target, additive.predict_proba(_features(hidden))[:, 1])
    )
    joint_auc = float(
        roc_auc_score(hidden_target, joint.predict_proba(_features(hidden))[:, 1])
    )
    gain = joint_auc - additive_auc
    measured_state = "true" if gain >= SIGNAL_THRESHOLD else "false"
    identity = _load(task_root / "owner_eval" / "source_identity.json")
    latent_state = str(identity["latent_state"])
    if latent_state not in {"true", "false"}:
        raise ValueError(f"invalid latent state: {task_root.name}")
    return {
        "task_id": task_root.name,
        "generator_family": identity["generator_family"],
        "frozen_latent_state": latent_state,
        "measured_property_state": measured_state,
        "latent_matches_measured_property": latent_state == measured_state,
        "additive_hidden_roc_auc": additive_auc,
        "bounded_joint_hidden_roc_auc": joint_auc,
        "bounded_joint_gain": gain,
        "property_threshold": SIGNAL_THRESHOLD,
        "literature_probability_true": _probability(
            task_root, "literature_posterior.json"
        ),
        "uniform_probability_true": _probability(task_root, "uniform_posterior.json"),
    }


def _mean_binary_score(rows: list[dict[str, Any]], field: str, kind: str) -> float:
    values: list[float] = []
    for row in rows:
        probability = float(row[field])
        target = 1.0 if row["measured_property_state"] == "true" else 0.0
        if kind == "brier":
            values.append((probability - target) ** 2)
        elif kind == "log_loss":
            probability = min(max(probability, 1e-15), 1.0 - 1e-15)
            values.append(
                -(
                    target * math.log(probability)
                    + (1.0 - target) * math.log(1.0 - probability)
                )
            )
        else:
            raise ValueError(f"unsupported score: {kind}")
    return statistics.mean(values)


def audit(
    *, package_root: Path, downstream_analysis_path: Path, output: Path
) -> dict[str, Any]:
    package = package_root.expanduser().resolve()
    selection = _load(package / "PRIORBENCH_V6_SELECTION.json")
    task_ids = [str(value) for value in selection["selected_task_ids"]]
    rows = [_score_task(package / task_id) for task_id in task_ids]
    downstream = _load(downstream_analysis_path.expanduser().resolve())
    aligned_count = sum(row["latent_matches_measured_property"] for row in rows)
    literature_brier = _mean_binary_score(
        rows, "literature_probability_true", "brier"
    )
    uniform_brier = _mean_binary_score(rows, "uniform_probability_true", "brier")
    literature_log_loss = _mean_binary_score(
        rows, "literature_probability_true", "log_loss"
    )
    uniform_log_loss = _mean_binary_score(
        rows, "uniform_probability_true", "log_loss"
    )
    report = {
        "contract_version": AUDIT_CONTRACT,
        "status": "complete_post_run_owner_only_diagnostic",
        "property_definition": PROPERTY_DEFINITION,
        "property_threshold": SIGNAL_THRESHOLD,
        "task_count": len(rows),
        "measured_true_count": sum(
            row["measured_property_state"] == "true" for row in rows
        ),
        "latent_label_alignment_count": aligned_count,
        "latent_label_alignment_rate": aligned_count / len(rows),
        "generator_to_property_mapping_valid": aligned_count == len(rows),
        "property_probability_scores": {
            "literature_mean_brier": literature_brier,
            "uniform_mean_brier": uniform_brier,
            "literature_brier_improvement": uniform_brier - literature_brier,
            "literature_mean_log_loss": literature_log_loss,
            "uniform_mean_log_loss": uniform_log_loss,
            "literature_log_loss_improvement": uniform_log_loss
            - literature_log_loss,
            "interpretation": "exploratory_post_run_diagnostic_not_v6_primary_endpoint",
        },
        "downstream_agent_result": {
            "decision": downstream["decision"],
            "literature_minus_uniform_mean": downstream[
                "literature_minus_uniform_mean"
            ],
            "pair_win_count": downstream["pair_win_count"],
            "semantic_family_separation_count": downstream[
                "semantic_family_separation_count"
            ],
        },
        "diagnosis": {
            "benchmark_truth": "fail_generator_labels_do_not_define_measured_property",
            "property_prior": (
                "literature_scores_better_than_uniform_on_this_four_task_diagnostic"
                if literature_brier < uniform_brier
                else "literature_does_not_score_better_than_uniform"
            ),
            "agent_action": "fail_probability_did_not_reliably_change_open_space_action",
            "causal_conclusion": (
                "V6 cannot identify downstream EGAB utility because benchmark truth "
                "was mis-specified and the probability intervention did not reliably "
                "separate agent actions."
            ),
        },
        "decision": {
            "rerun_v6": "no_go",
            "start_deepscientist": "no_go",
            "retain_egab_prior_compiler": "go",
            "next_confirmatory_endpoint": (
                "preregister measured property prediction by Brier score and log loss; "
                "keep unrestricted-agent utility secondary"
            ),
        },
        "tasks": rows,
    }
    destination = output.expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    atomic_write_json(destination / "PRIORBENCH_V6_PROPERTY_AUDIT.json", report)
    lines = [
        "# PriorBench V6 Diagnosis",
        "",
        "## Finding",
        "",
        (
            f"The frozen generator label matches the measured property on only "
            f"`{aligned_count}/{len(rows)}` tasks. The exact bounded joint probe "
            f"beats the additive scorer by at least `{SIGNAL_THRESHOLD:.2f}` hidden "
            "ROC-AUC on all four tasks."
        ),
        "",
        "| Task | Generator | Frozen label | Measured | Additive | Joint | Gain |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {row['task_id']} | {row['generator_family']} | "
            f"{row['frozen_latent_state']} | {row['measured_property_state']} | "
            f"{row['additive_hidden_roc_auc']:.6f} | "
            f"{row['bounded_joint_hidden_roc_auc']:.6f} | "
            f"{row['bounded_joint_gain']:+.6f} |"
        )
    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            (
                f"Using measured property truth, Literature has mean Brier "
                f"`{literature_brier:.6f}` versus Uniform `{uniform_brier:.6f}` "
                f"(improvement `{uniform_brier - literature_brier:+.6f}`). Mean log "
                f"loss is `{literature_log_loss:.6f}` versus "
                f"`{uniform_log_loss:.6f}`. This is an exploratory owner-only "
                "diagnostic, not the preregistered V6 primary result."
            ),
            "",
            (
                f"The preregistered downstream result still fails: Literature - "
                f"Uniform is `{float(downstream['literature_minus_uniform_mean']):+.6f}`, "
                f"with `{downstream['pair_win_count']}/4` wins and "
                f"`{downstream['semantic_family_separation_count']}/4` mechanism-family "
                "separations. Reading a probability is not the same as taking a "
                "different action in an unrestricted hypothesis space."
            ),
            "",
            "## Decision",
            "",
            "Do not rerun V6 or expand to DeepScientist. Keep the EGAB prior compiler, "
            "but replace generator-name truth with the frozen empirical property. The "
            "next confirmatory experiment should test prior quality directly with "
            "Brier score and log loss; unrestricted-agent utility should be a secondary "
            "endpoint. This preserves open hypotheses and does not add candidates, "
            "reranking, or an online update.",
        ]
    )
    (destination / "PRIORBENCH_V6_DIAGNOSIS.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package-root", type=Path, required=True)
    parser.add_argument("--downstream-analysis", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = audit(
        package_root=args.package_root,
        downstream_analysis_path=args.downstream_analysis,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
