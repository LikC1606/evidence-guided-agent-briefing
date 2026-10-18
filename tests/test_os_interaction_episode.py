from copy import deepcopy
from contextlib import contextmanager
import json
from types import SimpleNamespace

import pytest

from scripts import appworld_episode as transport_module
from scripts import os_interaction_episode as episode


BASH = "Think: Inspect the file.\nAct: bash\n```bash\ncat /tmp/public.txt\n```"
FINISH = "Think: The task is complete.\nAct: finish"
PRIVATE = "private grading script and provider credential must stay hidden"


@pytest.fixture(autouse=True)
def forbid_processes(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("mocked episode tests must not launch processes or containers")

    monkeypatch.setattr(episode.subprocess, "Popen", forbidden)
    monkeypatch.setattr(episode.subprocess, "run", forbidden)


def config(tmp_path):
    instruction = "Create the requested public file."
    instruction_sha = episode.instruction_digest(instruction)
    return {
        "schema": episode.SCHEMA,
        "task": {"sample_index": "fixture-0", "instruction": instruction,
                 "instruction_sha256": instruction_sha},
        "worker": {
            "environment": "os_interaction", "source": str(tmp_path / "source"),
            "data_file": str(tmp_path / "private-data.json"), "data_sha256": "a" * 64,
            "prompt_path": str(tmp_path / "prompt.txt"), "image_id": "sha256:" + "b" * 64,
            "sample_index": "fixture-0", "public_instruction_sha256": instruction_sha,
            "max_round": 4, "command_timeout": 5, "task_wall_seconds": 60,
            "run_id": "fixture-run",
        },
        "worker_python": str(tmp_path / "worker-python"),
        "system_prompt": "Complete the public task using the native Bash tool.",
        "model": {"mode": "scripted", "name": "fixture-model", "wire_api": "responses",
                  "reasoning_effort": "low", "max_output_tokens": 100,
                  "input_framing_tokens": 0,
                  "timeout_seconds": 10, "responses": [BASH, FINISH]},
        "limits": {"max_model_calls": 4, "max_rounds": 4,
                   "max_total_tokens": 20000, "wall_seconds": 60},
    }


class FakeWorker:
    def __init__(self, value, statuses=("completed",), outcome="correct"):
        self.history = [
            {"role": "user", "content": "Public native demonstration."},
            {"role": "assistant", "content": "Public demonstration response."},
            {"role": "user", "content": value["task"]["instruction"]},
        ]
        self.ready = {"kind": "ready", "status": "running", "messages": self.history}
        self.statuses = iter(statuses)
        self.status = "running"
        self.outcome = outcome
        self.operations = []
        self.closed = False
        self.exit_code = 0
        self.grade_cleanup_ok = True
        self.grade_extra = {}
        self.before_grade = None
        self.private_script = PRIVATE

    def receive(self, timeout):
        assert timeout > 0
        return deepcopy(self.ready)

    def exchange(self, message, timeout):
        assert timeout > 0
        self.operations.append(deepcopy(message))
        if message["op"] == "act":
            self.status = next(self.statuses)
            self.history.extend([
                {"role": "assistant", "content": message["text"]},
                {"role": "user", "content": "Public command output."},
            ])
        elif message["op"] == "limit":
            self.status = "task_limit_reached"
        elif message["op"] == "grade":
            assert self.status != "running"
            self.before_grade = deepcopy(self.history)
            return {"kind": "grade", "outcome": self.outcome,
                    "cleanup": {"ok": self.grade_cleanup_ok}, **self.grade_extra}
        else:
            pytest.fail("unexpected worker operation")
        return {"kind": "observation", "status": self.status,
                "messages": deepcopy(self.history)}

    def close(self):
        self.closed = True
        if isinstance(self.exit_code, Exception):
            raise self.exit_code
        return self.exit_code


def run_mocked(value, tmp_path, worker, *, transport_factory=episode.OSRecordedTransport,
               cleanup_ok=True):
    out = tmp_path / "episode"
    cleanup_calls = []

    def cleanup(run_id):
        cleanup_calls.append(run_id)
        return {"run_id": run_id, "ok": cleanup_ok, "remaining_ids": []}

    result = episode.run_episode(
        value, out, worker_factory=lambda config, out: worker,
        transport_factory=transport_factory, cleanup_factory=cleanup,
    )
    assert worker.closed
    assert cleanup_calls == [value["worker"]["run_id"]]
    assert json.loads((out / "episode.json").read_text()) == result
    return result, out


def requests(out):
    return [json.loads(path.read_text()) for path in sorted(out.glob("calls/*/request.json"))]


def live_config(tmp_path, monkeypatch):
    value = config(tmp_path)
    value["model"].pop("responses")
    value["model"].update(mode="live", base_url_env="TEST_OS_EPISODE_ENDPOINT",
                          api_key_env="TEST_OS_EPISODE_KEY", proxy_env=None)
    monkeypatch.setenv("TEST_OS_EPISODE_ENDPOINT", "https://fixture-provider.test/v1")
    monkeypatch.setenv("TEST_OS_EPISODE_KEY", "fixture-secret-key-never-persist")
    return value


def stream_response():
    return {
        "status": "completed", "model": "fixture-model",
        "output": [{"type": "message", "content": [{"type": "output_text", "text": FINISH}]}],
        "usage": {"input_tokens": 2, "output_tokens": 1, "total_tokens": 3},
    }


class StreamFactory:
    def __init__(self, response):
        self.response = response
        self.transports = []
        self.attempts = []
        self.closed = False

    def __call__(self, runtime, out, started):
        transport = episode.OSRecordedTransport(runtime, out, started, client=self)

        def stream(request, folder, timeout):
            self.attempts.append(deepcopy(request))
            if isinstance(self.response, Exception):
                raise self.response
            transport.terminal_event_type = "response.completed"
            return deepcopy(self.response)

        transport.stream_response = stream
        self.transports.append(transport)
        return transport

    def post(self, *args, **kwargs):
        pytest.fail("Responses fixtures must not make HTTP requests")

    def close(self):
        self.closed = True


class EventStreamFactory(StreamFactory):
    def __init__(self, events, *, before_event=None, close_error=None, batches=None):
        super().__init__(None)
        self.events, self.before_event = events, before_event
        self.close_error, self.batches = close_error, batches
        self.delivered = []
        self.stream_exits = 0

    def __call__(self, runtime, out, started):
        transport = episode.OSRecordedTransport(runtime, out, started, client=self)

        def events(batch):
            for value in batch:
                if self.before_event is not None:
                    self.before_event()
                if isinstance(value, Exception):
                    raise value
                self.delivered.append(deepcopy(value))
                yield SimpleNamespace(model_dump=lambda *, mode, value=value: deepcopy(value))

        @contextmanager
        def create(**request):
            batch = self.events if self.batches is None else self.batches[len(self.attempts)]
            self.attempts.append(deepcopy(request))
            try:
                yield events(batch)
            finally:
                self.stream_exits += 1
                if self.close_error is not None:
                    raise self.close_error

        transport.responses_client = SimpleNamespace(
            responses=SimpleNamespace(create=create), close=self.close)
        self.transports.append(transport)
        return transport


@pytest.mark.parametrize("outcome", ["correct", "incorrect"])
def test_terminal_result_keeps_private_grade_out_of_model_history(tmp_path, outcome):
    value = config(tmp_path)
    worker = FakeWorker(value, statuses=("running", "completed"), outcome=outcome)
    initial = deepcopy(worker.history)
    result, out = run_mocked(value, tmp_path, worker)

    assert result["status"] == "completed" and result["stop_batch"] is False
    assert result["outcome"] == outcome and result["native_status"] == "completed"
    assert (result["actions_submitted"], result["model_requests"], result["grade_calls"]) == (2, 2, 1)
    assert result["usage"] == {"input_tokens": 2, "output_tokens": 2, "total_tokens": 4}
    assert result["usage_is_synthetic"] is True and result["price_usd"] is None
    assert [item["op"] for item in worker.operations] == ["act", "act", "grade"]
    assert json.loads((out / "public-history.json").read_text()) == worker.before_grade
    actual = requests(out)
    assert actual[0]["messages"] == [{"role": "system", "content": value["system_prompt"]}] + initial
    assert actual[1]["messages"][1:] == worker.before_grade[:-2]
    assert all(PRIVATE not in json.dumps(item) for item in actual)
    assert all("outcome" not in json.dumps(item) and "cleanup" not in json.dumps(item) for item in actual)
    assert json.loads((out / "grade.json").read_text())["outcome"] == outcome


def test_initial_worker_failure_makes_no_model_request(tmp_path):
    value = config(tmp_path)
    worker = FakeWorker(value)
    worker.ready = {"kind": "error", "phase": "reset", "error_type": "NativeResetError"}
    result, out = run_mocked(value, tmp_path, worker)

    assert result["status"] == "infrastructure_failure" and result["stop_batch"] is True
    assert result["outcome"] == "unknown"
    assert result["model_requests"] == result["actions_submitted"] == result["grade_calls"] == 0
    assert worker.operations == [] and requests(out) == []
    assert json.loads((out / "public-history.json").read_text()) == []


@pytest.mark.parametrize("boundary", ["rounds", "model_calls"])
def test_final_bash_reaches_limit_without_extra_request_or_fabricated_finish(tmp_path, boundary):
    value = config(tmp_path)
    value["model"]["responses"] = [BASH, BASH, "must never be requested"]
    if boundary == "rounds":
        value["limits"]["max_rounds"] = value["worker"]["max_round"] = 2
    else:
        value["limits"]["max_model_calls"] = 2
    worker = FakeWorker(value, statuses=("running", "running"), outcome="incorrect")
    result, out = run_mocked(value, tmp_path, worker)

    assert result["status"] == "budget_exhausted" and result["stop_batch"] is False
    assert result["native_status"] == "task_limit_reached" and result["outcome"] == "incorrect"
    assert result["model_requests"] == result["actions_submitted"] == 2
    assert worker.operations == [
        {"op": "act", "text": BASH}, {"op": "act", "text": BASH},
        {"op": "limit"}, {"op": "grade"},
    ]
    assert len(requests(out)) == 2
    assert FINISH not in json.dumps(json.loads((out / "public-history.json").read_text()))


def test_genuine_finish_on_last_round_is_honored(tmp_path):
    value = config(tmp_path)
    value["limits"].update(max_rounds=2, max_model_calls=2)
    value["worker"]["max_round"] = 2
    worker = FakeWorker(value, statuses=("running", "completed"))
    result, out = run_mocked(value, tmp_path, worker)

    assert result["status"] == "completed" and result["stop_batch"] is False
    assert result["native_status"] == "completed"
    assert worker.operations == [{"op": "act", "text": BASH},
                                 {"op": "act", "text": FINISH}, {"op": "grade"}]
    assert len(requests(out)) == 2


@pytest.mark.parametrize("failure,error_type,usage_complete", [
    ("exception", "ProviderFailure", False),
    ("missing_usage", "UsageUnavailable", False),
    ("wrong_model", "ProviderFailure", True),
    ("incomplete", "ProviderFailure", True),
    ("usage_exceeded", "BudgetExhausted", True),
])
def test_provider_failure_stops_without_action_grade_or_retry(
        tmp_path, monkeypatch, failure, error_type, usage_complete):
    value = live_config(tmp_path, monkeypatch)
    response = stream_response()
    if failure == "exception":
        response = RuntimeError(PRIVATE)
    elif failure == "missing_usage":
        response.pop("usage")
    elif failure == "wrong_model":
        response["model"] = "different-model"
    elif failure == "incomplete":
        response["status"] = "incomplete"
    elif failure == "usage_exceeded":
        response["usage"].update(output_tokens=101, total_tokens=103)
    factory = StreamFactory(response)
    worker = FakeWorker(value)
    result, out = run_mocked(value, tmp_path, worker, transport_factory=factory)

    assert result["status"] == "infrastructure_failure" and result["stop_batch"] is True
    assert result["outcome"] == "unknown" and result["error_type"] == error_type
    assert result["model_requests"] == 1 and len(factory.attempts) == 1
    assert result["actions_submitted"] == result["grade_calls"] == 0
    assert worker.operations == [] and not (out / "grade.json").exists()
    assert result["usage_complete"] is usage_complete
    assert result["token_allowance_exceeded"] is (failure == "usage_exceeded")
    if usage_complete:
        assert result["usage"] == result["known_partial_usage"]
        assert result["usage"]["total_tokens"] == (103 if failure == "usage_exceeded" else 3)
    else:
        assert all(item is None for item in result["usage"].values())
        assert all(item == 0 for item in result["known_partial_usage"].values())
    assert factory.closed
    assert all(PRIVATE not in path.read_text() for path in out.rglob("*.json"))


def test_wrong_model_at_wall_boundary_stops_before_action_or_grade(tmp_path, monkeypatch):
    value = live_config(tmp_path, monkeypatch)
    now = [0.0]
    monkeypatch.setattr(transport_module, "clock", lambda: now[0])
    response = stream_response()
    response["model"] = "different-model"

    def reach_deadline():
        now[0] = value["limits"]["wall_seconds"]

    factory = EventStreamFactory(
        [{"type": "response.completed", "response": response}], before_event=reach_deadline)
    worker = FakeWorker(value)
    result, out = run_mocked(value, tmp_path, worker, transport_factory=factory)

    assert result["status"] == "infrastructure_failure" and result["stop_batch"] is True
    assert result["error_type"] == "ProviderFailure" and result["outcome"] == "unknown"
    assert result["usage_complete"] is True
    assert result["usage"] == result["known_partial_usage"] == response["usage"]
    assert result["model_requests"] == len(factory.attempts) == 1
    assert result["actions_submitted"] == result["grade_calls"] == 0
    assert worker.operations == [] and not (out / "grade.json").exists()
    assert json.loads((out / "calls/001/response.json").read_text()) == response
    assert factory.closed


@pytest.mark.parametrize("event_type", ["response.failed", "response.incomplete"])
def test_failed_terminal_event_cannot_claim_completed_status(tmp_path, monkeypatch, event_type):
    value = live_config(tmp_path, monkeypatch)
    response = stream_response()
    factory = EventStreamFactory([{"type": event_type, "response": response}])
    worker = FakeWorker(value)
    result, out = run_mocked(value, tmp_path, worker, transport_factory=factory)

    assert response["status"] == "completed"
    assert result["status"] == "infrastructure_failure" and result["stop_batch"] is True
    assert result["error_type"] == "ProviderFailure" and result["outcome"] == "unknown"
    assert result["usage_complete"] is True
    assert result["usage"] == result["known_partial_usage"] == response["usage"]
    assert result["model_requests"] == len(factory.attempts) == 1
    assert result["actions_submitted"] == result["grade_calls"] == 0
    assert worker.operations == [] and not (out / "grade.json").exists()
    assert factory.transports[0].terminal_event_type == event_type
    events = [json.loads(line) for line in (out / "calls/001/events.jsonl").read_text().splitlines()]
    assert events == [{"type": event_type, "response": response}]
    assert json.loads((out / "calls/001/response.json").read_text()) == response
    assert factory.closed


@pytest.mark.parametrize("overrun", [0.0, 0.25])
def test_completed_terminal_at_wall_limit_records_usage_before_budget_stop(
        tmp_path, monkeypatch, overrun):
    value = live_config(tmp_path, monkeypatch)
    now = [0.0]
    monkeypatch.setattr(transport_module, "clock", lambda: now[0])
    response = stream_response()

    def reach_deadline():
        now[0] = value["limits"]["wall_seconds"] + overrun

    factory = EventStreamFactory(
        [{"type": "response.completed", "response": response}], before_event=reach_deadline)
    worker = FakeWorker(value, outcome="incorrect")
    result, out = run_mocked(value, tmp_path, worker, transport_factory=factory)

    assert result["status"] == "budget_exhausted" and result["stop_batch"] is False
    assert result["error_type"] is None and result["outcome"] == "incorrect"
    assert result["native_status"] == "task_limit_reached"
    assert result["usage_complete"] is True
    assert result["usage"] == result["known_partial_usage"] == response["usage"]
    assert result["model_requests"] == len(factory.attempts) == 1
    assert result["actions_submitted"] == 0 and result["grade_calls"] == 1
    assert worker.operations == [{"op": "limit"}, {"op": "grade"}]
    assert json.loads((out / "calls/001/response.json").read_text()) == response
    assert factory.transports[0].terminal_event_type == "response.completed" and factory.closed


def test_stream_without_terminal_keeps_usage_unknown_and_skips_action_and_grade(tmp_path, monkeypatch):
    value = live_config(tmp_path, monkeypatch)
    partial = stream_response()
    partial["status"] = "in_progress"
    events = [{"type": "response.created", "response": partial},
              {"type": "response.output_text.delta", "delta": FINISH}]
    factory = EventStreamFactory(events)
    worker = FakeWorker(value)
    result, out = run_mocked(value, tmp_path, worker, transport_factory=factory)

    assert result["status"] == "infrastructure_failure" and result["stop_batch"] is True
    assert result["error_type"] == "ProviderFailure" and result["outcome"] == "unknown"
    assert result["usage_complete"] is False
    assert all(item is None for item in result["usage"].values())
    assert all(item == 0 for item in result["known_partial_usage"].values())
    assert result["model_requests"] == len(factory.attempts) == 1
    assert result["actions_submitted"] == result["grade_calls"] == 0
    assert worker.operations == [] and not (out / "grade.json").exists()
    assert not (out / "calls/001/response.json").exists()
    recorded = [json.loads(line) for line in (out / "calls/001/events.jsonl").read_text().splitlines()]
    assert recorded == events
    assert factory.transports[0].terminal_event_type is None and factory.closed


@pytest.mark.parametrize("later_completed", [False, True])
@pytest.mark.parametrize("code", ["upstream_stream_read_error", None, PRIVATE])
def test_error_event_stops_before_any_later_completion(tmp_path, monkeypatch, later_completed, code):
    value = live_config(tmp_path, monkeypatch)
    prefix = [
        {"type": "response.created", "response": {"status": "in_progress"}},
        {"type": "response.output_text.delta", "delta": FINISH},
        {"type": "error", "code": code, "message": PRIVATE, "param": PRIVATE},
    ]
    events = prefix + ([{"type": "response.completed", "response": stream_response()}]
                       if later_completed else [])
    factory = EventStreamFactory(events)
    worker = FakeWorker(value)
    result, out = run_mocked(value, tmp_path, worker, transport_factory=factory)

    assert result["status"] == "infrastructure_failure" and result["stop_batch"] is True
    assert result["outcome"] == "unknown" and result["error_type"] == "ProviderFailure"
    assert result["model_requests"] == len(factory.attempts) == 1
    assert result["actions_submitted"] == result["grade_calls"] == 0 and worker.operations == []
    assert result["usage_complete"] is False and all(item is None for item in result["usage"].values())
    assert result["known_partial_usage"]["total_tokens"] == 0
    assert not (out / "calls/001/response.json").exists() and not (out / "grade.json").exists()
    assert factory.delivered == prefix and factory.stream_exits == 1 and factory.closed
    diagnostic = json.loads((out / "calls/001/stream-diagnostic.json").read_text())
    assert diagnostic["end_reason"] == "error_event"
    assert diagnostic["events_recorded"] == 3 and diagnostic["output_text_delta_events"] == 1
    assert diagnostic["terminal_event_type"] is None and diagnostic["http_status_code"] is None
    assert diagnostic["error_code"] == ("other" if code == PRIVATE else code)
    assert PRIVATE not in json.dumps(diagnostic)
    assert PRIVATE not in (out / "calls/001/error.json").read_text()


@pytest.mark.parametrize("event_type", ["response.completed", "response.failed", "response.incomplete"])
@pytest.mark.parametrize("has_usage", [False, True])
def test_terminal_close_error_preserves_known_usage_and_stops(tmp_path, monkeypatch, event_type, has_usage):
    value = live_config(tmp_path, monkeypatch)
    response = stream_response()
    response["status"] = event_type.removeprefix("response.")
    if not has_usage:
        response.pop("usage")
    factory = EventStreamFactory([{"type": event_type, "response": response}],
                                 close_error=RuntimeError(PRIVATE))
    worker = FakeWorker(value)
    result, out = run_mocked(value, tmp_path, worker, transport_factory=factory)

    assert result["status"] == "infrastructure_failure" and result["stop_batch"] is True
    assert result["outcome"] == "unknown"
    assert result["model_requests"] == len(factory.attempts) == 1
    assert result["actions_submitted"] == result["grade_calls"] == 0 and worker.operations == []
    assert result["usage_complete"] is has_usage
    assert result["known_partial_usage"]["total_tokens"] == (3 if has_usage else 0)
    if has_usage:
        assert result["usage"] == response["usage"]
    else:
        assert all(item is None for item in result["usage"].values())
    assert json.loads((out / "calls/001/response.json").read_text()) == response
    diagnostic = json.loads((out / "calls/001/stream-diagnostic.json").read_text())
    assert diagnostic["end_reason"] == "terminal_close_error"
    assert diagnostic["terminal_event_type"] == event_type
    assert diagnostic["events_recorded"] == 1 and diagnostic["exception_kind"] == "other"
    assert PRIVATE not in json.dumps(diagnostic)
    assert not (out / "grade.json").exists() and factory.stream_exits == 1 and factory.closed


def test_second_request_error_keeps_first_usage_without_executing_partial_output(tmp_path, monkeypatch):
    value = live_config(tmp_path, monkeypatch)
    first = stream_response()
    first["output"][0]["content"][0]["text"] = BASH
    batches = [
        [{"type": "response.completed", "response": first}],
        [{"type": "response.created", "response": {"status": "in_progress"}},
         {"type": "response.output_text.delta", "delta": FINISH},
         {"type": "error", "code": "upstream_stream_read_error", "message": PRIVATE}],
    ]
    factory = EventStreamFactory([], batches=batches)
    worker = FakeWorker(value, statuses=("running",))
    result, out = run_mocked(value, tmp_path, worker, transport_factory=factory)

    assert result["status"] == "infrastructure_failure" and result["stop_batch"] is True
    assert result["outcome"] == "unknown" and result["model_requests"] == len(factory.attempts) == 2
    assert result["actions_submitted"] == 1 and result["grade_calls"] == 0
    assert worker.operations == [{"op": "act", "text": BASH}]
    assert result["usage_complete"] is False and all(item is None for item in result["usage"].values())
    assert result["known_partial_usage"] == first["usage"]
    assert not (out / "calls/002/response.json").exists() and not (out / "step-002.json").exists()
    assert not (out / "grade.json").exists() and factory.stream_exits == 2 and factory.closed


@pytest.mark.parametrize("events,reason", [
    ([], "missing_terminal"),
    ([{"type": "response.output_text.delta", "delta": FINISH}], "missing_terminal"),
    ([{"type": "response.completed", "response": None}], "invalid_event"),
    ([{"missing_type": PRIVATE}], "invalid_event"),
    ([RuntimeError(PRIVATE)], "exception"),
])
def test_stream_diagnostics_distinguish_failure_boundaries(tmp_path, monkeypatch, events, reason):
    value = live_config(tmp_path, monkeypatch)
    factory = EventStreamFactory(events)
    worker = FakeWorker(value)
    result, out = run_mocked(value, tmp_path, worker, transport_factory=factory)

    assert result["stop_batch"] is True and result["outcome"] == "unknown"
    assert worker.operations == [] and result["model_requests"] == len(factory.attempts) == 1
    diagnostic = json.loads((out / "calls/001/stream-diagnostic.json").read_text())
    assert diagnostic["end_reason"] == reason and PRIVATE not in json.dumps(diagnostic)
    assert factory.stream_exits == 1 and factory.closed


@pytest.mark.parametrize("boundary", ["event_log_limit", "wall_limit"])
def test_nonterminal_stream_resource_limit_stops_without_actions_or_grade(tmp_path, monkeypatch, boundary):
    value = live_config(tmp_path, monkeypatch)
    now = [0.0]
    monkeypatch.setattr(transport_module, "clock", lambda: now[0])

    def before_event():
        if boundary == "wall_limit":
            now[0] = value["limits"]["wall_seconds"]

    delta = "x" * 4_000_001 if boundary == "event_log_limit" else FINISH
    factory = EventStreamFactory([{"type": "response.output_text.delta", "delta": delta}],
                                 before_event=before_event)
    worker = FakeWorker(value)
    result, out = run_mocked(value, tmp_path, worker, transport_factory=factory)

    assert result["status"] == "infrastructure_failure" and result["stop_batch"] is True
    assert result["outcome"] == "unknown" and result["model_requests"] == 1
    assert worker.operations == [] and result["actions_submitted"] == result["grade_calls"] == 0
    assert result["usage_complete"] is False and not (out / "calls/001/response.json").exists()
    diagnostic = json.loads((out / "calls/001/stream-diagnostic.json").read_text())
    assert diagnostic["end_reason"] == boundary and diagnostic["terminal_event_type"] is None
    assert diagnostic["events_recorded"] == int(boundary == "wall_limit")
    assert factory.stream_exits == 1 and factory.closed


@pytest.mark.parametrize("framing_tokens", [0, 16384])
@pytest.mark.parametrize("after_action", [False, True])
def test_insufficient_token_reservation_does_not_submit_an_extra_request(
        tmp_path, after_action, framing_tokens):
    value = config(tmp_path)
    value["model"]["input_framing_tokens"] = framing_tokens
    worker = FakeWorker(value, statuses=("running",))
    messages = [{"role": "system", "content": value["system_prompt"]}] + worker.history
    value["limits"]["max_total_tokens"] = (
        transport_module.input_bound(messages) + framing_tokens + int(after_action))
    result, out = run_mocked(value, tmp_path, worker)

    assert result["status"] == "budget_exhausted" and result["stop_batch"] is False
    assert result["usage_complete"] is True and result["token_allowance_exceeded"] is False
    assert result["model_requests"] == result["actions_submitted"] == int(after_action)
    expected = ([{"op": "act", "text": BASH}] if after_action else [])
    assert worker.operations == expected + [{"op": "limit"}, {"op": "grade"}]
    assert len(requests(out)) == int(after_action)


@pytest.mark.parametrize("framing_tokens", [0, 16384])
def test_explicit_framing_reserve_handles_provider_overhead_without_changing_usage(
        tmp_path, monkeypatch, framing_tokens):
    value = live_config(tmp_path, monkeypatch)
    value["model"].update(input_framing_tokens=framing_tokens, max_output_tokens=4096)
    value["limits"]["max_total_tokens"] = 250000
    worker = FakeWorker(value)
    messages = [{"role": "system", "content": value["system_prompt"]}] + worker.history
    reported_input = transport_module.input_bound(messages) + 84
    response = stream_response()
    response["usage"] = {"input_tokens": reported_input, "output_tokens": 319,
                         "total_tokens": reported_input + 319}
    factory = StreamFactory(response)
    result, out = run_mocked(value, tmp_path, worker, transport_factory=factory)

    assert result["model_requests"] == len(factory.attempts) == 1
    assert result["usage_complete"] is True
    assert result["usage"] == result["known_partial_usage"] == response["usage"]
    assert json.loads((out / "calls/001/response.json").read_text())["usage"] == response["usage"]
    assert factory.attempts[0]["input"] == messages
    assert factory.attempts[0]["max_output_tokens"] == 4096
    assert json.loads((out / "config.json").read_text())["model"]["input_framing_tokens"] == framing_tokens
    if framing_tokens == 0:
        assert result["status"] == "infrastructure_failure" and result["stop_batch"] is True
        assert result["outcome"] == "unknown" and result["error_type"] == "BudgetExhausted"
        assert result["token_allowance_exceeded"] is True
        assert result["actions_submitted"] == result["grade_calls"] == 0
        assert worker.operations == [] and not (out / "grade.json").exists()
    else:
        assert result["status"] == "completed" and result["stop_batch"] is False
        assert result["outcome"] == "correct" and result["token_allowance_exceeded"] is False
        assert result["actions_submitted"] == result["grade_calls"] == 1
        assert worker.operations == [{"op": "act", "text": FINISH}, {"op": "grade"}]
    assert factory.closed


@pytest.mark.parametrize("invalid", [-1, 1.0, "16384", True, False, None])
def test_invalid_input_framing_reserve_is_rejected_before_outputs(tmp_path, invalid):
    value = config(tmp_path)
    value["model"]["input_framing_tokens"] = invalid
    out = tmp_path / "episode"

    def forbidden(*args, **kwargs):
        pytest.fail("invalid framing reserve must be rejected before transport or worker startup")

    with pytest.raises(ValueError):
        episode.run_episode(value, out, worker_factory=forbidden,
                            transport_factory=forbidden, cleanup_factory=forbidden)
    assert not out.exists()


@pytest.mark.parametrize("legacy", ["missing_framing", "v1_schema"])
def test_v2_requires_an_explicit_framing_reserve_and_schema(tmp_path, legacy):
    value = config(tmp_path)
    if legacy == "missing_framing":
        value["model"].pop("input_framing_tokens")
    else:
        value["schema"] = "egab.os_interaction_episode.v1"
    with pytest.raises(ValueError):
        episode.validate(value)


@pytest.mark.parametrize("failure", ["grade_cleanup", "parent_cleanup", "worker_exit", "worker_close"])
def test_cleanup_or_worker_close_failure_stops_batch(tmp_path, failure):
    value = config(tmp_path)
    worker = FakeWorker(value)
    worker.grade_cleanup_ok = failure != "grade_cleanup"
    if failure == "worker_exit":
        worker.exit_code = 1
    elif failure == "worker_close":
        worker.exit_code = RuntimeError(PRIVATE)
    result, out = run_mocked(value, tmp_path, worker, cleanup_ok=failure != "parent_cleanup")

    assert result["status"] == "infrastructure_failure" and result["stop_batch"] is True
    assert result["model_requests"] == result["actions_submitted"] == result["grade_calls"] == 1
    assert result["outcome"] == ("unknown" if failure == "grade_cleanup" else "correct")
    assert len(requests(out)) == 1
    assert all(PRIVATE not in path.read_text() for path in out.rglob("*.json"))


@pytest.mark.parametrize("field", ["messages", "detail", "script", "output", "finish_reason"])
def test_private_grade_payload_is_rejected_and_never_used_in_model_history(tmp_path, field):
    value = config(tmp_path)
    worker = FakeWorker(value)
    worker.grade_extra[field] = PRIVATE
    result, out = run_mocked(value, tmp_path, worker)

    assert result["status"] == "infrastructure_failure" and result["stop_batch"] is True
    assert result["outcome"] == "unknown" and result["error_type"] == "WorkerFailure"
    assert result["model_requests"] == 1 and result["grade_calls"] == 1
    assert not (out / "grade.json").exists()
    assert PRIVATE not in (out / "public-history.json").read_text()
    assert all(PRIVATE not in json.dumps(item) for item in requests(out))


@pytest.mark.parametrize("mismatch", ["sample", "worker_instruction", "task_instruction", "rounds", "wall"])
def test_public_task_and_worker_binding_is_validated_before_factories_or_outputs(tmp_path, mismatch):
    value = config(tmp_path)
    if mismatch == "sample":
        value["worker"]["sample_index"] = "different-task"
    elif mismatch == "worker_instruction":
        value["worker"]["public_instruction_sha256"] = "c" * 64
    elif mismatch == "task_instruction":
        value["task"]["instruction"] = "A different instruction."
    elif mismatch == "rounds":
        value["worker"]["max_round"] += 1
    else:
        value["worker"]["task_wall_seconds"] += 1

    def forbidden(*args, **kwargs):
        pytest.fail("invalid public/worker binding must be rejected before starting anything")

    out = tmp_path / "episode"
    with pytest.raises(ValueError):
        episode.run_episode(value, out, worker_factory=forbidden,
                            transport_factory=forbidden, cleanup_factory=forbidden)
    assert not out.exists()


def test_native_reset_with_different_public_instruction_is_rejected_before_request(tmp_path):
    value = config(tmp_path)
    worker = FakeWorker(value)
    worker.history[-1]["content"] = "An unexpected task."
    result, out = run_mocked(value, tmp_path, worker)

    assert result["status"] == "infrastructure_failure" and result["stop_batch"] is True
    assert result["model_requests"] == result["actions_submitted"] == result["grade_calls"] == 0
    assert worker.operations == [] and requests(out) == []


def test_command_environment_failure_does_not_request_another_action_or_grade(tmp_path):
    value = config(tmp_path)
    worker = FakeWorker(value, statuses=("task_environment_error",))
    result, out = run_mocked(value, tmp_path, worker)

    assert result["status"] == "infrastructure_failure" and result["stop_batch"] is True
    assert result["native_status"] == "task_environment_error" and result["outcome"] == "unknown"
    assert result["model_requests"] == result["actions_submitted"] == 1
    assert result["grade_calls"] == 0 and worker.operations == [{"op": "act", "text": BASH}]
    assert len(requests(out)) == 1


def test_saved_live_configuration_contains_only_environment_references(tmp_path, monkeypatch):
    value = live_config(tmp_path, monkeypatch)
    frozen = deepcopy(value)
    factory = StreamFactory(stream_response())
    worker = FakeWorker(value)
    result, out = run_mocked(value, tmp_path, worker, transport_factory=factory)

    assert result["status"] == "completed" and result["stop_batch"] is False
    assert result["usage_is_synthetic"] is False and result["usage"]["total_tokens"] == 3
    assert value == frozen and json.loads((out / "config.json").read_text()) == frozen
    saved = json.loads((out / "config.json").read_text())["model"]
    assert saved["base_url_env"] == "TEST_OS_EPISODE_ENDPOINT"
    assert saved["api_key_env"] == "TEST_OS_EPISODE_KEY"
    assert "base_url" not in saved and "api_key" not in saved
    for path in out.rglob("*.json"):
        assert "https://fixture-provider.test/v1" not in path.read_text()
        assert "fixture-secret-key-never-persist" not in path.read_text()
    assert factory.attempts[0]["reasoning"] == {"effort": "low"}
    assert factory.attempts[0]["stream"] is True and factory.attempts[0]["store"] is False
    assert factory.closed


def test_stalled_worker_input_has_a_deadline():
    import os
    from types import SimpleNamespace

    incoming, outgoing = os.pipe()
    client = episode.WorkerClient.__new__(episode.WorkerClient)
    writer = os.fdopen(outgoing, "wb", buffering=0)
    os.set_blocking(outgoing, False)
    client.process = SimpleNamespace(stdin=writer)
    client.receive = lambda timeout: pytest.fail("stalled input must fail before receiving")
    try:
        with pytest.raises(episode.WorkerFailure, match="input deadline"):
            client.exchange({"op": "act", "text": "x" * 500_000}, timeout=0.02)
    finally:
        writer.close()
        os.close(incoming)


def test_worker_input_limit_matches_the_worker_before_writing():
    client = episode.WorkerClient.__new__(episode.WorkerClient)
    with pytest.raises(episode.WorkerFailure, match="input size limit"):
        client.exchange({"op": "act", "text": "x" * episode.PROTOCOL_INPUT_LIMIT}, timeout=0.02)
