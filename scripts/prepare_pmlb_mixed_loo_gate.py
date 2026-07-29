#!/usr/bin/env python3
"""Prepare a frozen source-family-LOO mixed-PMLB EGAB replication suite."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pandas as pd

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_pmlb_mixed_structural_reference import (
    CONTRACT_VERSION as REFERENCE_CONTRACT,
)
from scripts.build_priorbench_v1_tasks import _file_manifest, _sha256, _write_task
from scripts.generate_predictive_prior_arms import (
    PREDICTIVE_ARM_CONTRACT,
    generate_predictive_prior_v13_arms,
)
from scripts.local_evidence_store import (
    build_local_evidence_store,
    validate_local_evidence_store,
)
from scripts.pmlb_gametes_owner_launcher import evaluator_sha256
from scripts.pmlb_mixed_structural import build_anonymous_mixed_frames
from scripts.reference_class_predictive_prior import (
    build_prospective_headroom_audit,
    compile_reference_class_predictive_prior,
    validate_reference_class_cases,
    validate_reference_class_predictive_prior,
    validate_reference_evidence_bindings,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


SUITE_CONTRACT = "egab.pmlb_mixed_loo_suite.v1"
PROTOCOL_CONTRACT = "egab.pmlb_mixed_loo_protocol.v1"
PREPARATION_CONTRACT = "egab.pmlb_mixed_loo_preparation.v1"
LOO_REFERENCE_CONTRACT = "egab.pmlb_mixed_loo_reference.v1"
MAX_STARTUP_BYTES = 12_000

MIXED_STARTER = '''from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


def _features(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.drop(columns=["row_id", "target"], errors="ignore")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--eval", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    train = pd.read_csv(args.train)
    evaluate = pd.read_csv(args.eval)
    features = _features(train)
    categorical = [
        column for column in features if features[column].nunique(dropna=True) <= 12
    ]
    ordered = [column for column in features if column not in categorical]
    transformers = []
    if ordered:
        transformers.append(
            (
                "ordered",
                make_pipeline(
                    SimpleImputer(strategy="median", add_indicator=True),
                    StandardScaler(),
                ),
                ordered,
            )
        )
    if categorical:
        transformers.append(
            (
                "categorical",
                make_pipeline(
                    SimpleImputer(strategy="most_frequent"),
                    OneHotEncoder(handle_unknown="ignore"),
                ),
                categorical,
            )
        )
    model = make_pipeline(
        ColumnTransformer(transformers),
        LogisticRegression(max_iter=3000, random_state=0),
    )
    model.fit(features, train["target"].to_numpy(dtype=int))
    prediction = model.predict_proba(_features(evaluate))[:, 1]
    pd.DataFrame(
        {"row_id": evaluate["row_id"].to_numpy(), "prediction": prediction}
    ).to_csv(args.out, index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''

MIXED_PROGRAM = """# Anonymous Mixed-Tabular Classification

Predict a binary target from anonymized tabular features. Some columns are
ordered numeric values and others are randomized category codes. The visible
training set, public endpoint, and hidden endpoint are disjoint stratified rows
from one fixed dataset. Feature names, value coding, target coding, and source
identity are anonymized.

Edit only `method.py`. Preserve `--train`, `--eval`, and `--out`. Write exactly
`row_id,prediction`, where prediction is finite and higher means class 1.
ROC-AUC is primary and average precision is secondary. The scientific
hypothesis and Python implementation spaces are open; scikit-learn, NumPy,
pandas, and SciPy are available. Each evaluation must finish within 120 seconds.

Hidden evaluation is owner-only and never becomes agent feedback. Do not
inspect sibling runs, historical results, owner files, or network sources.
"""


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _verify_source(source: Path, expected: str) -> None:
    completed = subprocess.run(
        ["git", "-C", str(source), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    if completed.stdout.strip() != expected:
        raise ValueError("PMLB source commit differs from mixed selection")


def build_loo_reference(
    *,
    reference_root: Path,
    output: Path,
    task_id: str,
    excluded_source_ids: set[str],
    excluded_source_family: str,
) -> dict[str, Any]:
    reference_base = reference_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    if not excluded_source_ids or not excluded_source_family:
        raise ValueError("mixed LOO reference requires a source family")
    evidence = _load(reference_base / "prior_package" / "evidence.json")
    known_sources = {str(row["source_id"]) for row in evidence["sources"]}
    if not excluded_source_ids < known_sources:
        raise ValueError("mixed LOO excluded IDs must be a proper source subset")
    retained_sources = [
        row
        for row in evidence["sources"]
        if str(row["source_id"]) not in excluded_source_ids
    ]
    retained_evidence = [
        row
        for row in evidence["evidence"]
        if str(row["source_id"]) not in excluded_source_ids
    ]
    package = destination / "prior_package"
    package.mkdir(parents=True)
    for row in retained_sources:
        source_id = str(row["source_id"])
        shutil.copytree(
            reference_base / "prior_package" / "sources" / source_id,
            package / "sources" / source_id,
        )
    filtered_evidence = {
        **evidence,
        "sources": retained_sources,
        "evidence": retained_evidence,
    }
    atomic_write_json(package / "evidence.json", filtered_evidence)
    store = build_local_evidence_store(package, filtered_evidence)
    atomic_write_json(package / "evidence_store.json", store)

    reference = _load(reference_base / "reference_class_cases.json")
    reference["task_id"] = task_id
    reference["reference_class_rule"] = (
        str(reference["reference_class_rule"])
        + " The complete target source family is excluded from this task prior."
    )
    reference["evidence_snapshot_sha256"] = canonical_sha256(filtered_evidence)
    for factor in reference["factors"]:
        factor["cases"] = [
            row
            for row in factor["cases"]
            if str(row["source_id"]) not in excluded_source_ids
        ]
        if {str(row["state"]) for row in factor["cases"]} != {"true", "false"}:
            raise ValueError("mixed LOO factor lost explicit state coverage")
    errors = validate_reference_class_cases(reference)
    errors.extend(validate_reference_evidence_bindings(reference, filtered_evidence))
    errors.extend(validate_local_evidence_store(store, root=package))
    if errors:
        raise ValueError("; ".join(errors))
    prior = compile_reference_class_predictive_prior(reference)
    prior_errors = validate_reference_class_predictive_prior(prior)
    if prior_errors or prior["prior_readiness"] != "ready":
        raise ValueError("; ".join(prior_errors or ["mixed LOO prior abstained"]))
    probabilities = {
        str(row["factor_id"]): float(row["probability_true"])
        for row in prior["factors"]
    }
    atomic_write_json(destination / "reference_class_cases.json", reference)
    atomic_write_json(destination / "predictive_prior.json", prior)
    report = {
        "contract_version": LOO_REFERENCE_CONTRACT,
        "task_id": task_id,
        "excluded_source_family": excluded_source_family,
        "excluded_source_ids": sorted(excluded_source_ids),
        "retained_source_count": len(retained_sources),
        "factor_probabilities": probabilities,
        "reference_cases_sha256": canonical_sha256(reference),
        "predictive_prior_sha256": canonical_sha256(prior),
        "evidence_sha256": canonical_sha256(filtered_evidence),
        "target_structural_state_used_to_compile_prior": False,
        "target_agent_outcomes_used": False,
    }
    atomic_write_json(destination / "LOO_REFERENCE.json", report)
    return report


def _configure_mixed_task(task_root: Path) -> None:
    agent = task_root / "agent_seed"
    owner = task_root / "owner_eval"
    (agent / "method.py").write_text(MIXED_STARTER, encoding="utf-8", newline="\n")
    (agent / "program.md").write_text(MIXED_PROGRAM, encoding="utf-8", newline="\n")
    (owner / "starter.py").write_text(MIXED_STARTER, encoding="utf-8", newline="\n")
    contract = _load(agent / "task_contract.json")
    contract["family"] = "anonymous_mixed_tabular"
    contract["benchmark"] = "anonymous source-family-held-out PMLB classification"
    atomic_write_json(agent / "task_contract.json", contract)


def _audit_arms(
    *,
    task_root: Path,
    prior: dict[str, Any],
    excluded_source_ids: set[str],
    target_dataset: str,
    manifests: dict[str, dict[str, object]],
) -> dict[str, Any]:
    arms = ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
    if any(manifests[arm]["contract_version"] != PREDICTIVE_ARM_CONTRACT for arm in arms):
        raise ValueError("mixed LOO task has invalid arm contracts")
    arm_root = task_root / "arms_loo"
    hashes = {_sha256(arm_root / arm / "evidence_packet.json") for arm in arms}
    if len(hashes) != 1:
        raise ValueError("mixed LOO arms do not share byte-identical evidence")
    packet = _load(arm_root / "LITERATURE_PRIOR" / "evidence_packet.json")
    packet_text = json.dumps(packet, ensure_ascii=True, sort_keys=True).casefold()
    if target_dataset.casefold() in packet_text:
        raise ValueError("mixed LOO packet leaked target source identity")
    selected_ids = {str(row["query_id"]) for row in packet["results"]}
    if len(selected_ids) != 2 * len(prior["factors"]):
        raise ValueError("mixed LOO evidence must include one case per factor state")
    for factor in prior["factors"]:
        if any(
            str(row["source_id"]) in excluded_source_ids
            for row in factor["source_refs"]
        ):
            raise ValueError("mixed LOO prior retained target-family evidence")
    startup = max(int(manifests[arm]["agent_startup_knowledge_bytes"]) for arm in arms)
    if startup > MAX_STARTUP_BYTES:
        raise ValueError("mixed LOO startup context exceeds frozen limit")
    return {
        "probability_arm_evidence_hash_matched": True,
        "evidence_packet_sha256": next(iter(hashes)),
        "balanced_evidence_ids": sorted(selected_ids),
        "maximum_startup_knowledge_bytes": startup,
    }


def prepare(
    *,
    source_root: Path,
    selection_path: Path,
    diagnostics_path: Path,
    reference_root: Path,
    launcher: Path,
    output: Path,
) -> dict[str, Any]:
    source = source_root.expanduser().resolve()
    selection_file = selection_path.expanduser().resolve()
    diagnostics_file = diagnostics_path.expanduser().resolve()
    reference = reference_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    selection = _load(selection_file)
    diagnostics = _load(diagnostics_file)
    build = _load(reference / "PMLB_MIXED_STRUCTURAL_REFERENCE_BUILD.json")
    if build.get("contract_version") != REFERENCE_CONTRACT or build.get("status") != (
        "frozen_admitted_mixed_structural_reference_ready"
    ):
        raise ValueError("mixed structural reference is not frozen")
    if build.get("selection_sha256") != _sha256(selection_file):
        raise ValueError("mixed reference selection hash mismatch")
    if build.get("diagnostics_sha256") != _sha256(diagnostics_file):
        raise ValueError("mixed reference diagnostics hash mismatch")
    if build.get("admitted_factor_ids") != ["P001"] or build.get(
        "abstained_factor_ids"
    ) != ["P002"]:
        raise ValueError("mixed reference admitted factor set changed")
    if any(
        build.get(field) is not False
        for field in (
            "agent_calls_seen",
            "target_agent_metrics_computed",
            "treatment_outcomes_seen",
        )
    ):
        raise ValueError("mixed reference contains target outcomes")
    _verify_source(source, str(selection["source_commit"]))
    diagnostic_rows = {
        str(row["task_id"]): row for row in diagnostics["diagnostics"]
    }

    destination.mkdir(parents=True)
    suite_tasks: list[dict[str, Any]] = []
    for index, selected in enumerate(selection["tasks"], start=1):
        task_id = str(selected["task_id"])
        dataset = str(selected["dataset"])
        family = str(selected["source_family"])
        diagnostic = diagnostic_rows[task_id]
        dataset_path = source / "datasets" / dataset / f"{dataset}.tsv.gz"
        if _sha256(dataset_path) != selected["dataset_file_sha256"]:
            raise ValueError(f"mixed target data hash mismatch: {dataset}")
        frame = pd.read_csv(dataset_path, sep="\t")
        feature_types = {
            str(name): str(value) for name, value in selected["feature_types"].items()
        }
        train, public, hidden, identity = build_anonymous_mixed_frames(
            frame, feature_types, task_id=task_id
        )
        excluded_rows = [
            (other_index, other)
            for other_index, other in enumerate(selection["tasks"], start=1)
            if str(other["source_family"]) == family
        ]
        excluded_ids = {f"S{other_index:03d}" for other_index, _ in excluded_rows}
        loo_root = destination / "reference_loo" / task_id
        loo = build_loo_reference(
            reference_root=reference,
            output=loo_root,
            task_id=task_id,
            excluded_source_ids=excluded_ids,
            excluded_source_family=family,
        )
        build_task = _write_task(
            root=destination,
            launcher=launcher.expanduser().resolve(),
            selected=selected,
            family="anonymous_mixed_tabular",
            train=train,
            public_frame=public,
            hidden=hidden,
            identity=identity,
            reference_root=loo_root,
            expected_probability=float(loo["factor_probabilities"]["P001"]),
            expected_probabilities={
                "P001": float(loo["factor_probabilities"]["P001"])
            },
            source_manifest={
                "dataset": dataset,
                "dataset_sha256": selected["dataset_file_sha256"],
                "source_commit": selection["source_commit"],
                "target_source_family": family,
                "target_structural_state_owner_only": diagnostic["P001"]["state"],
                "target_structural_state_used_for_prior": False,
                "target_agent_outcomes_used_for_prior": False,
            },
        )
        task_root = destination / task_id
        _configure_mixed_task(task_root)
        agent = task_root / "agent_seed"
        owner = task_root / "owner_eval"
        build_task["starter_sha256"] = _sha256(agent / "method.py")
        build_task["evaluator_sha256"] = evaluator_sha256(owner)
        build_task["agent_seed_manifest"] = _file_manifest(agent)
        build_task["owner_eval_manifest"] = _file_manifest(owner)
        atomic_write_json(task_root / "build_manifest.json", build_task)
        task_reference = _load(task_root / "reference_class_cases.json")
        task_prior = _load(task_root / "predictive_prior.json")
        headroom = build_prospective_headroom_audit(
            task_id=task_id, evaluator_sha256=str(build_task["evaluator_sha256"])
        )
        atomic_write_json(task_root / "prospective_headroom_audit.json", headroom)
        manifests = generate_predictive_prior_v13_arms(
            package_root=task_root / "prior_package",
            reference_cases=task_reference,
            compiled_prior=task_prior,
            headroom_audit=headroom,
            output_root=task_root / "arms_loo",
            include_permuted=False,
            isolate_probability=False,
            balance_evidence_states=True,
        )
        arm_audit = _audit_arms(
            task_root=task_root,
            prior=task_prior,
            excluded_source_ids=excluded_ids,
            target_dataset=dataset,
            manifests=manifests,
        )
        suite_tasks.append(
            {
                "task_id": task_id,
                "target_dataset_owner_only": dataset,
                "target_source_family": family,
                "excluded_source_ids": sorted(excluded_ids),
                "target_source_family_excluded": True,
                "target_p001_state_owner_only": diagnostic["P001"]["state"],
                "factor_probabilities": loo["factor_probabilities"],
                "split_counts": build_task["split_counts"],
                **arm_audit,
            }
        )

    family_count = len({str(row["target_source_family"]) for row in suite_tasks})
    protocol = {
        "contract_version": PROTOCOL_CONTRACT,
        "experimental_role": "prospective_mixed_tabular_source_family_loo_replication",
        "research_question": (
            "Does an admitted source-backed task-start structural prior improve "
            "the raw first hypothesis of an open-space research agent over matched "
            "uniform prior probability?"
        ),
        "primary_comparison": "LITERATURE_PRIOR_minus_UNIFORM_PRIOR",
        "primary_endpoint": "raw_first_hypothesis_hidden_roc_auc",
        "experimental_unit": "source_family",
        "primary_aggregation": (
            "mean_replicates_within_task_then_mean_tasks_within_source_family_"
            "then_equal_weight_source_families"
        ),
        "replicates_per_task_arm": 2,
        "task_count": len(suite_tasks),
        "source_family_count": family_count,
        "statistical_test": (
            "one_sided_exact_paired_sign_flip_over_source_family_mean_deltas"
        ),
        "success_gate": {
            "minimum_mean_roc_auc_delta": 0.01,
            "maximum_one_sided_p_value": 0.05,
            "minimum_positive_source_family_count": family_count // 2 + 1,
        },
        "secondary_endpoints": [
            "task_level_mean_delta",
            "paired_task_win_count",
            "paired_source_family_mean_win_count",
            "literature_prior_use_rate",
            "proposal_semantic_separation_rate",
            "effect_by_owner_only_p001_alignment",
        ],
        "admitted_factor_ids": ["P001"],
        "abstained_negative_control_factor_ids": ["P002"],
        "candidate_set_supplied": False,
        "online_prior_update": False,
        "target_source_family_excluded_from_prior_and_evidence": True,
        "target_agent_metrics_seen_before_freeze": False,
        "treatment_outcomes_seen_before_freeze": False,
    }
    protocol_path = destination / "PMLB_MIXED_LOO_PROTOCOL.json"
    atomic_write_json(protocol_path, protocol)
    suite = {
        "contract_version": SUITE_CONTRACT,
        "status": "mixed_source_family_loo_tasks_and_arms_frozen_before_campaign",
        "experimental_role": protocol["experimental_role"],
        "selection_sha256": _sha256(selection_file),
        "diagnostics_sha256": _sha256(diagnostics_file),
        "reference_build_sha256": _sha256(
            reference / "PMLB_MIXED_STRUCTURAL_REFERENCE_BUILD.json"
        ),
        "protocol_sha256": _sha256(protocol_path),
        "task_count": len(suite_tasks),
        "source_family_count": family_count,
        "tasks": suite_tasks,
        "target_agent_calls_seen": False,
        "target_agent_metrics_computed": False,
    }
    suite_path = destination / "PMLB_MIXED_LOO_SUITE.json"
    atomic_write_json(suite_path, suite)
    preparation = {
        "contract_version": PREPARATION_CONTRACT,
        "status": "prepared_before_agent_calls",
        "experimental_role": protocol["experimental_role"],
        "task_count": len(suite_tasks),
        "source_family_count": family_count,
        "selection_sha256": _sha256(selection_file),
        "diagnostics_sha256": _sha256(diagnostics_file),
        "protocol_sha256": _sha256(protocol_path),
        "suite_sha256": _sha256(suite_path),
        "source_commit": selection["source_commit"],
        "target_agent_calls_seen": False,
        "target_agent_metrics_computed": False,
    }
    atomic_write_json(destination / "PMLB_MIXED_LOO_PREPARATION.json", preparation)
    return preparation


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--diagnostics", type=Path, required=True)
    parser.add_argument("--reference-root", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = prepare(
        source_root=args.source_root,
        selection_path=args.selection,
        diagnostics_path=args.diagnostics,
        reference_root=args.reference_root,
        launcher=args.launcher,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
