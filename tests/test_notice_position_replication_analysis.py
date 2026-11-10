from copy import deepcopy
import json

import pytest

from paper.analysis import notice_position_replication as replication


def make_rows():
    reference, current = [], []
    for family in range(6):
        for index in range(6):
            task = f"family-{family}-task-{index}"
            for arm in replication.base.ARMS:
                common = {"task": task, "family": f"family-{family}", "arm": arm}
                reference.append({**common, "success": arm == "notice_tail" and index % 2 == 0})
                current.append({**common, "success": arm == "notice_front" and index % 2 == 1})
    return current, reference


def test_difference_resamples_both_models_and_all_arms_as_one_task():
    current, reference = make_rows()
    # Each model's contrast varies by task, but their paired difference is
    # always +1. Independent model/arm resampling would invent uncertainty.
    result = replication.cross_model_difference(list(reversed(current)), reference, samples=100)
    assert result["tasks"] == 36
    assert result["reference_front_minus_tail"] == -.5
    assert result["replication_front_minus_tail"] == .5
    assert result["difference"] == 1
    assert result["stratified_bootstrap_95_percentile_interval"] == [1., 1.]
    assert len(result["paired_tasks"]) == 36
    for block in result["paired_tasks"]:
        assert set(block["reference_success"]) == set(replication.base.ARMS)
        assert set(block["replication_success"]) == set(replication.base.ARMS)


def test_difference_rejects_task_mismatch_and_incomplete_blocks():
    current, reference = make_rows()
    wrong_task = deepcopy(current)
    for row in wrong_task:
        if row["task"] == "family-0-task-0":
            row["task"] = "replacement-task"
    with pytest.raises(AssertionError, match="task IDs differ"):
        replication.cross_model_difference(wrong_task, reference, samples=10)
    with pytest.raises(AssertionError, match="three-arm task blocks"):
        replication.cross_model_difference(current[:-1], reference, samples=10)


def test_summarize_validates_lock_and_task_hash_before_base_analysis(tmp_path, monkeypatch):
    current, reference = make_rows()
    campaign, old = tmp_path / "replication", tmp_path / "reference"
    campaign.mkdir()
    (old / "derived").mkdir(parents=True)
    tasks = [{"id": row["task"], "family": row["family"], "sha256": str(i).zfill(64)}
             for i, row in enumerate(reference) if row["arm"] == "notice_absent"]
    reference_plan = {"model": replication.REFERENCE_MODEL, "tasks": tasks}
    plan = {"model": replication.REPLICATION_MODEL, "tasks": deepcopy(tasks)}
    (old / "plan.json").write_text(json.dumps(reference_plan))
    reference_result = {"campaign": old.name, "episodes": 108, "primary": {"tasks": 36},
                        "plan_sha256": replication.base.digest(old / "plan.json"),
                        "analysis_script_sha256": replication.base.digest(replication.base.__file__)}
    (old / "derived/result.json").write_text(json.dumps(reference_result))
    lock = {"reference_campaign": old.name,
            "reference_plan_sha256": reference_result["plan_sha256"],
            "reference_result_sha256": replication.base.digest(old / "derived/result.json"),
            "base_analyzer_sha256": reference_result["analysis_script_sha256"],
            "replication_analyzer_sha256": replication.base.digest(replication.__file__)}
    (campaign / "replication-lock.json").write_text(json.dumps(lock))
    plan["tasks"][0]["sha256"] = "f" * 64
    (campaign / "plan.json").write_text(json.dumps(plan))
    monkeypatch.setattr(replication.base, "summarize", lambda _: pytest.fail("Base analyzer ran before identity check"))
    with pytest.raises(AssertionError, match="task ID/hash/family mismatch"):
        replication.summarize(campaign, old)
    lock["replication_analyzer_sha256"] = "0" * 64
    (campaign / "replication-lock.json").write_text(json.dumps(lock))
    with pytest.raises(AssertionError, match="Replication analyzer hash mismatch"):
        replication.summarize(campaign, old)
