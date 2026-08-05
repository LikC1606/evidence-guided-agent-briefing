from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from scripts.agent_public_analysis_runtime import (
    METHOD_CANDIDATE_PREFIX,
    array_span,
    array_summary,
    describe_public_inputs,
    emit_method_candidate,
    emit_method_file_candidate,
    load_json,
    load_npz,
    runtime_report,
)


def test_loads_and_describes_public_json_and_npz(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "contract.json").write_text(
        json.dumps({"task_id": "fixture"}), encoding="utf-8"
    )
    np.savez(tmp_path / "train.npz", X=np.array([[1.0, 3.0], [2.0, 7.0]]))

    assert load_json("contract.json")["task_id"] == "fixture"
    arrays = load_npz("train.npz")
    assert arrays["X"].shape == (2, 2)
    assert array_span(arrays["X"], axis=0).tolist() == [1.0, 4.0]
    assert array_summary(arrays["X"])["ptp"] == 6.0

    report = describe_public_inputs(
        json_paths=["contract.json"], npz_paths=["train.npz"]
    )
    assert report["runtime"]["contract_version"] == "egab.public_analysis_runtime.v1"
    assert report["runtime"]["numpy"] == np.__version__
    assert report["npz"]["train.npz"]["arrays"]["X"]["finite_count"] == 4


def test_rejects_inputs_outside_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "outside.json"
    outside.write_text("{}\n", encoding="utf-8")
    monkeypatch.chdir(workspace)

    with pytest.raises(ValueError, match="inside the round workspace"):
        load_json(outside)


def test_emits_public_validation_to_exact_method_binding(capsys) -> None:
    source = "VALUE = 1\n"

    payload = emit_method_candidate(
        source,
        hypothesis_id="H1",
        validation_kind="cross_validation",
        metric_key="nmse",
        candidate_metric=0.2,
        reference_metric=0.4,
        metric_direction="decrease",
        parameter_source="coefficients fitted on public folds",
        prior_property_id="P1",
        prior_test_outcome="supports",
    )

    output = capsys.readouterr().out.strip()
    assert output.startswith(METHOD_CANDIDATE_PREFIX)
    assert json.loads(output.removeprefix(METHOD_CANDIDATE_PREFIX)) == payload
    assert payload["method_sha256"] == __import__("hashlib").sha256(
        source.encode("utf-8")
    ).hexdigest()


def test_emits_v2_binding_with_simple_positional_api(capsys) -> None:
    payload = emit_method_candidate(
        "VALUE = 1\n", 0.2, 0.4, "supports", validation_kind="heldout"
    )

    assert payload == {
        "contract_version": "egab.analysis_method_candidate.v2",
        "method_sha256": __import__("hashlib").sha256(b"VALUE = 1\n").hexdigest(),
        "method_source": "VALUE = 1\n",
        "validation_kind": "heldout",
        "candidate_metric": 0.2,
        "reference_metric": 0.4,
        "prior_test_outcome": "supports",
    }
    assert capsys.readouterr().out.startswith(METHOD_CANDIDATE_PREFIX)


def test_accepts_support_edge_validation_kind(capsys) -> None:
    payload = emit_method_candidate(
        "VALUE = 1\n", 0.2, 0.4, "supports", validation_kind="support_edge"
    )

    assert payload["validation_kind"] == "support_edge"
    assert capsys.readouterr().out.startswith(METHOD_CANDIDATE_PREFIX)


def test_accepts_natural_metric_aliases_and_runtime_details(capsys) -> None:
    payload = emit_method_candidate(
        "VALUE = 1\n",
        public_generalization_metric=0.2,
        matched_reference_metric=0.4,
        prior_test_outcome="inconclusive",
    )

    assert payload["candidate_metric"] == 0.2
    assert payload["reference_metric"] == 0.4
    report = runtime_report({"folds": 5})
    assert report["analysis"] == {"folds": 5}
    capsys.readouterr()


def test_emits_binding_from_exact_final_method_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    monkeypatch.chdir(tmp_path)
    raw = b"VALUE = 1\r\n"
    (tmp_path / "method.py").write_bytes(raw)

    payload = emit_method_file_candidate(
        "method.py",
        hypothesis_id="H1",
        validation_kind="heldout",
        metric_key="nmse",
        candidate_metric=0.2,
        reference_metric=0.4,
        metric_direction="decrease",
        parameter_source="public held-out split",
        prior_property_id=None,
        prior_test_outcome="not_available",
    )

    assert payload["method_source"].encode("utf-8") == raw
    assert payload["method_sha256"] == __import__("hashlib").sha256(raw).hexdigest()
    assert capsys.readouterr().out.startswith(METHOD_CANDIDATE_PREFIX)


def test_method_binding_rejects_in_sample_metric() -> None:
    with pytest.raises(ValueError, match="estimate public generalization"):
        emit_method_candidate(
            "VALUE = 1\n",
            hypothesis_id="H1",
            validation_kind="in_sample",
            metric_key="nmse",
            candidate_metric=0.1,
            reference_metric=0.2,
            metric_direction="decrease",
            parameter_source="public fit",
            prior_property_id=None,
            prior_test_outcome="not_available",
        )


@pytest.mark.parametrize("relative", ["owner/data.json", "hidden/data.json", ".ds/data.json"])
def test_rejects_owner_hidden_and_runtime_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, relative: str
) -> None:
    monkeypatch.chdir(tmp_path)
    path = tmp_path / relative
    path.parent.mkdir(parents=True)
    path.write_text("{}\n", encoding="utf-8")

    with pytest.raises(ValueError, match="forbidden"):
        load_json(relative)
