import json
import os
import sys

import pytest

from scripts import benchmark_scibench_egab as runner
from scripts.benchmark_scibench_egab import SciBenchEvidenceAdviser, _exec_python, load_scibench_problems


@pytest.mark.skipif(not runner.SCIBENCH_DIR.is_dir(), reason="requires the local SciBench download")
def test_load_scibench_problems():
    probs = load_scibench_problems()
    assert len(probs) == 578
    assert len({p["_source"] for p in probs}) == 10


def test_scibench_adviser_runtime_checks():
    adv = SciBenchEvidenceAdviser("What is the probability that X > 2?")
    r1 = adv.review_before_final("ANSWER: 0.25", step=1, max_steps=6)
    assert r1 is not None and "No passing run_python execution" in r1

    n1 = adv.observe_call('{"code": "x = R * T"}', '{"returncode": 1, "stdout": "", "stderr": "NameError: name \'R\' is not defined"}')
    assert n1 is not None and "NameError" in n1

    assert adv.observe_call('{"code": "print(1.8)"}', '{"returncode": 0, "stdout": "1.8\\n", "stderr": ""}') is None
    r2 = adv.review_before_final("ANSWER: 2.5", step=3, max_steps=6)
    assert r2 is not None and "does not match executed Python outputs" in r2


def test_final_evidence_keeps_the_calculation_that_produced_the_output():
    adviser = SciBenchEvidenceAdviser("Calculate distance", include_calculation_source=True)
    adviser.observe_call({"code": "print(7 * 9)"}, '{"returncode":0,"stdout":"63"}')
    adviser.observe_call({"code": "print(81); 1/0"}, '{"returncode":1,"stdout":"81"}')
    prompt = adviser.final_request("Calculate distance")[1]["content"]
    assert '"stdout": "63", "last_script_lines": "print(7 * 9)"' in prompt
    assert "81" not in prompt


def test_only_an_observed_python_failure_is_reported_as_failed():
    adviser = SciBenchEvidenceAdviser("Calculate distance")
    assert "No passing" in adviser.review_before_final("ANSWER: 5", step=0, max_steps=6)
    assert adviser.review_before_final("ANSWER: 5", step=1, max_steps=6) is None
    adviser.observe_call({"code": "1/0"}, '{"returncode":1,"stderr":"ZeroDivisionError"}')
    assert "latest run_python execution failed" in adviser.review_before_final("ANSWER: 5", step=2, max_steps=6)


def test_scibench_exec_python_constants_and_sympy():
    python_bin = os.environ.get("SCIBENCH_PYTHON_BIN", sys.executable)
    if python_bin == sys.executable:
        pytest.importorskip("scipy")
        pytest.importorskip("sympy")
    res = _exec_python(
        "from scipy import constants; import sympy as sp; print(round(constants.R, 4), float(sp.sqrt(2).evalf()))",
        python_bin=python_bin,
    )
    assert '"returncode": 0' in res
    assert "8.3145" in res


def test_interactive_expression_output_keeps_existing_prints_and_evaluates_once():
    code = "numbers = [3, 2]\nprint('length', len(numbers))\nnumbers.pop()"
    old = json.loads(_exec_python(code, python_bin=sys.executable))
    new = json.loads(_exec_python(code, python_bin=sys.executable, display_final_expression=True))
    assert old["stdout"] == "length 2\n"
    assert new["returncode"] == 0
    assert new["stdout"] == "length 2\n2\n"


@pytest.mark.parametrize("enabled", [False, True])
def test_silent_calculation_evidence_reaches_next_agent_turn(monkeypatch, enabled):
    scripts = iter(["value = 2 ** 2\nvalue", "value = 2 ** 2\nvalue", "print(2 ** 2)"])
    receipts = []

    def reply(base_url, model, messages, tools, **kwargs):
        if messages[-1]["role"] == "tool":
            receipts.append(messages[-1]["content"])
        code = next(scripts, None)
        if code is None:
            message = {"content": "ANSWER: 4"}
        else:
            message = {"tool_calls": [{
                "id": f"call_{len(receipts)}",
                "function": {"name": "run_python", "arguments": json.dumps({"code": code})},
            }]}
        return {"choices": [{"message": message}]}

    monkeypatch.setattr(runner, "_chat_completion", reply)
    result = runner.run_problem(
        {"problem_text": "What is 2 squared?", "_gold": 4, "_id": "fixture", "_source": "fixture"},
        arm="baseline-egab", base_url="mock", model="mock", python_bin=sys.executable,
        max_tokens=50, max_turns=4, temperature=0.0, seed=42, cite_silent_output=enabled,
    )
    assert result["correct"]
    assert len(receipts) == 3
    assert ("The final expression `value`" in receipts[0]) == enabled
    assert all("[EGAB] Receipt" not in receipt for receipt in receipts[1:])
    assert json.JSONDecoder().raw_decode(receipts[0])[0]["stdout"] == ""


def test_invalid_tool_text_retries_with_schema_and_keeps_final_turn(monkeypatch):
    fake_replies = iter([
        {"content": '<tool_call>{"name": "run_python", invalid JSON'},
        {"tool_calls": [{
            "id": "call_1", "function": {"name": "run_python", "arguments": '{"code": "print(4)"}'},
        }]},
        {"content": "ANSWER: 4"},
    ])
    choices = []

    def reply(*args, tool_choice, **kwargs):
        choices.append(tool_choice)
        return {"choices": [{"message": next(fake_replies)}]}

    monkeypatch.setattr(runner, "_chat_completion", reply)
    monkeypatch.setattr(runner, "_exec_python", lambda *args, **kwargs: '{"returncode": 0, "stdout": "4"}')
    row = runner.run_problem(
        {"problem_text": "What is 2 + 2?", "_gold": 4, "_id": "fixture", "_source": "fixture"},
        arm="baseline-egab", base_url="", model="", python_bin="", max_turns=3,
        max_tokens=64, temperature=0, seed=42, repair_tool_intent=True,
    )
    assert choices == ["auto", {"type": "function", "function": {"name": "run_python"}}, "none"]
    assert row["python_successes"] == 1
    assert row["parsed_answer"] == 4 and row["correct"]


def test_complete_multiline_python_request_reaches_executor(monkeypatch):
    code = "x = 2\nprint(x * x)"
    tool_text = '<tool_call>{"name":"run_python","arguments":{"code":"' + code + '"}}</tool_call>'
    fake_replies = iter([{"content": tool_text}, {"content": "ANSWER: 4"}])
    monkeypatch.setattr(
        runner, "_chat_completion", lambda *args, **kwargs: {"choices": [{"message": next(fake_replies)}]},
    )

    def execute(source, **kwargs):
        assert source == code
        return '{"returncode": 0, "stdout": "4"}'

    monkeypatch.setattr(runner, "_exec_python", execute)
    row = runner.run_problem(
        {"problem_text": "What is 2 squared?", "_gold": 4, "_id": "fixture", "_source": "fixture"},
        arm="baseline-egab", base_url="", model="", python_bin="", max_turns=2,
        max_tokens=64, temperature=0, seed=42, recover_multiline_tool_text=True,
    )
    assert row["correct"] and row["python_successes"] == 1 and row["recovered_text_calls"] == 1
    assert runner.unparsed_tool_call(tool_text + tool_text, runner.TOOLS, call_id="test", allow_literal_controls=True) is None


def test_compact_final_request_uses_only_successful_outputs(monkeypatch):
    def reply(base_url, model, messages, tools, *, tool_choice, **kwargs):
        if tool_choice == "none":
            assert tools == []
            assert [msg["role"] for msg in messages] == ["system", "user"]
            body = messages[-1]["content"]
            assert "joule" in body and '"stdout": "Energy: 4.0"' in body
            assert "failed candidate" not in body and "print(" not in body
            message = {"content": "ANSWER: 4"}
        else:
            message = {"tool_calls": [
                {"id": "call_fail", "function": {"name": "run_python", "arguments": '{"code":"failed"}'}},
                {"id": "call_ok", "function": {"name": "run_python", "arguments": '{"code":"print(4)"}'}},
            ]}
        return {"choices": [{"message": message}]}

    def execute(code, **kwargs):
        if code == "failed":
            return '{"returncode":1,"stdout":"failed candidate: 5"}'
        return '{"returncode":0,"stdout":"Energy: 4.0"}'

    monkeypatch.setattr(runner, "_chat_completion", reply)
    monkeypatch.setattr(runner, "_exec_python", execute)
    row = runner.run_problem(
        {"problem_text": "What is the energy?", "unit": "joule", "_gold": 4, "_id": "fixture", "_source": "fixture"},
        arm="baseline-egab", base_url="", model="", python_bin="", max_turns=2,
        max_tokens=64, temperature=0, seed=42, compact_final_evidence=True,
    )
    assert row["correct"] and row["final_request"]
