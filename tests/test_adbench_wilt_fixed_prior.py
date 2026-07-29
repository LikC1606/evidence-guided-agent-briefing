from __future__ import annotations

import json
from pathlib import Path

import scripts.build_adbench_wilt_fixed_prior as wilt_prior


SOURCE = Path(
    r"D:\My work\external_benchmarks\ADBench\adbench\datasets\Classical\44_Wilt.npz"
)
CACHE = Path(
    r"D:\My work\egab_runs\adbench_speech_prior_v6_neutral_20260719\package\sources"
)


def test_wilt_prior_is_continuous_competing_and_source_grounded(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(
        wilt_prior,
        "_fetch",
        lambda url: (
            b"<html><body>Small number of training samples of diseased trees, "
            b"large number for other land cover. The segments contain spectral "
            b"information from the Quickbird multispectral image bands and texture "
            b"information from the panchromatic (Pan) image band.</body></html>"
        ),
    )
    output = tmp_path / "prior"

    report = wilt_prior.build(output, SOURCE, source_cache=CACHE)

    assert report["task_id"] == "adbench-wilt-supervised-v0"
    assert report["treatment_status"] == "blocked_until_explicit_launch"
    assert report["prior_actionability"]["status"] == "ready"
    assert report["arm_audit"]["crosses_neutral"] is True
    probabilities = report["prior_probabilities_after_robustness"]
    assert min(probabilities.values()) < 0.5 < max(probabilities.values())
    assert report["arm_audit"]["permuted_changes_assignment"] is True
    retrieval = (
        output / "package" / "search" / "retrieval_log.jsonl"
    ).read_text(encoding="utf-8")
    assert wilt_prior.UCI_URL in retrieval
    assert len([line for line in retrieval.splitlines() if line.strip()]) == 6
    literature = json.loads(
        (output / "arms" / "LITERATURE_PRIOR" / "task_start_prior.json").read_text(
            encoding="utf-8"
        )
    )
    assert literature["proposal_space"] == "open"
    assert literature["prior_timing"] == "task_start_frozen"
