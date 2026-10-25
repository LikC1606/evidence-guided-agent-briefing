"""Protocol v7 uses the same native task through on-demand EGAB sessions."""
from copy import deepcopy
import hashlib
import json
from types import SimpleNamespace

import pytest

from scripts.agent_model import ModelReply
from scripts.benchmark_database import (
    ACTOR_INSTRUCTIONS, COLLABORATION_ACTIONS, DatabaseSession,
    parse_database_action, summarize_jobs,
)
from scripts.database_evidence import annotate_receipt


def plan(**changes):
    value = {"protocol_revision": 7, "memory_max_facts": 48, "memory_max_chars": 8000,
             "helper_max_tokens": 512, "response_timeout_seconds": 60,
             "question_wall_seconds": 240, "actor_max_calls_per_question": 12,
             "actor_max_tokens": 512, "helper_calls_per_question": 6,
             "helper_requests_per_question": 3, "helper_steps_per_request": 2,
             "helper_timeout_seconds": 20, "consolidation_calls_per_question": 0,
             "query_budget": 15, "semantic_assistance": False, "query_guard_arms": [],
             "helper_feedback_triggers": ["sql_error", "empty_result"]}
    value.update(changes)
    return value


def query(index=0, prompt="How many rows are in inventory?"):
    return SimpleNamespace(prompt=prompt, instance_id=f"public-{index}", instance_index=index,
                           metadata={"reference_sql": "private-reference", "gold": "private-gold"})


def finding(message="Use the current public observation.", evidence_ids=()):
    return {"tool": "respond_to_main_agent", "arguments": {
        "kind": "finding", "message": message, "scope": "The current public data only.",
        "unknowns": [], "progress": {"completed": "", "remaining": "", "evidence_ids": list(evidence_ids)}}}


def need_observation():
    return {"tool": "respond_to_main_agent", "arguments": {
        "kind": "need_observation", "message": "The zero needs a population check.",
        "request": {"gap": "Whether inventory has any rows", "why": "An empty population changes the meaning of zero.",
                    "observation": "Execute SELECT COUNT(*) AS n FROM inventory."}}}


class ScriptedModel:
    def __init__(self, actors, helpers=()):
        self.actors, self.helpers = iter(actors), iter(helpers)
        self.calls, self.context = [], {}

    def generate(self, messages, *, role="actor", max_tokens=512, timeout=60):
        item = next(self.actors if role == "actor" else self.helpers)
        if callable(item):
            item = item(messages)
        text = item if isinstance(item, str) else json.dumps(item)
        record = {"call_id": len(self.calls) + 1, **deepcopy(self.context), "role": role,
                  "messages": deepcopy(messages), "text": text, "seconds": 0,
                  "usage": {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3}}
        self.calls.append(record)
        return ModelReply(text, usage=record["usage"])


def observe(session, action, body, *, terminal=False):
    session.executed_action = action
    session.executed_metadata = {}
    session.observe(SimpleNamespace(content=body, instance_complete=terminal))


SCHEMA = ("Query result (1/15 queries used, 14 remaining):\n"
          "cid | name | type | notnull | dflt_value | pk\n"
          "----+------+------+---------+------------+---\n0 | value | TEXT | 0 | NULL | 0")
COUNT = "Query result (2/15 queries used, 13 remaining):\nn\n---\n12"
ERROR = "Query result (1/15 queries used, 14 remaining):\nERROR: no such column: absent"
EMPTY = "Query result (1/15 queries used, 14 remaining):\n(no results)"


def test_v7_success_has_no_opening_or_final_consultation(tmp_path):
    model = ScriptedModel([{"action": "QUERY", "content": "SELECT COUNT(*) AS n FROM inventory"},
                           {"action": "ANSWER", "content": "12"}])
    session = DatabaseSession(model, plan(), "egab_experience", 0, tmp_path)
    action, _ = session.respond(query())
    observe(session, action, COUNT)
    answer, _ = session.respond(query())
    assert answer == {"action": "ANSWER", "content": "12"}
    assert session.current["consultations"] == []
    assert [call["role"] for call in model.calls] == ["actor", "actor"]
    assert all(call["messages"][0]["content"] == ACTOR_INSTRUCTIONS + "\n" + COLLABORATION_ACTIONS
               for call in model.calls)


def test_explicit_help_spends_actor_call_without_executing_native_query(tmp_path):
    candidate = {"action": "QUERY", "content": "PRAGMA table_info(inventory)"}
    model = ScriptedModel([{"action": "ASK_EGAB", "content": "Which field should I inspect?", "candidate": candidate},
                           candidate], [finding()])
    session = DatabaseSession(model, plan(), "egab_no_experience", 0, tmp_path)
    action, metadata = session.respond(query())
    assert action == candidate and not metadata
    assert session.current["actor_calls"] == 2 and session.current["actions"] == [candidate]
    assert [call["role"] for call in model.calls] == ["actor", "helper", "actor"]
    assert session.current["consultations"][0]["trigger"] == "explicit"
    assert 'MAIN AGENT CANDIDATE' in json.dumps(model.calls[1]["messages"])
    assert set(session.collaboration.tools) == {"calculate", "read_public_evidence"}
    assert session.receipts == []
    advice = json.loads(next(message["content"].split("\n", 1)[1] for message in model.calls[-1]["messages"]
                             if message["content"].startswith("Optional EGAB advice")))
    assert advice["scope"] == "The current public data only." and advice["unknowns"] == []


def test_exact_observation_response_resumes_same_job_and_budget(tmp_path):
    def linked_query(messages):
        request = json.loads(next(message["content"].split("\n", 1)[1] for message in reversed(messages)
                                  if message["content"].startswith("Optional EGAB advice")))["request"]
        return {"action": "QUERY", "content": "SELECT COUNT(*) AS n FROM inventory", "response_to": request["id"]}

    model = ScriptedModel([{"action": "ASK_EGAB", "content": "Can zero answer the task?"}, linked_query,
                           {"action": "ANSWER", "content": "12"}], [need_observation(), finding(evidence_ids=["O1"])])
    session = DatabaseSession(model, plan(), "egab_experience", 0, tmp_path)
    action, _ = session.respond(query())
    assert set(action) == {"action", "content"}
    request = session.collaboration.pending_request
    job = deepcopy(session.collaboration.report()["jobs"][0])
    observe(session, action, COUNT)
    assert session.pending_feedback[0] == "observation_response"
    answer, _ = session.respond(query())
    assert answer["content"] == "12"
    report = session.collaboration.report()
    assert len(report["jobs"]) == 1 and report["model_calls"] == 2
    assert report["jobs"][0]["deadline"] == job["deadline"]
    assert report["jobs"][0]["observation_requests"][0]["response_evidence_ids"] == ["O1"]
    assert session.receipts[0]["response_to"] == request["id"]
    observe(session, answer, "private terminal feedback", terminal=True)
    assert session.episodes[0]["unknown_resolution"]["model_supported"] == 1
    assert "private terminal feedback" not in json.dumps(model.calls)


@pytest.mark.parametrize("body,trigger", [(ERROR, "sql_error"), (EMPTY, "empty_result")])
def test_error_or_empty_can_trigger_on_demand_help(tmp_path, body, trigger):
    model = ScriptedModel([{"action": "QUERY", "content": "SELECT absent FROM inventory"},
                           {"action": "ANSWER", "content": "unresolved"}], [finding()])
    session = DatabaseSession(model, plan(), "egab_no_experience", 0, tmp_path)
    action, _ = session.respond(query())
    observe(session, action, body)
    session.respond(query())
    assert [item["trigger"] for item in session.current["consultations"]] == [trigger]
    assert session.collaboration.report()["model_calls"] == 1


def test_unrelated_receipt_never_answers_pending_request(tmp_path):
    model = ScriptedModel([{"action": "ASK_EGAB", "content": "Can zero answer the task?"},
                           {"action": "QUERY", "content": "SELECT absent FROM inventory"},
                           {"action": "ANSWER", "content": "unresolved"}], [need_observation()])
    session = DatabaseSession(model, plan(), "egab_experience", 0, tmp_path)
    action, _ = session.respond(query())
    observe(session, action, ERROR)
    assert session.pending_feedback is None
    session.respond(query())
    assert session.collaboration.pending_request["response_evidence_ids"] == []
    assert len([call for call in model.calls if call["role"] == "helper"]) == 1


def test_repeat_ask_returns_the_waiting_request_then_accepts_an_explicit_receipt(tmp_path):
    def linked_query(messages):
        advice = json.loads(next(message["content"].split("\n", 1)[1] for message in reversed(messages)
                                 if message["content"].startswith("Optional EGAB advice")))
        assert advice["status"] == "waiting_observation"
        assert advice["request"]["id"] in advice["observation_response"]
        return {"action": "QUERY", "content": "SELECT COUNT(*) AS n FROM inventory",
                "response_to": advice["request"]["id"]}

    model = ScriptedModel([{"action": "ASK_EGAB", "content": "Can zero answer the task?"},
                           {"action": "ASK_EGAB", "content": "Help again"}, linked_query,
                           {"action": "ANSWER", "content": "12"}],
                          [need_observation(), finding(evidence_ids=["O1"])])
    session = DatabaseSession(model, plan(), "egab_no_experience", 0, tmp_path)
    action, _ = session.respond(query())
    report = session.collaboration.report()
    deadline = report["jobs"][0]["deadline"]
    assert report["requests"] == 1 and report["model_calls"] == 1
    assert len(report["jobs"]) == len(report["jobs"][0]["observation_requests"]) == 1
    assert session.current["validation_errors"] == []
    observe(session, action, COUNT)
    assert session.respond(query())[0]["content"] == "12"
    report = session.collaboration.report()
    assert report["jobs"][0]["deadline"] == deadline
    assert report["requests"] == report["model_calls"] == 2
    assert report["jobs"][0]["observation_requests"][0]["response_evidence_ids"] == ["O1"]
    assert session.current["validation_errors"] == []


@pytest.mark.parametrize("limits", [{"helper_requests_per_question": 1}, {"helper_calls_per_question": 1}])
def test_exhausted_auto_help_does_not_append_repeated_unavailable_messages(tmp_path, limits):
    bad = {"action": "QUERY", "content": "SELECT absent FROM inventory"}
    model = ScriptedModel([bad, bad, bad, {"action": "ANSWER", "content": "unresolved"}], [finding()])
    session = DatabaseSession(model, plan(**limits), "egab_no_experience", 0, tmp_path)
    for _ in range(3):
        action, _ = session.respond(query())
        observe(session, action, ERROR)
    assert session.respond(query())[0]["action"] == "ANSWER"
    assert session.collaboration.report()["requests"] == 1
    assert session.collaboration.report()["model_calls"] == 1
    assert len(session.current["consultations"]) == 1
    assert session.current["consultations"][0]["reply"]["kind"] == "finding"


def test_wrong_response_to_is_rejected_before_native_execution(tmp_path):
    model = ScriptedModel([{"action": "QUERY", "content": "SELECT 1", "response_to": "unregistered"},
                           {"action": "QUERY", "content": "SELECT 1"}])
    session = DatabaseSession(model, plan(), "egab_no_experience", 0, tmp_path)
    action, _ = session.respond(query())
    assert action == {"action": "QUERY", "content": "SELECT 1"}
    assert len(session.current["actions"]) == 1 and len(session.current["validation_errors"]) == 1


@pytest.mark.parametrize("arm,retains", [("egab_no_experience", False), ("egab_experience", True)])
def test_session_owns_memory_lifecycle_and_only_c_retains(tmp_path, arm, retains):
    schema_action = {"action": "QUERY", "content": "PRAGMA table_info(inventory)"}
    model = ScriptedModel([schema_action, {"action": "ANSWER", "content": "done"},
                           {"action": "ASK_EGAB", "content": "What schema applies now?"}, schema_action], [finding()])
    session = DatabaseSession(model, plan(), arm, 0, tmp_path)
    action, _ = session.respond(query())
    helper = session.helper
    observe(session, action, SCHEMA)
    answer, _ = session.respond(query())
    observe(session, answer, "private terminal feedback", terminal=True)
    assert "host_extraction" not in session.episodes[0]
    assert session.episodes[0]["experience_extraction"]["added_count"] > 0
    session.respond(query(1))
    assert session.helper is helper and session.bank is helper.experience
    assert ("Q0:O1" in json.dumps(session.current["experience_snapshot"])) is retains
    assert ("Q0:O1" in json.dumps(model.calls[-1]["messages"])) is retains
    assert "private-gold" not in json.dumps(model.calls)
    assert "private-reference" not in json.dumps(model.calls)


@pytest.mark.parametrize("enabled", [False, True])
def test_guard_is_separate_from_collaboration(tmp_path, enabled):
    first = {"action": "QUERY", "content": "SELECT absent FROM inventory"}
    model = ScriptedModel([first, first, {"action": "QUERY", "content": "PRAGMA table_info(inventory)"}],
                          [finding()])
    settings = plan(helper_feedback_triggers=[], query_guard_arms=["egab_no_experience"] if enabled else [])
    session = DatabaseSession(model, settings, "egab_no_experience", 0, tmp_path)
    action, _ = session.respond(query())
    observe(session, action, ERROR)
    action, _ = session.respond(query())
    assert bool(session.current["proposal_rejections"]) is enabled
    assert (action == first) is not enabled


def test_guard_rejects_union_arm_missing_from_complete_public_catalog_and_actor_recovers(tmp_path):
    catalog_query = {"action": "QUERY", "content": "SELECT name FROM sqlite_master WHERE type='table'"}
    catalog_observation = "Query result:\nname\n----\ninventory\nattrs_g3_legacy"
    catalog = annotate_receipt(catalog_query, catalog_observation)
    catalog.update(stage="post_migration", evidence_id="Q20:O1")
    wrong = {"action": "QUERY", "content":
             "SELECT COUNT(*) FROM product_attributes UNION ALL SELECT COUNT(*) FROM attrs_g3_legacy"}
    corrected = {"action": "QUERY", "content":
                 "SELECT COUNT(*) FROM inventory UNION ALL SELECT COUNT(*) FROM attrs_g3_legacy"}
    model = ScriptedModel([wrong, corrected])
    session = DatabaseSession(model, plan(query_guard_arms=["egab_experience"]),
                              "egab_experience", 0, tmp_path)
    session.constraints = lambda: [catalog]

    action, metadata = session.respond(query())

    assert action == corrected and not metadata
    assert session.current["actor_calls"] == 2
    assert session.receipts == []
    rejection = session.current["proposal_rejections"][0]
    assert rejection["action"] == wrong
    assert "complete public catalog does not contain product_attributes" in rejection["reason"]
    assert "No QUERY was executed or spent" in session.messages[-2]["content"]


def test_query_guard_keeps_unknown_pragma_available_for_schema_discovery(tmp_path):
    action = {"action": "QUERY", "content": "PRAGMA table_info(products)"}
    model = ScriptedModel([action])
    catalog = {"evidence_id": "Q20:O1", "stage": "post_migration",
               "outcome": "success", "schema": {"kind": "table_list",
               "tables": ["items_g3", "attrs_g3_legacy"], "complete": True}}
    session = DatabaseSession(model, plan(query_guard_arms=["egab_experience"]),
                              "egab_experience", 0, tmp_path)
    session.constraints = lambda: [catalog]

    proposed, metadata = session.respond(query())

    assert proposed == action and not metadata
    assert session.current["proposal_rejections"] == []


def test_opt_in_guard_rejects_multiple_statements_before_query_execution(tmp_path):
    malformed = {"action": "QUERY", "content":
                 "SELECT COUNT(*) FROM inventory; SELECT COUNT(*) FROM attrs"}
    recovered = {"action": "QUERY", "content": "SELECT COUNT(*) FROM inventory"}
    model = ScriptedModel([malformed, recovered])
    session = DatabaseSession(model, plan(query_guard_arms=["egab_experience"]),
                              "egab_experience", 0, tmp_path)

    action, metadata = session.respond(query())

    assert action == recovered and not metadata
    assert session.receipts == []
    assert "multiple statements" in session.current["proposal_rejections"][0]["reason"]


def test_semantic_guard_rejects_category_filter_absent_from_observed_attribute_schema(tmp_path):
    schema_query = {"action": "QUERY", "content": "PRAGMA table_info(attrs_g3_legacy)"}
    schema_observation = ("Query result:\ncid | name | type\n----+------+-----\n"
                         "0 | ref_id | TEXT\n1 | attr_key | TEXT\n2 | attr_val | TEXT")
    schema = annotate_receipt(schema_query, schema_observation)
    schema.update(stage="post_migration", evidence_id="Q23:O3")
    wrong = {"action": "QUERY", "content":
             "SELECT COUNT(*) FROM attrs_g3_legacy WHERE category='musical instruments'"}
    corrected = {"action": "QUERY", "content":
                 "SELECT COUNT(*) FROM attrs_g3_legacy WHERE attr_key='category' AND attr_val='musical instruments'"}
    model = ScriptedModel([wrong, corrected])
    settings = plan(query_guard_arms=["egab_experience"], semantic_assistance=True, assistance_mode="brief")
    session = DatabaseSession(model, settings, "egab_experience", 0, tmp_path)
    session.constraints = lambda: [schema]

    action, metadata = session.respond(query())

    assert action == corrected and not metadata
    assert session.receipts == []
    assert session.current["proposal_rejections"][0]["actor_call"] == 1
    reason = session.current["proposal_rejections"][0]["reason"]
    assert "complete public schema for attrs_g3_legacy lacks category" in reason
    assert "observed columns are `attr_key`, `attr_val`, `ref_id`" in reason
    assert session.current["query_diagnostics"][0]["diagnostic"]["blocking_issues"] == []


def test_semantic_guard_briefs_after_rejected_query_to_help_actor_recover(tmp_path):
    schema = annotate_receipt(
        {"action": "QUERY", "content": "PRAGMA table_info(attrs_g3_legacy)"},
        "Query result:\ncid | name | type\n----+------+-----\n0 | ref_id | TEXT\n1 | attr_key | TEXT\n2 | attr_val | TEXT")
    schema.update(stage="post_migration", evidence_id="Q23:O3")
    wrong = {"action": "QUERY", "content":
             "SELECT COUNT(*) FROM attrs_g3_legacy WHERE category='musical instruments'"}
    corrected = {"action": "QUERY", "content":
                 "SELECT COUNT(*) FROM attrs_g3_legacy WHERE attr_key='category' AND attr_val='musical instruments'"}
    model = ScriptedModel([wrong, corrected], [finding(
        "Public schema O1 shows attrs_g3_legacy has attr_key and attr_val, not category.", ["O1"])])
    settings = plan(query_guard_arms=["egab_experience"], semantic_assistance=True, assistance_mode="brief")
    session = DatabaseSession(model, settings, "egab_experience", 0, tmp_path)
    session.constraints = lambda: [schema]
    consultations = []
    def brief():
        consultations.append(session.current["actor_calls"])
        session.messages.append({"role": "user", "content": "EGAB: use the observed attr_key/attr_val schema."})
        session.current.setdefault("consultations", []).append({"trigger": "brief"})
    session.consult_brief = brief

    action, metadata = session.respond(query())

    assert action == corrected and not metadata
    assert consultations == [0, 1]
    assert [call["role"] for call in model.calls] == ["actor", "actor"]
    assert session.current["proposal_rejections"][0]["actor_call"] == 1
    assert session.current["consultations"][-1]["trigger"] == "brief"


def test_baseline_keeps_native_interface_and_prompt_bytes(tmp_path):
    model = ScriptedModel([{"action": "ASK_EGAB", "content": "help"}, {"action": "ANSWER", "content": "12"}])
    session = DatabaseSession(model, plan(), "baseline", 0, tmp_path)
    answer, _ = session.respond(query())
    assert answer["content"] == "12" and session.helper is None
    assert [call["role"] for call in model.calls] == ["actor", "actor"]
    assert model.calls[0]["messages"] == [{"role": "system", "content": ACTOR_INSTRUCTIONS},
                                         {"role": "user", "content": query().prompt}]
    assert COLLABORATION_ACTIONS not in json.dumps(model.calls)
    assert hashlib.sha256(ACTOR_INSTRUCTIONS.encode()).hexdigest() == "a6738f810822aa0658a24584d243943112ae37d15ce72cba0826672d2d83d15c"
    with pytest.raises(ValueError):
        parse_database_action('{"action":"ASK_EGAB","content":"help"}')


def test_unknown_metrics_are_lifecycle_counts_not_correctness():
    metrics = summarize_jobs([
        {"status": "concluded", "observation_requests": [{"response_evidence_ids": ["O1"], "conclusion": "model_supported"}]},
        {"status": "unresolved", "observation_requests": [{"response_evidence_ids": []}]},
        {"status": "expired", "observation_requests": [{"response_evidence_ids": ["O2"]}]},
    ])
    assert {key: metrics[key] for key in ("requested", "observed", "model_supported", "expired", "unresolved")} == {
        "requested": 3, "observed": 2, "model_supported": 1, "expired": 1, "unresolved": 1}
    assert "proves" in metrics["definition"]


def test_public_migration_notice_marks_prior_experience_stale(tmp_path):
    schema_action = {"action": "QUERY", "content": "PRAGMA table_info(inventory)"}
    model = ScriptedModel([schema_action, {"action": "ANSWER", "content": "done"},
                           {"action": "ASK_EGAB", "content": "Which schema applies now?"}, schema_action], [finding()])
    session = DatabaseSession(model, plan(), "egab_experience", 0, tmp_path)
    action, _ = session.respond(query())
    observe(session, action, SCHEMA)
    answer, _ = session.respond(query())
    observe(session, answer, "private terminal feedback", terminal=True)
    session.respond(query(20, "NOTICE: The live database schema or contents may have changed\nFind inventory value"))
    assert session.stage == "post_migration"
    snapshot = session.current["experience_snapshot"]
    assert snapshot["facts"] == []
    assert snapshot["stale_facts"] and all(fact["status"] == "stale" for fact in snapshot["stale_facts"])
    assert "pre_migration" in json.dumps(snapshot)


def test_feedback_triggers_can_be_disabled_without_disabling_explicit_help(tmp_path):
    model = ScriptedModel([{"action": "QUERY", "content": "SELECT absent FROM inventory"},
                           {"action": "ASK_EGAB", "content": "Explain the observed failure."},
                           {"action": "ANSWER", "content": "unresolved"}], [finding()])
    session = DatabaseSession(model, plan(helper_feedback_triggers=[]), "egab_no_experience", 0, tmp_path)
    action, _ = session.respond(query())
    observe(session, action, ERROR)
    assert session.pending_feedback is None
    session.respond(query())
    assert [item["trigger"] for item in session.current["consultations"]] == ["explicit"]


def test_ignored_observation_request_is_recorded_unresolved_at_close(tmp_path):
    model = ScriptedModel([{"action": "ASK_EGAB", "content": "Can zero answer the task?"},
                           {"action": "ANSWER", "content": "unresolved"}], [need_observation()])
    session = DatabaseSession(model, plan(), "egab_experience", 0, tmp_path)
    answer, _ = session.respond(query())
    observe(session, answer, "private terminal feedback", terminal=True)
    report = session.episodes[0]["unknown_resolution"]
    assert report["requested"] == report["unresolved"] == 1
    assert report["observed"] == report["model_supported"] == 0


def test_baseline_cannot_opt_into_failed_query_guard(tmp_path):
    model = ScriptedModel([{"action": "QUERY", "content": "SELECT absent FROM inventory"},
                           {"action": "QUERY", "content": "SELECT absent FROM inventory"}])
    session = DatabaseSession(model, plan(query_guard_arms=["baseline"]), "baseline", 0, tmp_path)
    first, _ = session.respond(query())
    observe(session, first, ERROR)
    second, _ = session.respond(query())
    assert second == first and not session.current["proposal_rejections"]


def test_late_requested_receipt_keeps_job_expired_without_new_helper_call(tmp_path):
    def linked_query(messages):
        advice = next(message["content"] for message in reversed(messages)
                      if message["content"].startswith("Optional EGAB advice"))
        request_id = json.loads(advice.split("\n", 1)[1])["request"]["id"]
        return {"action": "QUERY", "content": "SELECT COUNT(*) AS n FROM inventory", "response_to": request_id}

    model = ScriptedModel([{"action": "ASK_EGAB", "content": "Can zero answer the task?"}, linked_query,
                           {"action": "ANSWER", "content": "12"}], [need_observation()])
    session = DatabaseSession(model, plan(), "egab_experience", 0, tmp_path)
    action, _ = session.respond(query())
    session.collaboration.active_job["deadline"] = 0
    observe(session, action, COUNT)
    answer, _ = session.respond(query())
    assert answer["content"] == "12"
    assert session.current["consultations"][-1]["reply"]["status"] == "timeout"
    assert len([call for call in model.calls if call["role"] == "helper"]) == 1
    observe(session, answer, "private terminal feedback", terminal=True)
    metrics = session.episodes[0]["unknown_resolution"]
    assert metrics["observed"] == metrics["expired"] == 1 and metrics["model_supported"] == 0


def test_analysis_reports_native_score_cost_and_unknown_metrics_separately(tmp_path):
    from scripts.benchmark_database import ARMS, analyze

    (tmp_path / "run").mkdir()
    (tmp_path / "plan.json").write_text(json.dumps({
        "run_indices": [0], "arms": list(ARMS), "scope": "public synthetic fixture"}))
    metrics = summarize_jobs([{"status": "concluded", "observation_requests": [
        {"response_evidence_ids": ["O1"], "conclusion": "model_supported"}]}])
    for arm in ARMS:
        record = {"arm": arm, "run_index": 0, "score": 0.0,
                  "metrics": {"correct": 0, "total_questions": 40, "total_queries": 40},
                  "outcomes": [{"instance_id": f"public-{index}", "instance_index": index,
                                "reward": 0.0, "success": False} for index in range(40)],
                  "cost": {"model_calls": 40}, "unknown_resolution": metrics}
        (tmp_path / "run" / f"{arm}--run-0--result.json").write_text(json.dumps(record))
    analysis = analyze(tmp_path)
    assert len(analysis["rows"]) == 3 and len(analysis["comparisons"]) == 2
    assert all(row["score"] == 0 and row["correct"] == 0 for row in analysis["rows"])
    assert all(row["unknown_resolution"]["model_supported"] == 1 for row in analysis["rows"])
    assert all(row["cost"] == {"model_calls": 40} for row in analysis["rows"])
