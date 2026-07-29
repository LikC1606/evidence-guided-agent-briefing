from pathlib import Path

import scripts.build_cmapss_fd002_fixed_prior as cmapss
from scripts.latent_scientific_prior import contains_route_directive


class _Page:
    def __init__(self, text: str) -> None:
        self.text = text

    def extract_text(self) -> str:
        return self.text


class _Reader:
    def __init__(self, _: Path) -> None:
        self.pages = [
            _Page("speci-\nfic device’s \u201cregime\u201d"),
            _Page("steady\tstate"),
        ]


def test_pdf_text_is_deterministically_normalized(monkeypatch) -> None:
    monkeypatch.setattr(cmapss, "PdfReader", _Reader)

    assert cmapss._pdf_text(Path("unused.pdf")) == (
        b'specific device\'s "regime" steady state\n'
    )


def test_prior_has_two_open_hypothesis_factors_and_explicit_counterevidence() -> None:
    candidate = cmapss._prior_candidate()
    factors = candidate["properties"]

    assert [row["property_id"] for row in factors] == [
        "P_regime_baseline_shift",
        "P_healthy_stage_plateau",
    ]
    assert all(
        not contains_route_directive(text)
        for row in factors
        for text in (
            row["proposition"],
            *row["scope_conditions"],
            *row["observable_implications"],
        )
    )
    plateau = factors[1]
    assert any(
        row["evidence_id"] == "E203" and row["directional_support"] < 0
        for row in plateau["evidence_assessments"]
    )


def test_retrieval_log_freezes_only_declared_open_sources() -> None:
    candidates, log = cmapss._retrieval_records()

    assert {row["source_id"] for row in candidates} == set(cmapss.SOURCE_RECORDS)
    assert all(row["acquisition_mode"] == "open_access_full_text" for row in candidates)
    assert log.count("\n") == len(candidates)
