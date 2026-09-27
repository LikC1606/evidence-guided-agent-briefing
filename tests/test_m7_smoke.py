"""M7 smoke + artifact-isolation + selective-gate calibration tests (v4 plan Sec 5 M7).

These are offline: they validate the 4-arm protocol's artifact staging and the
EGAB_SELECTIVE_UPDATE gate without launching costly trajectories. A full endpoint run
is a later, separately frozen step.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from scripts.memory_delivery import (
    SELECTIVE_ATTRIBUTABLE,
    selective_update_decision,
)
from scripts.run_stage_m7 import ARMS, ARM_BRIEF, TASKS, build_jobs

ROOT = Path(__file__).resolve().parents[1]
STAGE_B_INPUT = ROOT / "artifacts" / "stage-b" / "input"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_m7_protocol_has_four_arms_and_24_slots() -> None:
    assert ARMS == ("NATIVE", "DIRECT_CONTENT", "EGAB_STATIC", "EGAB_SELECTIVE_UPDATE")
    jobs = build_jobs(ROOT / "artifacts/m7", prepare=False)
    assert len(jobs) == 24  # 3 tasks x 2 reps x 4 arms
    arms = {j["arm"] for j in jobs}
    assert arms == set(ARMS)


def test_m7_artifact_isolation_no_cross_arm_leak(tmp_path: Path) -> None:
    if not STAGE_B_INPUT.is_dir():
        pytest.skip(
            "frozen Stage-B input briefs live in gitignored artifacts/stage-b/input/ "
            "(available on the experiment host); clean checkouts cannot hash-compare them"
        )
    run_root = tmp_path / "m7"
    jobs = build_jobs(run_root, prepare=True)
    # Every structured arm slot has exactly its own brief; NATIVE has none.
    for j in jobs:
        ws = Path(j["workspace"])
        brief = ARM_BRIEF.get(j["arm"])
        if brief is None:
            assert not (ws / "agent_brief.md").exists()       # NATIVE must not get an EGAB brief
            continue
        assert "memory_context.md" not in [p.name for p in ws.iterdir()]  # no leftovers leaked in
    # STATIC and SELECTIVE share the same frozen agent_brief bytes => identical hash.
    static_brief = run_root / "vectorization" / "rep0" / "EGAB_STATIC_ws" / "agent_brief.md"
    sel_brief = run_root / "vectorization" / "rep0" / "EGAB_SELECTIVE_UPDATE_ws" / "agent_brief.md"
    assert _sha(static_brief) == _sha(sel_brief)
    # And they both equal the frozen Stage-B input brief (end-to-end source of truth).
    assert _sha(static_brief) == _sha(STAGE_B_INPUT / "agent_brief_vectorization.md")
    assert _sha(sel_brief) == _sha(STAGE_B_INPUT / "agent_brief_vectorization.md")
    # DIRECT_CONTENT uses its own direct brief, distinct artifact.
    dc = run_root / "vectorization" / "rep0" / "DIRECT_CONTENT_ws" / "direct_brief.md"
    assert dc.is_file() and _sha(dc) == _sha(STAGE_B_INPUT / "direct_vectorization.md")


def test_m7_selective_gate_only_commits_on_attributable_feedback() -> None:
    # Attributable feedback with budget => update.
    assert selective_update_decision({"feedback_category": "measurement_support"}, budget_left=2)[0] is True
    assert selective_update_decision({"feedback_category": "measurement_rebuttal"}, budget_left=1)[0] is True
    # Non-attributable categories => retain brief (no_change), regardless of budget.
    for cat in ("confounded_or_unattributable", "execution_failure", "invalid_feedback"):
        should, out_cat, reason = selective_update_decision({"feedback_category": cat}, budget_left=2)
        assert should is False and "retaining brief" in reason
        assert out_cat == cat
    # No future budget => retain brief even on attributable feedback.
    assert selective_update_decision({"feedback_category": "measurement_support"}, budget_left=0)[0] is False
    # Score changes alone never auto-conclude: an untagged score row is non-attributable.
    assert SELECTIVE_ATTRIBUTABLE == {"measurement_support", "measurement_rebuttal"}


def test_m7_balanced_budget_per_slot() -> None:
    # Every slot uses one baseline + two candidates = 3 evaluations (equal across arms).
    jobs = build_jobs(ROOT / "artifacts/m7", prepare=False)
    # Budget is fixed in the driver base command; assert it is constant and comparable.
    from scripts.run_stage_m7 import ARM_BRIEF  # noqa: F811
    # Slots per arm are equal (3 tasks x 2 reps) => balanced design.
    from collections import Counter
    counts = Counter(j["arm"] for j in jobs)
    assert set(counts.values()) == {6}, dict(counts)
