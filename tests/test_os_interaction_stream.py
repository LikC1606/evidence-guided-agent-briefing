"""Exercise the installed Responses SDK against in-memory HTTP streams only."""
from copy import deepcopy
import json
import platform
import socket
import subprocess

import pytest

from scripts import appworld_episode as transport_module
from scripts.os_interaction_episode import OSRecordedTransport


httpx = pytest.importorskip("httpx")
openai = pytest.importorskip("openai")
PRIVATE = "fixture-private-message-header-and-endpoint"
MESSAGES = [{"role": "user", "content": "Return exactly STREAM_OK."}]
USAGE = {"input_tokens": 2, "output_tokens": 1, "total_tokens": 3}


def completed(event_type="response.completed"):
    return {"type": event_type, "response": {
        "status": event_type.removeprefix("response."), "model": "fixture-model",
        "output": [{"type": "message", "role": "assistant", "content": [
            {"type": "output_text", "text": "STREAM_OK."}]}], "usage": deepcopy(USAGE),
    }}


@pytest.fixture(autouse=True)
def forbid_external_io(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("SDK stream tests must not use sockets, subprocesses, or containers")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)
    monkeypatch.setattr(platform, "platform", lambda: "fixture-platform")


@pytest.fixture
def sdk_transport(tmp_path):
    transports = []

    def build(events, *, status=200, read_error=None, close_error=None):
        attempts, closed = [], []
        wire = b"".join(("event: " + event.get("type", "error") + "\ndata: "
                         + json.dumps(event) + "\n\n").encode() for event in events)

        class Bytes(httpx.SyncByteStream):
            def __iter__(self):
                for start in range(0, len(wire), 7):
                    yield wire[start:start + 7]
                if read_error is not None:
                    raise read_error

            def close(self):
                closed.append(True)
                if close_error is not None:
                    raise close_error

        def handle(request):
            attempts.append(json.loads(request.content))
            if status != 200:
                return httpx.Response(status, json={"error": {"message": PRIVATE}},
                                      headers={"x-private-header": PRIVATE})
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=Bytes())

        client = httpx.Client(transport=httpx.MockTransport(handle), trust_env=False)
        config = {
            "model": {"mode": "live", "name": "fixture-model", "wire_api": "responses",
                      "reasoning_effort": "low", "max_output_tokens": 100,
                      "timeout_seconds": 10, "input_framing_tokens": 16384},
            "limits": {"max_model_calls": 4, "max_total_tokens": 100000, "wall_seconds": 60},
        }
        transport = OSRecordedTransport(config, tmp_path, transport_module.clock(), client=client)
        transport.responses_client = openai.OpenAI(
            api_key="fixture-only-key", base_url="https://fixture.invalid/v1",
            max_retries=0, http_client=client)
        transports.append(transport)
        return transport, attempts, closed

    yield build
    for transport in transports:
        transport.close()


def diagnostic(tmp_path):
    value = json.loads((tmp_path / "calls/001/stream-diagnostic.json").read_text())
    assert PRIVATE not in json.dumps(value)
    error_path = tmp_path / "calls/001/error.json"
    if error_path.exists():
        assert PRIVATE not in error_path.read_text()
    return value


@pytest.mark.parametrize("later_completed", [False, True])
def test_sdk_error_event_never_accepts_a_later_completion(tmp_path, sdk_transport, later_completed):
    events = [
        {"type": "response.output_text.delta", "delta": "partial", "output_index": 0,
         "content_index": 0, "item_id": "fixture", "sequence_number": 0},
        {"type": "error", "code": "upstream_stream_read_error", "message": PRIVATE,
         "sequence_number": 1},
    ] + ([completed()] if later_completed else [])
    transport, attempts, closed = sdk_transport(events)

    with pytest.raises(transport_module.ProviderFailure):
        transport(messages=MESSAGES)

    value = diagnostic(tmp_path)
    assert value["end_reason"] == "error_event" and value["events_recorded"] == 2
    assert value["http_status_code"] == 200 and value["terminal_event_type"] is None
    assert value["error_code"] == "upstream_stream_read_error"
    assert transport.usages == [] and len(attempts) == len(closed) == 1
    assert not (tmp_path / "calls/001/response.json").exists()


def test_sdk_nested_error_is_redacted_and_not_retried(tmp_path, sdk_transport):
    transport, attempts, closed = sdk_transport([
        {"type": "error", "error": {"message": PRIVATE, "code": "server_error"}}, completed()])

    with pytest.raises(transport_module.ProviderFailure):
        transport(messages=MESSAGES)

    value = diagnostic(tmp_path)
    assert value["end_reason"] == "exception" and value["exception_kind"] == "provider"
    assert value["events_recorded"] == 0 and value["error_code"] is None
    assert transport.usages == [] and len(attempts) == len(closed) == 1
    assert not (tmp_path / "calls/001/response.json").exists()


@pytest.mark.parametrize("status", [401, 429, 503])
def test_sdk_http_errors_do_not_retry_or_persist_error_bodies(tmp_path, sdk_transport, status):
    transport, attempts, _ = sdk_transport([], status=status)

    with pytest.raises(transport_module.ProviderFailure):
        transport(messages=MESSAGES)

    value = diagnostic(tmp_path)
    assert value["end_reason"] == "exception" and value["exception_kind"] == "provider"
    assert value["http_status_code"] == status and value["events_recorded"] == 0
    assert transport.usages == [] and len(attempts) == 1
    assert not (tmp_path / "calls/001/response.json").exists()


@pytest.mark.parametrize("error,kind,reason", [
    (None, "local_stop", "missing_terminal"),
    (httpx.ReadTimeout(PRIVATE), "timeout", "exception"),
    (httpx.ReadError(PRIVATE), "connection", "exception"),
    (httpx.RemoteProtocolError(PRIVATE), "connection", "exception"),
])
def test_sdk_disconnect_preserves_partial_event_but_no_usage(tmp_path, sdk_transport, error, kind, reason):
    transport, attempts, closed = sdk_transport([
        {"type": "response.output_text.delta", "delta": "partial", "output_index": 0,
         "content_index": 0, "item_id": "fixture", "sequence_number": 0}], read_error=error)

    with pytest.raises(transport_module.ProviderFailure):
        transport(messages=MESSAGES)

    value = diagnostic(tmp_path)
    assert value["end_reason"] == reason and value["exception_kind"] == kind
    assert value["events_recorded"] == value["output_text_delta_events"] == 1
    assert transport.usages == [] and len(attempts) == len(closed) == 1
    assert not (tmp_path / "calls/001/response.json").exists()


@pytest.mark.parametrize("event_type", ["response.completed", "response.failed", "response.incomplete"])
def test_sdk_terminal_close_failure_retains_one_usage_charge(tmp_path, sdk_transport, event_type):
    transport, attempts, closed = sdk_transport([completed(event_type)], close_error=httpx.ReadError(PRIVATE))

    with pytest.raises(transport_module.ProviderFailure):
        transport(messages=MESSAGES)

    value = diagnostic(tmp_path)
    assert value["end_reason"] == "terminal_close_error" and value["terminal_event_type"] == event_type
    assert value["exception_kind"] == "connection" and value["events_recorded"] == 1
    assert transport.usages == [USAGE] and transport.tokens == 3
    assert len(attempts) == len(closed) == 1
    assert (tmp_path / "calls/001/response.json").exists()


def test_sdk_valid_completion_preserves_request_and_usage(tmp_path, sdk_transport):
    transport, attempts, closed = sdk_transport([completed()])
    response = transport(messages=MESSAGES)

    assert response["choices"][0]["message"]["content"] == "STREAM_OK."
    assert transport.usages == [USAGE] and transport.tokens == 3
    assert len(attempts) == len(closed) == 1
    assert attempts[0]["input"] == MESSAGES
    assert attempts[0]["model"] == "fixture-model" and attempts[0]["reasoning"] == {"effort": "low"}
    assert attempts[0]["stream"] is True and attempts[0]["store"] is False
    assert diagnostic(tmp_path)["end_reason"] == "terminal_event"
