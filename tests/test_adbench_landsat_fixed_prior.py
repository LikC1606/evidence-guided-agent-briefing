from __future__ import annotations

from pathlib import Path

from scripts.build_adbench_landsat_fixed_prior import (
    ADBENCH_SOURCE_SHA256,
    TASK_ID,
    _prior_candidate,
    _cached_page,
    _retrieval_records,
    _task_contract,
    _task_facts,
)
from scripts.latent_scientific_prior import LATENT_PRIOR_CANDIDATE_CONTRACT
from scripts.task_prior_contracts import TASK_CONTRACT


SOURCE = Path(
    r"D:\My work\external_benchmarks\ADBench\adbench\datasets\Classical\19_landsat.npz"
)


def test_landsat_prior_contract_keeps_open_factor_space() -> None:
    contract = _task_contract()
    candidate = _prior_candidate()

    assert contract["contract_version"] == TASK_CONTRACT
    assert contract["task_id"] == TASK_ID
    assert "Native screening outcomes" in contract["forbidden_inputs"]
    assert candidate["contract_version"] == LATENT_PRIOR_CANDIDATE_CONTRACT
    assert len(candidate["properties"]) == 4
    assert all("method.py" not in row["proposition"] for row in candidate["properties"])


def test_landsat_task_facts_match_frozen_source() -> None:
    assert SOURCE.is_file()
    facts = _task_facts(SOURCE).decode("utf-8")

    assert ADBENCH_SOURCE_SHA256 == "ba17e2158c07469597b89db49d3982c874c6b713ff6670721ddc88969da77987"
    assert "training positive rows: 800" in facts
    assert "training feature columns: 36" in facts
    assert "feature standard-deviation ratio: 1.013449641703" in facts
    assert "standardized effective rank: 2.732113398570" in facts


def test_cached_sources_are_rehashed_before_reuse() -> None:
    cache = Path(
        r"D:\My work\egab_runs\adbench_speech_prior_v6_neutral_20260719\package\sources"
    )
    raw, parsed, record = _cached_page(
        cache,
        source_id="S001",
        url=(
            "https://proceedings.neurips.cc/paper_files/paper/2022/hash/"
            "cf93972b116ca5268827d575f2cc226b-Abstract-Datasets_and_Benchmarks.html"
        ),
    )

    assert raw and parsed
    assert record["cache_reused"] is True
    assert len(str(record["cache_raw_sha256"])) == 64


def test_retrieval_trace_records_cache_hits() -> None:
    candidates, log = _retrieval_records(cache_reused=True)

    assert len(candidates) == 6
    assert all(row["status"] == "retained" for row in candidates)
    assert log.count('"cache_reused": true') == 5
    assert log.count('"cache_reused": false') == 1
