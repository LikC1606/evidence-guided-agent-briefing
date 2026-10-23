"""Synthetic local HTTP and stdio checks; no paid endpoint or task execution."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import selectors
import shutil
import subprocess
import sys
import threading

import pytest

from scripts.operation_memory import build_bank


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts" / "run_collaboration.py"


@contextmanager
def endpoint(respond):
    requests, failures = [], []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append(request)
            try:
                action = respond(request, len(requests))
                payload = {"model": "synthetic-collaboration-fixture", "choices": [{"message": {
                    "content": json.dumps(action)}}], "usage": {
                        "prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13}}
            except Exception as error:
                failures.append(error)
                payload = {}
            raw = json.dumps(payload).encode("utf-8")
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
           if key in {"PATH", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "SYSTEMROOT"}}
    env["NO_PROXY"] = env["no_proxy"] = "127.0.0.1,localhost"
    return env


def cli(commands, cwd, env, args=()):
    data = "\n".join(command if isinstance(command, str) else json.dumps(command) for command in commands) + "\n"
    return subprocess.run([sys.executable, str(CLI), *args], cwd=cwd, env=env,
                          input=data, capture_output=True, text=True, timeout=15)


def responses(process):
    assert process.returncode == 0, process.stderr + process.stdout
    return [json.loads(line) for line in process.stdout.splitlines()]


def response_action(kind, message):
    return {"tool": "respond_to_main_agent", "arguments": {"kind": kind, "message": message}}


def test_stdio_historical_and_current_evidence_are_citable_with_separate_sources(tmp_path, cli_env):
    def respond(request, turn):
        visible = json.dumps(request["messages"])
        assert "Q0:O1" in visible and "[O1]" in visible
        return {"tool": "respond_to_main_agent", "arguments": {
            "kind": "suggestion", "message": "Recheck the old schema against the current error.",
            "progress": {"completed": "A current error was observed.", "remaining": "Revalidate schema.",
                         "evidence_ids": ["M1", "Q0:O1", "O1"]}}}
    historical = {"M1": {"claim": "Old resource schema", "status": "stale", "stage": "old",
                          "semantically_verified": False},
                  "Q0:O1": {"public_text": "Historical schema", "stage": "old", "status": "stale",
                             "outcome": "success", "semantically_verified": False}}
    with endpoint(respond) as (url, requests):
        process = cli([
            {"op": "start", "task": "Help diagnose the schema", "historical_evidence": historical},
            {"op": "observe", "action": "inspect", "observation": "Current schema error"},
            {"op": "ask", "question": "What should the main agent check?"}, {"op": "close"},
        ], tmp_path, {**cli_env, "EGAB_BASE_URL": url, "EGAB_MODEL": "synthetic-fixture"})
    output = responses(process)
    assert all(reply["ok"] for reply in output) and len(requests) == 1
    cited = {entry["evidence_id"]: entry for entry in output[2]["result"]["evidence"]}
    assert cited["M1"]["source"] == cited["Q0:O1"]["source"] == "historical_experience"
    assert cited["M1"]["status"] == "stale" and cited["M1"]["semantically_verified"] is False
    assert cited["O1"]["source"] == "main_observation"


def test_stdio_question_answer_continues_same_session_and_streams_events(tmp_path, cli_env):
    output = tmp_path / "support"

    def respond(request, turn):
        assert request["max_tokens"] == 123
        visible = json.dumps(request["messages"], ensure_ascii=False)
        if turn == 1:
            assert "observed-sensor-21" in visible
            assert "actor-picked-cabinet" in visible
            return response_action("question", "Which cabinet is the target?")
        assert turn == 2
        assert "cabinet 1" in visible and "observed-sensor-21" in visible
        assert any(json.loads(line).get("event") for line in (output / "events.jsonl").read_text().splitlines())
        return response_action("suggestion", "The main agent can place the item in cabinet 1.")

    with endpoint(respond) as (url, requests):
        env = {**cli_env, "EGAB_BASE_URL": url, "EGAB_MODEL": "synthetic-fixture", "EGAB_API_KEY": "fixture-only-key"}
        process = subprocess.Popen([sys.executable, str(CLI), "--out", "support", "--max-tokens", "123"],
                                   cwd=tmp_path, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True, bufsize=1)

        def send(command):
            process.stdin.write(json.dumps(command) + "\n")
            process.stdin.flush()
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                assert selector.select(timeout=5), "collaboration CLI did not flush a JSON response"
            line = process.stdout.readline()
            assert line, process.stderr.read() if process.poll() is not None else "unexpected EOF"
            return json.loads(line)

        try:
            assert send({"op": "start", "task": "Help the main agent place the item", "task_id": "task-a"})["ok"]
            observed = send({"op": "observe", "action": "actor-picked-cabinet", "observation": "observed-sensor-21"})
            assert observed["ok"] and not requests
            first = send({"op": "ask", "question": "What evidence is missing?"})
            assert first["ok"] and first["result"]["kind"] == "question"
            question_id = first["result"].get("reply_id") or first["result"].get("id")
            assert isinstance(question_id, str) and question_id
            rejected = send({"op": "ask", "question": "cabinet 1", "reply_to": "unknown-question"})
            assert not rejected["ok"] and len(requests) == 1
            second = send({"op": "ask", "question": "cabinet 1", "reply_to": question_id})
            assert second["ok"] and second["result"]["kind"] == "suggestion"
            closed = send({"op": "close"})
            process.stdin.close()
            process.wait(timeout=5)
            assert process.returncode == 0
            assert not process.stdout.read()
            assert len(requests) == 2
            saved = json.loads((output / "report.json").read_text())
            assert saved == closed["result"]
            assert saved["model_calls"] == 2
            events = [json.loads(line) for line in (output / "events.jsonl").read_text().splitlines()]
            assert events
            assert saved["closed"] is True
            assert len([event for event in events if event.get("event") == "support_event"
                        and event.get("detail", {}).get("event") == "model_request"]) == 2
            assert "fixture-only-key" not in json.dumps(saved) + process.stderr.read()
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
            process.stdout.close()
            process.stderr.close()


def test_protocol_errors_recover_without_extra_calls_and_budget_never_resets(tmp_path, cli_env):
    commands = [
        {"op": "ask", "question": "too early"},
        "not json", {"op": "missing"}, {"op": "start", "task": "Get advice"},
        {"op": "start", "task": "Do not reset the budget"},
        {"op": "ask", "question": "", "ignored": True},
        '{"op":"ask","question":"x","question":"y"}',
        {"op": "ask", "question": "first"}, {"op": "ask", "question": "second"},
        {"op": "observe", "observation": {"new": "evidence"}},
        {"op": "ask", "question": "third"}, {"op": "close"},
    ]
    with endpoint(lambda request, turn: response_action("information", f"information {turn}")) as (url, requests):
        env = {**cli_env, "EGAB_BASE_URL": url, "EGAB_MODEL": "fixture"}
        process = cli(commands, tmp_path, env, ["--max-model-calls", "1", "--out", "report"])
    output = responses(process)
    assert len(output) == len(commands)
    assert [item["ok"] for item in output[:7]] == [False, False, False, True, False, False, False]
    assert output[7]["result"]["kind"] == "information"
    assert output[8]["result"]["kind"] == "unavailable"
    assert output[9]["ok"]
    assert output[10]["result"]["kind"] == "unavailable"
    assert len(requests) == 1
    assert output[-1]["result"]["model_calls"] == 1
    assert json.loads((tmp_path / "report" / "report.json").read_text()) == output[-1]["result"]


def test_eof_closes_and_saves_without_an_unsolicited_stdout_response(tmp_path, cli_env):
    with endpoint(lambda request, turn: {"final": "Visible evidence only."}) as (url, requests):
        process = cli([{"op": "start", "task": "Get support"}, {"op": "ask", "question": "What is known?"}],
                      tmp_path, {**cli_env, "EGAB_BASE_URL": url, "EGAB_MODEL": "fixture"}, ["--out", "saved"])
    output = responses(process)
    assert len(output) == 2
    assert output[1]["result"]["kind"] == "information"
    assert len(requests) == 1
    saved = json.loads((tmp_path / "saved" / "report.json").read_text())
    assert saved["model_calls"] == 1


def test_out_directory_is_fresh_and_configuration_is_required(tmp_path, cli_env):
    existing = tmp_path / "existing"
    existing.mkdir()
    (existing / "sentinel").write_text("preserved")
    with endpoint(lambda request, turn: response_action("information", "unused")) as (url, requests):
        env = {**cli_env, "EGAB_BASE_URL": url, "EGAB_MODEL": "fixture"}
        process = cli([{"op": "start", "task": "unused"}], tmp_path, env, ["--out", "existing"])
        assert process.returncode == 2
        assert not json.loads(process.stdout)["ok"]
        assert not requests
    assert (existing / "sentinel").read_text() == "preserved"
    assert sorted(path.name for path in existing.iterdir()) == ["sentinel"]
    missing = cli([], tmp_path, cli_env, ["--out", "missing-config"])
    assert missing.returncode == 2 and "EGAB_BASE_URL" in missing.stderr
    assert not (tmp_path / "missing-config").exists()


def test_knowledge_reads_are_available_and_memory_sources_are_audited(tmp_path, cli_env):
    knowledge = tmp_path / "knowledge"
    knowledge.mkdir()
    (knowledge / "facts.txt").write_text("synthetic-readonly-evidence")
    source = tmp_path / "source"
    shutil.copytree(ROOT / "examples" / "operation-memory", source)
    bank = build_bank(json.loads((source / "drafts.json").read_text()), source)
    (source / "bank.json").write_text(json.dumps(bank))

    def respond(request, turn):
        if turn == 1:
            return {"tool": "read_file", "arguments": {"path": "facts.txt"}}
        assert "synthetic-readonly-evidence" in json.dumps(request["messages"])
        return response_action("information", "The facts document contains synthetic evidence.")

    commands = [{"op": "start", "task": "Find source evidence"},
                {"op": "ask", "question": "What does facts.txt say?"}, {"op": "close"}]
    with endpoint(respond) as (url, requests):
        env = {**cli_env, "EGAB_BASE_URL": url, "EGAB_MODEL": "fixture"}
        args = ["--knowledge", "knowledge", "--memory-bank", "source/bank.json", "--out", "run"]
        process = cli(commands, tmp_path, env, args)
        output = responses(process)
        assert output[0]["result"]["memory_audit"]["status"] == "ok"
        assert output[1]["result"]["kind"] == "information"
        assert len(requests) == 2
        (source / "trace.json").write_text("modified evidence")
        failed = cli(commands, tmp_path, env, args[:-1] + ["failed"])
        assert failed.returncode == 2 and "audit" in failed.stderr.lower()
        assert len(requests) == 2
        assert not (tmp_path / "failed").exists()
    assert (knowledge / "facts.txt").read_text() == "synthetic-readonly-evidence"
