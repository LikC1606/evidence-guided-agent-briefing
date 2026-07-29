from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.egab_v15 import V15_LIKELIHOOD_CALIBRATION_CONTRACT
from scripts.generate_bayesian_prior_arms import (
    V5_ARMS,
    V6_ARM_CONTRACT,
    generate_bayesian_prior_arms,
    validate_bayesian_prior_arm_manifest,
)
from scripts.local_evidence_store import build_local_evidence_store
from scripts.priorbench_v5_bayes import (
    build_visible_observations,
    condition_shared_likelihood,
    make_structure_property_prior,
)
from scripts.reference_class_predictive_prior import (
    REFERENCE_CASES_CONTRACT,
    compile_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json
from scripts.run_fixed_prior_agent_round import _bundle_inputs


def _fixture(tmp_path: Path) -> tuple[Path, dict[str, object], dict[str, object]]:
    package = tmp_path / "package"
    sources = []
    evidence_rows = []
    states = ("true",) * 10 + ("false",) * 3
    cases = []
    for index, state in enumerate(states, start=1):
        source_id = f"S{index:03d}"
        evidence_id = f"E{index:03d}"
        text = f"Frozen reference result {index}: {state}."
        root = package / "sources" / source_id
        root.mkdir(parents=True)
        parsed = root / "parsed.md"
        parsed.write_text(text + "\n", encoding="utf-8")
        source = {
            "source_id": source_id,
            "status": "retained",
            "artifact": "parsed.md",
            "sha256": hashlib.sha256(parsed.read_bytes()).hexdigest(),
            "acquisition_kind": "page",
        }
        sources.append(source)
        evidence_rows.append(
            {
                "evidence_id": evidence_id,
                "source_id": source_id,
                "evidence_kind": "fact",
                "claim": text,
                "quote": text,
                "locator": {
                    "artifact": "parsed.md",
                    "character_start": 0,
                    "character_end": len(text),
                },
                "task_relation": "Matched reference case.",
                "route_implication": "No method is prescribed.",
                "limitations": [],
                "confidence": "high",
                "review_status": "accepted",
            }
        )
        cases.append(
            {
                "case_id": f"C{index:03d}",
                "state": state,
                "source_id": source_id,
                "evidence_id": evidence_id,
                "context_match": True,
                "explicit_support": True,
                "locator": {"artifact": "parsed.md", "case": index},
            }
        )
    evidence = {
        "contract_version": "egab.task_prior_evidence.v1",
        "sources": sources,
        "evidence": evidence_rows,
    }
    atomic_write_json(package / "evidence.json", evidence)
    atomic_write_json(
        package / "evidence_store.json", build_local_evidence_store(package, evidence)
    )
    reference = {
        "contract_version": REFERENCE_CASES_CONTRACT,
        "task_id": "pb5-fixture",
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "target_context": {"train_rows": 96},
        "reference_class_rule": "Same frozen n=96 regime.",
        "factors": [
            {
                "factor_id": "P001",
                "factor_type": "mechanism",
                "question": "Is bounded joint structure learnable?",
                "state_true": "Joint structure is learnable.",
                "state_false": "Additive scoring remains competitive.",
                "observable_if_true": "A bounded joint probe gains AUC.",
                "observable_if_false": "The same probe does not gain AUC.",
                "scope_conditions": ["Binary classification with 96 labels."],
                "cases": cases,
            }
        ],
    }
    return package, reference, compile_reference_class_predictive_prior(reference)


def test_shared_likelihood_updates_beta_11_4_and_beta_1_1(tmp_path: Path) -> None:
    package, reference, literature_base = _fixture(tmp_path)
    calibration = {
        "contract_version": V15_LIKELIHOOD_CALIBRATION_CONTRACT,
        "calibration_id": "pb5-fixture-calibration",
        "frozen_before_target_profile": True,
        "target_profile_seen": False,
        "target_outcomes_seen": False,
        "treatment_outcomes_seen": False,
        "entries": [
            {
                "calibration_entry_id": "CAL-P001",
                "factor_id": "P001",
                "likelihood_model": "beta_binomial_binary_signal",
                "signal_definition": {
                    "profile_field": "factor_signals.P001.signal_present",
                    "operator": "equals",
                    "reference_value": True,
                },
                "cases": [
                    {
                        "case_id": f"K{index:03d}",
                        "source_family": f"family-{index:03d}",
                        "state": "true" if index <= 10 else "false",
                        "signal_present": index <= 5,
                    }
                    for index in range(1, 14)
                ],
            }
        ],
    }
    profile = {
        "factor_signals": {"P001": {"signal_present": True}},
    }
    atomic_write_json(tmp_path / "likelihood_calibration.json", calibration)
    atomic_write_json(tmp_path / "public_profile.json", profile)
    observations = build_visible_observations(
        task_id="pb5-fixture",
        profile_path=tmp_path / "public_profile.json",
        calibration_path=tmp_path / "likelihood_calibration.json",
    )
    literature, uniform, audit = condition_shared_likelihood(
        literature_base_prior=literature_base,
        observations=observations,
        task_root=tmp_path,
    )

    assert audit["same_likelihood_across_probability_arms"] is True
    assert audit["factors"][0]["likelihood_ratio"] == pytest.approx(2.5)
    assert literature["factors"][0]["probability_true"] == pytest.approx(55 / 63)
    assert uniform["factors"][0]["probability_true"] == pytest.approx(5 / 7)

    manifests = generate_bayesian_prior_arms(
        package_root=package,
        reference_cases=reference,
        literature_posterior=literature,
        uniform_posterior=uniform,
        bayesian_update_audit=audit,
        output_root=tmp_path / "arms",
    )
    assert tuple(manifests) == V5_ARMS
    assert all(
        validate_bayesian_prior_arm_manifest(manifest) == []
        for manifest in manifests.values()
    )
    cards = {
        arm: json.loads(
            (tmp_path / "arms" / arm / "task_start_prior.json").read_text()
        )
        for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
    }
    assert cards["UNIFORM_PRIOR"]["probability_mode"] == "uniform_posterior"
    assert cards["LITERATURE_PRIOR"]["probability_mode"] == "literature_posterior"
    assert cards["UNIFORM_PRIOR"]["factor_text_sha256"] == cards[
        "LITERATURE_PRIOR"
    ]["factor_text_sha256"]


def test_isolated_probability_arms_do_not_receive_result_bearing_evidence(
    tmp_path: Path,
) -> None:
    package, reference, literature_base = _fixture(tmp_path)
    neutral_base = make_structure_property_prior(literature_base)
    calibration = {
        "contract_version": V15_LIKELIHOOD_CALIBRATION_CONTRACT,
        "calibration_id": "pb6-fixture-calibration",
        "frozen_before_target_profile": True,
        "target_profile_seen": False,
        "target_outcomes_seen": False,
        "treatment_outcomes_seen": False,
        "entries": [
            {
                "calibration_entry_id": "CAL-P001",
                "factor_id": "P001",
                "likelihood_model": "beta_binomial_binary_signal",
                "signal_definition": {
                    "profile_field": "factor_signals.P001.signal_present",
                    "operator": "equals",
                    "reference_value": True,
                },
                "cases": [
                    {
                        "case_id": f"K{index:03d}",
                        "source_family": f"family-{index:03d}",
                        "state": "true" if index <= 10 else "false",
                        "signal_present": index <= 5,
                    }
                    for index in range(1, 14)
                ],
            }
        ],
    }
    atomic_write_json(tmp_path / "likelihood_calibration.json", calibration)
    atomic_write_json(
        tmp_path / "public_profile.json",
        {"factor_signals": {"P001": {"signal_present": False}}},
    )
    observations = build_visible_observations(
        task_id="pb5-fixture",
        profile_path=tmp_path / "public_profile.json",
        calibration_path=tmp_path / "likelihood_calibration.json",
    )
    literature, uniform, audit = condition_shared_likelihood(
        literature_base_prior=neutral_base,
        observations=observations,
        task_root=tmp_path,
    )
    output = tmp_path / "isolated-arms"
    manifests = generate_bayesian_prior_arms(
        package_root=package,
        reference_cases=reference,
        literature_posterior=literature,
        uniform_posterior=uniform,
        bayesian_update_audit=audit,
        output_root=output,
        isolate_probability=True,
    )

    assert all(row["contract_version"] == V6_ARM_CONTRACT for row in manifests.values())
    assert all(validate_bayesian_prior_arm_manifest(row) == [] for row in manifests.values())
    assert (output / "EVIDENCE_ONLY" / "evidence_packet.json").is_file()
    for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR"):
        assert not (output / arm / "evidence_packet.json").exists()
        card = json.loads((output / arm / "task_start_prior.json").read_text())
        factor = card["factors"][0]
        assert factor["factor_type"] == "property"
        rendered = " ".join(
            str(factor[field])
            for field in (
                "question",
                "state_true",
                "state_false",
                "observable_if_true",
                "observable_if_false",
            )
        ).lower()
        assert not {"tree", "logistic", "probe", "interaction"}.intersection(
            rendered.split()
        )

    literature_packet, literature_card = _bundle_inputs(
        SimpleNamespace(
            treatment_bundle=output / "LITERATURE_PRIOR",
            arm="LITERATURE_PRIOR",
            task_id="pb5-fixture",
        )
    )[1:]
    evidence_packet, evidence_card = _bundle_inputs(
        SimpleNamespace(
            treatment_bundle=output / "EVIDENCE_ONLY",
            arm="EVIDENCE_ONLY",
            task_id="pb5-fixture",
        )
    )[1:]
    assert literature_packet is None
    assert literature_card is not None
    assert evidence_packet is not None
    assert evidence_card is None
