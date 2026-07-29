from __future__ import annotations

import hashlib
import json
from pathlib import Path

from scripts.build_structural_pmlb_reference import (
    BUILD_CONTRACT as STRUCTURAL_REFERENCE_CONTRACT,
    HIGHER_ORDER_PROPERTY_TEXT,
)
from scripts.generate_predictive_prior_arms import PREDICTIVE_ARM_CONTRACT
from scripts.prepare_priorbench_v10_structural_gate import (
    GENERATORS,
    TASK_IDS,
    prepare,
    task_specs,
)
from scripts.priorbench_v5_bayes import STRUCTURE_PROPERTY_TEXT
from scripts.reference_class_predictive_prior import (
    REFERENCE_CASES_CONTRACT,
    compile_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json
from test_generate_predictive_prior_arms import _package


def _factor(
    factor_id: str,
    property_text: dict[str, str],
    *,
    source_offset: int,
    states: tuple[str, ...],
) -> dict[str, object]:
    return {
        **property_text,
        "factor_id": factor_id,
        "factor_type": "property",
        "scope_conditions": ["Frozen anonymous discrete n=96 protocol."],
        "cases": [
            {
                "case_id": f"{factor_id}-RC-{index:03d}",
                "state": state,
                "source_id": f"S{source_offset + index:03d}",
                "evidence_id": f"E{source_offset + index:03d}",
                "context_match": True,
                "explicit_support": True,
                "locator": {"artifact": "parsed.md", "case": index},
            }
            for index, state in enumerate(states, start=1)
        ],
    }


def _structural_reference(root: Path) -> Path:
    package, evidence = _package(root / "prior_package", source_count=26)
    assert package == root / "prior_package"
    reference = {
        "contract_version": REFERENCE_CASES_CONTRACT,
        "task_id": "pmlb-discrete-n96-structural-reference-v2",
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "target_context": {"protocol": "n96"},
        "reference_class_rule": "Frozen two-resolution structural reference.",
        "factors": [
            _factor(
                "P001",
                STRUCTURE_PROPERTY_TEXT,
                source_offset=0,
                states=("true",) * 10 + ("false",) * 3,
            ),
            _factor(
                "P002",
                HIGHER_ORDER_PROPERTY_TEXT,
                source_offset=13,
                states=("true",) * 2 + ("false",) * 11,
            ),
        ],
    }
    prior = compile_reference_class_predictive_prior(reference)
    atomic_write_json(root / "reference_class_cases.json", reference)
    atomic_write_json(root / "predictive_prior.json", prior)
    atomic_write_json(
        root / "STRUCTURAL_REFERENCE_BUILD.json",
        {
            "contract_version": STRUCTURAL_REFERENCE_CONTRACT,
            "status": "frozen_structural_reference_ready_before_new_target_tasks",
            "factor_ids": ["P001", "P002"],
            "probability_true": {"P001": 0.733333333333, "P002": 0.2},
            "reference_class_cases_sha256": canonical_sha256(reference),
            "predictive_prior_sha256": canonical_sha256(prior),
            "target_agent_calls_seen": False,
            "target_outcomes_seen": False,
            "treatment_outcomes_seen": False,
        },
    )
    return root


def test_v10_specs_are_fresh_balanced_and_outcome_blind() -> None:
    specs = task_specs()

    assert tuple(row["task_id"] for row in specs) == TASK_IDS
    assert tuple(row["generator_family"] for row in specs) == GENERATORS
    assert TASK_IDS == tuple(
        f"priorbench-posterior-rule-{index:02d}-v1" for index in range(29, 33)
    )
    assert len({row["selection_key"] for row in specs}) == 4
    assert all("latent_property_state" not in row for row in specs)
    assert all("target_outcome" not in row for row in specs)


def test_v10_freezes_matched_evidence_enabled_two_factor_arms(tmp_path: Path) -> None:
    reference = _structural_reference(tmp_path / "reference")
    launcher = tmp_path / "launcher.py"
    launcher.write_text("def main():\n    return 0\n", encoding="utf-8")
    output = tmp_path / "v10"

    report = prepare(reference_root=reference, launcher=launcher, output=output)

    assert report["pilot_task_ids"] == list(TASK_IDS)
    assert report["target_metrics_computed"] is False
    assert report["target_agent_calls_seen"] is False
    assert report["experimental_role"] == "mechanism_resolution_development_gate"
    assert report["confirmatory_effect_claim_allowed"] is False
    for task_id in TASK_IDS:
        task = output / task_id
        binding = json.loads((task / "prior_binding.json").read_text())
        assert binding["factor_probabilities"] == {
            "P001": 0.733333333333,
            "P002": 0.2,
        }
        arms = task / "arms_v10"
        manifests = {
            arm: json.loads((arms / arm / "arm_manifest.json").read_text())
            for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
        }
        assert all(
            row["contract_version"] == PREDICTIVE_ARM_CONTRACT
            for row in manifests.values()
        )
        assert all(row["evidence_enabled"] is True for row in manifests.values())
        packet_hashes = {
            hashlib.sha256(
                (arms / arm / "evidence_packet.json").read_bytes()
            ).hexdigest()
            for arm in manifests
        }
        assert len(packet_hashes) == 1
        packet = json.loads(
            (arms / "LITERATURE_PRIOR" / "evidence_packet.json").read_text()
        )
        assert len(packet["results"]) == 4
        selected_ids = {str(row["query_id"]) for row in packet["results"]}
        prior = json.loads((task / "predictive_prior.json").read_text())
        for factor in prior["factors"]:
            assert {
                str(row["state"])
                for row in factor["source_refs"]
                if str(row["evidence_id"]) in selected_ids
            } == {"true", "false"}
        literature = json.loads(
            (arms / "LITERATURE_PRIOR" / "task_start_prior.json").read_text()
        )
        uniform = json.loads(
            (arms / "UNIFORM_PRIOR" / "task_start_prior.json").read_text()
        )
        assert [row["factor_id"] for row in literature["factors"]] == ["P001", "P002"]
        assert [row["probability_true"] for row in literature["factors"]] == [
            0.733333333333,
            0.2,
        ]
        assert [row["probability_true"] for row in uniform["factors"]] == [0.5, 0.5]
        assert literature["factor_text_sha256"] == uniform["factor_text_sha256"]
    arm_suite = json.loads((output / "ARM_SUITE_V10.json").read_text())
    assert arm_suite["evidence_state_sampling"] == "one_true_and_one_false_per_factor"
    assert arm_suite["experimental_role"] == "mechanism_resolution_development_gate"
    assert arm_suite["confirmatory_effect_claim_allowed"] is False
