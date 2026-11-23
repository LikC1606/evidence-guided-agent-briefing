from io import BytesIO, StringIO
import json
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request

import pytest

from scripts import benchmark_appworld_agent as runner
from scripts.appworld_chat import open_chat, recoverable_inference_error


CONTEXT_ERROR = {"message": "This model's maximum context length is 32768 tokens.",
                 "param": "input_tokens", "code": 400}


def rejected(request, error):
    return HTTPError(request.full_url, 400, "Bad Request", {}, BytesIO(json.dumps({"error": error}).encode()))


def test_context_retry_keeps_initial_prompt_latest_observation_and_budget():
    messages = [
        {"role": "user", "content": "Example"}, {"role": "assistant", "content": "Example action"},
        {"role": "user", "content": "Actual request"},
        {"role": "assistant", "content": "Old action"}, {"role": "user", "content": "Old output"},
        {"role": "assistant", "content": "Last action"}, {"role": "user", "content": "Latest output"},
    ]
    payload = {"model": "gemma", "messages": messages, "max_tokens": 1536, "seed": 42}
    request = Request("http://localhost/v1/chat/completions", data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"})
    attempts = []
    trimmed = []

    def call(req, timeout):
        assert req.full_url == request.full_url and timeout == 15
        assert "Content-length" not in dict(req.header_items())
        attempts.append(json.loads(req.data))
        if len(attempts) == 1:
            req.add_unredirected_header("Content-length", str(len(req.data)))
            raise rejected(req, CONTEXT_ERROR)
        return BytesIO(b"reply")

    with open_chat(request, call, prefix_size=3, timeout=15, on_trim=lambda: trimmed.append(True)) as response:
        assert response.read() == b"reply"
    assert attempts == [payload, payload | {"messages": messages[:3] + messages[-2:]}]
    assert trimmed == [True]


@pytest.mark.parametrize("error", [CONTEXT_ERROR, {"message": "invalid argument", "param": "max_tokens"}])
def test_retry_does_not_drop_the_latest_turn_or_mask_other_errors(error):
    payload = {"messages": [
        {"role": "user", "content": "Task"}, {"role": "assistant", "content": "Action"},
        {"role": "user", "content": "Latest tool output"},
    ]}
    request = Request("http://localhost/v1/chat/completions", data=json.dumps(payload).encode())
    attempts = []

    def call(req, timeout):
        attempts.append(req)
        raise rejected(req, error)

    with pytest.raises(RuntimeError, match="Inference HTTP 400") as raised:
        open_chat(request, call, prefix_size=1, timeout=15)
    assert attempts == [request]
    assert recoverable_inference_error(f"RuntimeError: {raised.value}") == (error == CONTEXT_ERROR)


def test_actor_keeps_recovered_context_and_replays_it(tmp_path, monkeypatch):
    initial = [{"role": "user", "content": "Count the matching records."}]
    cell = runner.FENCE + "python\nprint('next')\n" + runner.FENCE
    attempts = []

    def call(request, timeout):
        messages = json.loads(request.data)["messages"]
        attempts.append(messages)
        if sum(len(message["content"]) for message in messages) > 800:
            raise rejected(request, CONTEXT_ERROR)
        return BytesIO(json.dumps({
            "model": "gemma", "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            "choices": [{"message": {"content": cell}, "finish_reason": "stop"}],
        }).encode())

    outputs = iter(["a" * 650, "b" * 100, "c" * 100, "done"] * 3)

    def execute(worker, code):
        observation = next(outputs)
        return {"observation": observation, "api_calls": [], "remaining_apis": 800,
                "complete": observation == "done"}

    def grade(command, **kwargs):
        runner.write_json(Path(command[-1]) / "score.json", {"success": True})

    monkeypatch.setattr(runner, "prompt_messages", lambda *_: initial)
    monkeypatch.setattr(runner, "setup_worker", lambda *_: [])
    monkeypatch.setattr(runner.subprocess, "Popen", lambda *_, **__: SimpleNamespace(
        stdin=StringIO(), poll=lambda: 0, wait=lambda timeout: 0,
    ))
    monkeypatch.setattr(runner.subprocess, "run", grade)
    monkeypatch.setattr(runner, "receive", lambda _: {"instruction": initial[0]["content"]})
    monkeypatch.setattr(runner, "execute", execute)
    monkeypatch.setattr(runner.urllib.request, "urlopen", call)

    config = dict(root=tmp_path, steps=4, apis=800, docs={}, api_base="http://localhost/v1",
                  model="gemma", seed=42, output_tokens=1536, thinking=False, split="test_normal")
    source = tmp_path / "source"
    source.mkdir()
    row = runner.solve(SimpleNamespace(**config, out=source, mode="react"), "episode", "")
    assert row["complete"] and row["model_calls"] == row["new_model_calls"] == 4
    assert [len(messages) for messages in attempts] == [1, 3, 5, 3, 5]
    assert attempts[3] == initial + attempts[2][-2:]
    assert attempts[4][:3] == attempts[3]
    trace = [json.loads(line) for line in (source / "episode/trajectory.jsonl").read_text().splitlines()]
    assert [step.get("discarded_history_pairs", 0) for step in trace] == [0, 0, 1, 0]
    assert list(runner.model_replay_inputs(initial, trace)) == attempts[:3] + attempts[-1:]

    for name, replay in [
        ("strict", {"model_replay": source, "replay_only": True}),
        ("reference", {"reference": [source], "replay_only": True}),
    ]:
        out = tmp_path / name
        out.mkdir()
        row = runner.solve(SimpleNamespace(**config, out=out, mode="commit-pagination", **replay),
                           "episode", "")
        assert row["complete"] and row["new_model_calls"] == 0
        assert len(attempts) == 5
        replayed = [json.loads(line) for line in (out / "episode/trajectory.jsonl").read_text().splitlines()]
        assert replayed[2]["discarded_history_pairs"] == 1
        assert list(runner.model_replay_inputs(initial, replayed)) == attempts[:3] + attempts[-1:]


@pytest.mark.parametrize("use_guided_reference", [True, False])
def test_login_rejection_replaces_the_saved_continuation(tmp_path, monkeypatch, use_guided_reference):
    task = {"instruction": "Use the phone contacts."}
    initial = [{"role": "user", "content": task["instruction"]}]
    endpoint = "/phone/auth/token"
    docs = {("phone", "login"): {"path": endpoint, "method": "POST", "parameters": [
        {"name": "username", "description": "Your account phone_number."},
    ]}}
    usage = {"prompt_tokens": 13, "completion_tokens": 5}
    failure = {
        "observation": 'Execution failed. Traceback:\nException: Response status code is 401:\n{"message":"Invalid credentials"}',
        "api_calls": [{"app": "phone", "api": "login", "method": "post",
                       "path": endpoint, "exception": "Exception"}],
        "remaining_apis": 799, "complete": False,
    }
    archived_code = "apis.phone.login(username=profile_email, password=phone_password)"
    new_code = "apis.phone.login(username=profile_phone, password=phone_password)"

    def fenced(code):
        return f"{runner.FENCE}python\n{code}\n{runner.FENCE}"

    source = tmp_path / "control"
    case = source / "episode"
    case.mkdir(parents=True)
    runner.write_json(case / "task.json", task)
    (case / "summary.json").touch()
    first = {"code": archived_code, "response": fenced(archived_code), "usage": usage,
             "finish_reason": "stop", "from_reference": False, **failure}
    # Without the recovery feedback, the old policy retries the rejected call.
    (case / "trajectory.jsonl").write_text("\n".join(map(json.dumps, [first, first])) + "\n")

    requests = []
    actions = []

    def call(request, timeout):
        requests.append(json.loads(request.data)["messages"])
        return BytesIO(json.dumps({
            "model": "gemma", "usage": usage,
            "choices": [{"message": {"content": fenced(new_code)}, "finish_reason": "stop"}],
        }).encode())

    def execute(worker, code):
        actions.append(code)
        if code == archived_code:
            return dict(failure)
        return {"observation": "done", "api_calls": [], "remaining_apis": 799, "complete": True}

    def grade(command, **kwargs):
        runner.write_json(Path(command[-1]) / "score.json", {"success": True})

    monkeypatch.setattr(runner, "prompt_messages", lambda *_: initial)
    monkeypatch.setattr(runner, "setup_worker", lambda *_: [])
    monkeypatch.setattr(runner.subprocess, "Popen", lambda *_, **__: SimpleNamespace(
        stdin=StringIO(), poll=lambda: 0, wait=lambda timeout: 0,
    ))
    monkeypatch.setattr(runner.subprocess, "run", grade)
    monkeypatch.setattr(runner, "receive", lambda _: task)
    monkeypatch.setattr(runner, "execute", execute)
    monkeypatch.setattr(runner.urllib.request, "urlopen", call)

    out = tmp_path / "treatment"
    out.mkdir()
    args = SimpleNamespace(
        root=tmp_path, out=out, mode="commit-page-check-receipt", steps=2, apis=800, docs=docs,
        api_base="http://localhost/v1", model="gemma", seed=42, output_tokens=1536, thinking=False,
        split="dev", login_recovery=True, model_replay=source,
        reference=[source] if use_guided_reference else [],
    )
    row = runner.solve(args, "episode", "")
    assert row["complete"] and row["new_model_calls"] == 1
    assert actions == [archived_code, new_code]
    observation = requests[0][-1]["content"]
    assert failure["observation"] in observation
    assert "Your account phone_number." in observation


def test_batch_feedback_reaches_the_actor_when_the_cell_catches_the_rejection(tmp_path, monkeypatch):
    task = {"instruction": "Close the selected tasks."}
    initial = [{"role": "user", "content": task["instruction"]}]
    usage = {"prompt_tokens": 13, "completion_tokens": 5}
    archived_code = "batch()"
    new_code = "finish_remaining()"
    step = {"observation": "Batch loop finished.", "api_calls": [], "remaining_apis": 12,
            "complete": False}

    def fenced(code):
        return f"{runner.FENCE}python\n{code}\n{runner.FENCE}"

    case = tmp_path / "control" / "episode"
    case.mkdir(parents=True)
    runner.write_json(case / "task.json", task)
    recorded = step | {"code": archived_code, "response": fenced(archived_code), "usage": usage,
                       "finish_reason": "stop", "from_reference": False}
    (case / "trajectory.jsonl").write_text("\n".join(map(json.dumps, [recorded, recorded])) + "\n")
    endpoint = "POST todoist.close_task"
    outcomes = [
        runner.native_write_outcome(endpoint, SimpleNamespace(
            status_code=200, json=lambda: {"message": "Task closed."},
        )),
        runner.native_write_outcome(endpoint, SimpleNamespace(
            status_code=409, json=lambda: {"detail": {"message": "Task already closed."}},
        )),
    ]
    requests = []

    def request(req, timeout):
        requests.append(json.loads(req.data)["messages"])
        return BytesIO(json.dumps({
            "model": "gemma", "usage": usage,
            "choices": [{"message": {"content": fenced(new_code)}, "finish_reason": "stop"}],
        }).encode())

    def execute(_, code):
        if code == archived_code:
            return step | {"native_write_outcomes": outcomes}
        assert code == new_code
        return step | {"complete": True}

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
    monkeypatch.setattr(runner.urllib.request, "urlopen", request)

    out = tmp_path / "treatment"
    out.mkdir()
    args = SimpleNamespace(root=tmp_path, out=out, mode="commit-page-check-receipt", steps=2,
                           apis=12, docs={}, api_base="http://localhost/v1", model="gemma",
                           seed=42, output_tokens=1536, thinking=False, split="dev",
                           batch_write_feedback="receipts", model_replay=case.parent)
    row = runner.solve(args, "episode", "")
    assert row["complete"] and row["new_model_calls"] == len(requests) == 1
    observation = requests[0][-1]["content"]
    assert "Batch loop finished." in observation
    assert '"status": 200, "message": "Task closed."' in observation
    assert '"status": 409, "message": "Task already closed."' in observation
