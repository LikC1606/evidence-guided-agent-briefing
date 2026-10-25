"""Public-cut isolation and zero-baseline replay checks; no real model calls."""

from copy import deepcopy
import json
from pathlib import Path

import pytest

from scripts.agent_model import ModelReply
from scripts import replay_database_collaboration as replay
from scripts import benchmark_database as database


class Protected(dict):
    """Fail if a projection even inspects a field outside the public cut."""

    def __getitem__(self, key):
        if key.startswith("private_") or key in {"metadata", "gold", "question_history", "outcomes"}:
            raise AssertionError(f"Private field inspected: {key}")
        return super().__getitem__(key)

    def get(self, key, default=None):
        if key in self:
            return self[key]
        return default


def receipt(sql, observation, *, terminal=False):
    return Protected(instance_complete=terminal,
                     action=Protected(action="QUERY", content=sql, metadata="PRIVATE_ACTION"),
                     observation=observation, metadata="PRIVATE_RECEIPT", response_metadata="PRIVATE_RESPONSE")


def episode(index=0):
    return Protected(question_index=index, question_id=str(index + 10), stage="pre_migration",
                     prompt="Return the item names.", receipts=[
                         receipt("PRAGMA table_info(items)",
                                 "cid | name | type | notnull | dflt_value | pk\n"
                                 "--- | --- | --- | --- | --- | ---\n"
                                 "0 | id | INTEGER | 0 | None | 1\n"
                                 "1 | name | TEXT | 0 | None | 0"),
                         receipt("SELECT name FROM items", "FUTURE_ONLY_OBSERVATION"),
                         receipt("SELECT 'budget terminal'", "PRIVATE_TERMINAL_REFERENCE", terminal=True),
                     ], collaboration_events=[
                         Protected(event="main_request", context={"queries_executed": 1},
                                   message="What can I query next?", candidate=Protected(
                                       action="QUERY", content="SELECT name FROM items", metadata="PRIVATE_CANDIDATE")),
                         Protected(event="main_request", context={"queries_executed": 2},
                                   message="FUTURE_ONLY_REQUEST", candidate=None),
                     ], metadata="PRIVATE_EPISODE", gold="PRIVATE_GOLD", question_history="PRIVATE_HISTORY")


class PublicClient:
    model = "scripted-public-no-inference"

    def __init__(self):
        self.calls = []
        self.context = {}

    def generate(self, messages, *, role="helper", max_tokens=512, timeout=60):
        usage = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
        if role == "actor":
            text = json.dumps({"action": "QUERY", "content": "SELECT name FROM items"})
        else:
            text = json.dumps({"tool": "respond_to_main_agent", "arguments": {
                "message": "The observed schema includes name; select names from items.", "sources": ["O1"]}})
        self.calls.append({"role": role, "messages": deepcopy(messages), "usage": usage,
                           "seconds": 0, "status": "ok", "text": text})
        return ModelReply(text, usage=usage, model=self.model)


def test_projection_never_reads_private_terminal_or_future_bodies():
    raw = episode()
    current = replay.public_episode(raw, receipt_count=1)
    request = replay.public_request(raw, 1)
    public = json.dumps({"current": current, "request": request})
    assert "PRIVATE" not in public and "FUTURE_ONLY" not in public
    assert len(current["receipts"]) == 1
    assert request == {"question": "What can I query next?", "candidate": {
        "action": "QUERY", "content": "SELECT name FROM items"}, "origin": "recorded_main_request"}
    history = replay.public_episode(raw)
    assert len(history["receipts"]) == 2
    assert "PRIVATE" not in json.dumps(history)
    with pytest.raises(ValueError, match="cut exceeds"):
        replay.public_episode(raw, receipt_count=3)


def test_replay_uses_only_its_public_cut_and_does_not_execute_actor_proposal():
    raw, client = episode(), PublicClient()
    case = {"name": "q00-after-1-queries", "history": [],
            "current": replay.public_episode(raw, receipt_count=1),
            "request": replay.public_request(raw, 1)}
    budget = replay.CallBudget(client, 2)
    result = replay.replay_case(case, budget, actor_next=True, entry="chat")
    assert result["status"] == "ok" and result["new_reply"]["sources"] == ["O1"]
    assert result["reply_cost"]["model_calls"] == 1
    assert result["actor_next"]["executed"] is False
    assert json.loads(result["actor_next"]["text"])["action"] == "QUERY"
    assert budget.remaining == 0
    assert [call["role"] for call in client.calls] == ["helper", "actor"]
    visible = json.dumps(client.calls)
    assert "PRIVATE" not in visible and "FUTURE_ONLY" not in visible
    assert replay.replay_case(case, budget)["status"] == "not_run_call_limit"
    assert len(client.calls) == 2


def test_past_public_receipts_rebuild_memory_without_inference():
    raw, client = episode(1), PublicClient()
    case = {"name": "q01-after-1-queries", "history": [replay.public_episode(episode(0))],
            "current": replay.public_episode(raw, receipt_count=1),
            "request": replay.public_request(raw, 1)}
    result = replay.replay_case(case, replay.CallBudget(client, 4), entry="chat")
    assert result["status"] == "ok"
    assert len(client.calls) == 1
    assert result["session_report"]["experience_snapshot"]["total_count"] > 0
    assert "PRIVATE" not in json.dumps(client.calls)


def test_brief_failure_cost_is_retained_without_injecting_an_actor_message():
    class TimeoutClient(PublicClient):
        def generate(self, messages, **kwargs):
            reply = super().generate(messages, **kwargs)
            if kwargs["role"] == "helper":
                raise database.ModelRequestError("RequestTimeoutError")
            return reply

    raw, client = episode(), TimeoutClient()
    raw["receipts"][1] = receipt("SELECT absent FROM items", "ERROR: no such column: absent")
    case = {"name": "q00-after-2-queries", "history": [],
            "current": replay.public_episode(raw, receipt_count=2),
            "request": replay.public_request(raw, 2)}

    result = replay.replay_case(case, replay.CallBudget(client, 2), entry="brief", actor_next=True)
    assert result["status"] == "no_information" and result["new_reply"] is None
    assert result["reply_cost"]["model_calls"] == 1
    assert result["reply_cost"]["tokens"]["total_tokens"] == 15
    actor_messages = client.calls[-1]["messages"]
    assert actor_messages == [
        {"role": "system", "content": replay.ACTOR_INSTRUCTIONS},
        {"role": "user", "content": case["current"]["prompt"]},
    ] + [message for public in case["current"]["receipts"] for message in (
        {"role": "assistant", "content": json.dumps(public["action"])},
        {"role": "user", "content": public["observation"]},
    )]


def fixture_campaign(tmp_path):
    campaign = tmp_path / "campaign"
    (campaign / "run").mkdir(parents=True)
    (campaign / "plan.json").write_text(json.dumps({"model": "scripted", "model_path": "/unused/model",
        "context_tokens": 24576, "query_budget": 15, "metadata": "PRIVATE_PLAN"}), encoding="utf-8")
    for index in (0, 1):
        (campaign / "run" / f"egab_experience--run-0--q-{index:02d}.json").write_text(
            json.dumps(episode(index)), encoding="utf-8")
    return campaign


def add_helper_model(campaign):
    path = campaign / "plan.json"
    plan = json.loads(path.read_text())
    helper = {"model": "scripted-helper", "model_path": "/unused/helper",
              "model_revision": "public-helper-v1", "context_tokens": 8192,
              "model_hashes": {"weights.safetensors": "public-synthetic-hash"}}
    plan["helper_model"] = helper
    path.write_text(json.dumps(plan), encoding="utf-8")
    return helper


def test_prepare_only_freezes_public_inputs_without_starting_any_worker(tmp_path, monkeypatch):
    campaign = fixture_campaign(tmp_path)
    out = tmp_path / "prepared"

    def forbidden_worker(*args, **kwargs):
        raise AssertionError("A prepared public projection must not start a model process")

    monkeypatch.setattr(replay, "open_model", forbidden_worker)
    assert replay.main(["--campaign", str(campaign), "--out", str(out), "--case", "1:1", "--prepare-only"]) == 0
    inputs = json.loads((out / "public-inputs.json").read_text())
    manifest = json.loads((out / "manifest.json").read_text())
    summary = json.loads((out / "summary.json").read_text())
    assert "PRIVATE" not in json.dumps(inputs)
    assert inputs["cases"][0]["current"]["question_index"] == 1
    assert len(inputs["cases"][0]["current"]["receipts"]) == 1
    assert len(inputs["cases"][0]["history"][0]["receipts"]) == 2
    assert manifest["input_sha256"] == replay._digest(out / "public-inputs.json")
    assert manifest["candidate_diagnostic"] is False
    assert inputs["cases"][0]["request"]["candidate"] is None
    assert manifest["caller_config"]["helper_steps_per_request"] == 2
    assert manifest["caller_config"]["helper_timeout_seconds"] == 20
    assert manifest["state_reconstruction"]["kind"] == "fresh_public_cut"
    assert summary["status"] == "prepared" and summary["model_calls"] == 0
    assert not (out / "calls.jsonl").exists()
    with pytest.raises(FileExistsError):
        replay.main(["--campaign", str(campaign), "--out", str(out), "--case", "1:1", "--prepare-only"])


def test_load_inputs_preserves_optional_helper_model_identity(tmp_path):
    campaign = fixture_campaign(tmp_path)
    helper = add_helper_model(campaign)

    inputs, _ = replay.load_inputs(campaign, [(0, 1)])

    assert inputs["config"]["helper_model"] == helper
    assert inputs["config"]["model"] == "scripted"
    assert "PRIVATE" not in json.dumps(inputs)


@pytest.mark.parametrize("independent_helper", [False, True])
def test_main_routes_replay_workers_and_merges_costs(tmp_path, monkeypatch, independent_helper):
    campaign = fixture_campaign(tmp_path)
    helper = add_helper_model(campaign) if independent_helper else None
    out, runtime = tmp_path / "replayed", tmp_path / "unused-runtime"
    runtime.mkdir()
    workers, events = [], []

    class LocalWorker(PublicClient):
        def __init__(self, command, log_path, stderr_path, model):
            super().__init__()
            self.model, self.command, self.log_path = model, command, log_path
            self.closed = False
            workers.append(self)

        def close(self):
            self.closed = True

    original_egab = replay.EGAB

    def record_events(*args, **kwargs):
        return original_egab(*args, event_sink=events.append, **kwargs)

    monkeypatch.setattr(database, "PipeModel", LocalWorker)
    monkeypatch.setattr(replay, "EGAB", record_events)

    assert replay.main([
        "--campaign", str(campaign), "--out", str(out), "--case", "0:1",
        "--runtime", str(runtime), "--entry", "chat", "--actor-next", "--max-calls", "2",
    ]) == 0

    manifest = json.loads((out / "manifest.json").read_text())
    inputs = json.loads((out / "public-inputs.json").read_text())
    result = json.loads((out / "q00-after-1-queries.json").read_text())
    summary = json.loads((out / "summary.json").read_text())
    assert len(workers) == (2 if independent_helper else 1)
    assert all(worker.closed for worker in workers)
    assert all(worker.context == {"fragment": "q00-after-1-queries"} for worker in workers)
    assert workers[0].command == manifest["worker_command"]
    assert workers[0].model == inputs["config"]["model"] == "scripted"
    if independent_helper:
        assert inputs["config"]["helper_model"] == manifest["caller_config"]["helper_model"] == helper
        assert workers[1].command == manifest["helper_worker_command"]
        assert workers[1].model == helper["model"]
        assert [call["role"] for call in workers[0].calls] == ["actor"]
        assert [call["role"] for call in workers[1].calls] == ["helper"]
        assert workers[0].log_path.name == "actor-calls.jsonl"
        assert workers[1].log_path.name == "helper-calls.jsonl"
        combined = [json.loads(line) for line in (out / "calls.jsonl").read_text().splitlines()]
        assert [call["call_id"] for call in combined] == [1, 2]
        assert [call["model"] for call in combined] == [helper["model"], "scripted"]
        helper_name = helper["model"]
    else:
        assert "helper_model" not in inputs["config"]
        assert "helper_worker_command" not in manifest
        assert [call["role"] for call in workers[0].calls] == ["helper", "actor"]
        assert workers[0].log_path.name == "calls.jsonl"
        helper_name = "scripted"
    support = [event["detail"] for event in events if event.get("event") == "support_event"]
    assert any(event["event"] == "started" and event["model"] == helper_name for event in support)
    assert any(event["event"] == "model_response" and event["model"] == helper_name for event in support)
    assert result["status"] == "ok" and result["actor_next"]["executed"] is False
    assert result["reply_cost"]["model_calls"] == 1
    assert result["cost"]["model_calls"] == 2
    assert result["cost"]["by_role"] == {"helper": 1, "actor": 1}
    assert result["cost"]["tokens"]["total_tokens"] == 30
    assert summary["status"] == "complete" and summary["cost"] == result["cost"]
    assert "PRIVATE" not in json.dumps([worker.calls for worker in workers])
    assert "FUTURE_ONLY" not in json.dumps([worker.calls for worker in workers])


def test_call_cap_cannot_exceed_twenty_and_cut_must_be_nonnegative():
    with pytest.raises(SystemExit):
        replay.parse_args(["--campaign", "unused", "--out", "unused", "--prepare-only", "--max-calls", "21"])
    with pytest.raises(SystemExit):
        replay.parse_args(["--campaign", "unused", "--out", "unused", "--prepare-only", "--case", "1:-1"])


def test_old_candidate_is_loaded_only_for_explicit_diagnostic(tmp_path):
    campaign = fixture_campaign(tmp_path)
    inputs, _ = replay.load_inputs(campaign, [(0, 1)])
    assert inputs["cases"][0]["request"]["candidate"] is None
    diagnostic, _ = replay.load_inputs(campaign, [(0, 1)], candidate_diagnostic=True)
    candidate = diagnostic["cases"][0]["request"]["candidate"]
    assert candidate == {"action": "QUERY", "content": "SELECT name FROM items"}
    result = replay.replay_case(diagnostic["cases"][0], replay.CallBudget(PublicClient(), 2),
                                entry="chat", candidate_diagnostic=True)
    assert result["mode"] == "candidate_diagnostic" and result["candidate"] == candidate
