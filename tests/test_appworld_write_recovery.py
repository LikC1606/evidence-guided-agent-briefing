import pytest

from scripts.benchmark_appworld_agent import (
    cell_observation,
    try_application_write,
    write_recovery_event,
)


DOCS = {
    ("todoist", "close_task"): {"method": "POST"},
    ("todoist", "show_task"): {"method": "GET"},
    ("supervisor", "complete_task"): {"method": "POST"},
}


def closed(task_id):
    return {"method": "post", "app": "todoist", "api": "close_task",
            "path": f"/todoist/tasks/{task_id}/close", "status": 200}


def failed_cell(*calls):
    return {"observation": "Execution failed. Traceback:\nHTTP error",
            "complete": False, "remaining_apis": 12, "api_calls": list(calls)}


def test_interrupted_write_cell_keeps_confirmed_and_uncertain_results_separate():
    failed = {k: v for k, v in closed(17).items() if k != "status"} | {"exception": "Exception"}
    cell = failed_cell(closed(16), failed)
    evidence = write_recovery_event(cell, [closed(12)], set(), DOCS, "receipts")
    advice = write_recovery_event(cell, [closed(12)], set(), DOCS, "advice")

    assert evidence["endpoint"] == advice["endpoint"] == "POST todoist.close_task"
    assert evidence["receipts"]["writes_in_this_cell"]["POST todoist.close_task"] == {
        "confirmed": 1, "unconfirmed": 1,
    }
    assert evidence["receipts"]["confirmed_path_examples_in_this_cell_for_interrupted_endpoint"] == [
        "/todoist/tasks/16/close",
    ]
    assert evidence["receipts"]["earlier_confirmed_calls_to_interrupted_endpoint"] == 1
    prompt = cell_observation(cell | {"write_recovery": evidence})
    assert prompt.startswith(cell_observation(cell | {"write_recovery": advice}))
    assert "/todoist/tasks/17/close" in prompt


def test_no_recovery_for_an_unrelated_error_or_a_used_endpoint():
    failed = closed(17) | {"status": 409}
    final_read = {"method": "get", "app": "todoist", "api": "show_task",
                  "path": "/todoist/tasks/16", "exception": "Exception"}
    completed = {"method": "post", "app": "supervisor", "api": "complete_task",
                 "path": "/supervisor/complete_task", "exception": "Exception"}
    assert write_recovery_event(failed_cell(closed(16), final_read), [], set(), DOCS, "receipts") is None
    assert write_recovery_event(failed_cell(completed), [], set(), DOCS, "receipts") is None
    assert write_recovery_event(
        failed_cell(failed), [], {"POST todoist.close_task"}, DOCS, "receipts",
    ) is None


def test_batch_recovery_covers_an_existing_first_target_or_a_partial_loop():
    failed = closed(17) | {"status": 409}
    partial = write_recovery_event(failed_cell(closed(16), failed), [], set(), DOCS, "batch")
    assert "egab_try_write('todoist', 'close_task', **params)" in cell_observation(
        failed_cell(failed) | {"write_recovery": partial},
    )
    assert write_recovery_event(failed_cell(failed), [], set(), DOCS, "batch") is None

    duplicate = failed_cell(failed)
    duplicate["observation"] += '\n{"message":"The task is already closed."}'
    assert write_recovery_event(duplicate, [], set(), DOCS, "batch")["batch_tool"]


def test_try_write_returns_the_native_rejection_and_preserves_budget_errors():
    class Response:
        status_code = 409

        def json(self):
            return {"message": "The task is already closed."}

    class Requester:
        client = object()

        def _request(self, app, endpoint, *, client, track, raise_on_failure, task_id):
            assert client is self.client and track
            if task_id == 18:
                raise RuntimeError("Episode API budget exhausted.")
            if raise_on_failure:
                raise RuntimeError("The task is already closed.")
            return Response()

    requester = Requester()
    assert try_application_write(requester, DOCS, "todoist", "close_task", {"task_id": 17}) == {
        "status_code": 409, "body": {"message": "The task is already closed."},
    }
    with pytest.raises(TypeError, match="quoted strings"):
        try_application_write(requester, DOCS, {}, "close_task", {"task_id": 17})
    with pytest.raises(RuntimeError, match="budget exhausted"):
        try_application_write(requester, DOCS, "todoist", "close_task", {"task_id": 18})
    with pytest.raises(ValueError, match="documented application write"):
        try_application_write(requester, DOCS, "supervisor", "complete_task", {})
