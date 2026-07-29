from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.generate_fixed_prior_arms import (
    ALL_ARMS,
    DECISION_ARM_CONTRACT,
    MAX_COMPACT_EVIDENCE_BYTES,
    MAIN_ARMS,
    build_frozen_evidence_packet,
    generate_fixed_prior_arms,
    generate_fixed_prior_v12_arms,
)
from scripts.fixed_prior_admission import build_fixed_prior_admission
from scripts.fixed_prior_decision import build_factor_decision_bridge
from scripts.fixed_task_prior import build_task_start_prior
from scripts.task_prior_contracts import atomic_write_json
from test_task_prior_freeze import make_latent_task_prior


def _package(root: Path) -> Path:
    package = make_latent_task_prior(root)
    prior_path = package / "latent_prior.json"
    prior = json.loads(prior_path.read_text(encoding="utf-8"))
    probabilities = [0.7, 0.35, 0.52, 0.68]
    for row, probability in zip(prior["properties"], probabilities, strict=True):
        row["prior_probability"] = probability
        row["uncapped_prior_probability"] = probability
        row["uncertainty"] = 1.0 - abs(2.0 * probability - 1.0)
    atomic_write_json(prior_path, prior)
    return package


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_refuses_arm_generation_for_an_abstaining_empty_prior(tmp_path: Path) -> None:
    package = _package(tmp_path / "package")
    prior_path = package / "latent_prior.json"
    prior = json.loads(prior_path.read_text(encoding="utf-8"))
    prior["properties"] = []
    prior["property_count"] = 0
    prior["sampling_eligible_property_count"] = 0
    prior["prior_readiness"] = "abstain"
    atomic_write_json(prior_path, prior)

    with pytest.raises(ValueError, match="prior readiness is abstain"):
        generate_fixed_prior_arms(package, tmp_path / "arms")

    assert not (tmp_path / "arms").exists()


def test_generates_fixed_main_arms_with_one_shared_evidence_packet(tmp_path: Path) -> None:
    package = _package(tmp_path / "package")
    output = tmp_path / "arms"

    manifests = generate_fixed_prior_arms(package, output, include_permuted=True)

    assert tuple(manifests) == ALL_ARMS
    assert MAIN_ARMS == (
        "NATIVE",
        "EVIDENCE_ONLY",
        "UNIFORM_PRIOR",
        "LITERATURE_PRIOR",
    )
    assert not (output / "NATIVE" / "evidence_packet.json").exists()
    assert not (output / "NATIVE" / "task_start_prior.json").exists()
    assert (output / "EVIDENCE_ONLY" / "evidence_packet.json").is_file()
    assert not (output / "EVIDENCE_ONLY" / "task_start_prior.json").exists()

    evidence_arms = ALL_ARMS[1:]
    packet_hashes = {
        _sha256(output / arm / "evidence_packet.json") for arm in evidence_arms
    }
    assert len(packet_hashes) == 1
    packet = json.loads(
        (output / "LITERATURE_PRIOR" / "evidence_packet.json").read_text(
            encoding="utf-8"
        )
    )
    assert packet["round"] == 0
    assert packet["results"]
    assert all(result["hits"] for result in packet["results"])
    agent_contents = [
        hit["content"]
        for result in packet["results"]
        for hit in result["hits"]
    ]
    assert agent_contents == ["Exact source text."]
    assert packet["results"][0]["query_id"] == "E-001"
    assert packet["results"][0]["purpose"] == "Direct"
    assert packet["results"][0]["hits"][0]["excerpt_sha256"] == hashlib.sha256(
        b"Exact source text."
    ).hexdigest()

    priors = {
        arm: json.loads(
            (output / arm / "task_start_prior.json").read_text(encoding="utf-8")
        )
        for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR", "PERMUTED_PRIOR")
    }
    assert len({prior["factor_text_sha256"] for prior in priors.values()}) == 1
    assert [row["probability_true"] for row in priors["UNIFORM_PRIOR"]["factors"]] == [
        0.5,
        0.5,
        0.5,
        0.5,
    ]
    assert priors["UNIFORM_PRIOR"]["prior_readiness"] == "abstain"
    assert priors["UNIFORM_PRIOR"]["informative_factor_count"] == 0
    assert all(not row["informative"] for row in priors["UNIFORM_PRIOR"]["factors"])
    assert [row["probability_true"] for row in priors["LITERATURE_PRIOR"]["factors"]] == [
        0.7,
        0.35,
        0.52,
        0.68,
    ]
    assert [row["probability_true"] for row in priors["PERMUTED_PRIOR"]["factors"]] == [
        0.35,
        0.52,
        0.68,
        0.7,
    ]
    for manifest in manifests.values():
        assert manifest["proposal_space"] == "open"
        assert manifest["online_prior_update"] is False
        assert manifest["model_calls_per_round"] == 2
    assert manifests["LITERATURE_PRIOR"]["prior_actionability"]["status"] == "abstain"
    assert (
        "no_informative_factors"
        in manifests["LITERATURE_PRIOR"]["prior_actionability"]["reasons"]
    )
    assert manifests["UNIFORM_PRIOR"]["prior_actionability"]["status"] == "abstain"
    assert manifests["EVIDENCE_ONLY"]["prior_actionability"] is None


def test_robustness_filtered_permutation_preserves_literature_multiset(
    tmp_path: Path,
) -> None:
    package = _package(tmp_path / "package")
    latent = json.loads((package / "latent_prior.json").read_text(encoding="utf-8"))
    fragile_id = latent["properties"][0]["property_id"]

    generate_fixed_prior_arms(
        package,
        tmp_path / "arms",
        include_permuted=True,
        robustness_report={
            "contract_version": "egab.prior_source_robustness.v1",
            "task_id": latent["task_id"],
            "fragile_factor_ids": [fragile_id],
        },
    )

    literature = json.loads(
        (tmp_path / "arms" / "LITERATURE_PRIOR" / "task_start_prior.json").read_text(
            encoding="utf-8"
        )
    )
    permuted = json.loads(
        (tmp_path / "arms" / "PERMUTED_PRIOR" / "task_start_prior.json").read_text(
            encoding="utf-8"
        )
    )
    literature_values = [row["probability_true"] for row in literature["factors"]]
    permuted_values = [row["probability_true"] for row in permuted["factors"]]

    assert sorted(permuted_values) == sorted(literature_values)
    assert permuted_values != literature_values


def test_rejects_route_directives_in_agent_facing_factor_text(tmp_path: Path) -> None:
    package = _package(tmp_path / "package")
    prior_path = package / "latent_prior.json"
    prior = json.loads(prior_path.read_text(encoding="utf-8"))
    prior["properties"][0]["scope_conditions"][0] = "You should replace the solver."
    atomic_write_json(prior_path, prior)

    with pytest.raises(ValueError, match="Agent-facing factor contains route-directive"):
        generate_fixed_prior_arms(package, tmp_path / "arms")


def test_frozen_packet_preserves_exact_windows_crlf_quotes(tmp_path: Path) -> None:
    package = tmp_path / "package"
    source = package / "sources" / "S001" / "parsed.md"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"first line\r\nsecond line\r\n")
    quote = "first line\r\nsecond line"
    atomic_write_json(
        package / "evidence.json",
        {
            "evidence": [
                {
                    "evidence_id": "E1",
                    "source_id": "S001",
                    "quote": quote,
                    "claim": "Two exact lines.",
                    "task_relation": "Fixture.",
                    "locator": {"artifact": "parsed.md"},
                }
            ]
        },
    )

    packet = build_frozen_evidence_packet(
        package,
        {
            "documents": [
                {
                    "source_id": "S001",
                    "path": "sources/S001/parsed.md",
                    "document_id": "D1",
                }
            ]
        },
        {"task_id": "fixture", "properties": []},
    )

    assert packet["results"][0]["hits"][0]["content"] == quote


def _v12_inputs(package: Path) -> tuple[dict[str, object], dict[str, object]]:
    latent = json.loads((package / "latent_prior.json").read_text(encoding="utf-8"))
    rows = [
        {
            "property_id": row["property_id"],
            "utility_if_true": (
                "Hypotheses representing the source-grounded conditional structure "
                f"for {row['property_id']} have higher expected utility."
            ),
            "utility_if_false": (
                "Added conditional structure without the source-grounded state "
                f"for {row['property_id']} risks variance without compensating fit."
            ),
            "discriminating_observation": (
                "Public residual grouping changes when the corresponding structural "
                f"requirement {row['property_id']} is represented."
            ),
        }
        for row in latent["properties"]
    ]
    bridge = build_factor_decision_bridge(latent, rows)
    robustness = {
        "contract_version": "egab.prior_source_robustness.v1",
        "task_id": latent["task_id"],
        "decision_policy": "soft_full_vector_no_global_map",
        "maximum_absolute_shift": 0.15,
        "status": "ready",
        "robust_factor_ids": [row["property_id"] for row in latent["properties"]],
        "fragile_factor_ids": [],
        "factor_count": len(latent["properties"]),
        "factors": [],
    }
    atomic_write_json(package / "factor_decision_bridge.json", bridge)
    atomic_write_json(package / "prior_robustness.json", robustness)
    task = json.loads((package / "task_contract.json").read_text(encoding="utf-8"))
    native = {
        "task_id": latent["task_id"],
        "hypothesis_id": "native-r1",
        "statement": "Test a mechanism visible from the starter only.",
    }
    literature = build_task_start_prior(
        latent, probability_mode="literature", decision_bridge=bridge
    )
    audit = build_fixed_prior_admission(
        prior=literature,
        decision_bridge=bridge,
        task_contract=task,
        native_hypothesis=native,
        source_robustness=robustness,
        assessments=[
            {
                "factor_id": row["property_id"],
                "task_contract_overlap": "absent",
                "native_hypothesis_overlap": "absent",
                "decision_separation": "separating",
                "rationale": "The frozen source factor adds a distinct scientific requirement.",
            }
            for row in latent["properties"]
        ],
        auditor_model="gpt-5.6-sol",
        auditor_reasoning_effort="xhigh",
    )
    return native, audit


def test_v12_requires_admission_and_uses_compact_costed_context(tmp_path: Path) -> None:
    package = _package(tmp_path / "package")
    native, audit = _v12_inputs(package)

    manifests = generate_fixed_prior_v12_arms(
        package, audit, native, tmp_path / "arms-v12"
    )

    assert tuple(manifests) == ALL_ARMS
    assert all(
        row["contract_version"] == DECISION_ARM_CONTRACT
        for row in manifests.values()
    )
    literature = manifests["LITERATURE_PRIOR"]
    assert literature["control_role"] == "source_grounded_probability_assignment"
    assert literature["intervention_components"]["task_matched_probability_assignment"]
    assert literature["agent_evidence_bytes"] <= MAX_COMPACT_EVIDENCE_BYTES
    assert literature["agent_startup_knowledge_bytes"] <= literature[
        "agent_startup_knowledge_limit_bytes"
    ]
    packet = json.loads(
        (tmp_path / "arms-v12" / "LITERATURE_PRIOR" / "evidence_packet.json").read_text()
    )
    assert len(packet["results"]) == 1


def test_v12_projects_every_treatment_artifact_to_admitted_factors(
    tmp_path: Path,
) -> None:
    package = _package(tmp_path / "package")
    latent_path = package / "latent_prior.json"
    latent = json.loads(latent_path.read_text(encoding="utf-8"))
    for informative in latent["properties"][:2]:
        second_contribution = dict(informative["source_contributions"][0])
        second_contribution["source_id"] = "S002"
        informative["source_contributions"].append(second_contribution)
        informative["source_ids"].append("S002")
        informative["independent_source_count"] = 2
        informative["sampling_eligible"] = True
    for excluded in latent["properties"][2:]:
        excluded["sampling_eligible"] = False
    latent["sampling_eligible_property_count"] = 2
    latent["prior_readiness"] = "ready"
    atomic_write_json(latent_path, latent)
    native, audit = _v12_inputs(package)
    bridge = json.loads(
        (package / "factor_decision_bridge.json").read_text(encoding="utf-8")
    )
    literature = build_task_start_prior(
        latent, probability_mode="literature", decision_bridge=bridge
    )
    eligible_ids = [
        row["factor_id"] for row in literature["factors"] if row["informative"]
    ]
    assert len(eligible_ids) == 2
    for row in audit["factors"]:
        if row["factor_id"] not in eligible_ids:
            row["native_hypothesis_overlap"] = "present"
            row["eligible"] = False
    audit["eligible_factor_ids"] = eligible_ids

    manifests = generate_fixed_prior_v12_arms(
        package, audit, native, tmp_path / "arms-v12"
    )

    assert tuple(manifests) == ALL_ARMS
    for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR", "PERMUTED_PRIOR"):
        prior = json.loads(
            (tmp_path / "arms-v12" / arm / "task_start_prior.json").read_text()
        )
        assert prior["factor_count"] == 2
        assert [row["factor_id"] for row in prior["factors"]] == eligible_ids
        assert prior["prior_readiness"] == (
            "abstain" if arm == "UNIFORM_PRIOR" else "ready"
        )
        assert manifests[arm]["decision_bridge_sha256"] == prior[
            "decision_bridge_sha256"
        ]
    packet = json.loads(
        (
            tmp_path
            / "arms-v12"
            / "LITERATURE_PRIOR"
            / "evidence_packet.json"
        ).read_text()
    )
    admitted_evidence = {
        evidence_id
        for factor in json.loads(
            (
                tmp_path
                / "arms-v12"
                / "LITERATURE_PRIOR"
                / "task_start_prior.json"
            ).read_text()
        )["factors"]
        for evidence_id in factor["evidence_for"]
    }
    assert {row["query_id"] for row in packet["results"]} <= admitted_evidence


def test_v12_refuses_treatment_for_rejected_route_collision(tmp_path: Path) -> None:
    package = _package(tmp_path / "package")
    native, audit = _v12_inputs(package)
    for row in audit["factors"]:
        row["native_hypothesis_overlap"] = "present"
        row["eligible"] = False
    audit["eligible_factor_ids"] = []
    audit["status"] = "rejected"
    audit["reason_codes"] = [
        "no_conditionally_novel_decision_separating_factor"
    ]

    with pytest.raises(ValueError, match="treatment generation blocked"):
        generate_fixed_prior_v12_arms(
            package, audit, native, tmp_path / "arms-v12"
        )
