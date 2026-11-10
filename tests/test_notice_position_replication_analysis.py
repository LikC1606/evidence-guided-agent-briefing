from copy import deepcopy
import json
import sys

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


@pytest.fixture
def campaign_pair(tmp_path):
    """Synthetic wrapper inputs; these are not model receipts or new evidence."""
    current, reference = make_rows()
    campaign, old = tmp_path / "replication", tmp_path / "reference"
    (campaign / "run").mkdir(parents=True)
    (old / "derived").mkdir(parents=True)
    (old / "run").mkdir()
    tasks = [{"id": row["task"], "family": row["family"], "sha256": str(i).zfill(64)}
             for i, row in enumerate(reference) if row["arm"] == "notice_absent"]
    reference_plan = {"model": replication.REFERENCE_MODEL,
                      "model_revision": replication.REFERENCE_REVISION, "tasks": tasks,
                      "schedule": [{"task": row["task"], "arm": row["arm"]} for row in reference],
                      "seed": 20261022, "max_actor_calls": 29, "egab_max_model_calls": 8,
                      "source_hashes": {"controller.py": "0" * 64},
                      "egab_notice_text": "fixed notice", "public_demonstrations": {"demo": "0" * 64},
                      "input_hashes": {"hf-pinned-tree.json": "0" * 64,
                                       "pilot-plan.json": "0" * 64, "model-path.txt": "0" * 64,
                                       "upstream-base-config.yaml": "0" * 64}}
    plan = {**deepcopy(reference_plan), "model": replication.REPLICATION_MODEL,
            "model_revision": replication.REPLICATION_REVISION}
    plan["input_hashes"]["hf-pinned-tree.json"] = "1" * 64
    (old / "plan.json").write_text(json.dumps(reference_plan))
    (campaign / "plan.json").write_text(json.dumps(plan))
    receipt_hashes = {}
    for row in reference:
        name = f"{row['task']}--{row['arm']}.json"
        receipt_path = old / "run" / name
        receipt_path.write_text(json.dumps({"row": row}))
        receipt_hashes[name] = replication.base.digest(receipt_path)
    (old / "run/rows.json").write_text(json.dumps(reference))
    (campaign / "run/rows.json").write_text(json.dumps(current))
    reference_result = {"campaign": old.name, "episodes": 108,
                        "primary": replication.base.paired(reference, "notice_front", "notice_tail"),
                        "receipt_sha256": receipt_hashes,
                        "plan_sha256": replication.base.digest(old / "plan.json"),
                        "analysis_script_sha256": replication.base.digest(replication.base.__file__)}
    (old / "derived/result.json").write_text(json.dumps(reference_result))
    lock = {"reference_campaign": old.name,
            "reference_plan_sha256": reference_result["plan_sha256"],
            "reference_result_sha256": replication.base.digest(old / "derived/result.json"),
            "base_analyzer_sha256": reference_result["analysis_script_sha256"],
            "replication_analyzer_sha256": replication.base.digest(replication.__file__)}
    (campaign / "replication-lock.json").write_text(json.dumps(lock))
    (campaign / "protocol-lock.json").write_text(json.dumps(
        {"analysis_script_sha256": lock["base_analyzer_sha256"]}))
    return campaign, old, plan, lock


def test_summarize_validates_lock_and_task_hash_before_base_analysis(campaign_pair, monkeypatch):
    campaign, old, plan, lock = campaign_pair
    plan["tasks"][0]["sha256"] = "f" * 64
    (campaign / "plan.json").write_text(json.dumps(plan))
    monkeypatch.setattr(replication.base, "summarize", lambda _: pytest.fail("Base analyzer ran before identity check"))
    with pytest.raises(AssertionError, match="task ID/hash/family mismatch"):
        replication.summarize(campaign, old)
    lock["replication_analyzer_sha256"] = "0" * 64
    (campaign / "replication-lock.json").write_text(json.dumps(lock))
    with pytest.raises(AssertionError, match="Replication analyzer hash mismatch"):
        replication.summarize(campaign, old)


def synthetic_base_result(campaign):
    rows = json.loads((campaign / "run/rows.json").read_text())
    primary = replication.base.paired(rows, "notice_front", "notice_tail")
    primary["stratified_bootstrap_95_percentile_interval"] = [.5, .5]
    arms = {arm: {"successes": sum(row["success"] for row in rows if row["arm"] == arm),
                  "episodes": 36, "mean_model_calls": 0, "mean_prompt_tokens": 0,
                  "mean_generated_tokens": 0,
                  "behaviour": {"zero_environment_step_episodes": 36, "think": 0, "ask": 0, "other": 0}}
            for arm in replication.base.ARMS}
    return {"campaign": campaign.name, "episodes": 108, "primary": primary,
            "analysis_script_sha256": replication.base.digest(replication.base.__file__),
            "protocol_sha256": "0" * 64, "plan_sha256": replication.base.digest(campaign / "plan.json"),
            "scope": "Synthetic fixture scope to be replaced", "arms": arms, "families": {},
            "secondary_descriptive": []}


def test_cli_writes_paired_result_with_verified_reference(campaign_pair, tmp_path, monkeypatch):
    campaign, old, _, lock = campaign_pair
    calls = []

    def analyze(path):
        # Only the existing base-analyzer boundary is stubbed. The wrapper,
        # reference receipt checks, pairing, rendering and CLI use real files.
        calls.append(path)
        return synthetic_base_result(path)

    monkeypatch.setattr(replication.base, "summarize", analyze)
    out = tmp_path / "derived"
    monkeypatch.setattr(sys, "argv", ["notice_position_replication", "--campaign", str(campaign),
                                     "--reference-campaign", str(old), "--out", str(out)])
    replication.main()
    result = json.loads((out / "result.json").read_text())
    report = (out / "result.md").read_text()
    assert calls == [campaign]
    assert result["reference_result_sha256"] == lock["reference_result_sha256"]
    assert result["scope"] == replication.SCOPE
    assert result["secondary_cross_model_descriptive"]["difference"] == 1
    assert result["secondary_cross_model_descriptive"]["bootstrap_samples"] == 20000
    assert result["primary"]["tasks"] == 36
    assert "same-task 14B replication" in report
    assert "+100.00 percentage points" in report
    assert "72 independent tasks" in report


@pytest.mark.parametrize("setting", ["schedule", "seed", "max_actor_calls", "egab_max_model_calls",
                                     "source_hashes", "egab_notice_text", "public_demonstrations",
                                     "input_hashes", "missing_model_hash", "model_revision"])
def test_summarize_rejects_replication_setting_drift(campaign_pair, monkeypatch, setting):
    campaign, old, plan, _ = campaign_pair
    monkeypatch.setattr(replication.base, "summarize", lambda _: pytest.fail("Drift reached base analyzer"))
    if setting == "missing_model_hash":
        del plan["input_hashes"]["model-path.txt"]
    elif setting == "schedule":
        plan[setting].reverse()
    elif setting == "input_hashes":
        plan[setting]["upstream-base-config.yaml"] = "1" * 64
    elif setting in ("source_hashes", "public_demonstrations"):
        plan[setting][next(iter(plan[setting]))] = "1" * 64
    elif type(plan[setting]) is int:
        plan[setting] += 1
    else:
        plan[setting] += "changed"
    (campaign / "plan.json").write_text(json.dumps(plan))
    with pytest.raises(AssertionError, match="settings differ|input hashes differ|model revision mismatch|input hashes missing"):
        replication.summarize(campaign, old)


@pytest.mark.parametrize("target", ["receipt", "rows"])
def test_summarize_rejects_reference_evidence_tampering(campaign_pair, monkeypatch, target):
    campaign, old, _, _ = campaign_pair
    monkeypatch.setattr(replication.base, "summarize", synthetic_base_result)
    if target == "receipt":
        path = next((old / "run").glob("*--notice_front.json"))
        path.write_text(path.read_text() + "\n")
        message = "Reference receipt hash mismatch"
    else:
        path = old / "run/rows.json"
        rows = json.loads(path.read_text())
        rows[0]["success"] = not rows[0]["success"]
        path.write_text(json.dumps(rows))
        message = "Reference row differs from pinned receipt"
    with pytest.raises(AssertionError, match=message):
        replication.summarize(campaign, old)


def test_cli_refuses_existing_output_before_analysis(tmp_path, monkeypatch):
    out = tmp_path / "existing"
    out.mkdir()
    sentinel = out / "result.json"
    sentinel.write_text("existing evidence\n")
    monkeypatch.setattr(replication, "summarize", lambda *_: pytest.fail("Existing output was analyzed"))
    monkeypatch.setattr(sys, "argv", ["notice_position_replication", "--campaign", "unused-new",
                                     "--reference-campaign", "unused-old", "--out", str(out)])
    with pytest.raises(SystemExit) as exc:
        replication.main()
    assert exc.value.code == 2
    assert sentinel.read_text() == "existing evidence\n"
