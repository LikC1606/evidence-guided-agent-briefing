"""Behavioral checks for the complete standalone Agent loop."""

from copy import deepcopy
import json
from pathlib import Path
import sys

import pytest

from egab import Agent, AgentConfig, ModelReply, Tool
from scripts.agent import parse_action
from scripts.operation_memory import build_bank


class Model:
    def __init__(self, *outputs, usage=None):
        self.outputs = iter(outputs)
        self.requests = []
        self.usage = usage

    def generate(self, messages, *, timeout):
        self.requests.append({"messages": deepcopy(messages), "timeout": timeout})
        output = next(self.outputs)
        if isinstance(output, BaseException):
            raise output
        if callable(output):
            output = output(messages)
        return ModelReply(json.dumps(output) if isinstance(output, dict) else output,
                          usage=self.usage)


def action(tool, **arguments):
    return {"tool": tool, "arguments": arguments}


def test_complete_task_uses_real_workspace_and_command(tmp_path):
    (tmp_path / "input.txt").write_text("21")

    def use_read_result(messages):
        observation = json.loads(messages[-1]["content"])["observation"]
        assert observation["ok"]
        assert observation["result"]["content"] == "21"
        return action("write_file", path="answer.txt", content="42")

    def finish(messages):
        result = json.loads(messages[-1]["content"])["observation"]
        assert result["ok"]
        assert result["result"]["returncode"] == 0
        assert result["result"]["stdout"].strip() == "42"
        return {"final": "answer.txt contains 42; checked with Python."}

    model = Model(action("read_file", path="input.txt"), use_read_result,
                  action("run_command", command=[sys.executable, "-c",
                      'from pathlib import Path; print(Path("answer.txt").read_text())']), finish,
                  usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15})
    result = Agent(model, workspace=tmp_path, allow_shell=True).run("Double input.txt into answer.txt.")
    assert result.status == "completed"
    assert (tmp_path / "answer.txt").read_text() == "42"
    assert result.model_calls == result.actor_calls == result.steps == 4
    assert result.tool_calls == 3
    assert result.usage["tokens"]["total_tokens"] == 60
    assert result.usage["complete"]
    command = next(e for e in result.events if e["event"] == "tool_start"
                   and e["action"]["tool"] == "run_command")
    assert 0 < command["action"]["arguments"]["timeout"] <= 30
    assert result.events[0]["observations"] == {}
    assert result.events[-1]["event"] == "finished"
    assert not (tmp_path / ".egab").exists()  # SDK has no implicit trace directory.


def test_recover_from_protocol_unknown_tool_and_file_errors(tmp_path):
    model = Model("not JSON", action("missing"), action("read_file", path="absent"),
                  action("write_file", path="result.txt", content="recovered"), {"final": "done"})
    result = Agent(model, workspace=tmp_path).run("Create result.txt")
    assert result.status == "completed"
    assert result.model_calls == 5 and result.tool_calls == 2
    assert (tmp_path / "result.txt").read_text() == "recovered"
    assert len([e for e in result.events if e["event"] == "protocol_error"]) == 1
    assert any(e["event"] == "tool_rejected" for e in result.events)
    assert "FileNotFoundError" in json.dumps(model.requests[3])
    assert result.usage["tokens"]["total_tokens"] is None
    assert result.usage["calls_with_token_counts"]["total_tokens"] == 0
    assert not result.usage["complete"]


def test_review_reconsiders_before_execution_and_note_is_transient(tmp_path):
    model = Model(action("write_file", path="bad.txt", content="bad"),
                  "CHECK-ONCE: the task asks for good.txt.",
                  action("write_file", path="good.txt", content="good"), {"final": "good.txt done"},
                  "Supported by the visible write result.", {"final": "good.txt done"})
    result = Agent(model, workspace=tmp_path,
                   config=AgentConfig(review=True, review_interval=1)).run("Create good.txt")
    assert result.status == "completed"
    assert not (tmp_path / "bad.txt").exists()
    assert (tmp_path / "good.txt").read_text() == "good"
    assert (result.steps, result.actor_calls, result.model_calls, result.tool_calls) == (2, 4, 6, 1)
    assert "CHECK-ONCE" in json.dumps(model.requests[2])
    assert "CHECK-ONCE" not in json.dumps(model.requests[3])
    assert "bad.txt" not in json.dumps(model.requests[3])


def test_reviewer_failure_is_counted_and_actor_can_continue(tmp_path):
    model = Model(action("write_file", path="ok", content="ok"), RuntimeError("review unavailable"),
                  {"final": "done"})
    result = Agent(model, workspace=tmp_path,
                   config=AgentConfig(review=True, review_interval=1, max_model_calls=3)).run("create ok")
    assert result.status == "completed" and result.model_calls == 3
    assert result.actor_calls == 2 and result.tool_calls == 1
    assert any(e["event"] == "review_failed" for e in result.events)
    assert any(e["event"] == "review_skipped" for e in result.events)


@pytest.mark.parametrize("config,status", [
    (AgentConfig(max_model_calls=1), "call_limit"),
    (AgentConfig(max_steps=1), "step_limit"),
])
def test_budgets_stop_without_unrecorded_extra_model_calls(tmp_path, config, status):
    model = Model(action("list_files"))
    result = Agent(model, workspace=tmp_path, config=config).run("Look around")
    assert result.status == status and result.model_calls == result.steps == 1
    assert result.tool_calls == 1 and len(model.requests) == 1


def test_actor_failure_and_interrupt_are_recorded(tmp_path):
    failed = Agent(Model(RuntimeError("provider unavailable")), workspace=tmp_path).run("task")
    assert failed.status == "model_error" and failed.model_calls == 1
    assert failed.usage["tokens"]["total_tokens"] is None
    interrupted = Agent(Model(KeyboardInterrupt()), workspace=tmp_path).run("task")
    assert interrupted.status == "interrupted" and interrupted.model_calls == 1
    assert interrupted.events[-1]["event"] == "finished"


def test_deadline_prevents_late_proposal_from_executing(tmp_path, monkeypatch):
    now = [0.0]
    monkeypatch.setattr("scripts.agent.time.monotonic", lambda: now[0])

    def late(messages):
        now[0] = 2
        return action("write_file", path="late", content="late")

    model = Model(late)
    result = Agent(model, workspace=tmp_path, config=AgentConfig(timeout=1)).run("task")
    assert result.status == "timeout" and result.model_calls == 1 and result.tool_calls == 0
    assert model.requests[0]["timeout"] == 1
    assert not (tmp_path / "late").exists()


def test_custom_benchmark_tools_receive_initial_observation_and_replace_files(tmp_path):
    seen = []
    tool = Tool("run_command", "One benchmark action", {"type": "object", "properties": {
        "command": {"type": "string"}}, "required": ["command"]}, lambda args: seen.append(args) or "OBS-ABC")
    model = Model(action("run_command", command="inspect"), {"final": "done"})
    result = Agent(model, tools=[tool]).run("task", observations={"code": "RESET-ABC"})
    assert result.status == "completed" and seen == [{"command": "inspect"}]
    assert "RESET-ABC" in json.dumps(model.requests[0])
    assert "OBS-ABC" in json.dumps(model.requests[1])
    assert "read_file" not in json.dumps(model.requests[0])


@pytest.mark.parametrize("max_steps,max_calls", [(2, 6), (6, 2)])
def test_handoff_reservation_is_dynamic_and_keeps_the_information_result(max_steps, max_calls):
    seen = []
    read = Tool("read", "Read public information", {"type": "object"},
                lambda arguments: seen.append("read") or "REAL_INFORMATION_MARKER")
    respond = Tool("respond", "Return reply", {"type": "object"}, lambda arguments: {"message": "done"})

    def finish(messages):
        assert "FINALIZE THIS REQUEST NOW" in messages[-1]["content"]
        assert "REAL_INFORMATION_MARKER" in json.dumps(messages)
        return action("respond")

    model = Model(action("read"), finish, usage={"total_tokens": 10})
    result = Agent(model, tools=[read, respond], handoff_tools=("respond",),
                   reserve_handoff_step=True, config=AgentConfig(
                       max_steps=max_steps, max_model_calls=max_calls)).run("Task")
    assert result.status == "handoff" and seen == ["read"]
    assert result.model_calls == 2 and result.tool_calls == 2
    assert result.usage["tokens"]["total_tokens"] == 20
    assert "FINALIZE THIS REQUEST NOW" not in json.dumps(model.requests[0])
    reserved = [e for e in result.events if e["event"] == "handoff_completion_reserved"]
    assert len(reserved) == 1


def test_final_handoff_step_rejects_new_lookup_without_executing_or_extra_call():
    seen = []
    read = Tool("read", "Read information", {"type": "object"},
                lambda arguments: seen.append("read") or "observed")
    respond = Tool("respond", "Return reply", {"type": "object"}, lambda arguments: "done")
    model = Model(action("read"), action("read"))
    result = Agent(model, tools=[read, respond], handoff_tools=("respond",),
                   reserve_handoff_step=True, config=AgentConfig(max_steps=2, max_model_calls=6)).run("Task")
    assert result.status == "step_limit" and result.model_calls == 2
    assert result.tool_calls == 1 and seen == ["read"]
    rejected = [e for e in result.events if e["event"] == "tool_rejected"]
    assert rejected[-1]["observation"]["error_type"] == "HandoffCompletionReserved"


@pytest.mark.parametrize("reserve,handoffs", [(False, ("respond",)), (True, ())])
def test_default_or_no_handoff_agent_keeps_normal_last_step_tools(reserve, handoffs):
    seen = []
    read = Tool("read", "Read information", {"type": "object"},
                lambda arguments: seen.append("read") or "observed")
    respond = Tool("respond", "Return reply", {"type": "object"}, lambda arguments: "done")
    model = Model(action("read"), action("read"))
    result = Agent(model, tools=[read, respond], handoff_tools=handoffs,
                   reserve_handoff_step=reserve, config=AgentConfig(max_steps=2)).run("Task")
    assert result.status == "step_limit" and seen == ["read", "read"]
    assert result.tool_calls == 2 and "FINALIZE THIS REQUEST NOW" not in json.dumps(model.requests)


def test_context_keeps_latest_observation_even_when_it_must_be_truncated():
    tool = Tool("observe", "Observe", {"type": "object"}, lambda args: "OBS-ABC " * 100)
    model = Model(action("observe"), {"final": "done"})
    result = Agent(model, tools=[tool], config=AgentConfig(max_history_chars=150)).run("task")
    assert result.status == "completed"
    assert "OBS-ABC" in json.dumps(model.requests[1])
    assert "Message truncated" in json.dumps(model.requests[1])


def test_reused_agent_has_no_cross_task_conversation_or_budget_state(tmp_path):
    model = Model({"final": "one"}, {"final": "two"})
    agent = Agent(model, workspace=tmp_path)
    first, second = agent.run("secret task one"), agent.run("task two")
    assert first.task_id != second.task_id
    assert first.model_calls == second.model_calls == 1
    assert "secret task one" not in json.dumps(model.requests[1])


def test_memory_is_internal_and_records_executed_actions_only(tmp_path):
    root = Path(__file__).resolve().parents[1] / "examples" / "operation-memory"
    bank = build_bank(json.loads((root / "drafts.json").read_text()), root)
    search = Tool("search", "Search primary records", {"type": "object", "properties": {
        "query": {"type": "string"}}, "required": ["query"]}, lambda args: {"found": True})
    model = Model(action("missing"), action("search", query="primary records"), {"final": "done"})
    result = Agent(model, tools=[search], memory_bank=bank).run(
        "search primary records", task_id="new-task", task_group_id="new-group",
        environment_id="fire-protocol-v1", observations={"needs_primary_lookup": True})
    assert result.status == "completed"
    assert any(e["kind"] == "selected" for e in result.memory_events)
    executed = [e for e in result.memory_events if e["kind"] == "executed"]
    assert len(executed) == 1 and executed[0]["action"]["tool"] == "search"
    assert "source_spans" not in json.dumps(model.requests)  # rendered advice, not bank internals.


def test_memory_and_review_share_one_loop_and_credit_only_the_revised_action():
    root = Path(__file__).resolve().parents[1] / "examples" / "operation-memory"
    bank = build_bank(json.loads((root / "drafts.json").read_text()), root)
    seen = []
    tool = Tool("search", "Search primary records", {"type": "object", "properties": {
        "query": {"type": "string"}}, "required": ["query"]},
        lambda arguments: seen.append(arguments) or {"found": True})
    model = Model(action("search", query="wrong entity"), "Check the primary entity.",
                  action("search", query="primary records"), {"final": "done"})
    result = Agent(model, tools=[tool], memory_bank=bank, config=AgentConfig(
        review=True, review_interval=1, max_model_calls=4)).run(
            "search primary records", task_id="new-task", task_group_id="new-group",
            environment_id="fire-protocol-v1", observations={"needs_primary_lookup": True})
    assert result.status == "completed" and result.model_calls == 4
    assert seen == [{"query": "primary records"}]
    executed = [event for event in result.memory_events if event["kind"] == "executed"]
    assert len(executed) == 1
    proposal = next(event for event in result.memory_events if event["kind"] == "proposed"
                    and event["call_id"] == executed[0]["call_id"])
    assert proposal["proposed_action"] == executed[0]["action"]
    assert executed[0]["selected"] is not None


@pytest.mark.parametrize("text", [
    '{"tool":"x","arguments":{"a":NaN}}', '{"final":"ok","final":"other"}',
    '{"final":""}', '[{"final":"no"}]', '{"tool":"x","arguments":[]}',
    'prefix {"final":"no"}', '{"final":"yes","tool":"x"}',
])
def test_invalid_protocol_is_never_an_action(text):
    with pytest.raises(ValueError):
        parse_action(text)
