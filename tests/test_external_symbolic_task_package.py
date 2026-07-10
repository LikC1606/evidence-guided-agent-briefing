import csv
import hashlib
import json
from pathlib import Path

import pytest

from scripts.prepare_external_symbolic_task import prepare_task


ROOT = Path(__file__).resolve().parents[1]
CATALOG = Path(__file__).parent / "fixtures" / "external_symbolic_source_catalog.json"
POLICY_SOURCE = ROOT / "examples" / "minimal" / "task"


def test_prepare_task_builds_canonical_isolated_arms(tmp_path: Path) -> None:
    result = prepare_task(
        CATALOG,
        tmp_path,
        policy_source=POLICY_SOURCE,
        seed=20260711,
        pilot_count=3,
        paper_count=6,
    )
    task_root = Path(result["task_root"])

    no_brief = task_root / "arm_artifacts" / "NO_BRIEF"
    free_text = task_root / "arm_artifacts" / "FREE_TEXT_BRIEF"
    verified = task_root / "arm_artifacts" / "VERIFIED_POLICY_BRIEF"
    assert (no_brief / "empty_artifact_declaration.json").is_file()
    assert not (no_brief / "agent_brief.md").exists()
    assert (free_text / "free_text_brief.md").is_file()
    assert not (free_text / "policy_ir.json").exists()
    assert (verified / "agent_brief.md").is_file()
    assert (verified / "policy_ir.json").is_file()

    free_manifest = json.loads((free_text / "mount_manifest.json").read_text(encoding="utf-8"))
    verified_manifest = json.loads((verified / "mount_manifest.json").read_text(encoding="utf-8"))
    assert free_manifest["evidence_fingerprint"] == verified_manifest["evidence_fingerprint"]
    hashes = list(csv.DictReader((task_root / "arm_artifacts" / "artifact_hashes.csv").open(encoding="utf-8")))
    assert [row["arm"] for row in hashes] == ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"]
    context = json.loads((task_root / "task_context.json").read_text(encoding="utf-8"))
    assert context["allowed_edits"] == ["strategy.json"]
    assert context["suite_problem_counts"] == {"pilot": 3, "paper": 6}
    assert result["verification_status"] == "ok"


def test_prepare_task_copies_frozen_runtime_and_hashes_every_file(tmp_path: Path) -> None:
    result = prepare_task(
        CATALOG,
        tmp_path,
        policy_source=POLICY_SOURCE,
        seed=20260711,
        pilot_count=3,
        paper_count=6,
    )
    task_root = Path(result["task_root"])
    expected_runtime = {
        "external_symbolic_executor.py",
        "external_symbolic_scorer.py",
        "build_symbolic_public_feedback.py",
        "symbolic_strategy_contract.py",
    }
    assert expected_runtime == {
        path.name for path in (task_root / "frozen" / "scripts").glob("*.py") if path.name != "__init__.py"
    }
    pilot_starter = json.loads((task_root / "starter_strategy.json").read_text(encoding="utf-8"))
    paper_starter = json.loads((task_root / "starter_strategy_paper.json").read_text(encoding="utf-8"))
    assert len(pilot_starter["formula_strategies"]) == 3
    assert len(paper_starter["formula_strategies"]) == 6

    hash_path = task_root / "frozen_artifact_hashes.csv"
    rows = list(csv.DictReader(hash_path.open(encoding="utf-8")))
    actual_files = {
        path.relative_to(task_root).as_posix()
        for path in task_root.rglob("*")
        if path.is_file() and path != hash_path
    }
    assert {row["path"] for row in rows} == actual_files
    for row in rows:
        assert hashlib.sha256((task_root / row["path"]).read_bytes()).hexdigest() == row["sha256"]


def test_prepare_task_rejects_incomplete_policy_source(tmp_path: Path) -> None:
    policy_source = tmp_path / "incomplete"
    policy_source.mkdir()
    (policy_source / "evidence_registry.json").write_text("[]\n", encoding="utf-8")

    with pytest.raises(FileNotFoundError, match="reviewed_memo_v2.md"):
        prepare_task(
            CATALOG,
            tmp_path / "output",
            policy_source=policy_source,
            seed=20260711,
            pilot_count=3,
            paper_count=6,
        )
