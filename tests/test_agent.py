"""Behavioral checks for the complete standalone Agent loop."""

from copy import deepcopy
import json
from pathlib import Path
import sys

import pytest

from egab import Agent, AgentConfig, ModelReply, ProblemPrior, Tool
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


def test_budget_advice_is_optional_and_surfaces_the_tighter_limit():
    calls = []
    tool = Tool("inspect", "Read a value", {"type": "object", "properties": {}},
                lambda args: calls.append(args) or {"value": 21})

    # A second run on the same agent gets an independent budget and advisory.
    actor = Model(action("inspect"), action("inspect"), {"final": "21"},
                  action("inspect"), action("inspect"), {"final": "21"})
    agent = Agent(actor, tools=[tool], config=AgentConfig(max_steps=9, max_model_calls=3,
                                                        budget_feedback=True))
    for _ in range(2):
        result = agent.run("Inspect the value")
        assert result.status == "completed" and result.model_calls == 3 and result.tool_calls == 2
        events = [event["note"] for event in result.events if event["event"] == "budget_advisory"]
        assert len(events) == 1 and "1 of 3 model calls left" in events[0]
        before = json.loads(actor.requests[-2]["messages"][-1]["content"])["observation"]
        after = json.loads(actor.requests[-1]["messages"][-1]["content"])["observation"]
        assert before == {"ok": True, "result": {"value": 21}}
        assert after == before | {"budget_advisory": events[0]}
    assert len(calls) == 4

    actor = Model(action("inspect"), action("inspect"), {"final": "21"})
    unassisted = Agent(actor, tools=[tool], config=AgentConfig(max_steps=9, max_model_calls=3))
    assert unassisted.run("Inspect the value").status == "completed"
    assert json.loads(actor.requests[-1]["messages"][-1]["content"])["observation"] == before


def test_budget_advice_preserves_execution_when_the_agent_continues():
    tool = Tool("inspect", "Read a value", {"type": "object", "properties": {}},
                lambda _args: {"value": 21})
    model = Model(*[action("inspect") for _ in range(5)], {"final": "21"})
    result = Agent(model, tools=[tool], config=AgentConfig(max_steps=6, budget_feedback=True)).run("Inspect")
    assert result.status == "completed" and result.tool_calls == 5
    observations = [json.loads(request["messages"][-1]["content"])["observation"]
                    for request in model.requests[1:]]
    assert "2 of 6 decisions left" in observations[3]["budget_advisory"]
    assert [i for i, receipt in enumerate(observations) if "budget_advisory" in receipt] == [3]


def test_silent_output_advice_cites_real_command_receipt_once_and_leaves_execution_to_actor(tmp_path):
    def run(code):
        return action("run_command", command=[sys.executable, "-c", code])

    def check_note(messages):
        receipt = json.loads(messages[-1]["content"])["observation"]
        assert receipt["result"]["stdout"] == ""
        assert "Command receipt #3" in receipt["silent_output_advisory"]
        assert "`sum(values)`" in receipt["silent_output_advisory"]
        return run("values = [13, 29]\nsum(values)")

    def show_value(messages):
        receipt = json.loads(messages[-1]["content"])["observation"]
        assert "silent_output_advisory" not in receipt and not receipt["result"]["stdout"]
        return run("values = [13, 29]\nprint(sum(values))")

    def finish(messages):
        receipt = json.loads(messages[-1]["content"])["observation"]
        assert receipt["result"]["stdout"].strip() == "42"
        return {"final": "42"}

    actor = Model(run("print(17)"), run("sum([None])"), run("values = [13, 29]\nsum(values)"),
                  check_note, show_value, finish)
    result = Agent(actor, workspace=tmp_path, allow_shell=True,
                   config=AgentConfig(max_steps=6, max_model_calls=6, silent_output_feedback=True)).run("Find the sum")
    assert (result.answer, result.tool_calls, result.model_calls) == ("42", 5, 6)
    assert [event["event"] for event in result.events].count("silent_output_advisory") == 1


@pytest.mark.parametrize("config", [AgentConfig(), AgentConfig(max_steps=1, silent_output_feedback=True)])
def test_silent_output_advice_requires_opt_in_and_a_remaining_decision(tmp_path, config):
    actor = Model(action("run_command", command=[sys.executable, "-c", "sum([1, 2])"]), {"final": "done"})
    result = Agent(actor, workspace=tmp_path, allow_shell=True, config=config).run("Find the sum")
    assert result.tool_calls == 1
    assert not any(event["event"] == "silent_output_advisory" for event in result.events)


def test_tight_history_keeps_feedback_and_receipt_from_a_noisy_command(tmp_path):
    code = "import sys\nprint('context' * 250, file=sys.stderr)\nsum([13, 29])"

    def display(messages):
        content = messages[-1]["content"]
        assert len(content) <= 450
        message = json.loads(content)
        assert message["tool"] == "run_command"
        observation = message["observation"]
        assert observation["ok"]
        assert "Command receipt #1" in observation["silent_output_advisory"]
        assert "`sum([13, 29])`" in observation["silent_output_advisory"]
        assert observation["receipt"]["truncated"]
        assert "returncode" in observation["receipt"]["excerpt"]
        return action("run_command", command=[sys.executable, "-c", "print(sum([13, 29]))"])

    model = Model(action("run_command", command=[sys.executable, "-c", code]), display, {"final": "42"})
    result = Agent(model, workspace=tmp_path, allow_shell=True, config=AgentConfig(
        max_history_chars=450, silent_output_feedback=True,
    )).run("Display the calculation result.")
    assert result.status == "completed"
    receipts = [event["observation"]["result"] for event in result.events if event["event"] == "tool_result"]
    assert "context" * 250 in receipts[0]["stderr"]
    assert receipts[1]["stdout"].strip() == "42"


def test_declared_tool_outcome_distinguishes_a_failed_operation_from_a_returned_response():
    schema = {"type": "object", "properties": {}}
    calls = []

    def submit(_):
        calls.append("submit")
        return {"accepted": False, "reason": "The draft is missing a title"}

    book = Tool("submit", "Submit the draft", schema, submit, success_field="accepted")
    inspect = Tool("inspect", "Inspect the draft", schema, lambda _: {"accepted": False})

    def reconsider(messages):
        previous = json.loads(messages[-3]["content"])["observation"]
        receipt = json.loads(messages[-1]["content"])["observation"]
        assert "outcome_advisory" not in previous
        assert receipt["ok"] and receipt["result"]["accepted"] is False
        assert "Tool receipt #2" in receipt["outcome_advisory"]
        assert "`accepted = false`" in receipt["outcome_advisory"]
        return {"final": "The draft was rejected because it needs a title."}

    model = Model(action("inspect"), action("submit"), reconsider)
    result = Agent(model, tools=[book, inspect]).run("Submit the draft.")
    assert result.status == "completed" and "rejected" in result.answer
    assert calls == ["submit"]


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


def test_workspace_path_feedback_uses_visible_listing_and_leaves_retry_to_actor(tmp_path):
    folder = tmp_path / "reports"
    folder.mkdir()
    (folder / "summary.txt").write_text("Observed source", encoding="utf-8")

    def retry(messages):
        receipt = json.loads(messages[-1]["content"])["observation"]
        assert not receipt["ok"]
        note = receipt["source_location_advisory"]
        assert "#1" in note and "reports/summary.txt" in note
        return action("read_file", path="reports/summary.txt")

    model = Model(action("list_files", path="reports"), action("read_file", path="summary.txt"),
                  retry, {"final": "Read the summary."})
    result = Agent(model, workspace=tmp_path, config=AgentConfig(source_location_feedback=True)).run("Read the summary")
    assert result.tool_calls == 3
    assert [event["note"] for event in result.events if event["event"] == "source_location_advisory"]


def test_workspace_path_feedback_retains_entries_in_a_truncated_listing(tmp_path):
    folder = tmp_path / "reports"
    folder.mkdir()
    for index in range(20):
        (folder / f'summary-{index:02d}".txt').touch()

    def choose_visible_file(messages):
        listing = json.loads(messages[-1]["content"])["observation"]["result"]
        assert listing["path"] == "reports"
        assert listing["truncated"] is True
        assert 0 < len(listing["entries"]) < 20
        chosen = listing["entries"][0]["path"]
        return action("read_file", path=Path(chosen).name)

    def retry(messages):
        receipt = json.loads(messages[-1]["content"])["observation"]
        listing = json.loads(messages[-3]["content"])["observation"]["result"]
        chosen = listing["entries"][0]["path"]
        assert receipt["error_type"] == "FileNotFoundError"
        assert repr(chosen) in receipt["source_location_advisory"]
        return action("read_file", path=chosen)

    model = Model(action("list_files", path="reports"), choose_visible_file, retry, {"final": "Read it."})
    result = Agent(model, workspace=tmp_path, config=AgentConfig(
        max_observation_chars=300, source_location_feedback=True,
    )).run("Open a summary from reports.")
    assert result.status == "completed"
    assert result.tool_calls == 3


def test_json_retry_advice_points_to_the_rejected_argument(tmp_path):
    def deserialize(args):
        return json.loads(args["payload"])

    tool = Tool("decode", "Read a JSON value.", {"type": "object", "properties": {
        "payload": {"type": "string"}, "other": {"type": "string"},
    }}, deserialize)

    def retry(messages):
        observation = json.loads(messages[-1]["content"])["observation"]
        assert observation["error_type"] == "JSONDecodeError"
        assert "argument 'payload'" in observation["tool_argument_advisory"]
        marker = "\nSame values with JSON escaping applied: "
        candidate = observation["tool_argument_advisory"].split(marker)[1]
        assert json.loads(candidate) == {"s": "one\ntwo"}
        return action("decode", payload=candidate, other="unparsed scratch text")

    model = Model(action("decode", payload='{"s": "one\ntwo"}', other="unparsed scratch text"), retry,
                  {"final": "decoded"})
    result = Agent(model, workspace=tmp_path, tools=[tool],
                   config=AgentConfig(tool_argument_feedback=True)).run("Decode text.")
    assert result.answer == "decoded"
    assert result.tool_calls == 2


def test_argument_placement_advice_requires_a_unique_source_and_leaves_retries_to_the_actor():
    handled = []
    tool = Tool("lookup", "Look up a record.", {
        "type": "object", "properties": {
            "selector": {"type": "object", "required": ["code"], "properties": {"code": {"type": "string"}}},
            "options": {"type": "object", "additionalProperties": True},
            "code": {"type": "string"},
        },
    }, lambda arguments: handled.append(arguments) or {"found": True})

    def try_unique(messages):
        observation = json.loads(messages[-1]["content"])["observation"]
        assert observation["error_type"] == "ValueError"
        assert "tool_argument_advisory" not in observation
        return action("lookup", selector={}, options={"code": "A123"})

    def actor_retry(messages):
        observation = json.loads(messages[-1]["content"])["observation"]
        assert observation["ok"] is False
        assert observation["error"] == "arguments.selector: missing required arguments ['code']"
        note = observation["tool_argument_advisory"]
        assert all(text in note for text in ("#2", "arguments.selector", "arguments.options", "'code'"))
        assert handled == []
        return action("lookup", selector={"code": "A123"})

    model = Model(action("lookup", selector={}, code="A123", options={"code": "B456"}),
                  try_unique, actor_retry, {"final": "found"})
    result = Agent(model, tools=[tool], config=AgentConfig(tool_argument_feedback=True)).run("Find A123.")
    assert result.answer == "found"
    assert result.tool_calls == 3
    assert handled == [{"selector": {"code": "A123"}}]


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


def test_problem_evidence_lookup_costs_a_decision_without_recording_an_experiment():
    task = "Check the meter."
    prior = ProblemPrior("meter", task)
    meter = Tool("measure", "Read the meter.", {"type": "object"}, lambda _: {"reading": 7})
    prediction = {"claim": "The reading is ten.", "check": "Read the meter.",
                  "pointer": "/reading", "expected": 10, "tolerance": 1}
    lookup = action("review_problem_evidence", hypothesis_id="H1")
    model = Model({**action("measure"), "prediction": prediction},
                  action("review_problem_evidence", hypothesis_id="H9"),
                  {**lookup, "prediction": prediction},
                  action("review_problem_evidence", hypothesis_id="H1", prediction=prediction),
                  lookup)
    result = Agent(model, tools=[meter], config=AgentConfig(problem_evidence_tool=True,
                   max_steps=5)).run(task, problem_prior=prior)
    assert result.status == "step_limit"
    assert result.steps == result.model_calls == result.tool_calls == 5
    observations = [e["observation"] for e in result.events if e["event"] == "tool_result"]
    assert [obs["ok"] for obs in observations] == [True, False, True, False, True]
    assert "Unknown hypothesis" in observations[1]["error"]
    assert observations[2]["result"] == observations[-1]["result"]
    assert "prediction" in observations[3]["error"]
    assert observations[-1]["result"] == prior.evidence_review("H1")
    assert "O1" in observations[-1]["result"] and "7" in observations[-1]["result"]
    state = prior.snapshot()
    assert [h["id"] for h in state["hypotheses"]] == ["H1"]
    assert [o["tool"] for o in state["observations"]] == ["measure"]
    assert [e["receipt"]["tool"] for e in result.events if e["event"] == "problem_observation"] == ["measure"]


@pytest.mark.parametrize("repeat", [False, True])
def test_actor_can_finish_or_repeat_after_a_counterexample_without_an_extra_review(repeat):
    task = "Inspect the meter."
    prior = ProblemPrior("meter", task)
    measure = action("measure")
    forecast = {"claim": "The meter reads 9", "check": "Read it", "pointer": "/x", "expected": 9}
    meter = Tool("measure", "Read meter", {"type": "object"}, lambda _: {"x": 7})
    model = Model({**measure, "prediction": forecast}, *([measure] if repeat else []), {"final": "Finished."})
    result = Agent(model, tools=[meter]).run(task, problem_prior=prior)
    assert result.status == "completed" and result.answer == "Finished."
    assert result.tool_calls == (2 if repeat else 1) and result.model_calls == result.tool_calls + 1
    read = json.loads(model.requests[1]["messages"][-1]["content"])["observation"]
    assert read["result"] == {"x": 7} and read["hypothesis_id"] == "H1"
    assert "H1" in read["advisory"] and "O1" in read["advisory"]
    if repeat:
        messages = model.requests[-1]["messages"]
        assert json.loads(messages[-1]["content"])["observation"] == {"ok": True, "result": {"x": 7}}
        assert sum(read["advisory"] in msg["content"] for msg in messages) == 1


@pytest.mark.parametrize("invalid", ["not an object", {"claim": "Reading is 7", "check": "Read it",
                                                       "pointer": "", "expected": 7, "supersedes": "H42"}])
def test_invalid_optional_prediction_does_not_veto_an_authorized_action(invalid):
    seen = []
    set_value = Tool("set_value", "Set the value", {"type": "object", "properties": {"value": {"type": "integer"}},
                     "required": ["value"], "additionalProperties": False}, lambda args: seen.append(args) or 7)
    task = "Set the value."
    prior = ProblemPrior("setting", task)
    model = Model({**action("set_value", value=7), "prediction": invalid},
                  action("set_value", value=7, prediction="not a native parameter"), {"final": "Done."})
    result = Agent(model, tools=[set_value]).run(task, problem_prior=prior)
    assert result.status == "completed" and seen == [{"value": 7}]
    observations = [json.loads(r["messages"][-1]["content"])["observation"] for r in model.requests[1:]]
    assert observations[0]["ok"] and "not recorded" in observations[0]["advisory"]
    assert not observations[1]["ok"] and "prediction" in observations[1]["error"]
    assert len([e for e in result.events if e["event"] == "prediction_not_registered"]) == 1
    state = prior.snapshot()
    assert state["hypotheses"] == []
    assert [o["ok"] for o in state["observations"]] == [True, False]


def test_opening_excerpts_keep_refs_and_leave_full_sources_in_problem_state():
    sources = [{"ref": f"S{i}", "title": f"Document {i}", "locator": f"manual.md#L{i}",
                "excerpt": f"Fact {i}: " + "x" * 400} for i in (1, 2, 3)]
    task = "Check my sources."
    prior = ProblemPrior("research", task, sources=sources)
    model = Model({"final": "Done."})
    result = Agent(model, tools=[]).run(task, problem_prior=prior)
    assert result.status == "completed" and result.tool_calls == 0
    opening = model.requests[0]["messages"][-1]["content"]
    assert "S1: Fact 1" in opening and "S2: Fact 2" in opening and "S3" not in opening
    assert opening.count("[excerpt shortened]") == 2 and "x" * 201 not in opening
    assert prior.sources == sources


def test_sdk_evidence_tool_uses_only_the_current_problem_when_agent_is_reused():
    measure = Tool("measure", "Get a value.", {"type": "object"}, lambda _: 1)
    first = {**action("measure"), "prediction": {"claim": "A is one", "check": "Measure A",
                                                 "pointer": "", "expected": 1}}
    lookup = action("review_problem_evidence", hypothesis_id="H1")
    model = Model(first, {"final": "done"}, lookup, {"final": "No evidence for B yet."})
    agent = Agent(model, tools=[measure], config=AgentConfig(problem_evidence_tool=True))
    assert agent.run("Measure A.").status == "completed"
    result = agent.run("Look for evidence in B.")
    found = next(e["observation"] for e in result.events if e["event"] == "tool_result")
    assert not found["ok"] and "Unknown hypothesis" in found["error"]
    assert not any(e["event"] == "problem_observation" for e in result.events)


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


def test_configurable_opening_sources_and_on_demand_source_review():
    sources = [{"ref": f"SRC-{i}", "title": f"Manual {i}", "locator": f"doc.md#L{i}",
                "excerpt": f"Formula {i}: " + "y" * 350} for i in (1, 2, 3)]
    task = "Inspect equations."
    prior = ProblemPrior("eq", task, sources=sources)
    model = Model(action("review_problem_evidence", hypothesis_id="SRC-3"),
                  action("review_problem_evidence", hypothesis_id="all"),
                  {"final": "Done."})
    cfg = AgentConfig(problem_evidence_tool=True, opening_source_limit=3, opening_source_chars=300)
    result = Agent(model, tools=[], config=cfg).run(task, problem_prior=prior)
    assert result.status == "completed"
    opening = model.requests[0]["messages"][-1]["content"]
    assert "SRC-1:" in opening and "SRC-2:" in opening and "SRC-3:" in opening
    assert "y" * 280 in opening
    observations = [json.loads(r["messages"][-1]["content"])["observation"] for r in model.requests[1:]]
    assert observations[0]["ok"] and ("y" * 350) in observations[0]["result"]
    assert observations[1]["ok"] and "Available source refs: SRC-1, SRC-2, SRC-3." in observations[1]["result"]


def test_json_evidence_format_and_non_retaining_invalid_response():
    sources = [{"ref": "SRC-1", "title": "Manual", "locator": "doc.md#L1", "excerpt": "y = 2*x"}]
    task = "Test protocol control."
    prior = ProblemPrior("ctrl", task, sources=sources)
    model = Model(
        action("review_problem_evidence", hypothesis_id="all"),
        'SECRET_SCRATCHPAD_MATH {"final":"Done."}',
        {"final": "Done."},
    )
    cfg = AgentConfig(
        problem_evidence_tool=True,
        problem_evidence_format="json",
        retain_invalid_response=False,
    )
    result = Agent(model, tools=[], config=cfg).run(task, problem_prior=prior)
    assert result.status == "completed" and result.answer == "Done."
    # First tool result is a compact JSON dict, not multi-line text
    obs = json.loads(model.requests[1]["messages"][-1]["content"])["observation"]
    assert obs["ok"] and isinstance(obs["result"], dict) and obs["result"]["problem_id"] == "ctrl"
    # Second request triggered protocol_error; the leaked scratchpad MUST NOT appear in request 2 history
    retry_history = json.dumps(model.requests[2]["messages"])
    assert "SECRET_SCRATCHPAD_MATH" not in retry_history
    assert "[Invalid non-JSON response omitted.]" in retry_history
    assert any(e["event"] == "protocol_error" for e in result.events)


def test_utility_tools_screened_sources_and_single_epistemic_final_review():
    from scripts.agent_tools import calculator_tool

    sources = [
        {"ref": "SRC-1", "title": "Legacy Calibration (Deprecated)", "locator": "old.md#L1", "excerpt": "Old scaling y=10x."},
        {"ref": "SRC-2", "title": "Unit Auto-Range Spec", "locator": "spec.md#L1", "excerpt": "Switches unit between mJ and J."},
    ]
    task = "Find the rate."
    prior = ProblemPrior("rev-test", task, sources=sources)
    calc = calculator_tool()
    probe = Tool("probe", "Measure", {"type": "object", "properties": {"x": {"type": "number"}}, "required": ["x"]},
                 lambda a: {"y": 2.0 * a["x"], "unit": "mJ" if a["x"] < 5 else "J"})
    model = Model(
        action("python_calc", expression="2 + 3"),
        {**action("probe", x=1), "prediction": {"claim": "guess", "check": "x=1", "pointer": "/y", "expected": 9.0}},
        action("probe", x=6),
        {"final": "initial"},
        {"final": "revised"},
    )
    cfg = AgentConfig(
        problem_evidence_tool=True,
        screen_opening_sources=True,
        epistemic_final_review=True,
        min_epistemic_conditions=3,
        utility_tools=("python_calc",),
        max_steps=8,
        max_model_calls=8,
    )
    result = Agent(model, tools=[calc, probe], config=cfg).run(task, problem_prior=prior)
    assert result.status == "completed" and result.answer == "revised"
    # Opening brief screened SRC-2 before SRC-1
    opening = model.requests[0]["messages"][-1]["content"]
    assert "Evidence Brief (screened by role):" in opening
    assert opening.index("SRC-2") < opening.index("SRC-1")
    # Utility tool python_calc was NOT logged into ProblemPrior.observations
    assert len(prior.snapshot()["observations"]) == 2
    # Epistemic review fired once with unit transition + contradicted H1 + <3 conditions, and allowed revision
    assert len([e for e in result.events if e["event"] == "epistemic_review_note"]) == 1
    review_msg = model.requests[-1]["messages"][-1]["content"]
    assert "Optional epistemic review" in review_msg
    assert "mJ vs J" in review_msg
