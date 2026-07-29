#!/usr/bin/env python3
"""Freeze a source-matched PMLB leave-one-source-group-out EGAB suite."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_priorbench_v1_tasks import _file_manifest, _sha256, _write_task
from scripts.build_structural_pmlb_reference import BUILD_CONTRACT as REFERENCE_CONTRACT
from scripts.generate_predictive_prior_arms import (
    PREDICTIVE_ARM_CONTRACT,
    generate_predictive_prior_v13_arms,
)
from scripts.local_evidence_store import (
    build_local_evidence_store,
    validate_local_evidence_store,
)
from scripts.reference_class_predictive_prior import (
    build_prospective_headroom_audit,
    compile_reference_class_predictive_prior,
    validate_reference_class_cases,
    validate_reference_class_predictive_prior,
    validate_reference_evidence_bindings,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


SELECTION_CONTRACT = "egab.pmlb_structural_loo_selection.v1"
SUITE_CONTRACT = "egab.pmlb_structural_loo_suite.v1"
PROTOCOL_CONTRACT = "egab.pmlb_structural_loo_protocol.v1"
PREPARATION_CONTRACT = "egab.pmlb_structural_loo_preparation.v1"
LOO_REFERENCE_CONTRACT = "egab.pmlb_structural_loo_reference.v1"
NAMESPACE = "pmlb-structural-loo-20260728"
TRAIN_ROWS = 96
PUBLIC_ROWS = 128
MAX_STARTUP_BYTES = 12_000


DISCRETE_PROGRAM = """# Anonymous Discrete Classification

Predict a binary target from anonymized discrete features. The visible training
set, public endpoint, and hidden endpoint are disjoint stratified rows from one
fixed dataset. Feature names, category codes, target coding, and source identity
are anonymized.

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


def _seed(*parts: str) -> int:
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") % (2**31)


def _verify_source_commit(source: Path, expected: str) -> None:
    completed = subprocess.run(
        ["git", "-C", str(source), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    if completed.stdout.strip() != expected:
        raise ValueError("PMLB source commit differs from the structural reference")


def _ordered_values(series: pd.Series) -> list[Any]:
    values = series.drop_duplicates().tolist()
    return sorted(values, key=lambda value: (type(value).__name__, repr(value)))


def _category_token(value: Any) -> str:
    if pd.isna(value):
        return "missing:"
    value_type = type(value)
    return f"{value_type.__module__}.{value_type.__qualname__}:{value!r}"


def build_target_frames(
    frame: pd.DataFrame, *, task_id: str
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Create deterministic disjoint anonymous n=96/public/hidden splits."""
    if "target" not in frame or frame["target"].isna().any():
        raise ValueError("PMLB LOO target labels must be complete")
    feature_names = [str(column) for column in frame if column != "target"]
    if not 5 <= len(feature_names) <= 20:
        raise ValueError("PMLB LOO target must have 5 to 20 features")
    labels = _ordered_values(frame["target"])
    if len(labels) != 2:
        raise ValueError("PMLB LOO target must be binary")
    if len(frame) < TRAIN_ROWS + PUBLIC_ROWS + 32:
        raise ValueError("PMLB LOO target does not have enough disjoint rows")

    target_flip = _seed(NAMESPACE, task_id, "target-code") % 2
    target_mapping = {
        value: int(index ^ target_flip) for index, value in enumerate(labels)
    }
    encoded_target = frame["target"].map(target_mapping).to_numpy(dtype=int)
    indices = np.arange(len(frame))
    train_indices, remainder = train_test_split(
        indices,
        train_size=TRAIN_ROWS,
        stratify=encoded_target,
        random_state=_seed(NAMESPACE, task_id, "train-split"),
    )
    public_indices, hidden_indices = train_test_split(
        remainder,
        train_size=PUBLIC_ROWS,
        stratify=encoded_target[remainder],
        random_state=_seed(NAMESPACE, task_id, "public-split"),
    )

    obfuscator = np.random.default_rng(_seed(NAMESPACE, task_id, "features"))
    source_order = [
        feature_names[index] for index in obfuscator.permutation(len(feature_names))
    ]
    encoded = pd.DataFrame(index=frame.index)
    category_mappings: dict[str, dict[str, int]] = {}
    for output_index, source_name in enumerate(source_order):
        tokens = frame[source_name].map(_category_token)
        values = _ordered_values(tokens)
        codes = obfuscator.permutation(len(values)).tolist()
        mapping = {value: int(code) for value, code in zip(values, codes, strict=True)}
        encoded[f"f{output_index:03d}"] = tokens.map(mapping).astype(int)
        category_mappings[f"f{output_index:03d}"] = {
            value: mapping[value] for value in values
        }

    def project(split: str, split_indices: np.ndarray) -> pd.DataFrame:
        projected = encoded.iloc[split_indices].reset_index(drop=True)
        prefix = {"train": "tr", "public": "pu", "hidden": "hi"}[split]
        projected.insert(
            0,
            "row_id",
            [f"{prefix}{index:06d}" for index in range(len(split_indices))],
        )
        projected["target"] = encoded_target[split_indices]
        if set(projected["target"]) != {0, 1}:
            raise ValueError(f"PMLB LOO split lacks both classes: {task_id}/{split}")
        return projected

    identity = {
        "feature_mapping": {
            f"f{index:03d}": source_name
            for index, source_name in enumerate(source_order)
        },
        "category_mappings": category_mappings,
        "target_mapping": {repr(key): value for key, value in target_mapping.items()},
        "split_source_indices": {
            "train": [int(value) for value in train_indices],
            "public": [int(value) for value in public_indices],
            "hidden": [int(value) for value in hidden_indices],
        },
    }
    return (
        project("train", train_indices),
        project("public", public_indices),
        project("hidden", hidden_indices),
        identity,
    )


def build_loo_reference(
    *,
    reference_root: Path,
    output: Path,
    task_id: str,
    excluded_source_ids: set[str],
    excluded_source_group: str,
) -> dict[str, Any]:
    """Compile one task prior after removing an entire source group."""
    reference_base = reference_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    if not excluded_source_ids or not excluded_source_group:
        raise ValueError("LOO reference requires a non-empty excluded source group")
    evidence = _load(reference_base / "prior_package" / "evidence.json")
    known_sources = {str(row["source_id"]) for row in evidence["sources"]}
    if not excluded_source_ids < known_sources:
        raise ValueError("LOO excluded source IDs must be a proper source subset")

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
    reference["target_context"] = {
        "benchmark": "anonymous source-group-held-out PMLB classification",
        "task_type": "binary_classification",
        "feature_value_type": "discrete",
        "train_size": TRAIN_ROWS,
    }
    reference["reference_class_rule"] = (
        str(reference["reference_class_rule"])
        + " The target source group is excluded from every factor and evidence artifact."
    )
    reference["evidence_snapshot_sha256"] = canonical_sha256(filtered_evidence)
    for factor in reference["factors"]:
        factor["cases"] = [
            row
            for row in factor["cases"]
            if str(row["source_id"]) not in excluded_source_ids
        ]
        if {str(row["state"]) for row in factor["cases"]} != {"true", "false"}:
            raise ValueError("LOO factor must retain explicit cases for both states")
    errors = validate_reference_class_cases(reference)
    errors.extend(validate_reference_evidence_bindings(reference, filtered_evidence))
    errors.extend(validate_local_evidence_store(store, root=package))
    if errors:
        raise ValueError("; ".join(errors))
    prior = compile_reference_class_predictive_prior(reference)
    prior_errors = validate_reference_class_predictive_prior(prior)
    if prior_errors or prior["prior_readiness"] != "ready":
        raise ValueError("; ".join(prior_errors or ["LOO prior is not informative"]))
    probabilities = {
        str(row["factor_id"]): float(row["probability_true"])
        for row in prior["factors"]
    }
    atomic_write_json(destination / "reference_class_cases.json", reference)
    atomic_write_json(destination / "predictive_prior.json", prior)
    report = {
        "contract_version": LOO_REFERENCE_CONTRACT,
        "task_id": task_id,
        "excluded_source_group": excluded_source_group,
        "excluded_source_ids": sorted(excluded_source_ids),
        "retained_source_count": len(retained_sources),
        "factor_probabilities": probabilities,
        "reference_cases_sha256": canonical_sha256(reference),
        "predictive_prior_sha256": canonical_sha256(prior),
        "evidence_sha256": canonical_sha256(filtered_evidence),
        "target_outcomes_used_to_select_or_compile_prior": False,
    }
    atomic_write_json(destination / "LOO_REFERENCE.json", report)
    return report


def _validate_reference_root(
    reference_root: Path,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    build = _load(reference_root / "STRUCTURAL_REFERENCE_BUILD.json")
    reference = _load(reference_root / "reference_class_cases.json")
    prior = _load(reference_root / "predictive_prior.json")
    if build.get("contract_version") != REFERENCE_CONTRACT or build.get("status") != (
        "frozen_structural_reference_ready_before_new_target_tasks"
    ):
        raise ValueError("invalid structural reference build")
    if any(
        build.get(field) is not False
        for field in (
            "target_agent_calls_seen",
            "target_outcomes_seen",
            "treatment_outcomes_seen",
        )
    ):
        raise ValueError("structural reference is not prospectively frozen")
    errors = [
        *validate_reference_class_cases(reference),
        *validate_reference_class_predictive_prior(prior),
    ]
    if errors:
        raise ValueError("; ".join(errors))
    if build.get("reference_class_cases_sha256") != canonical_sha256(reference):
        raise ValueError("structural reference hash mismatch")
    if build.get("predictive_prior_sha256") != canonical_sha256(prior):
        raise ValueError("structural prior hash mismatch")
    diagnostics = build.get("diagnostics")
    if not isinstance(diagnostics, list) or not diagnostics:
        raise ValueError("structural build has no source diagnostics")
    required = {
        "base_case_id",
        "dataset",
        "dataset_sha256",
        "source_id",
        "source_group",
    }
    if any(
        not isinstance(row, dict) or not required <= set(row) for row in diagnostics
    ):
        raise ValueError("structural diagnostics lack LOO source identities")
    if len({str(row["dataset"]) for row in diagnostics}) != len(diagnostics):
        raise ValueError("structural diagnostics contain duplicate datasets")
    return build, sorted(diagnostics, key=lambda row: str(row["dataset"]).casefold())


def _write_agent_context(task_root: Path, *, feature_count: int) -> None:
    agent = task_root / "agent_seed"
    contract = _load(agent / "task_contract.json")
    contract["family"] = "anonymous_discrete"
    contract["benchmark"] = "anonymous source-group-held-out PMLB classification"
    contract["public_task_context"] = {
        "task_type": "binary_classification",
        "feature_value_type": "discrete",
        "feature_count": feature_count,
        "train_size": TRAIN_ROWS,
    }
    atomic_write_json(agent / "task_contract.json", contract)
    (agent / "program.md").write_text(DISCRETE_PROGRAM, encoding="utf-8", newline="\n")


def _audit_task_arms(
    *,
    task_root: Path,
    prior: dict[str, Any],
    excluded_source_ids: set[str],
    target_dataset: str,
    manifests: dict[str, dict[str, object]],
) -> dict[str, Any]:
    arms = ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
    if any(
        manifests[arm]["contract_version"] != PREDICTIVE_ARM_CONTRACT for arm in arms
    ):
        raise ValueError("LOO task does not use complete predictive arm contracts")
    arm_root = task_root / "arms_loo"
    hashes = {_sha256(arm_root / arm / "evidence_packet.json") for arm in arms}
    if len(hashes) != 1:
        raise ValueError("LOO probability arms do not share identical evidence")
    packet = _load(arm_root / "LITERATURE_PRIOR" / "evidence_packet.json")
    packet_text = json.dumps(packet, ensure_ascii=True, sort_keys=True).casefold()
    if target_dataset.casefold() in packet_text:
        raise ValueError("LOO packet leaked the target dataset source")
    selected_ids = {str(row["query_id"]) for row in packet["results"]}
    if len(selected_ids) != 2 * len(prior["factors"]):
        raise ValueError("LOO packet must contain one excerpt per factor state")
    for factor in prior["factors"]:
        if any(
            str(row["source_id"]) in excluded_source_ids
            for row in factor["source_refs"]
        ):
            raise ValueError("LOO prior retained an excluded source")
        for state in ("true", "false"):
            state_ids = {
                str(row["evidence_id"])
                for row in factor["source_refs"]
                if row["state"] == state
            }
            if len(selected_ids & state_ids) != 1:
                raise ValueError("LOO packet state coverage mismatch")
    startup = max(int(manifests[arm]["agent_startup_knowledge_bytes"]) for arm in arms)
    if startup > MAX_STARTUP_BYTES:
        raise ValueError("LOO startup knowledge exceeds the frozen limit")
    return {
        "probability_arm_evidence_hash_matched": True,
        "evidence_packet_sha256": next(iter(hashes)),
        "balanced_evidence_ids": sorted(selected_ids),
        "maximum_startup_knowledge_bytes": startup,
    }


def prepare(
    *, source_root: Path, reference_root: Path, launcher: Path, output: Path
) -> dict[str, Any]:
    source = source_root.expanduser().resolve()
    reference = reference_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    build, diagnostics = _validate_reference_root(reference)
    source_commit = str(build["source_commit"])
    _verify_source_commit(source, source_commit)

    destination.mkdir(parents=True)
    groups = sorted({str(row["source_group"]) for row in diagnostics})
    selected = []
    for index, row in enumerate(diagnostics, start=1):
        selected.append(
            {
                "task_id": f"priorbench-pmlb-loo-{index:02d}-v1",
                "dataset": str(row["dataset"]),
                "target_source_id": str(row["source_id"]),
                "target_source_group": str(row["source_group"]),
                "selection_key": hashlib.sha256(
                    f"{NAMESPACE}|{row['dataset']}|{source_commit}".encode("utf-8")
                ).hexdigest(),
            }
        )
    selection = {
        "contract_version": SELECTION_CONTRACT,
        "status": "all_reference_cases_frozen_as_targets_before_agent_calls",
        "namespace": NAMESPACE,
        "selection_rule": "Use every frozen structural reference dataset once; no outcome filtering.",
        "task_count": len(selected),
        "source_group_count": len(groups),
        "source_groups": groups,
        "tasks": selected,
        "target_states_used_for_selection": False,
        "target_metrics_seen": False,
        "treatment_outcomes_seen": False,
    }
    selection_path = destination / "PMLB_STRUCTURAL_LOO_SELECTION.json"
    atomic_write_json(selection_path, selection)

    suite_tasks: list[dict[str, Any]] = []
    for selected_row in selected:
        dataset = str(selected_row["dataset"])
        task_id = str(selected_row["task_id"])
        target_group = str(selected_row["target_source_group"])
        dataset_path = source / "datasets" / dataset / f"{dataset}.tsv.gz"
        diagnostic = next(row for row in diagnostics if str(row["dataset"]) == dataset)
        if _sha256(dataset_path) != diagnostic["dataset_sha256"]:
            raise ValueError(f"PMLB target dataset hash mismatch: {dataset}")
        frame = pd.read_csv(dataset_path, sep="\t")
        train, public, hidden, identity = build_target_frames(frame, task_id=task_id)
        excluded_rows = [
            row for row in diagnostics if str(row["source_group"]) == target_group
        ]
        excluded_ids = {str(row["source_id"]) for row in excluded_rows}
        loo_root = destination / "reference_loo" / task_id
        loo = build_loo_reference(
            reference_root=reference,
            output=loo_root,
            task_id=task_id,
            excluded_source_ids=excluded_ids,
            excluded_source_group=target_group,
        )
        build_task = _write_task(
            root=destination,
            launcher=launcher.expanduser().resolve(),
            selected=selected_row,
            family="anonymous_discrete",
            train=train,
            public_frame=public,
            hidden=hidden,
            identity=identity,
            reference_root=loo_root,
            expected_probability=float(loo["factor_probabilities"]["P001"]),
            expected_probabilities={
                key: float(value) for key, value in loo["factor_probabilities"].items()
            },
            source_manifest={
                "dataset": dataset,
                "dataset_sha256": diagnostic["dataset_sha256"],
                "source_commit": source_commit,
                "target_source_id": selected_row["target_source_id"],
                "target_source_group": target_group,
                "target_outcomes_used_for_prior": False,
            },
        )
        task_root = destination / task_id
        _write_agent_context(task_root, feature_count=len(frame.columns) - 1)
        agent = task_root / "agent_seed"
        build_task["agent_seed_manifest"] = _file_manifest(agent)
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
        arm_audit = _audit_task_arms(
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
                "target_source_id": selected_row["target_source_id"],
                "target_source_group": target_group,
                "excluded_source_ids": sorted(excluded_ids),
                "target_source_group_excluded": True,
                "factor_probabilities": loo["factor_probabilities"],
                "split_counts": build_task["split_counts"],
                **arm_audit,
            }
        )

    protocol = {
        "contract_version": PROTOCOL_CONTRACT,
        "experimental_role": "source_matched_cross_source_group_main_gate",
        "research_question": (
            "Does a source-backed task-start structural prior improve the first "
            "hypothesis of an open-space research agent over matched uniform marginals?"
        ),
        "primary_comparison": "LITERATURE_PRIOR_minus_UNIFORM_PRIOR",
        "primary_endpoint": "raw_first_hypothesis_hidden_roc_auc",
        "experimental_unit": "source_group",
        "primary_aggregation": (
            "mean_replicates_within_task_then_mean_tasks_within_source_group_"
            "then_equal_weight_source_groups"
        ),
        "replicates_per_task_arm": 2,
        "task_count": len(suite_tasks),
        "source_group_count": len(groups),
        "statistical_test": (
            "one_sided_exact_paired_sign_flip_over_source_group_mean_deltas"
        ),
        "success_gate": {
            "minimum_mean_roc_auc_delta": 0.01,
            "maximum_one_sided_p_value": 0.05,
            "minimum_positive_source_group_count": max(1, len(groups) // 2 + 1),
        },
        "secondary_endpoints": [
            "task_level_mean_delta",
            "paired_task_win_count",
            "paired_source_group_mean_win_count",
            "literature_prior_use_rate",
            "proposal_semantic_separation_rate",
        ],
        "candidate_set_supplied": False,
        "online_prior_update": False,
        "target_source_group_excluded_from_prior_and_evidence": True,
        "target_metrics_seen_before_freeze": False,
        "treatment_outcomes_seen_before_freeze": False,
    }
    protocol_path = destination / "PMLB_STRUCTURAL_LOO_PROTOCOL.json"
    atomic_write_json(protocol_path, protocol)
    suite = {
        "contract_version": SUITE_CONTRACT,
        "status": "source_group_loo_tasks_and_arms_frozen_before_campaign",
        "experimental_role": protocol["experimental_role"],
        "selection_sha256": _sha256(selection_path),
        "protocol_sha256": _sha256(protocol_path),
        "task_count": len(suite_tasks),
        "source_group_count": len(groups),
        "tasks": suite_tasks,
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
    }
    suite_path = destination / "PMLB_STRUCTURAL_LOO_SUITE.json"
    atomic_write_json(suite_path, suite)
    preparation = {
        "contract_version": PREPARATION_CONTRACT,
        "status": "prepared_before_baseline_scoring_or_agent_calls",
        "experimental_role": protocol["experimental_role"],
        "task_count": len(suite_tasks),
        "source_group_count": len(groups),
        "selection_sha256": _sha256(selection_path),
        "protocol_sha256": _sha256(protocol_path),
        "suite_sha256": _sha256(suite_path),
        "structural_reference_build_sha256": _sha256(
            reference / "STRUCTURAL_REFERENCE_BUILD.json"
        ),
        "source_commit": source_commit,
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
    }
    atomic_write_json(destination / "PMLB_STRUCTURAL_LOO_PREPARATION.json", preparation)
    return preparation


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--reference-root", type=Path, required=True)
    parser.add_argument("--launcher", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = prepare(
        source_root=args.source_root,
        reference_root=args.reference_root,
        launcher=args.launcher,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
