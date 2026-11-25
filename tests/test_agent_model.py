"""Real local HTTP checks for the standalone model provider; no paid calls."""

import json
import socket
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from scripts.agent_model import AgentModelError, ModelReply, OpenAICompatibleModel


@contextmanager
def local_endpoint(*, response=None, raw=None, status=200, delay=0, headers=None):
    seen = []
    if response is None:
        response = {"choices": [{"message": {"content": '{"final":"done"}'}}]}
    raw = json.dumps(response).encode("utf-8") if raw is None else raw

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(
                {
                    "path": self.path,
                    "headers": dict(self.headers),
                    "body": json.loads(self.rfile.read(int(self.headers["Content-Length"]))),
                }
            )
            if delay:
                time.sleep(delay)
            self.send_response(status)
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            try:
                self.wfile.write(raw)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=lambda: server.serve_forever(poll_interval=0.01), daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", seen
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=1)


def test_real_request_preserves_text_usage_and_request_limits():
    usage = {"prompt_tokens": 12, "completion_tokens": 4, "vendor_detail": {"cached": 2}}
    response = {
        "model": "local-model-resolved",
        "choices": [{"message": {"content": '{"final":"你好"}'}}],
        "usage": usage,
    }
    with local_endpoint(response=response) as (url, seen):
        model = OpenAICompatibleModel(url + "/v1/", "local-model", "test-secret", 37, 0.1)
        reply = model.generate([{"role": "user", "content": "你好"}])
    assert reply == ModelReply('{"final":"你好"}', usage, "local-model-resolved")
    assert len(seen) == 1
    assert seen[0]["path"] == "/v1/chat/completions"
    assert seen[0]["headers"]["Authorization"] == "Bearer test-secret"
    assert seen[0]["body"] == {
        "model": "local-model",
        "messages": [{"role": "user", "content": "你好"}],
        "max_tokens": 37,
        "temperature": 0.1,
        "stream": False,
    }


def test_full_endpoint_and_local_endpoint_without_key():
    with local_endpoint() as (url, seen):
        model = OpenAICompatibleModel(url + "/custom/chat/completions", "local")
        reply = model.generate([{"role": "user", "content": "go"}])
    assert seen[0]["path"] == "/custom/chat/completions"
    assert "Authorization" not in seen[0]["headers"]
    assert reply.usage is None
    assert reply.model is None


@pytest.mark.parametrize("usage", [None, {}, {"completion_tokens": 8}])
def test_usage_remains_unknown_or_partial(usage):
    response = {"choices": [{"message": {"content": "ok"}}], "usage": usage}
    with local_endpoint(response=response) as (url, _):
        reply = OpenAICompatibleModel(url, "local").generate([{"role": "user", "content": "go"}])
    assert reply.usage == usage
    if reply.usage is not None:
        assert "prompt_tokens" not in reply.usage


def test_http_errors_are_single_attempt_and_do_not_expose_secrets():
    secret = "key-test-redaction"
    response = {"error": {"message": f"sensitive response body with {secret}"}}
    with local_endpoint(response=response, status=429) as (url, seen):
        model = OpenAICompatibleModel(url, "local", secret)
        with pytest.raises(AgentModelError) as caught:
            model.generate([{"role": "user", "content": "private task"}])
    assert str(caught.value) == "Model endpoint returned HTTP 429."
    assert secret not in str(caught.value)
    assert "sensitive response body" not in str(caught.value)
    assert secret not in repr(model)
    assert len(seen) == 1


def test_redirects_do_not_forward_authorization_or_repeat_requests():
    with local_endpoint(status=302, headers={"Location": "/stolen"}) as (url, seen):
        model = OpenAICompatibleModel(url, "local", "secret")
        with pytest.raises(AgentModelError, match="HTTP 302"):
            model.generate([{"role": "user", "content": "go"}])
    assert len(seen) == 1


@pytest.mark.parametrize(
    "response",
    [
        {},
        {"choices": []},
        {"choices": [{"message": {"content": None}}]},
        {"choices": [{"message": {"content": [{"type": "text", "text": "x"}]}}]},
        {"choices": [{"message": {"content": "ok"}}], "usage": []},
        ["secret-response"],
    ],
)
def test_malformed_response_has_readable_redacted_error(response):
    with local_endpoint(response=response) as (url, _):
        model = OpenAICompatibleModel(url, "local", "secret")
        with pytest.raises(AgentModelError, match=r"choices\[0\].message.content as text") as caught:
            model.generate([{"role": "user", "content": "go"}])
    assert "secret" not in str(caught.value)


def test_non_json_response_is_not_echoed():
    with local_endpoint(raw=b"private-server-response key-123") as (url, _):
        model = OpenAICompatibleModel(url, "local", "key-123")
        with pytest.raises(AgentModelError, match="not valid JSON") as caught:
            model.generate([{"role": "user", "content": "go"}])
    assert "private-server-response" not in str(caught.value)
    assert "key-123" not in str(caught.value)


@pytest.mark.parametrize("request_timeout,remaining", [(0.04, 1), (1, 0.04)])
def test_timeout_uses_smaller_request_or_remaining_budget(request_timeout, remaining):
    with local_endpoint(delay=0.25) as (url, seen):
        model = OpenAICompatibleModel(url, "local", timeout=request_timeout)
        started = time.monotonic()
        with pytest.raises(AgentModelError, match="timed out"):
            model.generate([{"role": "user", "content": "go"}], timeout=remaining)
        elapsed = time.monotonic() - started
    assert elapsed < 0.2
    assert len(seen) == 1


def test_exhausted_budget_fails_without_an_http_request():
    with local_endpoint() as (url, seen):
        model = OpenAICompatibleModel(url, "local")
        with pytest.raises(AgentModelError, match="remaining timeout"):
            model.generate([{"role": "user", "content": "go"}], timeout=0)
    assert seen == []


def test_response_size_is_bounded():
    with local_endpoint(raw=b"x" * 40) as (url, _):
        model = OpenAICompatibleModel(url, "local")
        model.MAX_RESPONSE_BYTES = 20
        with pytest.raises(AgentModelError, match="size limit"):
            model.generate([{"role": "user", "content": "go"}])


def test_length_stop_does_not_retry_or_expand_the_budget():
    response = {"choices": [{"message": {"content": "partial"}, "finish_reason": "length"}]}
    with local_endpoint(response=response) as (url, seen):
        model = OpenAICompatibleModel(url, "local", max_tokens=19)
        assert model.generate([{"role": "user", "content": "go"}]).text == "partial"
    assert len(seen) == 1
    assert seen[0]["body"]["max_tokens"] == 19


def test_connection_failure_is_readable_and_redacted():
    with socket.socket() as reserved:
        reserved.bind(("127.0.0.1", 0))
        port = reserved.getsockname()[1]
        # Keep the port reserved without listening, so connections are refused.
        model = OpenAICompatibleModel(f"http://127.0.0.1:{port}", "local", "private-key")
        with pytest.raises(AgentModelError, match="Could not connect") as caught:
            model.generate([{"role": "user", "content": "private task"}])
    assert "private-key" not in str(caught.value)
    assert "private task" not in str(caught.value)


def test_from_env_uses_documented_precedence_and_explicit_overrides(monkeypatch):
    for key, value in {
        "EGAB_BASE_URL": "http://localhost:7777/v1",
        "EGAB_MODEL": "main",
        "EGAB_API_KEY": "main-key",
        "EGAB_LLM_BASE_URL": "http://localhost:8888/v1",
        "EGAB_LLM_MODEL": "legacy",
        "EGAB_LLM_API_KEY": "legacy-key",
        "OPENAI_API_KEY": "fallback-key",
    }.items():
        monkeypatch.setenv(key, value)
    model = OpenAICompatibleModel.from_env()
    assert model.endpoint == "http://localhost:7777/v1/chat/completions"
    assert model.model == "main"
    assert model._api_key == "main-key"
    model = OpenAICompatibleModel.from_env(base_url="http://localhost:9999", model="explicit", api_key="")
    assert model.endpoint == "http://localhost:9999/chat/completions"
    assert model.model == "explicit"
    assert model._api_key == ""
    for key in ("EGAB_BASE_URL", "EGAB_MODEL", "EGAB_API_KEY"):
        monkeypatch.delenv(key)
    model = OpenAICompatibleModel.from_env()
    assert model.model == "legacy"
    assert model._api_key == "legacy-key"
    monkeypatch.delenv("EGAB_LLM_API_KEY")
    assert OpenAICompatibleModel.from_env()._api_key == "fallback-key"


def test_from_env_requires_explicit_endpoint_and_model(monkeypatch):
    for key in ("EGAB_BASE_URL", "EGAB_LLM_BASE_URL", "EGAB_MODEL", "EGAB_LLM_MODEL"):
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(AgentModelError, match="EGAB_BASE_URL"):
        OpenAICompatibleModel.from_env()
    with pytest.raises(AgentModelError, match="EGAB_MODEL"):
        OpenAICompatibleModel.from_env(base_url="http://localhost:7777")


@pytest.mark.parametrize("url", ["file:///tmp/x", "https://secret@host/v1", "https://host:invalid/v1", "http://host/v1?api_key=secret"])
def test_invalid_endpoint_does_not_echo_credentials(url):
    with pytest.raises(AgentModelError) as caught:
        OpenAICompatibleModel(url, "local")
    assert "secret" not in str(caught.value)


@pytest.mark.parametrize("messages", [[], [{"role": "user", "content": None}], [{"content": "go"}]])
def test_non_text_messages_are_rejected_before_request(messages):
    with local_endpoint() as (url, seen):
        model = OpenAICompatibleModel(url, "local")
        with pytest.raises(AgentModelError):
            model.generate(messages)
    assert seen == []


def test_extra_body_is_forwarded_without_clobbering_core_fields():
    extra = {"seed": 42, "chat_template_kwargs": {"enable_thinking": False}, "model": "ignored", "stream": True}
    with local_endpoint() as (url, seen):
        model = OpenAICompatibleModel(url, "real-model", extra_body=extra)
        extra["seed"] = 999  # caller mutation must not leak
        model.generate([{"role": "user", "content": "hi"}])
    body = seen[0]["body"]
    assert body["seed"] == 42
    assert body["chat_template_kwargs"] == {"enable_thinking": False}
    assert body["model"] == "real-model"
    assert body["stream"] is False
    with pytest.raises(AgentModelError):
        OpenAICompatibleModel("http://localhost:8000/v1", "m", extra_body=["not-a-dict"])


def test_length_truncated_reasoning_without_content_is_a_clear_error():
    response = {"choices": [{"finish_reason": "length", "message": {"content": None, "reasoning": "x" * 50}}]}
    with local_endpoint(response=response) as (url, seen):
        model = OpenAICompatibleModel(url, "local")
        with pytest.raises(AgentModelError, match="max_tokens"):
            model.generate([{"role": "user", "content": "go"}])
    assert len(seen) == 1
