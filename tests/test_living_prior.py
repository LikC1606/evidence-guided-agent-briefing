from __future__ import annotations

import math
import copy
import hashlib
import stat
from pathlib import Path

from scripts.living_prior import (
    DELTA_CARD_CONTRACT,
    LIVING_PRIOR_CONTRACT,
    OBSERVATION_CONTRACT,
    UPDATE_CONTRACT,
    compile_living_prior,
    update_living_prior_from_literature,
    update_living_prior_from_observation,
    validate_literature_delta_card,
    validate_literature_delta_card_artifact,
    validate_living_prior,
    validate_living_prior_observation,
    validate_living_prior_transition,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.living_prior_agent import (
    AGENT_TRACE_CONTRACT,
    apply_living_prior_round,
    materialize_living_prior_context,
    mount_living_prior_context,
    render_living_prior_prompt,
    validate_living_prior_agent_trace,
)


def _card(
    card_id: str,
    *,
    gain: float,
    variance: float,
    url: str,
) -> dict[str, object]:
    return {
        "contract_version": DELTA_CARD_CONTRACT,
        "card_id": card_id,
        "operator_id": "residual-frequency-reweighting",
        "context": {
            "summary": "Physics-informed regression with uneven spectral error.",
            "tags": ["scientific-regression", "spectral-bias"],
        },
        "baseline": "Uniformly weighted residual minimization.",
        "modification": "Increase loss weight on underfit frequency bands.",
        "effect": {
            "metric": "normalized validation improvement",
            "direction": "increase",
            "reported_change": f"{gain:+.3f} normalized gain",
            "normalized_gain": gain,
            "variance": variance,
            "normalization": "gain divided by the task's incumbent-to-target scale",
        },
        "mechanism": {
            "summary": "The reweighting counters spectral learning imbalance.",
            "causal_chain": [
                "high-frequency residual remains underfit",
                "reweighting raises its gradient contribution",
                "held-out spectral error decreases",
            ],
        },
        "applicability_conditions": ["Residual error is frequency-imbalanced."],
        "failure_modes": ["Noise dominates the underfit frequency bands."],
        "source": {
            "title": f"Frequency study {card_id}",
            "url": url,
            "artifact_sha256": card_id[1] * 64,
            "locator": "Section 4, Table 2",
            "published_at": "2025-01-15",
            "retrieved_at": "2026-08-03T10:00:00+08:00",
        },
        "uncertainty": {
            "confidence": "medium",
            "notes": ["Normalized from the paper's reported validation metric."],
        },
    }


def test_compile_living_prior_aggregates_literature_without_closing_action_space() -> None:
    cards = [
        _card("C1", gain=0.2, variance=0.04, url="https://example.org/paper-1"),
        _card("C2", gain=0.4, variance=0.01, url="https://example.org/paper-2"),
    ]

    assert all(validate_literature_delta_card(card) == [] for card in cards)

    prior = compile_living_prior(
        cards,
        task_id="pinn-fast-001",
        task_context="Fit a stiff PDE under a short experiment budget.",
        native_base_mass=0.2,
    )

    assert prior["contract_version"] == LIVING_PRIOR_CONTRACT
    assert prior["round"] == 0
    assert prior["task_evidence"] == []
    assert prior["generation_policy"] == {
        "proposal_space": "open",
        "candidate_set": "unbounded",
        "controller_reranking": False,
        "native_base_mass": 0.2,
        "knowledge_mass": 0.8,
        "native_support_preserved": True,
    }
    operator = prior["operators"][0]
    assert operator["operator_id"] == "residual-frequency-reweighting"
    assert math.isclose(operator["literature_posterior"]["mean"], 0.36)
    assert math.isclose(operator["literature_posterior"]["variance"], 0.008)
    assert operator["posterior"] == operator["literature_posterior"]
    assert [row["url"] for row in operator["sources"]] == [
        "https://example.org/paper-1",
        "https://example.org/paper-2",
    ]
    assert operator["sources"][0]["baseline"] == (
        "Uniformly weighted residual minimization."
    )
    assert operator["sources"][0]["modification"] == (
        "Increase loss weight on underfit frequency bands."
    )
    assert operator["sources"][0]["mechanism"]["summary"] == (
        "The reweighting counters spectral learning imbalance."
    )
    assert operator["sources"][0]["failure_modes"] == [
        "Noise dominates the underfit frequency bands."
    ]
    assert validate_living_prior(prior) == []


def test_living_prior_validation_detects_delta_or_posterior_tampering() -> None:
    prior = compile_living_prior(
        [_card("C1", gain=0.2, variance=0.04, url="https://example.org/paper-1")],
        task_id="pinn-fast-001",
        task_context="Fit a stiff PDE under a short experiment budget.",
    )
    changed_delta = copy.deepcopy(prior)
    changed_delta["operators"][0]["sources"][0]["modification"] = (
        "A different modification not present in the source card."
    )
    changed_posterior = copy.deepcopy(prior)
    changed_posterior["operators"][0]["posterior"]["mean"] = 0.9

    assert "living prior source card hash mismatch" in validate_living_prior(
        changed_delta
    )
    assert "living prior posterior does not match its evidence" in validate_living_prior(
        changed_posterior
    )


def test_delta_card_is_bound_to_the_downloaded_source_artifact(tmp_path: Path) -> None:
    artifact = tmp_path / "paper.pdf"
    artifact.write_bytes(b"downloaded paper bytes")
    card = _card("C1", gain=0.2, variance=0.04, url="https://example.org/paper-1")
    card["source"]["artifact_sha256"] = hashlib.sha256(
        artifact.read_bytes()
    ).hexdigest()

    assert validate_literature_delta_card_artifact(card, artifact) == []

    artifact.write_bytes(b"different paper bytes")
    assert validate_literature_delta_card_artifact(card, artifact) == [
        "literature Delta Card artifact hash mismatch"
    ]


def test_task_result_updates_only_task_likelihood_and_records_hashed_transition() -> None:
    prior = compile_living_prior(
        [
            _card("C1", gain=0.2, variance=0.04, url="https://example.org/paper-1"),
            _card("C2", gain=0.4, variance=0.01, url="https://example.org/paper-2"),
        ],
        task_id="pinn-fast-001",
        task_context="Fit a stiff PDE under a short experiment budget.",
    )
    observation = {
        "contract_version": OBSERVATION_CONTRACT,
        "task_id": "pinn-fast-001",
        "round": 1,
        "hypothesis_id": "H001",
        "hypothesis_sha256": "f" * 64,
        "operator_id": "residual-frequency-reweighting",
        "operator_definition": None,
        "metric": "relative L2 error",
        "metric_direction": "decrease",
        "baseline_value": 0.25,
        "candidate_value": 0.30,
        "normalized_gain": -0.2,
        "variance": 0.02,
        "normalization": "improvement divided by incumbent error",
        "normalization_scale": 0.25,
        "attributable": True,
        "mechanism_assessment": "The emphasized bands were dominated by noise.",
        "failure_analysis": "The literature applicability condition did not hold.",
        "observed_at": "2026-08-03T11:00:00+08:00",
    }
    mismatched = copy.deepcopy(observation)
    mismatched["normalized_gain"] = 0.0
    assert "living prior observation normalized gain mismatch" in (
        validate_living_prior_observation(mismatched)
    )

    next_prior, update = update_living_prior_from_observation(prior, observation)

    operator = next_prior["operators"][0]
    assert next_prior["round"] == 1
    assert next_prior["parent_prior_sha256"] == canonical_sha256(prior)
    assert operator["literature_posterior"] == prior["operators"][0][
        "literature_posterior"
    ]
    assert operator["task_likelihood"] == {
        "observation_count": 1,
        "precision": 50.0,
        "precision_weighted_gain": -10.0,
    }
    assert math.isclose(operator["posterior"]["mean"], 0.2)
    assert math.isclose(operator["posterior"]["variance"], 1.0 / 175.0)
    assert operator["posterior"]["evidence_count"] == 3
    assert update["contract_version"] == UPDATE_CONTRACT
    assert update["event_type"] == "task_observation"
    assert update["previous_prior_sha256"] == canonical_sha256(prior)
    assert update["input_sha256"] == canonical_sha256(observation)
    assert update["next_prior_sha256"] == canonical_sha256(next_prior)
    assert next_prior["task_evidence"] == [
        {
            "round": 1,
            "hypothesis_id": "H001",
            "hypothesis_sha256": "f" * 64,
            "operator_id": "residual-frequency-reweighting",
            "baseline_value": 0.25,
            "candidate_value": 0.30,
            "normalized_gain": -0.2,
            "variance": 0.02,
            "attribution_status": "startup_predictive_association",
            "mechanism_assessment": "The emphasized bands were dominated by noise.",
            "failure_analysis": "The literature applicability condition did not hold.",
            "observed_at": "2026-08-03T11:00:00+08:00",
        }
    ]
    assert validate_living_prior(next_prior) == []
    assert validate_living_prior_transition(prior, observation, next_prior, update) == []


def test_new_literature_updates_global_prior_without_erasing_task_results() -> None:
    prior = compile_living_prior(
        [
            _card("C1", gain=0.2, variance=0.04, url="https://example.org/paper-1"),
            _card("C2", gain=0.4, variance=0.01, url="https://example.org/paper-2"),
        ],
        task_id="pinn-fast-001",
        task_context="Fit a stiff PDE under a short experiment budget.",
    )
    observation = {
        "contract_version": OBSERVATION_CONTRACT,
        "task_id": "pinn-fast-001",
        "round": 1,
        "hypothesis_id": "H001",
        "hypothesis_sha256": "f" * 64,
        "operator_id": "residual-frequency-reweighting",
        "operator_definition": None,
        "metric": "relative L2 error",
        "metric_direction": "decrease",
        "baseline_value": 0.25,
        "candidate_value": 0.30,
        "normalized_gain": -0.2,
        "variance": 0.02,
        "normalization": "improvement divided by incumbent error",
        "normalization_scale": 0.25,
        "attributable": True,
        "mechanism_assessment": "The emphasized bands were dominated by noise.",
        "failure_analysis": "The literature applicability condition did not hold.",
        "observed_at": "2026-08-03T11:00:00+08:00",
    }
    after_task, task_update = update_living_prior_from_observation(prior, observation)
    new_card = _card(
        "C3",
        gain=0.6,
        variance=0.04,
        url="https://example.org/new-paper",
    )

    refreshed, literature_update = update_living_prior_from_literature(
        after_task,
        new_card,
        previous_update_sha256=canonical_sha256(task_update),
    )

    operator = refreshed["operators"][0]
    assert refreshed["round"] == 1
    assert operator["task_likelihood"] == after_task["operators"][0][
        "task_likelihood"
    ]
    assert math.isclose(operator["literature_posterior"]["mean"], 0.4)
    assert math.isclose(operator["literature_posterior"]["variance"], 1.0 / 150.0)
    assert operator["literature_posterior"]["evidence_count"] == 3
    assert math.isclose(operator["posterior"]["mean"], 0.25)
    assert math.isclose(operator["posterior"]["variance"], 1.0 / 200.0)
    assert operator["posterior"]["evidence_count"] == 4
    assert operator["sources"][-1]["url"] == "https://example.org/new-paper"
    assert literature_update["event_type"] == "literature_ingested"
    assert literature_update["previous_update_sha256"] == canonical_sha256(task_update)
    assert validate_living_prior_transition(
        after_task,
        new_card,
        refreshed,
        literature_update,
    ) == []


def test_new_literature_can_expand_the_operator_knowledge_base() -> None:
    prior = compile_living_prior(
        [_card("C1", gain=0.2, variance=0.04, url="https://example.org/paper-1")],
        task_id="pinn-fast-001",
        task_context="Fit a stiff PDE under a short experiment budget.",
    )
    new_card = _card(
        "C4",
        gain=0.3,
        variance=0.05,
        url="https://example.org/new-operator",
    )
    new_card["operator_id"] = "causal-residual-resampling"
    new_card["baseline"] = "Keep scientific samples fixed."
    new_card["modification"] = "Resample where causal residual checks fail."

    refreshed, update = update_living_prior_from_literature(prior, new_card)

    added = next(
        row
        for row in refreshed["operators"]
        if row["operator_id"] == "causal-residual-resampling"
    )
    assert added["origin"] == "literature"
    assert added["task_likelihood"]["observation_count"] == 0
    assert added["literature_posterior"] == {
        "mean": 0.3,
        "variance": 0.05,
        "evidence_count": 1,
    }
    assert update["operator_id"] == "causal-residual-resampling"
    assert validate_living_prior(refreshed) == []


def test_native_agent_can_introduce_and_learn_a_previously_unlisted_operator() -> None:
    prior = compile_living_prior(
        [_card("C1", gain=0.2, variance=0.04, url="https://example.org/paper-1")],
        task_id="pinn-fast-001",
        task_context="Fit a stiff PDE under a short experiment budget.",
    )
    observation = {
        "contract_version": OBSERVATION_CONTRACT,
        "task_id": "pinn-fast-001",
        "round": 1,
        "hypothesis_id": "H-native-001",
        "hypothesis_sha256": "e" * 64,
        "operator_id": "native::adaptive-collocation-refresh",
        "operator_definition": {
            "operator_id": "native::adaptive-collocation-refresh",
            "baseline": "Keep collocation points fixed for all rounds.",
            "modification": "Refresh points where the current residual is largest.",
            "mechanism": {
                "summary": "New points concentrate optimization on unresolved regions.",
                "causal_chain": [
                    "residual localizes",
                    "collocation density follows residual",
                    "coverage of unresolved regions increases",
                ],
            },
            "applicability_conditions": ["Residuals can be evaluated between rounds."],
            "failure_modes": ["Noisy residual peaks cause sampling churn."],
        },
        "metric": "relative L2 error",
        "metric_direction": "decrease",
        "baseline_value": 0.25,
        "candidate_value": 0.175,
        "normalized_gain": 0.3,
        "variance": 0.05,
        "normalization": "improvement divided by incumbent error",
        "normalization_scale": 0.25,
        "attributable": True,
        "mechanism_assessment": "Residual coverage improved in the held-out region.",
        "failure_analysis": "No failure condition was observed.",
        "observed_at": "2026-08-03T11:30:00+08:00",
    }

    next_prior, update = update_living_prior_from_observation(prior, observation)

    native = next(
        row
        for row in next_prior["operators"]
        if row["operator_id"] == "native::adaptive-collocation-refresh"
    )
    assert native["origin"] == "native_discovery"
    assert native["sources"] == []
    assert native["literature_posterior"] == {
        "mean": 0.0,
        "variance": 1.0,
        "evidence_count": 0,
    }
    assert math.isclose(native["posterior"]["mean"], 6.0 / 21.0)
    assert math.isclose(native["posterior"]["variance"], 1.0 / 21.0)
    assert native["posterior"]["evidence_count"] == 1
    assert update["operator_id"] == "native::adaptive-collocation-refresh"
    assert validate_living_prior(next_prior) == []


def test_agent_adapter_exposes_causal_evidence_before_open_generation(
    tmp_path: Path,
) -> None:
    prior = compile_living_prior(
        [_card("C1", gain=0.2, variance=0.04, url="https://example.org/paper-1")],
        task_id="pinn-fast-001",
        task_context="Fit a stiff PDE under a short experiment budget.",
        native_base_mass=0.25,
    )

    prompt = render_living_prior_prompt(prior)

    assert "complete open hypothesis space" in prompt
    assert "Uniformly weighted residual minimization." in prompt
    assert "Increase loss weight on underfit frequency bands." in prompt
    assert "The reweighting counters spectral learning imbalance." in prompt
    assert "+0.200" in prompt
    assert "Noise dominates the underfit frequency bands." in prompt
    assert "https://example.org/paper-1" in prompt
    assert "native base mass: 0.250" in prompt
    assert "Candidate 1" not in prompt

    manifest = materialize_living_prior_context(prior, tmp_path / "egab_living_prior")
    assert (tmp_path / "egab_living_prior" / "living_prior.json").is_file()
    assert (tmp_path / "egab_living_prior" / "RESEARCH_CONTEXT.md").read_text(
        encoding="utf-8"
    ) == prompt
    assert manifest["prior_sha256"] == canonical_sha256(prior)

    trace = {
        "contract_version": AGENT_TRACE_CONTRACT,
        "task_id": "pinn-fast-001",
        "round": 1,
        "hypothesis_id": "H001",
        "hypothesis_sha256": "d" * 64,
        "knowledge_use": "adapt",
        "primary_operator_id": "residual-frequency-reweighting",
        "operator_definition": None,
        "source_card_ids": ["C1"],
        "mechanism_trace": "Adapt frequency weighting to measured residual bands.",
        "predicted_normalized_gain": 0.15,
        "falsification_condition": "No reduction in held-out spectral error.",
        "literature_query": None,
        "literature_query_purpose": None,
    }
    assert validate_living_prior_agent_trace(prior, trace) == []
    legacy_trace = copy.deepcopy(trace)
    legacy_trace["contract_version"] = "egab.living_prior_agent_trace.v1"
    legacy_trace.pop("literature_query")
    legacy_trace.pop("literature_query_purpose")
    assert validate_living_prior_agent_trace(prior, legacy_trace) == []
    observation = {
        "contract_version": OBSERVATION_CONTRACT,
        "task_id": "pinn-fast-001",
        "round": 1,
        "hypothesis_id": "H001",
        "hypothesis_sha256": "d" * 64,
        "operator_id": "residual-frequency-reweighting",
        "operator_definition": None,
        "metric": "relative L2 error",
        "metric_direction": "decrease",
        "baseline_value": 0.25,
        "candidate_value": 0.20,
        "normalized_gain": 0.2,
        "variance": 0.02,
        "normalization": "improvement divided by incumbent error",
        "normalization_scale": 0.25,
        "attributable": True,
        "mechanism_assessment": "Held-out spectral error fell.",
        "failure_analysis": "No listed failure mode was observed.",
        "observed_at": "2026-08-03T12:00:00+08:00",
    }
    next_prior, update = apply_living_prior_round(prior, trace, observation)
    assert next_prior["round"] == 1
    assert update["event_type"] == "task_observation"

    updated_prompt = render_living_prior_prompt(next_prior)
    assert "predictive task memory, not a causal claim" in updated_prompt
    assert "H001" in updated_prompt
    assert "Held-out spectral error fell." in updated_prompt
    assert "No listed failure mode was observed." in updated_prompt


def test_living_prior_mount_is_identical_for_both_research_frameworks(
    tmp_path: Path,
) -> None:
    prior = compile_living_prior(
        [_card("C1", gain=0.2, variance=0.04, url="https://example.org/paper-1")],
        task_id="pinn-fast-001",
        task_context="Fit a stiff PDE under a short experiment budget.",
    )

    ds = mount_living_prior_context(
        prior, tmp_path / "deepscientist", framework="deepscientist"
    )
    ar = mount_living_prior_context(
        prior, tmp_path / "autoresearch", framework="autoresearch"
    )

    ds_root = Path(ds["mount_root"])
    ar_root = Path(ar["mount_root"])
    assert ds["prior_sha256"] == ar["prior_sha256"] == canonical_sha256(prior)
    assert ds["startup_instruction"] == ar["startup_instruction"]
    assert "updated Living Prior" in ds["startup_instruction"]
    for name in ("living_prior.json", "RESEARCH_CONTEXT.md", "context_manifest.json"):
        assert (ds_root / name).read_bytes() == (ar_root / name).read_bytes()
        assert (ds_root / name).stat().st_mode & stat.S_IWRITE == 0
