import json

import pytest

from paper.analysis.prepare_notice_control import FAMILIES, digest, prepare


def fixture_pool(tmp_path):
    tasks = []
    for family, prefix in FAMILIES.items():
        for index in range(3):
            relative = f"json_2.1.1/valid_seen/{prefix}-Object-{index}/trial/game.tw-pddl"
            path = tmp_path / "data" / relative
            path.parent.mkdir(parents=True)
            path.write_text(f"public-game-{family}-{index}")
            if index == 0:
                tasks.append({"id": family, "family": family, "gamefile": relative,
                              "sha256": digest(path)})
    pilot = tmp_path / "pilot-plan.json"
    pilot.write_text(json.dumps({"split": "valid_seen", "train_eval": "eval_in_distribution",
                                 "tasks": tasks}))
    exposure = tmp_path / "exposure.json"
    exposure.write_text(json.dumps({"excluded_valid_seen": [t["gamefile"] for t in tasks],
                                   "exposure_manifest_files": [{"path": str(pilot), "sha256": digest(pilot)}]}))
    return exposure, tasks


def test_selection_excludes_exposed_and_preserves_pilot(tmp_path):
    exposure, tasks = fixture_pool(tmp_path)
    result = prepare(tmp_path, exposure, 2)
    assert result == prepare(tmp_path, exposure, 2)
    assert result["tasks"][:6] == tasks
    assert len(result["confirmation_task_ids"]) == 12
    selected = result["tasks"][6:]
    assert not {t["gamefile"] for t in selected} & {t["gamefile"] for t in tasks}
    assert all(sum(t["family"] == family for t in selected) == 2 for family in FAMILIES)
    assert all(t["sha256"] == digest(tmp_path / "data" / t["gamefile"]) for t in selected)


def test_selection_rejects_insufficient_or_drifted_inventory(tmp_path):
    exposure, _ = fixture_pool(tmp_path)
    with pytest.raises(ValueError, match="Insufficient"):
        prepare(tmp_path, exposure, 3)
    (tmp_path / "pilot-plan.json").write_text((tmp_path / "pilot-plan.json").read_text() + "\n")
    with pytest.raises(ValueError, match="Exposure source changed"):
        prepare(tmp_path, exposure, 2)
