import json

import pytest

try:
    from scripts.benchmark_bfcl_egab import (
        BfclEvidenceAdviser,
        CATEGORIES,
        catalog_change_note,
        compile_bfcl_tools,
        decode_fc_to_python_calls,
        load_bfcl_category,
    )
except ModuleNotFoundError as exc:
    if not (exc.name or "").startswith("bfcl_eval"):
        raise
    pytest.skip("requires the local BFCL checkout (bfcl_eval)", allow_module_level=True)


def test_bfcl_loads_all_categories_and_compiles_tools():
    for cat in CATEGORIES:
        entries, answers = load_bfcl_category(cat)
        assert len(entries) == 200
        assert len(answers) == 200
        tools = compile_bfcl_tools(entries[0]["function"])
        assert len(tools) > 0
        for t in tools:
            assert t["type"] == "function"
            assert t["function"]["parameters"]["type"] == "object"


def test_decode_fc_to_python_calls():
    calls = decode_fc_to_python_calls([
        {"function": {"name": "cd", "arguments": '{"folder": "document"}'}},
        {"function": {"name": "ls", "arguments": "{}"}},
    ])
    assert calls == ["cd(folder='document')", "ls()"]


def test_catalog_cites_results_only_from_preceding_request():
    def result(name, text):
        return [
            {"role": "assistant", "tool_calls": [{"id": name, "function": {"name": name}}]},
            {"role": "tool", "tool_call_id": name, "content": text},
        ]

    history = [
        {"role": "user", "content": "Previous request."},
        *result("list_items", '{"items": [1]}'),
        {"role": "user", "content": "Current request."},
        *result("read_item", '{"item": 4}\n[EGAB Adviser] Observed result.'),
        {"role": "user", "content": "[EGAB Recovery Check] Check the following tool."},
        *result("list_items", '{"error": "Unavailable"}'),
        *result("update_item", '{"success": false}'),
    ]
    added = ["list_items", "read_item", "update_item"]
    note = catalog_change_note(added, history, cite_prior_results=True)
    assert "Previous tool results for this request: `read_item` in E2." in note
    assert "Previous tool results" not in catalog_change_note(added, history, cite_prior_results=False)


def test_argument_feedback_uses_the_rejected_field_from_this_call():
    tools = [{"function": {"name": "ls", "parameters": {"properties": {}, "required": []}}}]
    adviser = BfclEvidenceAdviser(tools, precise_argument_feedback=True)
    error = "Error during execution: GorillaFileSystem.ls() got an unexpected keyword argument 'path'"
    note = adviser.observe_call("ls", '{"path":"tmp"}', error)
    assert "ls rejected 'path'" in note and "allowed_params=" not in note
    assert "allowed_params=" in adviser.observe_call("ls", '{"recursive":true}', error)
    assert adviser.precise_argument_hints == 1


def test_identical_read_requires_equal_observed_results():
    tools = [{"function": {"name": "getOutsideTemperature", "parameters": {}}}]
    adviser = BfclEvidenceAdviser(tools)
    assert adviser.observe_call("getOutsideTemperature", "{}", '{"outsideTemperature":36}') is None
    assert adviser.observe_call("getOutsideTemperature", "{}", '{"outsideTemperature":31}') is None
    note = adviser.observe_call("getOutsideTemperature", "{}", '{"outsideTemperature":31}')
    assert "Identical read to E2" in note


def test_failed_read_cites_a_unique_path_until_the_directory_changes():
    tools = [{"function": {"name": name, "parameters": {}}} for name in ("find", "cat", "cd")]
    failed = '{"error":"cat: report.txt: No such file or directory"}'
    found = '{"matches":["./archive/report.txt"]}'
    moved = '{"current_working_directory":"reports"}'

    def batch(adviser, *observations):
        for name, args, result in observations:
            adviser.observe_call(name, args, result)
        return adviser.file_location_note([result for _, _, result in observations])

    adviser = BfclEvidenceAdviser(tools)
    assert batch(adviser, ("find", {"path": "."}, found)) is None
    index, note = batch(adviser, ("cat", {"file_name": "report.txt"}, failed))
    assert index == 0 and "[E1]" in note and "'./archive/report.txt'" in note
    assert batch(adviser, ("cat", {"file_name": "report.txt"}, failed)) is None

    for later_observation in [
        ("cd", {"folder": "reports"}, moved),
        ("find", {"path": "."}, '{"matches":["./reports/report.txt"]}'),
    ]:
        adviser = BfclEvidenceAdviser(tools)
        assert batch(adviser, ("find", {"path": "."}, found)) is None
        assert batch(adviser, ("cat", {"file_name": "report.txt"}, failed), later_observation) is None
        assert batch(adviser, ("cat", {"file_name": "report.txt"}, failed)) is None


@pytest.mark.parametrize("attempted", ["report.txt", "archive/report.txt"])
def test_failed_read_cites_the_matching_move_in_local_argument_form(attempted):
    tools = [{"function": {"name": name}} for name in ("cat", "cd", "mv")]
    adviser = BfclEvidenceAdviser(tools)
    moved = json.dumps({"result": "'report.txt' moved to 'archive/report.txt'"})
    failed = json.dumps({"error": f"cat: '{attempted}': No such file or directory"})
    adviser.observe_call("mv", {"source": "report.txt", "destination": "archive"}, moved)
    assert adviser.cite_observed_move([moved], [{"content": moved}]) is None

    adviser.start_turn()
    note = adviser.observe_call("cat", {"file_name": attempted}, failed)
    messages = [{"content": failed + "\n" + note}]
    assert adviser.cite_observed_move([failed], messages) == 0
    text = messages[0]["content"]
    assert text.startswith(failed + "\n")
    assert "E1 confirms the file moved into 'archive'" in text
    assert "file_name='report.txt'" in text and "recent moves=" not in text


@pytest.mark.parametrize(("name", "args", "payload"), [
    ("cd", {"folder": "reports"}, {"current_working_directory": "reports"}),
    ("touch", {"file_name": "report.txt"}, {"result": "'report.txt' created"}),
    ("mv", {"source": "archive", "destination": "other"}, {"result": "'archive' moved to 'other'"}),
])
def test_later_filesystem_change_invalidates_move_feedback_in_the_same_batch(name, args, payload):
    tools = [{"function": {"name": tool}} for tool in ("cat", "cd", "touch", "mv")]
    adviser = BfclEvidenceAdviser(tools)
    moved = json.dumps({"result": "'report.txt' moved to 'archive/report.txt'"})
    adviser.observe_call("mv", {"source": "report.txt", "destination": "archive"}, moved)
    adviser.cite_observed_move([moved], [{"content": moved}])

    failed = json.dumps({"error": "cat: 'report.txt': No such file or directory"})
    note = adviser.observe_call("cat", {"file_name": "report.txt"}, failed)
    changed = json.dumps(payload)
    adviser.observe_call(name, args, changed)
    messages = [{"content": failed + "\n" + note}, {"content": changed}]
    assert adviser.cite_observed_move([failed, changed], messages) is None
    assert messages[0]["content"] == failed + "\n" + note


def test_bfcl_adviser_tracks_state_and_recovers_errors():
    tools = [
        {"type": "function", "function": {"name": "ls", "description": "list", "parameters": {"type": "object", "properties": {"a": {"type": "boolean"}}, "required": []}}},
        {"type": "function", "function": {"name": "cd", "description": "change working directory", "parameters": {"type": "object", "properties": {"folder": {"type": "string"}}, "required": ["folder"]}}},
        {"type": "function", "function": {"name": "lockDoors", "description": "This tool belongs to the vehicle control system, which allows users to control various aspects of the car such as engine. Tool description: Lock the doors.", "parameters": {"type": "object", "properties": {"unlock": {"type": "boolean"}, "door": {"type": "array"}}, "required": ["unlock", "door"]}}},
        {"type": "function", "function": {"name": "startEngine", "description": "This tool belongs to the vehicle control system, which allows users to control various aspects of the car such as engine. Tool description: Start the engine.", "parameters": {"type": "object", "properties": {"ignitionMode": {"type": "string"}}, "required": ["ignitionMode"]}}},
        {"type": "function", "function": {"name": "pressBrakePedal", "description": "press brake pedal", "parameters": {"type": "object", "properties": {"pedalPosition": {"type": "number"}}, "required": ["pedalPosition"]}}},
        {"type": "function", "function": {"name": "get_account_info", "description": "get account balance", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "fund_account", "description": "deposit money", "parameters": {"type": "object", "properties": {"amount": {"type": "number"}}, "required": ["amount"]}}},
        {"type": "function", "function": {"name": "get_tweet", "description": "fetch social post", "parameters": {"type": "object", "properties": {"tweet_id": {"type": "string"}}, "required": ["tweet_id"]}}},
        {"type": "function", "function": {"name": "get_zipcode_based_on_city", "description": "get zip code for city", "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}},
        {"type": "function", "function": {"name": "estimate_distance", "description": "distance between zip codes", "parameters": {"type": "object", "properties": {"cityA": {"type": "string", "description": "5 digit zip code"}}, "required": ["cityA"]}}},
        {"type": "function", "function": {"name": "mv", "description": "move file", "parameters": {"type": "object", "properties": {"source": {"type": "string"}, "destination": {"type": "string"}}, "required": ["source", "destination"]}}},
    ]
    adv = BfclEvidenceAdviser(tools)
    adv.start_turn()
    assert adv.observe_call("ls", '{"a": true}', '{"current_working_directory": "workspace", "current_directory_content": ["archive", "log.txt"]}') is None
    assert adv.observe_call("mv", '{"source": "log.txt", "destination": "archive"}', '{"result": "\'log.txt\' moved to \'archive/log.txt\'"}') is None

    n1 = adv.observe_call("ls", '{"path": "tmp"}', "Error during execution: GorillaFileSystem.ls() got an unexpected keyword argument 'path'")
    assert n1 is not None and "allowed_params=" in n1

    n2 = adv.observe_call("mv", '{"source": "Documents/a.txt", "destination": "archive/a.txt"}', '{"error": "mv: cannot move \'Documents/a.txt\': No such file or directory"}')
    assert n2 is not None and "cd(folder=...)" in n2 and "get_tweet" not in n2

    n3 = adv.observe_call("startEngine", '{"ignitionMode": "START"}', '{"error": "All doors must be locked before starting the engine."}')
    assert n3 is not None and "lockDoors" in n3 and "startEngine" not in n3.split("Consider related unused tools:", 1)[1] and "get_tweet" not in n3

    n4 = adv.observe_call("rm", '{"file_name": "x"}', "Error during execution: rm() got an unexpected keyword argument 'file_name'")
    assert n4 is not None and "not in the currently declared tools" in n4

    # 4th error in the same turn (> 2 errors) should NOT trigger recovery nag
    assert adv.review_before_end_turn(step=4) is None

    adv.start_turn()
    adv.observe_call("estimate_distance", '{"cityA": "Rivermist"}', '{"error": "distance not found in database."}')
    rev = adv.review_before_end_turn(step=3)
    assert rev is not None and "get_zipcode_based_on_city" in rev and "workspace" in rev and "get_tweet" not in rev

    # Retry after state mutation and successful retry must NOT emit "Duplicate of failed"
    adv.start_turn()
    assert adv.observe_call("pressBrakePedal", '{"pedalPosition": 1.0}', '{"brakePedalStatus": "pressed"}') is None
    assert adv.observe_call("startEngine", '{"ignitionMode": "START"}', '{"engineState": "running"}') is None

    # JSON dict mutation (fund_account) must invalidate prior read epoch for inspect tools
    assert adv.observe_call("get_account_info", '{}', '{"account_id": 1, "balance": 100.0}') is None
    assert adv.observe_call("fund_account", '{"amount": 50.0}', '{"account_id": 1, "balance": 150.0}') is None
    assert adv.observe_call("get_account_info", '{}', '{"account_id": 1, "balance": 150.0}') is None


def test_large_evidence_reuse_preserves_changed_values_across_turns():
    adviser = BfclEvidenceAdviser([])
    field = list(range(1200))
    first = json.dumps({"history": field, "current": 41})
    adviser.observe_call("inspect", "{}", first)
    first_visible = adviser.reuse_large_tool_evidence("inspect", first)
    assert first_visible == first + "\n[EGAB Evidence E1]"

    adviser.start_turn()
    second = json.dumps({"history": field, "current": 42, "new_history": field + [1200]})
    adviser.observe_call("inspect", "{}", second)
    second_visible = adviser.reuse_large_tool_evidence("inspect", second)
    data, _ = json.JSONDecoder().raw_decode(second_visible)
    assert data["history"] == "[Same value as E1 field 'history']"
    assert data["current"] == 42
    assert data["new_history"] == field + [1200]
    assert len(second_visible) < len(second)

    adviser.observe_call("different_tool", "{}", first)
    assert adviser.reuse_large_tool_evidence("different_tool", first) == first + "\n[EGAB Evidence E3]"


def test_large_list_reuse_preserves_first_value_and_order_changes():
    adviser = BfclEvidenceAdviser([])
    values = ["ABCD", "EFGH"] * 150
    raw = repr(values)
    reordered = repr(values[::-1])

    adviser.observe_call("get_watchlist", "{}", raw)
    assert adviser.reuse_large_list_result("get_watchlist", raw) == f"{raw}\n[EGAB Evidence E1]"

    adviser.start_turn()
    adviser.observe_call("get_watchlist", "{}", raw)
    repeated = adviser.reuse_large_list_result("get_watchlist", raw)
    assert "exactly matches E1" in repeated
    assert raw not in repeated

    adviser.observe_call("get_watchlist", "{}", reordered)
    assert adviser.reuse_large_list_result("get_watchlist", reordered).startswith(reordered)
    adviser.observe_call("other_list", "{}", raw)
    assert adviser.reuse_large_list_result("other_list", raw).startswith(raw)

    assert adviser.large_list_results_reused == 1
    assert adviser.large_list_result_chars_saved == len(raw) - len(repeated)


def test_scoped_feedback_matches_explicit_prerequisites_within_api():
    def schema(name, family):
        return {"type": "function", "function": {
            "name": name,
            "description": f"This tool belongs to the {family} API. Tool description: {name}.",
        }}

    adviser = BfclEvidenceAdviser(
        [schema("startEngine", "vehicle"), schema("lockDoors", "vehicle"), schema("pressBrakePedal", "vehicle"),
         schema("releaseBrakePedal", "vehicle"), schema("list_all_following", "social"),
         schema("lockDoorsRemotely", "unrelated vehicle")],
        grounded_recovery=True,
        scoped_error_feedback=True,
    )
    door_hint = adviser.observe_call(
        "startEngine", {}, '{"error":"All doors must be locked before starting the engine."}'
    )
    assert "matching lockDoors." in door_hint
    assert "list_all_following" not in door_hint
    assert "lockDoors" in adviser.review_before_end_turn(step=1)

    adviser.start_turn()
    brake_hint = adviser.observe_call(
        "startEngine", {}, '{"error":"Must press the brake fully before starting the engine."}'
    )
    assert "matching pressBrakePedal." in brake_hint
    assert "releaseBrakePedal" not in brake_hint

    adviser.start_turn()
    missing_hint = adviser.observe_call(
        "startEngine", {"ignitionMode": "START"}, '{"error":"Cannot start the engine because all records are missing."}'
    )
    assert missing_hint is None
    assert adviser.review_before_end_turn(step=1) is None
    assert adviser.explicit_prerequisite_hints == 2


def test_prerequisite_setting_cites_only_the_documented_matching_state():
    scope = "This tool belongs to the vehicle API. Tool description: "
    tools = [
        {"function": {"name": "startEngine", "description": scope + "Start the engine."}},
        {"function": {
            "name": "pressBrakePedal",
            "description": scope + "Press the brake pedal.",
            "parameters": {
                "required": ["pedalPosition"],
                "properties": {"pedalPosition": {
                    "type": "number", "description": "Position between 0 (not pressed) and 1 (fully pressed).",
                }},
            },
        }},
    ]
    adviser = BfclEvidenceAdviser(tools, scoped_error_feedback=True)
    negative = json.dumps({"error": "The brake pedal must be released, not pressed, before starting the engine."})
    note = adviser.observe_call("startEngine", {}, negative, cite_prerequisite_setting=True)
    assert "matching pressBrakePedal" in note and "pedalPosition=" not in note

    rejected = json.dumps({"error": "Brake pedal needs to be pressed when starting the engine."})
    note = adviser.observe_call("startEngine", {}, rejected, cite_prerequisite_setting=True)
    assert "[E2] The public pressBrakePedal documentation" in note
    assert "pedalPosition=1" in note and "pedalPosition=0" not in note
    assert adviser.prerequisite_setting_hints == 1
    assert "pedalPosition=" not in adviser.observe_call("startEngine", {}, rejected, cite_prerequisite_setting=True)
