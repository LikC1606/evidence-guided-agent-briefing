"""Actor citations retain one public body through projection and trimming."""

from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from scripts.agent_model import ModelReply
from scripts.benchmark_database import (
    ADVICE_PREFIX, EVIDENCE_SLOT, DatabaseSession, cited_sources,
    evidence_context, evidence_slot, historical_sources, receipt_marker,
)
from scripts.experience_memory import _knowledge_claim


def schema_fact(index, table, *, receipt_id="Q0:O1", status="current", columns=None):
    schema = {"kind": "table_schema", "table": table,
              "columns": columns or [{"name": f"unique_column_{table}", "type": "TEXT"}],
              "complete": True}
    claim = _knowledge_claim(schema)
    return {"id": f"M{index}", "claim": claim, "knowledge": {"kind": "table_schema", "table": table},
            "stage": "pre_migration", "status": status, "question_index": 0,
            "evidence_backed": True, "semantically_verified": False, "source": "host_extraction",
            "evidence_ids": [receipt_id], "evidence": [{
                "evidence_id": receipt_id, "public_text": claim, "truncated": False,
                "outcome": "success", "error_kind": None, "tables": [table],
                "missing_identifier": None, "schema": schema, "knowledge": [],
                "sql_fingerprint": "public-fingerprint", "stage": "pre_migration"}]}


def snapshot(*facts, stale=()):
    return {"stage": "pre_migration", "facts": list(facts), "stale_facts": list(stale),
            "total_count": len(facts) + len(stale), "omitted_count": 0, "archived_count": 0}


def slot(messages):
    slots = [message["content"] for message in messages if message["content"].startswith(EVIDENCE_SLOT)]
    assert len(slots) == 1
    return json.loads(slots[0][len(EVIDENCE_SLOT):])


class Model:
    def __init__(self, citations, actions):
        self.citations, self.actions = iter(citations), iter(actions)
        self.calls, self.context = [], {}

    def generate(self, messages, *, role="actor", max_tokens=512, timeout=60):
        if role == "helper":
            payload = {"tool": "respond_to_main_agent", "arguments": {
                "kind": "suggestion", "message": "Use the cited public evidence.",
                "progress": {"completed": "", "remaining": "Inspect current data.",
                             "evidence_ids": next(self.citations)}}}
        else:
            assert role == "actor"
            payload = next(self.actions)
        text = json.dumps(payload)
        self.calls.append({**deepcopy(self.context), "role": role, "messages": deepcopy(messages),
                           "text": text, "usage": {"prompt_tokens": 1, "completion_tokens": 1,
                                                   "total_tokens": 2}, "seconds": 0})
        return ModelReply(text, usage=self.calls[-1]["usage"])


@pytest.fixture
def plan():
    return {"memory_max_facts": 48, "memory_max_chars": 8000, "helper_max_tokens": 512,
            "response_timeout_seconds": 60, "question_wall_seconds": 240,
            "actor_max_calls_per_question": 6, "actor_max_tokens": 512,
            "consolidation_calls_per_question": 0}


def query():
    return SimpleNamespace(prompt="Inspect the public table.", instance_id="question-1", instance_index=1)


def observe(session, action, text):
    session.executed_action = action
    session.observe(SimpleNamespace(content=text, instance_complete=False))


def test_projection_indexes_m_and_keeps_all_catalog_columns_under_q():
    columns = [{"name": f"column_{index:03d}", "type": "TEXT"} for index in range(80)]
    original = snapshot(schema_fact(1, "first", columns=columns),
                        schema_fact(2, "second"), schema_fact(3, "third"))
    before = deepcopy(original)
    registered = historical_sources(original)
    assert original == before
    for memory_id in ("M1", "M2", "M3"):
        assert "evidence" not in registered[memory_id] and "claim" not in registered[memory_id]
        assert registered[memory_id]["evidence_ids"] == ["Q0:O1"]
        assert registered[memory_id]["semantically_verified"] is False
    projections = registered["Q0:O1"]["projections"]
    assert [item["schema"]["table"] for item in projections] == ["first", "second", "third"]
    assert projections[0]["schema"]["columns"] == columns
    assert all(item["schema"]["complete"] is True for item in projections)
    assert all("public_text" not in item for item in projections)
    selected = cited_sources({"evidence": [], "progress": {"evidence_ids": ["M1", "Q0:O1"]}}, registered)
    assert set(selected) == {"M1", "Q0:O1"}
    assert selected["Q0:O1"]["projections"] == projections


def test_projection_preserves_stale_negative_qualifications_and_noncanonical_prose():
    knowledge = {"kind": "missing_column", "tables": ["inventory"], "identifier": "title"}
    claim = _knowledge_claim(knowledge)
    fact = {"id": "M9", "claim": claim, "knowledge": knowledge, "stage": "old", "status": "stale",
            "question_index": 0, "evidence_ids": ["Q0:O4"], "semantically_verified": False,
            "evidence": [{"evidence_id": "Q0:O4", "public_text": claim, "truncated": False,
                          "outcome": "error", "error_kind": "missing_column", "tables": ["inventory"],
                          "missing_identifier": "title", "schema": {}, "knowledge": [knowledge]}]}
    registered = historical_sources(snapshot(stale=[fact]))
    selected = cited_sources({"evidence": [], "progress": {"evidence_ids": ["M9"]}}, registered)
    assert set(selected) == {"M9", "Q0:O4"}
    assert all(item["stage"] == "old" and item["status"] == "stale" for item in selected.values())
    assert all(item["semantically_verified"] is False for item in selected.values())
    assert selected["Q0:O4"]["knowledge"] == [knowledge]
    assert selected["Q0:O4"]["outcome"] == "error"
    assert selected["Q0:O4"]["error_kind"] == "missing_column"
    assert selected["Q0:O4"]["missing_identifier"] == "title"
    assert selected["Q0:O4"]["public_text"] == claim
    fact["claim"] = "An additional unstructured qualification."
    fact["evidence"][0]["public_text"] = "An independently qualified excerpt."
    registered = historical_sources(snapshot(stale=[fact]))
    assert registered["M9"]["claim"] == fact["claim"]
    assert registered["Q0:O4"]["public_text"] == fact["evidence"][0]["public_text"]


def test_table_list_names_live_once_in_q_and_format_cautions_are_retained():
    table_list = {"kind": "table_list", "tables": ["uncommon_table_name"], "complete": False}
    value_format = {"kind": "value_format", "table": "events", "column": "created", "format": "integer text"}
    facts = []
    for index, knowledge in enumerate((table_list, value_format), 1):
        claim = _knowledge_claim(knowledge)
        facts.append({"id": f"M{index}", "claim": claim, "knowledge": knowledge,
                      "stage": "pre_migration", "status": "current", "question_index": 0,
                      "evidence_ids": [f"Q0:O{index}"], "semantically_verified": False,
                      "evidence": [{"evidence_id": f"Q0:O{index}", "public_text": claim,
                                    "truncated": False, "outcome": "success", "tables": ["sqlite_master"],
                                    "schema": knowledge if index == 1 else {},
                                    "knowledge": [] if index == 1 else [knowledge]}]})
    registered = historical_sources(snapshot(*facts))
    assert registered["M1"]["knowledge"] == {"kind": "table_list"}
    assert json.dumps(registered).count("uncommon_table_name") == 1
    assert registered["Q0:O1"]["schema"] == table_list
    assert registered["Q0:O2"]["knowledge"] == [value_format]
    assert registered["Q0:O2"]["public_text"].endswith("no timestamp unit or epoch is inferred.")


def test_actual_calls_send_only_cited_history_once_and_keep_raw_audit(tmp_path, plan, monkeypatch):
    original = snapshot(schema_fact(1, "selected"), schema_fact(2, "uncited", receipt_id="Q0:O2"))
    model = Model([["M1", "Q0:O1"], ["M1", "Q0:O1"]], [
        {"action": "QUERY", "content": "SELECT 1"}, {"action": "ANSWER", "content": "1"}])
    session = DatabaseSession(model, plan, "egab_experience", 0, tmp_path)
    monkeypatch.setattr(session.bank, "snapshot", lambda *_: deepcopy(original))
    action, _ = session.respond(query())
    observe(session, action, "Query result (1/15):\n1")
    session.consult("followup", "Reconsider the same relevant evidence.")
    session.respond(query())
    actor_calls = [call for call in model.calls if call["role"] == "actor"]
    assert len(actor_calls) == 2
    assert [call["role"] for call in model.calls] == ["helper", "actor", "helper", "actor"]
    for call in actor_calls:
        delivered = slot(call["messages"])
        assert set(delivered) == {"M1", "Q0:O1"}
        encoded = json.dumps(call["messages"])
        assert encoded.count("unique_column_selected") == 1
        assert "unique_column_uncited" not in encoded
        assert "EGAB historical knowledge (" not in encoded
        for message in call["messages"]:
            if message["content"].startswith(ADVICE_PREFIX):
                advice = json.loads(message["content"][len(ADVICE_PREFIX):])
                assert advice["evidence_ids"] == ["M1", "Q0:O1"]
                assert "evidence" not in advice
    assert session.current["experience_snapshot"] == original
    for event in session.current["consultations"]:
        assert event["reply"] == event["raw_reply"]
        assert any(item["evidence_id"] == "Q0:O1" and item["schema"]["complete"]
                   for item in event["raw_reply"]["evidence"])
    assert "unique_column_uncited" in json.dumps(model.calls[0]["messages"])


def test_current_o_evidence_uses_original_feedback_without_copying_body(tmp_path, plan):
    model = Model([[], ["O1"]], [{"action": "QUERY", "content": "SELECT broken FROM inventory"},
                                 {"action": "QUERY", "content": "PRAGMA table_info(inventory)"}])
    session = DatabaseSession(model, plan, "egab_no_experience", 0, tmp_path)
    action, _ = session.respond(query())
    original = "Query result (1/15):\nERROR: no such column: broken"
    observe(session, action, original)
    session.respond(query())
    actual = [call for call in model.calls if call["role"] == "actor"][-1]["messages"]
    delivered = slot(actual)["O1"]
    assert delivered["outcome"] == "error" and delivered["truncated"] is False
    assert delivered["body_in"] == receipt_marker("O1", "Q1:O1")
    assert "observation" not in delivered and "excerpt" not in delivered
    assert json.dumps(actual).count("no such column: broken") == 1
    assert original in "\n".join(message["content"] for message in actual)
    assert session.current["consultations"][-1]["raw_reply"]["evidence"][0]["observation"] == original


@pytest.mark.parametrize("original", ["Query result (1/15):\nERROR: no such column: broken",
                                      "Query result (1/15):\nNo rows returned."])
def test_baseline_receives_exact_original_feedback_without_egab_guidance(tmp_path, plan, original):
    model = Model([], [{"action": "QUERY", "content": "SELECT broken FROM inventory"},
                       {"action": "QUERY", "content": "SELECT broken FROM inventory LIMIT 1"}])
    session = DatabaseSession(model, plan, "baseline", 0, tmp_path)
    action, _ = session.respond(query())
    observe(session, action, original)
    assert session.messages[-1] == {"role": "user", "content": original}
    assert session.pending_feedback is None
    session.respond(query())
    assert model.calls[-1]["messages"][-1] == {"role": "user", "content": original}
    assert [call["role"] for call in model.calls] == ["actor", "actor"]


def test_trimmed_old_o_is_read_back_once_with_explicit_incompleteness():
    sources = {"O1": {"evidence_id": "O1", "source": "main_observation", "truncated": True,
                      "excerpt": "earlier_result_excerpt: action SELECT old; observation old header"}}
    receipts = [{"evidence_id": "Q1:O1", "stage": "pre_migration", "outcome": "success"},
                {"evidence_id": "Q1:O2", "stage": "pre_migration", "outcome": "success"}]
    messages = [{"role": "system", "content": "format"}, {"role": "user", "content": "goal"},
                {"role": "user", "content": evidence_slot(sources, receipts)},
                {"role": "user", "content": 'Initial advice cites O1.'},
                {"role": "assistant", "content": 'SELECT old'},
                {"role": "user", "content": "old full receipt " * 500 + "\n" + receipt_marker("O1", "Q1:O1")},
                {"role": "assistant", "content": 'SELECT recent'},
                {"role": "user", "content": "recent receipt\n" + receipt_marker("O2", "Q1:O2")},
                {"role": "user", "content": 'Recent advice still cites O1.'}]
    before = deepcopy(messages)
    context, _, fallback_ids = evidence_context(messages, 4, 1400, sources, receipts, 2)
    assert fallback_ids == ["O1"] and len(json.dumps(context, ensure_ascii=False)) <= 1400
    assert slot(context)["O1"]["truncated"] is True
    assert slot(context)["O1"]["excerpt"] == sources["O1"]["excerpt"]
    assert json.dumps(context).count("earlier_result_excerpt") == 1
    assert "old full receipt" not in json.dumps(context)
    assert messages == before


def test_wide_visible_o_points_to_explicitly_truncated_original():
    sources = {"O1": {"evidence_id": "O1", "source": "main_observation", "truncated": True,
                      "excerpt": "bounded helper excerpt must not be copied"}}
    receipts = [{"evidence_id": "Q1:O1", "stage": "pre_migration", "outcome": "success"}]
    messages = [{"role": "system", "content": "format"}, {"role": "user", "content": "goal"},
                {"role": "user", "content": evidence_slot(sources, receipts)},
                {"role": "assistant", "content": "SELECT wide"},
                {"role": "user", "content": "HEADER\n" + "rows " * 2000 + "\nLAST\n" + receipt_marker("O1", "Q1:O1")}]
    context, _, fallback_ids = evidence_context(messages, 3, 1100, sources, receipts, 2)
    assert fallback_ids == []
    assert slot(context)["O1"]["truncated"] is True
    assert "[Message truncated for context budget;" in context[-1]["content"]
    assert "HEADER" in context[-1]["content"] and "LAST" in context[-1]["content"]
    assert "bounded helper excerpt must not be copied" not in json.dumps(context)


def test_assistant_echo_of_o_marker_does_not_count_as_original_feedback():
    sources = {"O1": {"evidence_id": "O1", "source": "main_observation", "truncated": True,
                      "excerpt": "the retained incomplete public observation"}}
    receipts = [{"evidence_id": "Q1:O1", "stage": "pre_migration", "outcome": "error"}]
    marker = receipt_marker("O1", "Q1:O1")
    messages = [{"role": "system", "content": "format"}, {"role": "user", "content": "goal"},
                {"role": "user", "content": evidence_slot(sources, receipts)},
                {"role": "assistant", "content": "I saw this marker: " + marker},
                {"role": "user", "content": "Recent advice cites O1, whose original exchange was omitted."}]
    context, _, fallback_ids = evidence_context(messages, 3, 1600, sources, receipts, 2)
    assert fallback_ids == ["O1"]
    assert slot(context)["O1"]["excerpt"] == sources["O1"]["excerpt"]
    assert slot(context)["O1"]["truncated"] is True
    assert any(message["role"] == "assistant" and message["content"].endswith(marker) for message in context)


def test_complete_historical_projection_is_never_clipped_to_force_context_fit():
    fact = schema_fact(1, "wide", columns=[{"name": f"long_column_{i}", "type": "TEXT"} for i in range(100)])
    sources = cited_sources({"progress": {"evidence_ids": ["M1"]}}, historical_sources(snapshot(fact)))
    messages = [{"role": "system", "content": "format"}, {"role": "user", "content": "goal"},
                {"role": "user", "content": evidence_slot(sources, [])}]
    with pytest.raises(ValueError, match="context budget"):
        evidence_context(messages, 3, 500, sources, [], 2)
    assert slot(messages)["Q0:O1"]["schema"]["columns"] == fact["evidence"][0]["schema"]["columns"]
