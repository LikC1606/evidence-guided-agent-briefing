import json
from io import BytesIO, StringIO
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from scripts import benchmark_appworld_agent as runner
from scripts.benchmark_appworld_agent import FENCE, model_replay_inputs


@pytest.mark.skipif(sys.version_info < (3, 11), reason="The AppWorld worker uses Python 3.11 traceback positions")
@pytest.mark.parametrize(("code", "receiver", "shape"), [
    ("rows['items']", "rows", {"type": "list", "length": 1, "first_item": {
        "type": "dict", "keys": ["file_type"], "length": 1,
    }}),
    ("rows[0]['missing']", "rows[0]", {"type": "dict", "keys": ["file_type"], "length": 1}),
    ("[row.get('name') for row in paths]", "row", {"type": "str"}),
])
def test_failed_access_reports_the_actual_receiver_without_values(code, receiver, shape):
    state = {"rows": [{"file_type": "private-file-value"}], "paths": ["private-path-value"],
             "row": {"outer_binding": "private-outer-value"}}
    with pytest.raises((TypeError, KeyError, AttributeError)) as caught:
        exec(compile(code, "<ipython-input-1-test>", "exec"), state)
    result = SimpleNamespace(info=SimpleNamespace(raw_cell=code), error_in_exec=caught.value)

    observed = runner.observe_error_shape(code, result)

    assert observed == {"receiver": receiver, "shape": shape}
    text = runner.cell_observation({"observation": "Execution failed.", "response_shape": observed})
    assert receiver in text and "private-" not in text


def test_response_shape_does_not_call_a_function_again_to_find_a_value():
    calls = []

    def get_rows():
        calls.append(1)
        return []

    code = "get_rows()['items']"
    with pytest.raises(TypeError) as caught:
        exec(compile(code, "<ipython-input-1-test>", "exec"), {"get_rows": get_rows})
    result = SimpleNamespace(info=SimpleNamespace(raw_cell=code), error_in_exec=caught.value)

    assert runner.observe_error_shape(code, result) is None
    assert calls == [1]


def test_missing_argument_feedback_uses_native_rejection_and_public_fields():
    code = "apis.docs_app.create_file(path='private-value', content=text)"
    document = {"name": "file_path", "type": "string", "description": "File path."}
    endpoint = "docs_app", "create_file"
    docs = {endpoint: {"method": "POST", "parameters": [document, {"name": "content"}]}}
    header = "Execution failed. Traceback:\nException: Response status code is 422:\n"
    result = {
        "observation": header + json.dumps({"message": "file_path: Field required\nundocumented: Field required"}),
        "api_calls": [
            {"app": endpoint[0], "api": endpoint[1], "method": "post", "status": 200},
            {"app": endpoint[0], "api": endpoint[1], "method": "post", "exception": "Exception"},
        ],
    }

    observed = runner.required_arguments_event(runner.execution_error_key(code, result), result, docs)

    assert observed == {"endpoint": list(endpoint), "missing": [document],
                        "undocumented_keywords_in_cell": ["path"], "confirmed_writes": True}
    feedback = runner.required_arguments_text(observed)
    assert "File path." in feedback and "Earlier writes succeeded" in feedback
    assert "private-value" not in feedback
    result["observation"] = header + json.dumps({"message": "file_path: Input should be a string"})
    assert runner.required_arguments_event(runner.execution_error_key(code, result), result, docs) is None


def test_session_binding_requires_an_unambiguous_documented_token_use():
    docs = {}
    for app in ("notes", "mail"):
        docs[app, "login"] = {"method": "POST", "parameters": [
            {"name": "username", "description": "Your account email."}, {"name": "password"},
        ]}
        docs[app, "show_items"] = {"parameters": [{"name": "access_token"}]}
    result = {"observation": 'Execution failed. Traceback:\nFile "<python-input>", line 2, in <module>\n'
             "NameError: name 'saved_token' is not defined", "api_calls": [], "remaining_apis": 10}
    code = "apis.mail.show_items(access_token=other_token)\napis.notes.show_items(access_token=saved_token)"
    error = runner.execution_error_key(code, result)

    binding = runner.missing_session_binding(error, result, docs)

    assert binding == {"app": "notes", "name": "saved_token"}
    assert "saved_token = egab_login('notes')" in runner.session_binding_text(binding)
    ambiguous = code + "; apis.mail.show_items(access_token=saved_token)"
    assert runner.missing_session_binding(runner.execution_error_key(ambiguous, result), result, docs) is None
    assert runner.missing_session_binding(error, result | {"remaining_apis": 2}, docs) is None


def test_repeated_read_uses_the_observed_page_without_guessing_an_empty_successor():
    endpoint = "notes", "list_notes"
    docs = {endpoint: {"method": "GET", "parameters": [
        {"name": "page_index", "default": 0}, {"name": "page_limit", "default": 5},
    ]}}
    call = {"app": "notes", "api": "list_notes", "method": "get", "status": 200,
            "scope": "query-a", "list_length": 5}
    first = {"step": 1, "code": "print(apis.notes.list_notes())",
             "observation": "five records", "api_calls": [call]}
    repeat = first | {"step": 2}
    event = runner.repeated_read_event(first, repeat, docs)
    assert event is not None
    assert "set page_index=1" in runner.repeated_read_text(event)
    for changed in (call | {"scope": "query-b"}, call | {"page_index": 1}):
        assert runner.repeated_read_event(first, repeat | {"api_calls": [changed]}, docs) is None
    assert runner.repeated_read_event(first, repeat | {"step": 3}, docs) is None
    assert runner.repeated_read_event(first, repeat | {"api_calls": [call, call]}, docs) is None
    assert runner.repeated_read_event(first, repeat, {endpoint: {"method": "POST"}}) is None
    empty = first | {"observation": "[]", "api_calls": [call | {"page_index": 4, "list_length": 0}]}
    text = runner.repeated_read_text(runner.repeated_read_event(empty, empty | {"step": 2}, docs))
    assert "page_index=4" in text and "page_index=5" not in text


def test_native_binding_logs_in_to_the_selected_simulator_app_and_preserves_an_existing_binding():
    endpoint = {"method": "POST", "parameters": [
        {"name": "username", "description": "Your account email."}, {"name": "password"},
    ]}
    calls = []

    def request(app, api, **kwargs):
        calls.append((app, api))
        if (app, api) == ("supervisor", "show_profile"):
            return {"email": "example@example.test"}
        if (app, api) == ("supervisor", "show_account_passwords"):
            return [{"account_name": "notes", "password": "fixture-password"}]
        assert (app, api) == ("notes", "login")
        assert kwargs == {"username": "example@example.test", "password": "fixture-password"}
        return {"access_token": "fixture-token"}

    binding = {"app": "notes", "name": "saved_token"}
    docs = {("notes", "login"): endpoint}
    namespace = {}
    assert runner.bind_session_variable(request, namespace, docs, binding)
    assert not runner.bind_session_variable(request, namespace, docs, binding)
    assert namespace == {"saved_token": "fixture-token"}
    assert calls == [("supervisor", "show_profile"), ("supervisor", "show_account_passwords"), ("notes", "login")]


def test_recovery_reconstructs_actor_inputs_without_echoing_a_truncated_reply():
    initial = [{"role": "user", "content": "Inspect the records."}]
    cell = FENCE + "python\nprint('records')\n" + FENCE
    trace = [
        {"response": cell, "observation": "records: 3"},
        {"response": "truncated explanation", "empty_action": True},
        {"response": "second incomplete reply", "empty_action": True},
        {"response": cell, "observation": "records: 4"},
        {"response": cell, "observation": "done"},
    ]

    _, preceding, first, second, resumed = model_replay_inputs(initial, trace)

    assert first[:-1] == second[:-1] == preceding[:-1]
    assert first[-1]["content"].startswith(preceding[-1]["content"])
    assert second[-1]["content"].startswith(first[-1]["content"])
    assert "No code was executed" in first[-1]["content"]
    assert "Recovery attempt 2" in second[-1]["content"]
    assert resumed[:len(preceding)] == preceding
    assert "records: 4" in resumed[-1]["content"]
    assert all("incomplete reply" not in message["content"] for message in resumed)


def test_replay_only_stops_when_a_recorded_reply_is_missing(tmp_path, monkeypatch):
    source = tmp_path / "source" / "episode"
    source.mkdir(parents=True)
    (source / "task.json").write_text(json.dumps({"instruction": "Inspect the inventory."}))
    (source / "trajectory.jsonl").write_text("")
    out = tmp_path / "runs"
    out.mkdir()
    monkeypatch.setattr(runner, "setup_worker", lambda *_: [])
    monkeypatch.setattr(runner.subprocess, "Popen", lambda *_, **__: SimpleNamespace(poll=lambda: 0))
    monkeypatch.setattr(runner, "receive", lambda _: {"instruction": "Inspect the inventory."})
    monkeypatch.setattr(runner, "prompt_messages", lambda *_: [])

    def unexpected_inference(*_):
        pytest.fail("Replay-only episodes must not call the model")

    monkeypatch.setattr(runner, "model_call", unexpected_inference)
    args = SimpleNamespace(
        out=out, mode="commit-pagination", model_replay=source.parent,
        replay_only=True, apis=800, steps=30,
    )
    with pytest.raises(RuntimeError, match="No recorded model reply matches the input at turn 1"):
        runner.solve(args, "episode", "")


def test_receipt_actor_branches_at_the_same_empty_reply_with_or_without_repair(tmp_path, monkeypatch):
    task = {"instruction": "Inspect the records and finish."}
    initial = [{"role": "user", "content": task["instruction"]}]
    usage = {"prompt_tokens": 5, "completion_tokens": 5}
    fetch = "print('records')"
    submit = "apis.supervisor.complete_task()"
    replies = [f"{FENCE}python\n{fetch}\n{FENCE}", "Incomplete reply", f"{FENCE}python\n{submit}\n{FENCE}"]
    executions, requests = [], []

    def execute(_, code):
        executions.append(code)
        return {"observation": "Three records." if code == fetch else "", "api_calls": [],
                "complete": code == submit, "remaining_apis": 800}

    def call(_, messages, **kwargs):
        requests.append(messages)
        return (replies[len(requests) - 1] if len(requests) <= 3 else replies[-1], usage, "stop")

    monkeypatch.setattr(runner, "prompt_messages", lambda *_: initial)
    monkeypatch.setattr(runner, "setup_worker", lambda *_: [])
    monkeypatch.setattr(runner, "receive", lambda _: task)
    monkeypatch.setattr(runner.subprocess, "Popen", lambda *_, **__: SimpleNamespace(
        stdin=StringIO(), poll=lambda: 0, wait=lambda timeout: 0,
    ))
    monkeypatch.setattr(runner.subprocess, "run", lambda command, **_: runner.write_json(
        Path(command[-1]) / "score.json", {"success": True},
    ))
    monkeypatch.setattr(runner, "model_call", call)
    monkeypatch.setattr(runner, "execute", execute)
    config = dict(root=tmp_path, mode="commit-page-check-receipt", steps=3, apis=800, docs={})

    for arm, flags in (("archive", {}), ("repair", {"repair_empty_action": True}),
                       ("live-control", {"resume_at_empty_action": True})):
        out = tmp_path / arm
        out.mkdir()
        source = {} if arm == "archive" else {"model_replay": tmp_path / "archive"}
        count, offset = len(requests), len(executions)
        result = runner.solve(SimpleNamespace(**config, **source, **flags, out=out), "case", "")
        assert result["complete"] and result["model_calls"] == 3
        assert len(requests) - count == result["new_model_calls"] == (3 if arm == "archive" else 1)
        assert executions[offset:] == ([fetch, submit] if arm == "repair" else [fetch, "", submit])
        if arm == "repair":
            assert "Three records." in requests[-1][-1]["content"]
            assert "No code was executed" in requests[-1][-1]["content"]
            assert all("Incomplete reply" not in message["content"] for message in requests[-1])
        elif arm == "live-control":
            assert requests[-1] == requests[2]


def test_page_review_live_restart_reuses_the_held_proposal_but_not_its_reply(tmp_path, monkeypatch):
    task = {"instruction": "Count all matching records."}
    usage = {"prompt_tokens": 5, "completion_tokens": 5}
    fetch = "print(apis.records.search())"
    followup = "print(apis.records.search(page_index=1))"
    submit = "apis.supervisor.complete_task(answer=6)"
    endpoint = "records", "search"
    docs = {endpoint: {"parameters": [
        {"name": "page_index", "default": 0}, {"name": "page_limit", "default": 5},
    ]}}
    calls = [{"app": endpoint[0], "api": endpoint[1], "method": "get", "path": "/records/search",
              "scope": "same-query", "status": 200, "list_length": 5}]
    replies = iter([fetch, submit, followup, submit] + [followup, submit] * 3)
    requests, executed = [], []

    def execute(_, code):
        executed.append(code)
        return {"observation": "Five records." if code == fetch else "",
                "api_calls": calls if code == fetch else [],
                "complete": code == submit, "remaining_apis": 799}

    def call(request, timeout):
        requests.append(json.loads(request.data))
        return BytesIO(json.dumps({
            "model": "qwen3.5-4b",
            "usage": usage,
            "choices": [{"message": {"content": f"{FENCE}python\n{next(replies)}\n{FENCE}"},
                         "finish_reason": "stop"}],
        }).encode())

    monkeypatch.setattr(runner, "prompt_messages", lambda *_: [{"role": "user", "content": task["instruction"]}])
    monkeypatch.setattr(runner, "setup_worker", lambda *_: [])
    monkeypatch.setattr(runner, "receive", lambda _: task)
    monkeypatch.setattr(runner.subprocess, "Popen", lambda *_, **__: SimpleNamespace(
        stdin=StringIO(), poll=lambda: 0, wait=lambda timeout: 0,
    ))
    monkeypatch.setattr(runner.subprocess, "run", lambda command, **_: runner.write_json(
        Path(command[-1]) / "score.json", {"success": True},
    ))
    monkeypatch.setattr(runner.urllib.request, "urlopen", call)
    monkeypatch.setattr(runner, "execute", execute)

    config = dict(root=tmp_path, steps=5, apis=800, docs=docs,
                  review_on_page_gap=True, repair_empty_action=True,
                  api_base="http://localhost/v1", model="qwen3.5-4b", seed=42,
                  output_tokens=1536, thinking=False)
    source = tmp_path / "source"
    source.mkdir()
    receipt = "commit-page-check-receipt"
    saved = runner.solve(SimpleNamespace(**config, out=source, mode=receipt), "case", "")
    assert saved["model_calls"] == saved["new_model_calls"] == 4

    for name, mode, budget in (("history", "commit-page-check-history", None),
                               ("receipt", receipt, None), ("reasoning", receipt, 512)):
        out = tmp_path / name
        out.mkdir()
        result = runner.solve(SimpleNamespace(**config, out=out, mode=mode,
                                               model_replay=source, resume_at_page_review=True,
                                               review_thinking_budget=budget), "case", "")
        assert result["complete"] and result["fork_sha256"] == saved["fork_sha256"]
        assert result["new_model_calls"] == 2
        assert executed[-3:] == [fetch, followup, submit]
        assert ("unobserved_next_pages" in requests[-2]["messages"][-1]["content"]) == (mode == receipt)
    assert requests[6:8] == requests[2:4]
    assert requests[8:] == [requests[6] | {
        "chat_template_kwargs": {"enable_thinking": True}, "thinking_token_budget": 512,
    }, requests[7]]


def test_failed_plan_restores_the_receipt_and_still_charges_both_attempts(tmp_path, monkeypatch):
    task = {"instruction": "Count all matching records.", "app_descriptions": {"records": "Records"}}
    initial = [{"role": "user", "content": task["instruction"]}]
    fetch = "print(apis.records.search())"
    submit = "apis.supervisor.complete_task(answer=6)"
    broken_plan = "submit(rows('records', 'missing'))"
    usage = {"prompt_tokens": 5, "completion_tokens": 5}
    docs = {("records", "search"): {"method": "GET", "description": "Find records.", "parameters": [
        {"name": "page_index", "default": 0}, {"name": "page_limit", "default": 5},
    ]}}
    receipt = {"app": "records", "api": "search", "method": "get", "path": "/records/search",
               "scope": "same-query", "status": 200, "list_length": 5}
    monkeypatch.setattr(runner, "prompt_messages", lambda *_: initial)
    monkeypatch.setattr(runner, "setup_worker", lambda *_: [])
    monkeypatch.setattr(runner, "receive", lambda _: task)
    monkeypatch.setattr(runner.subprocess, "Popen", lambda *_, **__: SimpleNamespace(
        stdin=StringIO(), poll=lambda: 0, wait=lambda timeout: 0,
    ))
    monkeypatch.setattr(runner.subprocess, "run", lambda command, **_: runner.write_json(
        Path(command[-1]) / "score.json", {"success": True},
    ))
    monkeypatch.setattr(runner, "execute", lambda _, code: {
        "observation": "First page." if code == fetch else "", "api_calls": [receipt] if code == fetch else [],
        "complete": code == submit, "remaining_apis": 800 - int(code == fetch),
        "native_dispatches": int(code == fetch),
    })
    monkeypatch.setattr(runner, "world_command", lambda _, action: {
        "observation": "No such endpoint", "plan_error": "No such endpoint",
        "api_calls": [], "remaining_apis": 799, "native_dispatches": 0,
    })
    config = dict(root=tmp_path, mode="commit-page-check-receipt", steps=5, apis=800, docs=docs,
                  review_on_page_gap=True, repair_action_plan=True, action_plan="execute")
    requests = {}
    for arm in ("control", "restored"):
        replies = iter([fetch, submit, broken_plan, broken_plan, submit])
        requests[arm] = []

        def call(_, messages, **kwargs):
            requests[arm].append(messages)
            return f"{FENCE}python\n{next(replies)}\n{FENCE}", usage, "stop"

        monkeypatch.setattr(runner, "model_call", call)
        out = tmp_path / arm
        out.mkdir()
        row = runner.solve(SimpleNamespace(**config, out=out,
                                          restore_receipt_on_plan_failure=arm == "restored"), "case", "")
        trace = [json.loads(line) for line in (out / "case" / "trajectory.jsonl").read_text().splitlines()]
        assert row["complete"] and row["model_calls"] == 5 and row["api_calls"] == 1
        assert trace[-2]["action_plan"].get("restored_receipt_context", False) == (arm == "restored")
        assert list(model_replay_inputs(initial, trace))[-1] == requests[arm][-1]
    assert requests["control"][:4] == requests["restored"][:4]
    assert "No such endpoint" in requests["control"][-1][-1]["content"]
    assert "unobserved_next_pages" in requests["restored"][-1][-1]["content"]
    assert all(broken_plan not in msg["content"] for msg in requests["restored"][-1])

    resumed_requests = []

    def resume(_, messages, **kwargs):
        resumed_requests.append(messages)
        return f"{FENCE}python\n{submit}\n{FENCE}", usage, "stop"

    monkeypatch.setattr(runner, "model_call", resume)
    resumed = tmp_path / "resumed"
    resumed.mkdir()
    row = runner.solve(SimpleNamespace(**config, out=resumed, model_replay=tmp_path / "control",
                                      resume_after_plan_failure=True), "case", "")
    assert row["complete"] and row["model_calls"] == 5 and row["new_model_calls"] == 1
    assert resumed_requests == requests["control"][-1:]


@pytest.mark.parametrize("status, compacted", [(None, True), (401, True), (200, False)])
def test_recovery_compacts_failed_receipts_and_replays_the_same_prompt(tmp_path, monkeypatch, status, compacted):
    task = {"instruction": "Rename the document."}
    initial = [{"role": "user", "content": task["instruction"]}]
    actions = ["print('document')", "rename_document()", "rename_document()", "rename_document()", "finish()"]
    failure = "Execution failed. Traceback:\nNameError: name 'new_title' is not defined"
    receipts = []
    if status is not None:
        receipts = [{"method": "post", "app": "drive", "api": "rename", "status": status}]
    if status == 401:
        failure = 'Execution failed. Traceback:\nException: Response status code is 401:\n{"message":"Unauthorized"}'
        receipts[0].pop("status")
        receipts[0]["exception"] = "Exception"
    output = ["document", failure, failure, failure, "done"]
    observed_calls = [[], receipts, receipts, receipts, []]
    calls = []
    replies = []

    def execute(_, code):
        index = len(calls) % len(actions)
        calls.append(code)
        return {"observation": output[index], "api_calls": observed_calls[index], "complete": code == "finish()",
                "remaining_apis": 9}

    def model_call(_, messages, **kwargs):
        replies.append(messages)
        action = actions[len(replies) - 1]
        return (f"{FENCE}python\n{action}\n{FENCE}", {"prompt_tokens": 5, "completion_tokens": 5}, "stop")

    monkeypatch.setattr(runner, "prompt_messages", lambda *_: initial)
    monkeypatch.setattr(runner, "setup_worker", lambda *_: [])
    monkeypatch.setattr(runner.subprocess, "Popen", lambda *_, **__: SimpleNamespace(
        stdin=StringIO(), poll=lambda: 0, wait=lambda timeout: 0,
    ))
    monkeypatch.setattr(runner.subprocess, "run", lambda command, **_: runner.write_json(
        Path(command[-1]) / "score.json", {"success": True},
    ))
    monkeypatch.setattr(runner, "receive", lambda _: task)
    monkeypatch.setattr(runner, "execute", execute)
    monkeypatch.setattr(runner, "model_call", model_call)
    source, replay = [tmp_path / name for name in ("source", "replay")]
    source.mkdir()
    replay.mkdir()
    args = dict(root=tmp_path, mode="react", steps=len(actions), apis=10, recover_repeated_errors=True,
                compact_repeated_errors=True, docs={("drive", "rename"): {"method": "POST"}})

    row = runner.solve(SimpleNamespace(**args, out=source), "episode", "")
    trace = [json.loads(line) for line in (source / "episode/trajectory.jsonl").read_text().splitlines()]

    assert calls == actions and row["model_calls"] == len(actions)
    assert [r["observation"] for r in trace] == output
    assert list(runner.model_replay_inputs(initial, trace)) == replies
    assert replies[-1][:3] == replies[2][:3]
    if compacted:
        assert "3 times in a row" in replies[-1][-1]["content"]
        assert sum("rename_document()" in message["content"] for message in replies[-1]) == 1
    else:
        assert "Some writes succeeded" in replies[-1][-1]["content"]
        assert sum("rename_document()" in message["content"] for message in replies[-1]) == 3

    row = runner.solve(SimpleNamespace(**args, out=replay, model_replay=source, replay_only=True), "episode", "")
    assert row["complete"] and row["new_model_calls"] == 0 and calls == actions * 2
