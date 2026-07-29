from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.generate_predictive_prior_arms import PREDICTIVE_ISOLATED_ARM_CONTRACT
from scripts.prepare_ising_symmetry_pilot import TRIANGULAR_CRITICAL_TASK_ID
from scripts.prepare_ising_symmetry_prior import SOURCE_SPECS, prepare
from scripts.task_prior_contracts import atomic_write_json


def _write_inputs(root: Path) -> tuple[Path, Path, Path]:
    sources = root / "sources"
    sources.mkdir(parents=True)
    for spec in SOURCE_SPECS:
        (sources / f"{spec.arxiv_id}.txt").write_text(
            f"prefix\n{spec.start_marker}\nsource evidence\n{spec.end_marker}\nsuffix\n",
            encoding="utf-8",
        )
        (sources / f"{spec.arxiv_id}.pdf").write_bytes(
            f"fake-pdf-{spec.arxiv_id}".encode("ascii")
        )

    task_package = root / "task_package"
    task = task_package / TRIANGULAR_CRITICAL_TASK_ID
    agent = task / "agent_seed"
    agent.mkdir(parents=True)
    (agent / "method.py").write_text("# incumbent\n", encoding="utf-8")
    atomic_write_json(
        agent / "task_contract.json",
        {
            "contract_version": "egab.ising_symmetry_task.v1",
            "task_id": TRIANGULAR_CRITICAL_TASK_ID,
            "round_budget": 1,
        },
    )
    evaluator = "e" * 64
    atomic_write_json(
        task / "build_manifest.json",
        {
            "task_id": TRIANGULAR_CRITICAL_TASK_ID,
            "evaluator_sha256": evaluator,
        },
    )
    native = root / "NATIVE_SCREEN_RESULT.json"
    atomic_write_json(
        native,
        {
            "status": "complete",
            "decision": "pass_to_prior_construction",
            "task_id": TRIANGULAR_CRITICAL_TASK_ID,
            "native_reached_ceiling": False,
            "hidden_evaluation_used": False,
            "treatment_outcomes_seen": False,
            "cell_status": {"evaluator_sha256": evaluator},
        },
    )
    return sources, task_package, native


def _load(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def test_prepares_source_grounded_probability_isolated_ising_prior(
    tmp_path: Path,
) -> None:
    sources, task_package, native = _write_inputs(tmp_path)
    output = tmp_path / "prepared"

    report = prepare(
        source_root=sources,
        task_package_root=task_package,
        native_screen_result=native,
        output=output,
    )

    assert report["status"] == "prepared_development_only"
    assert report["literature_probability_true"] == pytest.approx(6 / 7)
    assert report["leave_one_source_out_probability_true"] == pytest.approx(5 / 6)
    assert report["leave_one_source_out_brier"] == pytest.approx(1 / 36)
    assert report["candidate_set_supplied"] is False
    assert report["route_directive_supplied"] is False

    compiled = _load(output / "predictive_prior.json")
    factor = compiled["factors"][0]
    assert factor["factor_type"] == "property"
    assert factor["posterior_alpha"] == 6.0
    assert factor["posterior_beta"] == 1.0
    assert factor["matched_source_count"] == 5

    reference = _load(output / "reference_class_cases.json")
    evidence = _load(output / "prior_package" / "evidence.json")
    for case in reference["factors"][0]["cases"]:
        row = next(
            item for item in evidence["evidence"] if item["evidence_id"] == case["evidence_id"]
        )
        locator = row["locator"]
        parsed = (
            output
            / "prior_package"
            / "sources"
            / row["source_id"]
            / locator["artifact"]
        ).read_text(encoding="utf-8")
        assert parsed[locator["character_start"] : locator["character_end"]] == row["quote"]

    native_hash = hashlib.sha256(native.read_bytes()).hexdigest()
    headroom = _load(output / "headroom_audit.json")
    assert headroom["native_artifact_sha256"] == native_hash
    assert headroom["status"] == "passed"

    cards = {}
    for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR"):
        arm_root = output / "arms" / TRIANGULAR_CRITICAL_TASK_ID / arm
        manifest = _load(arm_root / "arm_manifest.json")
        assert manifest["contract_version"] == PREDICTIVE_ISOLATED_ARM_CONTRACT
        assert manifest["evidence_enabled"] is False
        assert not (arm_root / "evidence_packet.json").exists()
        cards[arm] = _load(arm_root / "task_start_prior.json")
    assert cards["UNIFORM_PRIOR"]["factor_text_sha256"] == cards["LITERATURE_PRIOR"]["factor_text_sha256"]
    assert cards["UNIFORM_PRIOR"]["factors"][0]["probability_true"] == 0.5
    assert cards["LITERATURE_PRIOR"]["factors"][0]["probability_true"] == pytest.approx(6 / 7)


def test_rejects_native_screen_that_reached_the_ceiling(tmp_path: Path) -> None:
    sources, task_package, native = _write_inputs(tmp_path)
    payload = _load(native)
    payload["native_reached_ceiling"] = True
    atomic_write_json(native, payload)

    with pytest.raises(ValueError, match="reached the frozen ceiling"):
        prepare(
            source_root=sources,
            task_package_root=task_package,
            native_screen_result=native,
            output=tmp_path / "prepared",
        )
