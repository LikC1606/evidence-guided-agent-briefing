from __future__ import annotations

import json
from pathlib import Path

import pytest

import scripts.analyze_matbench_glass_fixed_prior_v9 as analysis


def _execution(replicates: list[int]) -> dict[str, object]:
    return {
        "arms": ["NATIVE", "LITERATURE_PRIOR"],
        "frameworks": ["deepscientist", "autoresearch"],
        "formal_replicate_ids": replicates,
        "formal_rounds": 1,
    }


def test_v9_design_keeps_five_replicates_for_formal_analysis() -> None:
    with pytest.raises(ValueError, match="at least five replicates"):
        analysis._design(_execution([1]))


def test_v9_design_accepts_one_replicate_only_for_pilot_analysis() -> None:
    _, _, replicates, _ = analysis._design(
        _execution([1]), minimum_replicates=1
    )

    assert replicates == ["1"]


def test_v9_pilot_cli_cannot_create_the_formal_public_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        analysis,
        "analyze_public",
        lambda root, *, pilot: {
            "status": "complete",
            "evidence_tier": "pilot",
            "decision": "pilot_only_expand_replicates_before_hidden",
        },
    )

    result = analysis.main(
        ["--phase", "public", "--root", str(tmp_path), "--pilot"]
    )

    assert result == 0
    report = json.loads(
        (tmp_path / "PUBLIC_PILOT_ANALYSIS.json").read_text(encoding="utf-8")
    )
    assert report["evidence_tier"] == "pilot"
    assert not (tmp_path / "PUBLIC_GATE_ANALYSIS.json").exists()


def test_v9_hidden_analysis_rejects_pilot_mode(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="pilot mode is public-only"):
        analysis.main(
            [
                "--phase",
                "hidden",
                "--root",
                str(tmp_path),
                "--snapshot",
                str(tmp_path / "snapshot"),
                "--pilot",
            ]
        )


def _framework_comparisons(mean: float, wins: int, losses: int) -> dict[str, object]:
    return {
        control: {
            "mean_difference": mean,
            "wins": wins,
            "losses": losses,
        }
        for control in (
            "NATIVE",
            "EVIDENCE_ONLY",
            "UNIFORM_PRIOR",
            "PERMUTED_PRIOR",
        )
    }


def test_v9_public_efficacy_gate_requires_every_framework_and_control() -> None:
    comparisons = {
        "deepscientist": _framework_comparisons(0.01, 3, 1),
        "autoresearch": _framework_comparisons(0.01, 3, 1),
    }

    passed = analysis._public_efficacy_gate(comparisons)
    comparisons["autoresearch"]["PERMUTED_PRIOR"] = {
        "mean_difference": -0.01,
        "wins": 1,
        "losses": 3,
    }
    failed = analysis._public_efficacy_gate(comparisons)

    assert passed["passed"] is True
    assert failed["passed"] is False
    assert failed["checks"]["autoresearch:PERMUTED_PRIOR"]["passed"] is False
