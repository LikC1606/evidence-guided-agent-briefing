from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.hyperspectral_salinas_multiround_bridge import (
    PROTOCOL_NAME,
    TASK_ID,
    _cell_root,
    analyze_framework,
    select_fresh_discordant_replicates,
)


def _public_contract(framework: str, used: tuple[int, ...]) -> dict[str, object]:
    return {
        "rows": [
            {
                "framework": framework,
                "task_id": TASK_ID,
                "replicate_id": replicate_id,
                "arm": arm,
            }
            for replicate_id in used
            for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
        ]
    }


def test_selects_first_two_unused_discordant_replicates() -> None:
    deep = select_fresh_discordant_replicates(
        framework="deepscientist",
        public_contract=_public_contract(
            "deepscientist", (1, 2, 4, 5, 9, 18)
        ),
    )
    auto = select_fresh_discordant_replicates(
        framework="autoresearch",
        public_contract=_public_contract(
            "autoresearch", (1, 2, 3, 4, 5, 12)
        ),
    )

    assert [row["replicate_id"] for row in deep] == [23, 25]
    assert [row["replicate_id"] for row in auto] == [14, 18]
    assert all(row["stratum"] == "literature_only_true" for row in deep + auto)
    assert all(0.5 <= row["common_random_number"] < 5 / 7 for row in deep + auto)


def test_superseded_protocol_replicates_are_excluded() -> None:
    deep = select_fresh_discordant_replicates(
        framework="deepscientist",
        public_contract=_public_contract(
            "deepscientist", (1, 2, 4, 5, 9, 18)
        ),
        additional_used=(23, 25),
    )
    auto = select_fresh_discordant_replicates(
        framework="autoresearch",
        public_contract=_public_contract(
            "autoresearch", (1, 2, 3, 4, 5, 12)
        ),
        additional_used=(14, 18),
    )

    assert [row["replicate_id"] for row in deep] == [27, 28]
    assert [row["replicate_id"] for row in auto] == [20, 21]


def _write_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _analysis_fixture(
    root: Path,
    *,
    literature_metrics: tuple[tuple[float, float], tuple[float, float]],
) -> None:
    framework = "deepscientist"
    control_metrics = {
        "NATIVE": ((0.90, 0.91), (0.89, 0.90)),
        "UNIFORM_PRIOR": ((0.91, 0.92), (0.90, 0.91)),
        "LITERATURE_PRIOR": literature_metrics,
    }
    rows = []
    order = 1
    for replicate_index, replicate_id in enumerate((23, 25)):
        for arm in ("NATIVE", "UNIFORM_PRIOR", "LITERATURE_PRIOR"):
            cell_id = f"fixture|{framework}|{arm}|{replicate_id}"
            rows.append(
                {
                    "order": order,
                    "cell_id": cell_id,
                    "framework": framework,
                    "arm": arm,
                    "replicate_id": replicate_id,
                    "stratum": "literature_only_true",
                }
            )
            order += 1
            cell_root = _cell_root(root, cell_id)
            _write_json(
                cell_root / "cell_status.json",
                {"status": "complete", "completed_rounds": [1, 2]},
            )
            for round_index, metric in enumerate(
                control_metrics[arm][replicate_index], start=1
            ):
                round_root = cell_root / "rounds" / f"round_{round_index:03d}"
                _write_json(
                    round_root / "agent_report.json",
                    {
                        "status": "ok",
                        "public_selection": {
                            "candidate_valid": True,
                            "candidate_metric": metric,
                            "final_metric": metric,
                            "candidate_promoted": True,
                        },
                        "startup_context_injected": (
                            arm != "NATIVE" and round_index == 1
                        ),
                        "online_prior_update": False,
                        "model_invocations": 1,
                        "model_tokens": 100,
                        "wall_time_seconds": 1.0,
                    },
                )
                _write_json(
                    round_root / "evaluation.json",
                    {"status": "ok", "metrics": {"status": "ok"}},
                )
    _write_json(
        root / PROTOCOL_NAME,
        {
            "rows": rows,
            "target_metric": 0.92,
        },
    )


@pytest.mark.parametrize(
    ("literature_metrics", "expected_status"),
    [
        (((0.93, 0.94), (0.92, 0.93)), "gate_passed"),
        (((0.88, 0.89), (0.89, 0.90)), "gate_failed"),
    ],
)
def test_analyze_framework_applies_frozen_auc_gate(
    tmp_path: Path,
    literature_metrics: tuple[tuple[float, float], tuple[float, float]],
    expected_status: str,
) -> None:
    _analysis_fixture(tmp_path, literature_metrics=literature_metrics)

    analysis = analyze_framework(tmp_path, "deepscientist")

    assert analysis["status"] == expected_status
    assert analysis["checks"]["one_shot_startup_context_audit_passed"] is True
    assert len(analysis["cells"]) == 6
    assert len(analysis["paired_results"]) == 2
    if expected_status == "gate_passed":
        assert analysis["mean_literature_minus_uniform_auc"] == pytest.approx(0.02)
        assert analysis["mean_literature_minus_native_auc"] == pytest.approx(0.03)
    else:
        assert analysis["mean_literature_minus_uniform_auc"] < 0.0
        assert analysis["mean_literature_minus_native_auc"] < 0.0
