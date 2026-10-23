"""Exercise the public CLI against a local scripted HTTP model and real tools."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading

import pytest

from scripts.operation_memory import build_bank


ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def endpoint(respond):
    requests, failures = [], []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append(body)
            try:
                text = respond(body, len(requests))
                payload = {"choices": [{"message": {"content": json.dumps(text)}}],
                           "model": "scripted-local-fixture", "usage": {
                               "prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13}}
            except Exception as exc:
                failures.append(exc)
                payload = {}
            raw = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=lambda: server.serve_forever(poll_interval=0.01), daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1", requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=1)
    assert not failures, failures


@pytest.fixture
def cli_env():
    env = {key: value for key, value in os.environ.items()
           if not key.startswith("EGAB_") and key not in ("OPENAI_API_KEY", "PYTHONPATH")}
    return env


def cli(args, cwd, env):
    return subprocess.run([sys.executable, str(ROOT / "egab.py"), "run", *args], cwd=cwd,
                          env=env, capture_output=True, text=True, timeout=15)


def test_cli_runs_complete_task_and_streams_trace_from_invoking_directory(tmp_path, cli_env):
    work = tmp_path / "work"
    work.mkdir()
    (work / "input.txt").write_text("21")
    output = tmp_path / "run"

    def respond(body, turn):
        assert body["model"] == "scripted-local-fixture"
        assert body["max_tokens"] == 123
        if turn == 1:
            return {"tool": "read_file", "arguments": {"path": "input.txt"}}
        observation = json.loads(body["messages"][-1]["content"])["observation"]
        events = [json.loads(line) for line in (output / "events.jsonl").read_text().splitlines()]
        assert any(event["event"] == "tool_result" for event in events)
        if turn == 2:
            assert observation["result"]["content"] == "21"
            return {"tool": "write_file", "arguments": {"path": "answer.txt", "content": "42"}}
        if turn == 3:
            assert observation["result"]["written"]
            return {"tool": "run_command", "arguments": {"command": [sys.executable, "-c",
                'from pathlib import Path; print(Path("answer.txt").read_text())']}}
        assert turn == 4 and observation["result"]["stdout"].strip() == "42"
        return {"final": "answer.txt contains 42, checked with Python."}

    with endpoint(respond) as (url, requests):
        env = {**cli_env, "EGAB_BASE_URL": url, "EGAB_MODEL": "scripted-local-fixture",
               "EGAB_API_KEY": "fixture-only-key"}
        args = ["Double input.txt into answer.txt and check it", "--workspace", "work", "--out", "run",
                "--json", "--allow-shell", "--max-tokens", "123"]
        process = cli(args, tmp_path, env)
        assert process.returncode == 0, process.stderr
        payload = json.loads(process.stdout)
        assert len(requests) == payload["model_calls"] == 4
        assert payload["status"] == "completed" and payload["tool_calls"] == 3
        assert payload["usage"]["tokens"]["total_tokens"] == 52
        assert payload["output_dir"] == str(output)
        assert (work / "answer.txt").read_text() == "42"
        assert json.loads((output / "result.json").read_text()) == payload
        events = [json.loads(line) for line in (output / "events.jsonl").read_text().splitlines()]
        assert events == payload["events"]
        assert "fixture-only-key" not in process.stdout + process.stderr + (output / "events.jsonl").read_text()
        repeat = cli(args, tmp_path, env)
        assert repeat.returncode == 2 and len(requests) == 4
        assert json.loads((output / "result.json").read_text()) == payload


def test_cli_limits_exit_nonzero_and_keep_partial_result(tmp_path, cli_env):
    with endpoint(lambda body, turn: {"tool": "list_files", "arguments": {}}) as (url, requests):
        process = cli(["look around", "--base-url", url, "--model", "fixture",
                       "--max-model-calls", "1", "--json"], tmp_path, cli_env)
    assert process.returncode == 1
    payload = json.loads(process.stdout)
    assert len(requests) == payload["steps"] == payload["model_calls"] == 1
    assert payload["status"] == "call_limit" and payload["answer"] is None
    assert Path(payload["output_dir"]).parent == tmp_path / ".egab" / "runs"
    assert json.loads((Path(payload["output_dir"]) / "result.json").read_text())["status"] == "call_limit"


def test_cli_optional_memory_audits_sources_automatically_and_rejects_changed_source(tmp_path, cli_env):
    source = tmp_path / "source"
    shutil.copytree(ROOT / "examples" / "operation-memory", source)
    bank = build_bank(json.loads((source / "drafts.json").read_text()), source)
    (source / "bank.json").write_text(json.dumps(bank))
    task_file = tmp_path / "task.txt"
    task_file.write_text("Describe the current workspace")
    with endpoint(lambda body, turn: {"final": "done"}) as (url, requests):
        env = {**cli_env, "EGAB_BASE_URL": url, "EGAB_MODEL": "fixture"}
        args = ["--task-file", "task.txt", "--memory-bank", "source/bank.json", "--json", "--out", "run"]
        process = cli(args, tmp_path, env)
        assert process.returncode == 0, process.stderr
        payload = json.loads(process.stdout)
        assert payload["memory_audit"]["status"] == "ok"
        assert (tmp_path / "run" / "memory-events.jsonl").is_file()
        (source / "trace.json").write_text("changed source")
        failed = cli(args[:-1] + ["failed"], tmp_path, env)
        assert failed.returncode == 2 and len(requests) == 1
        assert "audit" in failed.stderr.lower() or "json" in failed.stderr.lower()
        assert not (tmp_path / "failed").exists()


def test_cli_requires_model_configuration_without_creating_a_run(tmp_path, cli_env):
    process = cli(["task"], tmp_path, cli_env)
    assert process.returncode == 2
    assert "EGAB_BASE_URL" in process.stderr
    assert not (tmp_path / ".egab").exists()
