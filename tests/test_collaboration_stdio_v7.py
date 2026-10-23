"""Version 7 job semantics through the actual JSONL process interface."""

import json
import selectors
import subprocess
import sys
import time

from egab import ObservationRequest
from tests.test_run_collaboration import CLI, cli, cli_env, endpoint, responses


def answer(kind, message, **fields):
    if kind == "finding":
        fields.setdefault("scope", "The current public observation")
        fields.setdefault("unknowns", [])
    return {"tool": "respond_to_main_agent", "arguments": {"kind": kind, "message": message, **fields}}


def test_observation_round_trip_keeps_job_deadline_and_costs(tmp_path, cli_env):
    def respond(request, turn):
        visible = json.dumps(request["messages"])
        if turn == 1:
            assert "candidate-zero" in visible
            return answer("need_observation", "Inspect the current schema before deciding.", request={
                "gap": "Current schema is unknown", "why": "The candidate relies on a column name",
                "observation": "Run PRAGMA table_info(events) with the main agent tool"})
        assert turn == 2 and "event_id" in visible and "O1" in visible
        return answer("finding", "The observed schema contains event_id.", scope="Current schema only",
                      unknowns=["Record count remains unknown"],
                      progress={"completed": "Schema inspected", "remaining": "Count current rows",
                                "evidence_ids": ["O1"]})

    with endpoint(respond) as (url, requests):
        process = subprocess.Popen([sys.executable, str(CLI), "--experience", "--no-retain-experience",
                                    "--max-requests", "3", "--max-model-calls", "2",
                                    "--memory-max-facts", "3", "--memory-max-chars", "2048"],
                                   cwd=tmp_path, env={**cli_env, "EGAB_BASE_URL": url, "EGAB_MODEL": "fixture"},
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, bufsize=1)

        def send(command):
            process.stdin.write(json.dumps(command) + "\n")
            process.stdin.flush()
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                assert selector.select(timeout=5), "No flushed protocol response"
            return json.loads(process.stdout.readline())

        try:
            deadline = time.monotonic() + 12
            assert send({"op": "start", "task": "Inspect events", "environment": "revision-one",
                         "question_index": 7, "deadline": deadline})["ok"]
            first = send({"op": "ask", "question": "Can I use candidate-zero?",
                          "candidate": {"action": "ANSWER", "content": "candidate-zero"},
                          "max_model_calls": 1})["result"]
            assert first["kind"] == "need_observation" and len(requests) == 1
            request = ObservationRequest(**first["request"])
            assert request.id and request.response_evidence_ids == []
            waiting = send({"op": "ask", "question": "Continue before the observation"})["result"]
            assert waiting["kind"] == "need_observation" and waiting["status"] == "waiting_observation"
            assert waiting["request"] == first["request"] and waiting["job_id"] == first["job_id"]
            assert waiting["cost"]["model_calls"] == 0 and len(requests) == 1
            rejected = send({"op": "observe", "response_to": "wrong-request", "observation": "ignored"})
            assert not rejected["ok"] and len(requests) == 1
            observed = send({"op": "observe", "response_to": request.id,
                "action": {"action": "QUERY", "content": "PRAGMA table_info(events)"},
                "observation": "Query result:\n\ncid | name | type | notnull | dflt_value | pk\n"
                               "----+------+------+---------+------------+---\n0 | event_id | INTEGER | 0 | NULL | 0"})
            assert observed["ok"] and len(requests) == 1
            second = send({"op": "ask", "question": "Continue from the observed schema", "max_model_calls": 1})["result"]
            assert second["kind"] == "finding" and second["job_id"] == first["job_id"]
            assert second["scope"] == "Current schema only"
            assert second["unknowns"] == ["Record count remains unknown"]
            closed = send({"op": "close"})["result"]
            process.stdin.close()
            process.wait(timeout=5)
            assert process.returncode == 0, process.stderr.read()
            assert closed["model_calls"] == 2 and closed["requests"] == 2 and len(requests) == 2
            assert closed["usage"]["tokens"]["total_tokens"] == 26
            assert len(closed["jobs"]) == 1 and closed["jobs"][0]["deadline"] == deadline
            assert closed["jobs"][0]["observation_requests"][0]["response_evidence_ids"] == ["O1"]
            assert closed["experience_extraction"]["added_count"] == 1
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
            process.stdout.close()
            process.stderr.close()


def test_new_fields_reject_invalid_values_before_model_calls(tmp_path, cli_env):
    commands = [
        {"op": "start", "task": "x", "environment": 3},
        {"op": "start", "task": "x", "question_index": True},
        {"op": "start", "task": "x", "question_index": -1},
        {"op": "start", "task": "x", "deadline": True},
        {"op": "start", "task": "x", "deadline": "tomorrow"},
        '{"op":"start","task":"x","deadline":NaN}',
        {"op": "start", "task": "x", "environment": "revision", "question_index": 0},
        {"op": "ask", "question": "x", "max_model_calls": True},
        {"op": "ask", "question": "x", "max_model_calls": 0},
        {"op": "observe", "response_to": " "},
        {"op": "close"},
    ]
    with endpoint(lambda request, turn: answer("abstain", "unused")) as (url, requests):
        process = cli(commands, tmp_path, {**cli_env, "EGAB_BASE_URL": url, "EGAB_MODEL": "fixture"})
    output = responses(process)
    assert [item["ok"] for item in output] == [False] * 6 + [True] + [False] * 3 + [True]
    assert not requests and output[-1]["result"]["model_calls"] == 0


def test_expired_monotonic_deadline_skips_generation(tmp_path, cli_env):
    with endpoint(lambda request, turn: answer("finding", "unused")) as (url, requests):
        process = cli([{"op": "start", "task": "x", "deadline": time.monotonic() - 1},
                       {"op": "ask", "question": "What is known?"}, {"op": "close"}],
                      tmp_path, {**cli_env, "EGAB_BASE_URL": url, "EGAB_MODEL": "fixture"})
    output = responses(process)
    assert output[1]["result"]["kind"] == "unavailable"
    assert output[1]["result"]["status"] == "timeout"
    assert not requests and output[-1]["result"]["model_calls"] == 0


def test_request_limit_is_configured_without_extra_model_calls(tmp_path, cli_env):
    with endpoint(lambda request, turn: answer("finding", "A bounded observation.")) as (url, requests):
        process = cli([{"op": "start", "task": "x"}, {"op": "ask", "question": "First"},
                       {"op": "ask", "question": "Second"}, {"op": "close"}],
                      tmp_path, {**cli_env, "EGAB_BASE_URL": url, "EGAB_MODEL": "fixture"},
                      ["--max-requests", "1"])
    output = responses(process)
    assert output[1]["result"]["kind"] == "finding"
    assert output[2]["result"]["status"] == "request_limit"
    assert len(requests) == 1 and output[-1]["result"]["model_calls"] == 1
