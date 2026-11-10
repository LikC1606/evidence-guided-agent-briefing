from paper.analysis.notice_position_control import action_timing, paired, stratified_interval


def test_paired_uses_tasks_and_bootstrap_retains_pairs():
    rows = [{"task": f"task-{i}", "family": f"family-{i % 2}", "arm": arm, "success": value}
            for i in range(8) for arm, value in
            (("notice_absent", False), ("notice_front", True), ("notice_tail", False))]
    primary = paired(rows, "notice_front", "notice_tail")
    assert primary["tasks"] == 8 and primary["wins"] == 8
    assert primary["exact_mcnemar_p"] == 2 / 256
    assert stratified_interval(rows, samples=100) == [1., 1.]
    for row in rows:
        row["success"] = row["task"] in ("task-0", "task-1")
    assert paired(rows, "notice_front", "notice_tail")["ties"] == 8
    assert stratified_interval(rows, samples=100) == [0., 0.]


def test_action_timing_uses_executed_steps_not_output_labels():
    receipt = {"actor_prompt_records": [{"public_steps_before": n} for n in (0, 0, 0, 2, 2)],
               "trace": [{}, {}, {}]}
    assert action_timing(receipt) == {"first_environment_step_actor_call": 3,
                                    "longest_actor_streak_without_environment_step": 2}
    receipt["actor_prompt_records"] = [{"public_steps_before": 0}] * 4
    receipt["trace"] = []
    assert action_timing(receipt) == {"first_environment_step_actor_call": None,
                                    "longest_actor_streak_without_environment_step": 4}
