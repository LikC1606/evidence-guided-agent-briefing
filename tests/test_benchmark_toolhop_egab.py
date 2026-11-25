import json
import re
import sys
from pathlib import Path

from scripts.benchmark_toolhop_egab import (
    SandboxPool,
    ToolHopEvidenceAdviser,
    analyze_evidence_use,
    grade_toolhop_response,
    run_single_query,
    run_tool_calls,
)


def test_grade_toolhop_response_strict_and_shortcut():
    sample = {"answer": "4", "sub_task": {"step1": "Stanley Park", "step2": "4"}}
    msgs_strict = [
        {"role": "assistant", "content": "The answer is <answer>4</answer>"},
    ]
    g1 = grade_toolhop_response(sample, msgs_strict)
    assert g1["official_correct"] == 1
    assert g1["strict_final_correct"] == 1
    assert g1["tool_shortcut_only"] == 0

    msgs_shortcut = [
        {"role": "tool", "content": json.dumps({"count": 4})},
        {"role": "assistant", "content": "I am not sure."},
    ]
    g2 = grade_toolhop_response(sample, msgs_shortcut)
    assert g2["official_correct"] == 1
    assert g2["strict_final_correct"] == 0
    assert g2["tool_shortcut_only"] == 1


def test_sandbox_pool_isolates_stdout_prints():
    pool = SandboxPool(sys.executable)
    try:
        fns = [
            "def noisy_add(a, b):\n    return a + b\nprint({'example': 1})\nprint(123)\n",
            "def clean_mul(a, b):\n    return a * b\n",
        ]
        ok1, res1 = pool.execute(fns, "noisy_add", {"a": 4, "b": 6})
        assert ok1 is True and res1 == 10
        ok2, res2 = pool.execute(fns, "clean_mul", {"a": 3, "b": 7})
        assert ok2 is True and res2 == 21
    finally:
        pool.close()


def test_sandbox_pool_executes_and_handles_errors():
    pool = SandboxPool(sys.executable)
    try:
        fns = ["def add_nums(a, b):\n    return {'sum': a + b}\n"]
        ok, res = pool.execute(fns, "add_nums", {"a": 2, "b": 3})
        assert ok is True
        assert res == {"sum": 5}

        ok2, err2 = pool.execute(fns, "add_nums", {"bad_arg": 1})
        assert ok2 is False
        assert "unexpected keyword" in err2
    finally:
        pool.close()


def test_analyze_evidence_use_tracks_intermediate_reuse():
    sample = {
        "answer": "4",
        "sub_task": {
            "q1": "Stanley Park",
            "q2": "Thomas Mawson",
            "q3": "4",
        },
    }
    messages = [
        {"role": "assistant", "content": None, "tool_calls": [{"id": "1", "function": {"name": "t1", "arguments": "{}"}}]},
        {"role": "tool", "content": '{"park": "Stanley Park"}'},
        {"role": "assistant", "content": None, "tool_calls": [{"id": "2", "function": {"name": "t2", "arguments": '{"name": "Stanley Park"}'}}]},
        {"role": "tool", "content": '{"person": "Thomas Mawson"}'},
        {"role": "assistant", "content": None, "tool_calls": [{"id": "3", "function": {"name": "t3", "arguments": '{"text": "wrong"}'}}]},
    ]
    ev = analyze_evidence_use(sample, messages)
    assert ev["verifiable_next_calls"] == 2
    assert ev["matched_prev_value_calls"] == 1


def test_evidence_reuse_excludes_adviser_text_and_argument_keys():
    sample = {"sub_task": {"lookup": "Anne", "year": "1912", "answer": "4"}}

    def call(arguments):
        return {"role": "assistant", "tool_calls": [{"function": {"arguments": json.dumps(arguments)}}]}

    messages = [
        {"role": "tool", "content": '{"result":"Joanne"}\n[EGAB Adviser] Earlier name: Anne'},
        {"role": "tool", "content": '{"error":"Anne not found"}'},
        call({"name": "Anne"}),
        {"role": "tool", "content": '{"result":"The author was Anne."}'},
        call({"Anne": "Joanne"}),
        call({"entity": {"name": "Anne"}}),
    ]
    result = analyze_evidence_use(sample, messages)
    assert result["intermediate_hits"] == 1
    assert result["verifiable_next_calls"] == 2
    assert result["matched_prev_value_calls"] == 1


def test_egab_reserves_last_turn_for_answer_within_existing_budget(monkeypatch):
    sample = {
        "id": 1,
        "question": "How many entries did the search find?",
        "answer": "4",
        "tools": {"lookup": {"name": "lookup", "parameters": {"type": "object"}}},
        "functions": [],
    }
    requests = []
    executed = []

    class Sandbox:
        def execute(self, functions, name, args):
            executed.append(name)
            return True, 4

    def model(session, base_url, name, messages, tools, **kwargs):
        requests.append((list(messages), tools, kwargs["tool_choice"], kwargs["answer_regex"]))
        if kwargs["tool_choice"] is None:
            msg = {"role": "assistant", "content": None, "tool_calls": [
                {"id": str(len(requests)), "function": {"name": "lookup", "arguments": "{}"}},
            ]}
        else:
            msg = {"role": "assistant", "content": "<answer>4</answer>"}
        return msg, {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}

    monkeypatch.setattr("scripts.benchmark_toolhop_egab.call_chat_model", model)
    common = {
        "base_url": "unused", "model": "model", "sandbox": Sandbox(),
        "max_turns": 2, "reserve_final_turn": True, "constrain_final_answer": True,
    }
    row = run_single_query(sample, arm="baseline-egab", **common)
    assert len(requests) == 2 and executed == ["lookup"]
    assert requests[1][0][-2]["content"] == "4"
    assert requests[0][1] == requests[1][1] and requests[1][2] == "none"
    assert requests[0][3] is None
    assert re.fullmatch(requests[1][3], "<answer>4</answer>")
    assert re.fullmatch(requests[1][3], "<answer>Àlex Ruiz</answer>")
    assert not re.fullmatch(requests[1][3], '<tool_call>{"name":"lookup"}</tool_call>')
    assert row["grade"]["strict_final_correct"] == 1
    assert row["adviser_stats"]["final_turn_reserved"] is True
    assert row["adviser_stats"]["final_answer_constrained"] is True

    requests.clear()
    executed.clear()
    row = run_single_query(sample, arm="baseline", **common)
    assert len(requests) == 2 and executed == ["lookup", "lookup"]
    assert row["adviser_stats"]["final_turn_reserved"] is False
    assert all(req[3] is None for req in requests)


def test_recover_text_tool_call_accepts_only_first_new_registered_call():
    schema = {"name": "lookup", "parameters": {
        "type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"],
    }}
    adviser = ToolHopEvidenceAdviser("Find the value", [{"function": schema}])
    valid = '<tool_call>{"name":"lookup","arguments":{"name":"sample"}}'
    raw = valid + '</tool_call><tool_call>{incomplete'
    recovered = adviser.recover_text_tool_call(raw, 0)
    assert recovered["function"]["name"] == "lookup"
    assert json.loads(recovered["function"]["arguments"]) == {"name": "sample"}
    assert adviser.recover_text_tool_call('Quoted example: ' + valid, 0) is None
    assert adviser.recover_text_tool_call(valid.replace('"lookup"', '"unknown"'), 0) is None
    assert adviser.recover_text_tool_call('<tool_call>{"name":"lookup","arguments":{}}', 0) is None
    adviser.observe_call(tool_name="lookup", raw_args="", parsed_args={"name": "sample"}, ok=True, res=4, turn=0)
    assert adviser.recover_text_tool_call(raw, 1) is None


def test_egab_final_recap_keeps_distinct_results_with_their_arguments(monkeypatch):
    sample = {
        "id": 1,
        "question": "What is the score for Rose?",
        "answer": "4",
        "tools": {"lookup": {"name": "lookup", "parameters": {"type": "object"}}},
        "functions": [],
    }
    names = ["Too old", "Rose", "Jules", "Mary", "Jules", "Oversized", "Failed"]
    results = {"Too old": 1, "Rose": 4, "Jules": 6, "Mary": 7, "Oversized": "x" * 400}
    requests = []

    class Sandbox:
        def execute(self, functions, name, args):
            key = args["name"]
            return (True, results[key]) if key in results else (False, "unavailable")

    def model(session, base_url, name, messages, tools, **kwargs):
        call_number = len(requests)
        requests.append(messages[-1]["content"])
        if call_number == len(names):
            assert kwargs["tool_choice"] == "none"
            return {"role": "assistant", "content": "<answer>4</answer>"}, usage
        assert kwargs["tool_choice"] is None and "Recent tool observations" not in requests[-1]
        call = {"name": "lookup", "arguments": json.dumps({"name": names[call_number]})}
        return {"role": "assistant", "tool_calls": [{"id": str(call_number), "function": call}]}, usage

    usage = {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
    monkeypatch.setattr("scripts.benchmark_toolhop_egab.call_chat_model", model)
    row = run_single_query(
        sample, arm="baseline-egab", base_url="unused", model="model", sandbox=Sandbox(),
        max_turns=len(names) + 1, reserve_final_turn=True, final_evidence_recap=True,
    )

    assert row["grade"]["strict_final_correct"] == 1
    assert row["adviser_stats"]["final_evidence_recap_entries"] == 3
    recap = requests[-1]
    assert 'lookup({"name":"Rose"}) => 4' in recap
    assert recap.count('lookup({"name":"Jules"}) => 6') == 1
    assert 'lookup({"name":"Mary"}) => 7' in recap
    assert all(name not in recap for name in ("Too old", "Oversized", "Failed", "unavailable"))


def test_runtime_argument_feedback_updates_only_the_current_episode(monkeypatch):
    parameters = {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "format": {"type": "string"},
        },
        "required": ["format"],
    }
    sample = {
        "id": 1,
        "question": "Look up the value for Rose.",
        "answer": "4",
        "tools": {"lookup": {"name": "lookup", "parameters": parameters}},
        "functions": [],
    }
    requests = []

    class Sandbox:
        def execute(self, functions, name, args):
            if "format" in args:
                return False, "lookup() got an unexpected keyword argument 'format'"
            if "name" not in args:
                return False, "lookup() missing 1 required positional argument: 'name'"
            return True, 4

    def model(session, base_url, name, messages, tools, **kwargs):
        requests.append((json.loads(json.dumps(tools)), messages[-1]["content"]))
        args = [{"format": "text"}, {}, {"name": "Rose"}]
        if len(requests) <= len(args):
            message = {"role": "assistant", "content": None, "tool_calls": [{
                "id": str(len(requests)),
                "function": {"name": "lookup", "arguments": json.dumps(args[len(requests) - 1])},
            }]}
        else:
            assert kwargs["tool_choice"] == "none"
            message = {"role": "assistant", "content": "<answer>4</answer>"}
        return message, {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}

    monkeypatch.setattr("scripts.benchmark_toolhop_egab.call_chat_model", model)
    row = run_single_query(
        sample, arm="baseline-egab", base_url="unused", model="model", sandbox=Sandbox(),
        max_turns=4, reserve_final_turn=True, runtime_argument_feedback=True,
    )
    assert row["grade"]["strict_final_correct"] == 1 and len(requests) == 4
    assert "rejected argument 'format'" in requests[1][1]
    assert "requires ['name']" in requests[2][1]
    assert "format" not in requests[1][0][0]["function"]["parameters"]["properties"]
    assert requests[2][0][0]["function"]["parameters"]["required"] == ["name"]
    assert row["adviser_stats"]["runtime_schema_updates"] == 2
    assert parameters["required"] == ["format"] and "format" in parameters["properties"]


def test_adviser_emits_schema_and_ledger_guidance():
    tools = [
        {
            "type": "function",
            "function": {
                "name": "director_lookup",
                "parameters": {
                    "type": "object",
                    "required": ["movie_title"],
                    "properties": {
                        "movie_title": {"type": "string"},
                        "release_year": {"type": "integer"},
                        "fuzzy_matching": {"type": "boolean"},
                    },
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "count_letters",
                "parameters": {"type": "object", "required": ["input"], "properties": {"input": {"type": "string"}}},
            },
        },
    ]
    adv = ToolHopEvidenceAdviser("How many letters in director's name?", tools)
    # 1. Transform before any retrieval triggers ungrounded advisory
    n1 = adv.observe_call(tool_name="count_letters", raw_args='{"input": "guess"}', parsed_args={"input": "guess"}, ok=True, res=3, turn=0)
    assert n1 is not None and "before any retrieval" in n1

    # 2. Failed lookup suggests dropping optional filter & enabling fuzzy_matching
    n2 = adv.observe_call(
        tool_name="director_lookup",
        raw_args='{"movie_title": "Test, The", "release_year": 2004}',
        parsed_args={"movie_title": "Test, The", "release_year": 2004},
        ok=True,
        res="Director not found",
        turn=1,
    )
    assert n2 is not None and "release_year" in n2 and "fuzzy_matching" in n2

    # 3. Successful lookup records unconsumed fact
    n3 = adv.observe_call(
        tool_name="director_lookup",
        raw_args='{"movie_title": "Test"}',
        parsed_args={"movie_title": "Test"},
        ok=True,
        res={"director": "Martha Coolidge"},
        turn=2,
    )
    assert n3 is None

    # 4. Stopping early before count_letters consumes Martha Coolidge triggers review
    hold = adv.review_before_finish(turn=3, max_turns=9, assistant_content="<answer>3</answer>")
    assert hold is not None and "Martha Coolidge" in hold and "count_letters" in hold

    # 5. End-to-end run_tool_calls invocation with adviser
    pool = SandboxPool(sys.executable)
    try:
        msgs, recs = run_tool_calls(
            pool,
            [{"id": "c1", "function": {"name": "count_letters", "arguments": '{"input": "Martha"}'}}],
            ["def count_letters(input):\n    return len(input) - 2\n"],
            {"count_letters"},
            adviser=adv,
            turn=4,
        )
        assert len(msgs) == 1 and msgs[0]["content"].startswith("4")
        assert len(recs) == 1 and recs[0]["ok"] is True
    finally:
        pool.close()


def test_adviser_filters_no_direct_and_tracks_sentence_consumption():
    tools = [
        {"type": "function", "function": {"name": "geo_finder", "parameters": {"type": "object", "properties": {"loc": {"type": "string"}}}}},
        {"type": "function", "function": {"name": "extract_first_name", "parameters": {"type": "object", "properties": {"full_name": {"type": "string"}}}}},
        {"type": "function", "function": {"name": "count_letters", "parameters": {"type": "object", "properties": {"input": {"type": "string"}}}}},
    ]
    adv = ToolHopEvidenceAdviser("How many letters?", tools)
    n0 = adv.observe_call(tool_name="geo_finder", raw_args='{"loc":"A"}', parsed_args={"loc": "A"}, ok=True, res={"result": "No direct link found between the specified locations."}, turn=0)
    assert n0 is not None and len(adv.observed_facts) == 0

    adv.observe_call(tool_name="geo_finder", raw_args='{"loc":"A"}', parsed_args={"loc": "A"}, ok=True, res="The historical figure associated with Stanley Park is Thomas Mawson.", turn=1)
    adv.observe_call(tool_name="extract_first_name", raw_args='{"full_name":"Thomas Mawson"}', parsed_args={"full_name": "Thomas Mawson"}, ok=True, res="Thomas", turn=2)
    hold = adv.review_before_finish(turn=3, max_turns=9, assistant_content="<answer>6</answer>")
    assert hold is not None and "Thomas" in hold and "count_letters" in hold


def test_ranked_final_recap_keeps_an_older_operation_the_question_requests():
    adviser = ToolHopEvidenceAdviser("What is the altitude of Pine Ridge?", [])
    for tool, result in (("get_altitude", 420), ("lookup", "A"), ("lookup", "B"), ("lookup", "C")):
        adviser.observe_call(tool_name=tool, raw_args={}, parsed_args={}, ok=True, res=result, turn=0)
    assert all("altitude" not in line for line in adviser.final_evidence_recap())
    assert adviser.final_evidence_recap(rank_for_question=True) == [
        "E1 get_altitude({}) => 420", 'E3 lookup({}) => "B"', 'E4 lookup({}) => "C"',
    ]


def test_failed_lookup_keeps_explicit_entity_and_year_when_suggesting_broader_search():
    tools = [{"function": {"name": "lookup", "parameters": {
        "required": ["title"], "properties": {"title": {}, "year": {}, "region": {}},
    }}}]
    adviser = ToolHopEvidenceAdviser(
        "Who directed Jack, the Bear (1993)?", tools, preserve_question_constraints=True,
    )
    args = {"title": "Jack, the Bear", "year": 1993, "region": "Georgia"}
    note = adviser.observe_call(tool_name="lookup", raw_args=args, parsed_args=args, ok=True, res="No match.", turn=0)
    assert "omit optional filter(s) ['region']" in note
    assert "The question specifies year=1993, title='Jack, the Bear'" in note
    assert "try core entity name 'Jack'" not in note
