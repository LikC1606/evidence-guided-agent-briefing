"""The database adapter must preserve actor authority and experience controls."""

from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.agent_model import ModelReply
from scripts.benchmark_database import (DatabaseSession, ModelRequestError, actor_context, analyze, native_task_with_receipts,
                                        historical_sources, parse_database_action, public_query, summarize_calls,
                                        worker_command, run)

SCHEMA_RESULT = "Query result (1/15 queries used, 14 remaining):\ncid | name | type | notnull | dflt_value | pk\n----+------+------\n0 | value | TEXT | 0 | NULL | 0"


class Model:
    def __init__(self):
        self.calls = []
        self.context = {}
        self.invalid = False

    def generate(self, messages, *, role="actor", max_tokens=512, timeout=60):
        observed = any(m["role"] == "user" and m["content"].startswith("Query result (") for m in messages)
        text = {
            "actor": json.dumps({"action": "ANSWER", "content": "sample"} if observed else
                                {"action": "QUERY", "content": "PRAGMA table_info(public_table)"}),
            "helper": json.dumps({"tool": "respond_to_main_agent", "arguments": {
                "kind": "suggestion", "message": "Inspect public_table before computing a new answer."}}),
            "consolidation": json.dumps({"facts": [{"claim": "public_table has column value of type TEXT.",
                "evidence_ids": [f"Q{self.context['question_index']}:O1"], "replaces": []}]}),
        }[role]
        if role == "actor" and self.invalid:
            text = "not JSON"
        self.calls.append({**deepcopy(self.context), "role": role, "messages": deepcopy(messages),
                           "text": text, "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
                           "seconds": 0.1})
        return ModelReply(text, usage=self.calls[-1]["usage"])


@pytest.fixture
def plan():
    return {"memory_max_facts": 48, "memory_max_chars": 6000, "helper_max_tokens": 512,
            "response_timeout_seconds": 60, "question_wall_seconds": 240,
            "actor_max_calls_per_question": 3, "actor_max_tokens": 512,
            "consolidation_max_tokens": 768, "consolidation_timeout_seconds": 60}


def query(index, prompt="Find a value from public_table"):
    return SimpleNamespace(prompt=prompt, instance_id=f"question-{index}", instance_index=index,
                           metadata={"db_path": "/private/evaluator.db", "gold": "secret-gold",
                                     "reference_sql": "secret-reference-sql"},
                           feedback=SimpleNamespace(content="secret-old-feedback"))


def finish(session, q):
    action, metadata = session.respond(q)
    assert not metadata
    # This hook represents the action as received by the native task.
    session.executed_action = action
    session.observe(SimpleNamespace(content=SCHEMA_RESULT, instance_complete=False))
    answer, metadata = session.respond(q)
    assert answer["action"] == "ANSWER" and not metadata
    session.executed_action = answer
    session.observe(SimpleNamespace(content="Your final answer was checked. The answer was sample.", instance_complete=True))


@pytest.mark.parametrize("arm,retains", [("egab_no_experience", False), ("egab_experience", True)])
def test_same_helper_and_consolidation_calls_but_only_c_retains_experience(tmp_path, plan, arm, retains):
    model = Model()
    session = DatabaseSession(model, plan, arm, 0, tmp_path)
    finish(session, query(0))
    assert session.current is None and session.messages == []
    session.respond(query(1))
    snapshot = session.current["experience_snapshot"]
    encoded = json.dumps(snapshot)
    assert ("TEXT" in encoded) is retains
    assert [c["role"] for c in model.calls] == ["helper", "actor", "actor", "consolidation", "helper", "actor"]
    # No gold, reference SQL, filesystem path or native feedback crosses the projection.
    requests = json.dumps(model.calls)
    for hidden in ("secret-gold", "secret-reference-sql", "/private/evaluator.db", "secret-old-feedback"):
        assert hidden not in requests
    if retains:
        assert "Q0:O1" in encoded


def test_baseline_has_no_helper_no_bank_and_fresh_actor_each_question(tmp_path, plan):
    model = Model()
    session = DatabaseSession(model, plan, "baseline", 0, tmp_path)
    finish(session, query(0, "old private-to-this-episode question"))
    session.respond(query(1, "new question"))
    assert [c["role"] for c in model.calls] == ["actor", "actor", "actor"]
    assert "old private-to-this-episode" not in json.dumps(model.calls[-1]["messages"])
    assert "prior_experience" not in json.dumps(model.calls[-1]["messages"])


def test_stage_switch_requires_public_notice_and_keeps_old_rules_stale(tmp_path, plan):
    model = Model()
    session = DatabaseSession(model, plan, "egab_experience", 0, tmp_path)
    finish(session, query(0))
    session.respond(query(20, "NOTICE: The live database schema or contents may have changed\nFind a new public_table value"))
    assert session.stage == "post_migration"
    snapshot = session.current["experience_snapshot"]
    assert "stale" in json.dumps(snapshot) and "pre_migration" in json.dumps(snapshot)
    # The host hasn't injected any new database rules at the stage boundary.
    assert "prc_v2" not in json.dumps(model.calls[-1]["messages"])


def test_invalid_outputs_spend_calls_and_eventually_use_native_timeout_action(tmp_path, plan):
    model = Model()
    model.invalid = True
    session = DatabaseSession(model, plan, "baseline", 0, tmp_path)
    action, metadata = session.respond(query(0))
    assert action == {"action": "ANSWER", "content": ""}
    assert metadata == {"latency_timeout": True}
    assert len(model.calls) == 3 and len(session.current["validation_errors"]) == 3


def test_late_valid_proposal_is_discarded_before_task_execution(tmp_path, plan, monkeypatch):
    from scripts import benchmark_database as adapter
    now = [0.0]
    monkeypatch.setattr(adapter.time, "monotonic", lambda: now[0])
    class SlowModel(Model):
        def generate(self, *args, **kwargs):
            reply = super().generate(*args, **kwargs)
            now[0] += 59
            return reply
    session = DatabaseSession(SlowModel(), plan, "baseline", 0, tmp_path)
    action, metadata = session.respond(query(0))
    assert action == {"action": "ANSWER", "content": ""}
    assert metadata == {"latency_timeout": True}
    assert session.current["host_limit"] == "late_model_response"
    assert len(session.current["discarded_proposals"]) == 1
    assert session.current["actions"] == [action]


@pytest.mark.parametrize("reason", ["ContextLimitError", "RequestTimeoutError", "timeout"])
def test_consolidation_limit_does_not_lose_completed_question(tmp_path, plan, reason):
    class LimitedModel(Model):
        def generate(self, *args, **kwargs):
            reply = super().generate(*args, **kwargs)
            if kwargs.get("role") == "consolidation":
                raise ModelRequestError(reason)
            return reply
    model = LimitedModel()
    session = DatabaseSession(model, plan, "egab_experience", 0, tmp_path)
    finish(session, query(0))
    assert session.episodes[0]["consolidation"]["errors"] == [reason]
    facts = session.episodes[0]["bank_after"]["facts"]
    assert facts and all(fact["knowledge"]["kind"] == "table_schema" for fact in facts)
    assert session.episodes[0]["host_extraction"]["added_count"] == 1
    assert (tmp_path / "egab_experience--run-0--q-00.json").is_file()
    session.respond(query(1))
    assert [call["role"] for call in model.calls].count("consolidation") == 1


def test_run_requires_execution_from_frozen_source(tmp_path):
    with pytest.raises(ValueError, match="frozen campaign/source"):
        run(tmp_path, image="unused", runtime=tmp_path, gpu="unused")


def test_receipts_record_native_timeout_override_not_unexecuted_proposal(tmp_path, plan):
    model = Model()
    session = DatabaseSession(model, plan, "baseline", 0, tmp_path)
    proposed, _ = session.respond(query(0))
    assert proposed["action"] == "QUERY"
    session.executed_action = {"action": "ANSWER", "content": ""}
    session.observe(SimpleNamespace(content="TIMED OUT", instance_complete=True))
    receipt = session.episodes[0]["receipts"][0]
    assert receipt["action"] == {"action": "ANSWER", "content": ""}
    assert session.episodes[0]["actions"][0]["action"] == "QUERY"


def test_native_task_hook_delegates_scoring_and_records_actual_action():
    response = SimpleNamespace(action=SimpleNamespace(model_dump=lambda: {"action": "ANSWER", "content": ""}))
    class NativeTask:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def step(self, actual):
            assert actual is response
            return "unaltered native score"
    session = SimpleNamespace(executed_action=None)
    task = native_task_with_receipts(session, SimpleNamespace(DatabaseExploration=NativeTask), schedule="default")
    assert task.step(response) == "unaltered native score"
    assert session.executed_action == {"action": "ANSWER", "content": ""}
    assert task.kwargs == {"schedule": "default"}


@pytest.mark.parametrize("text", [
    '{"action":"QUERY","content":"SELECT 1","content":"SELECT 2"}',
    '{"action":"QUERY","content":"SELECT 1","gold":3}',
    '{"action":"DROP","content":"DROP TABLE test"}',
    '{"action":"ANSWER","content":42}',
    '{"action":"ANSWER","content":""}',
    '{"action":"ANSWER","content":NaN}',
    'prefix {"action":"ANSWER","content":"1"}',
])
def test_malformed_actions_cannot_bypass_the_native_interface(text):
    with pytest.raises((ValueError, TypeError)):
        parse_database_action(text)


def test_public_projection_omits_entire_private_metadata_and_feedback():
    assert public_query(query(3)) == {"prompt": "Find a value from public_table",
                                      "question_id": "question-3", "question_index": 3}


def test_worker_mounts_only_weights_runtime_and_generic_worker(tmp_path):
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    campaign = tmp_path / "campaign"
    plan = {"model_path": str(tmp_path / "model"), "model": "local-model", "context_tokens": 24576}
    command = worker_command(campaign, plan, image="sha256:pinned", runtime=runtime, gpu="GPU-test")
    mounts = [command[i + 1] for i, value in enumerate(command) if value == "-v"]
    assert len(mounts) == 3 and all(m.endswith(":ro") for m in mounts)
    assert not any("upstream" in m or "assets" in m or m.endswith(f"{campaign}:ro") for m in mounts)
    assert command[command.index("--network") + 1] == "none"


def test_cost_marks_missing_usage_incomplete_instead_of_reporting_zero():
    cost = summarize_calls([{"role": "actor", "usage": {"total_tokens": 12}, "seconds": 2},
                            {"role": "helper", "seconds": 1}])
    assert cost["model_calls"] == 2 and cost["by_role"] == {"actor": 1, "helper": 1}
    assert cost["tokens"]["total_tokens"] == 12 and not cost["usage_complete"]
    assert cost["gpu_cost_usd"] is None


def test_context_budget_preserves_goal_advice_and_whole_latest_receipts():
    prefix = [{"role": "system", "content": "format"}, {"role": "user", "content": "original goal"},
              {"role": "user", "content": "optional advice"}]
    older = [{"role": "assistant", "content": "old query"}, {"role": "user", "content": "old result " * 500}]
    latest = [{"role": "assistant", "content": "latest query"}, {"role": "user", "content": "latest result"}]
    context, omitted = actor_context(prefix + older + latest, 3, 500)
    assert omitted == 2 and context[:3] == prefix and context[-2:] == latest
    assert "2 older messages omitted" in context[3]["content"]
    assert len(json.dumps(context)) <= 500


def test_analyze_requires_identical_question_order(tmp_path):
    (tmp_path / "run").mkdir()
    (tmp_path / "plan.json").write_text(json.dumps({"run_indices": [0], "arms": ["baseline", "egab_no_experience", "egab_experience"],
                                                   "scope": "synthetic"}))
    for arm in ("baseline", "egab_no_experience", "egab_experience"):
        result = {"score": 0, "metrics": {"correct": 0, "total_questions": 40, "total_queries": 0},
                  "outcomes": [{"instance_id": f"q{i}", "instance_index": i, "reward": 0, "success": False}
                               for i in range(40)], "cost": {}}
        if arm == "egab_experience":
            result["outcomes"][0]["instance_id"] = "wrong-question"
        (tmp_path / "run" / f"{arm}--run-0--result.json").write_text(json.dumps(result))
    with pytest.raises(ValueError, match="order differs"):
        analyze(tmp_path)


class InteractiveModel(Model):
    def __init__(self, actions, *, repair_first_citation=False, bad_advice=False):
        super().__init__()
        self.actions = iter(actions)
        self.helper_count = 0
        self.repair_first_citation = repair_first_citation
        self.bad_advice = bad_advice

    def generate(self, messages, *, role="actor", max_tokens=512, timeout=60):
        if role == "actor":
            payload = next(self.actions)
        elif role == "helper":
            self.helper_count += 1
            cited = (["Q999:O99"] if self.repair_first_citation and self.helper_count == 1 else
                     ["O1"] if "[O1]" in messages[1]["content"] else [])
            payload = {"tool": "respond_to_main_agent", "arguments": {
                "kind": "suggestion", "message": ("Try ```sql\nSELECT name FROM inventory_x\n```"
                    if self.bad_advice else "Inspect the actual inventory_x columns before computing the answer."),
                "progress": {"completed": "An error was observed." if cited else "",
                             "remaining": "Verify schema and compute the value.", "evidence_ids": cited}}}
        else:
            payload = {"facts": []}
        text = json.dumps(payload)
        self.calls.append({**deepcopy(self.context), "role": role, "messages": deepcopy(messages),
                           "text": text, "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
                           "seconds": 0.1})
        return ModelReply(text, usage=self.calls[-1]["usage"])


@pytest.mark.parametrize("arm", ["egab_no_experience", "egab_experience"])
def test_failed_sql_cannot_be_reexecuted_by_changing_only_limit(tmp_path, plan, arm):
    plan["actor_max_calls_per_question"] = 8
    model = InteractiveModel([
        {"action": "QUERY", "content": "SELECT name FROM inventory_x"},
        {"action": "QUERY", "content": "SELECT name FROM inventory_x LIMIT 1"},
        {"action": "QUERY", "content": "PRAGMA table_info(inventory_x)"},
    ])
    session = DatabaseSession(model, plan, arm, 0, tmp_path)
    first, _ = session.respond(query(0))
    session.executed_action = first
    session.observe(SimpleNamespace(content="Query result (1/15):\nERROR: no such column: name", instance_complete=False))
    second, metadata = session.respond(query(0))
    assert second == {"action": "QUERY", "content": "PRAGMA table_info(inventory_x)"} and not metadata
    assert len(session.receipts) == 1
    assert len(session.current["proposal_rejections"]) == 1
    assert len(session.current["actions"]) == 2
    if arm != "baseline":
        assert not session.collaboration.closed
        feedback = session.current["consultations"][1]
        assert feedback["trigger"] == "sql_error" and feedback["receipt_count"] == 1
        assert feedback["reply"]["evidence"][0]["source"] == "main_observation"
        assert feedback["actor_evidence_ids"] == ["O1"]
        actor_input = [call for call in model.calls if call["role"] == "actor"][-1]["messages"]
        assert any("no such column: name" in message["content"] and
                   "[Current execution receipt O1;" in message["content"] for message in actor_input)
        assert "[O1]" in json.dumps([c["messages"] for c in model.calls if c["role"] == "helper"])
        assert all(c["trigger"] in {"initial", "sql_error", "repeated_query"}
                   for c in session.current["consultations"])


def test_original_baseline_proposals_receive_no_egab_filtering(tmp_path, plan):
    actions = [{"action": "QUERY", "content": "SELECT name FROM inventory_x"},
               {"action": "QUERY", "content": "SELECT name FROM inventory_x LIMIT 1"}]
    model = InteractiveModel(actions)
    session = DatabaseSession(model, plan, "baseline", 0, tmp_path)
    first, _ = session.respond(query(0))
    session.executed_action = first
    session.observe(SimpleNamespace(content="Query result (1/15):\nERROR: no such column: name", instance_complete=False))
    second, metadata = session.respond(query(0))
    assert [first, second] == actions and metadata == {}
    assert session.current["proposal_rejections"] == []
    assert session.current["consultations"] == []
    assert session.collaboration is None
    assert [call["role"] for call in model.calls] == ["actor", "actor"]
    assert all("SELECT name, sql FROM sqlite_master" not in call["messages"][0]["content"]
               for call in model.calls)


def test_initial_helper_repairs_unknown_citation_and_remains_open_for_feedback(tmp_path, plan):
    model = InteractiveModel([{"action": "QUERY", "content": "PRAGMA table_info(inventory_x)"}],
                             repair_first_citation=True)
    session = DatabaseSession(model, plan, "egab_experience", 0, tmp_path)
    session.respond(query(0))
    assert session.current["consultation"]["status"] == "ok"
    assert session.current["consultation"]["cost"]["model_calls"] == 2
    assert model.helper_count == 2 and not session.collaboration.closed


def test_current_failed_sql_is_not_delivered_as_positive_helper_advice(tmp_path, plan):
    model = InteractiveModel([
        {"action": "QUERY", "content": "SELECT name FROM inventory_x"},
        {"action": "QUERY", "content": "PRAGMA table_info(inventory_x)"},
    ], bad_advice=True)
    session = DatabaseSession(model, plan, "egab_no_experience", 0, tmp_path)
    first, _ = session.respond(query(0))
    session.executed_action = first
    session.observe(SimpleNamespace(content="ERROR: no such column: name", instance_complete=False))
    session.respond(query(0))
    feedback = session.current["consultations"][1]
    assert feedback["reply"]["status"] == "contradicted_advice"
    assert "Try ```sql" not in feedback["actor_advice"]


def test_previous_failed_sql_is_neither_positive_advice_nor_reexecuted_from_memory(tmp_path, plan):
    plan["actor_max_calls_per_question"] = 8
    model = InteractiveModel([
        {"action": "QUERY", "content": "SELECT name FROM inventory_x LIMIT 1"},
        {"action": "QUERY", "content": "PRAGMA table_info(inventory_x)"},
    ], bad_advice=True)
    session = DatabaseSession(model, plan, "egab_experience", 0, tmp_path)
    session.bank.observe_receipts([{"evidence_id": "Q0:O1", "question_index": 0, "stage": "pre_migration",
        "action": {"action": "QUERY", "content": "SELECT name FROM inventory_x"},
        "observation": "ERROR: no such column: name"}], question_index=0, stage="pre_migration")
    action, metadata = session.respond(query(1, "Find a count in inventory_x"))
    assert action["content"] == "PRAGMA table_info(inventory_x)" and not metadata
    assert len(session.current["proposal_rejections"]) == 1 and session.receipts == []
    assert session.current["consultation"]["status"] == "contradicted_advice"
    assert "SELECT name FROM inventory_x" not in json.dumps(session.current["experience_snapshot"])
    assert session.current["experience_snapshot"]["facts"][0]["evidence"][0]["outcome"] == "error"


def test_stale_failed_sql_does_not_veto_new_stage_operations(tmp_path, plan):
    model = InteractiveModel([{"action": "QUERY", "content": "SELECT name FROM inventory_x"}])
    session = DatabaseSession(model, plan, "egab_experience", 0, tmp_path)
    session.bank.observe_receipts([{"evidence_id": "Q0:O1", "question_index": 0, "stage": "pre_migration",
        "action": {"action": "QUERY", "content": "SELECT name FROM inventory_x"},
        "observation": "ERROR: no such column: name"}], question_index=0, stage="pre_migration")
    action, metadata = session.respond(query(20, "NOTICE: The live database schema or contents may have changed\nFind inventory_x name"))
    assert action["content"] == "SELECT name FROM inventory_x" and not metadata
    assert session.current["proposal_rejections"] == []
    assert session.current["experience_snapshot"]["facts"] == []
    assert session.current["experience_snapshot"]["stale_facts"]


def test_helper_infrastructure_error_is_not_silently_treated_as_advice(tmp_path, plan):
    class BrokenHelper(Model):
        def generate(self, messages, **kwargs):
            if kwargs.get("role") == "helper":
                raise ModelRequestError("WorkerProcessFailure")
            return super().generate(messages, **kwargs)
    session = DatabaseSession(BrokenHelper(), plan, "egab_no_experience", 0, tmp_path)
    with pytest.raises(ModelRequestError, match="WorkerProcessFailure"):
        session.respond(query(0))


def test_terminal_feedback_and_answer_rows_do_not_reach_consolidator(tmp_path, plan):
    model = Model()
    session = DatabaseSession(model, plan, "egab_experience", 0, tmp_path)
    action, _ = session.respond(query(0))
    session.executed_action = action
    session.observe(SimpleNamespace(content=SCHEMA_RESULT, instance_complete=False))
    action, _ = session.respond(query(0))
    session.executed_action = action
    session.observe(SimpleNamespace(content="ANSWER secret-final-answer-marker", instance_complete=True))
    consolidation = next(c for c in model.calls if c["role"] == "consolidation")
    assert "secret-final-answer-marker" not in json.dumps(consolidation["messages"])
    assert "secret-final-answer-marker" not in json.dumps(session.episodes[0]["bank_after"])
    assert session.episodes[0]["collaboration_report"]["closed"]
    assert session.episodes[0]["collaboration_report"]["requests"] == 1


def test_host_extraction_retains_schema_without_a_redundant_model_rewrite(tmp_path, plan):
    plan["consolidation_calls_per_question"] = 0
    model = Model()
    session = DatabaseSession(model, plan, "egab_experience", 0, tmp_path)
    finish(session, query(0))
    episode = session.episodes[0]
    assert [call["role"] for call in model.calls] == ["helper", "actor", "actor"]
    assert episode["consolidation"] == {"status": "host_extraction_only", "model_calls": 0}
    assert episode["host_extraction"]["added_count"] == 1
    session.respond(query(1))
    assert "public_table" in json.dumps(session.current["experience_snapshot"])


def test_historical_source_registration_preserves_negative_and_stale_semantics():
    fact = {"id": "M1", "claim": "inventory_x lacks column name", "stage": "old", "status": "stale",
            "question_index": 0, "evidence": [{"evidence_id": "Q0:O1", "outcome": "error",
                "error_kind": "missing_column", "missing_identifier": "name", "tables": ["inventory_x"]}]}
    sources = historical_sources({"facts": [], "stale_facts": [fact]})
    assert sources["M1"]["status"] == sources["Q0:O1"]["status"] == "stale"
    assert sources["Q0:O1"]["outcome"] == "error"
    assert sources["Q0:O1"]["semantically_verified"] is False
    assert not any(key.startswith("O") for key in sources)


def test_one_catalog_citation_preserves_every_retrieved_table_projection():
    facts = [{"id": f"M{index}", "claim": f"Observed {table}", "stage": "pre", "status": "current",
              "question_index": 0, "evidence": [{"evidence_id": "Q0:O1", "outcome": "success",
                   "tables": [table], "schema": {"kind": "table_schema", "table": table,
                                               "columns": [{"name": "id", "type": "INTEGER"}]}}]}
             for index, table in enumerate(("inventory_a", "inventory_b", "inventory_c"), 1)]
    sources = historical_sources({"facts": facts})
    projections = sources["Q0:O1"]["projections"]
    assert [entry["schema"]["table"] for entry in projections] == ["inventory_a", "inventory_b", "inventory_c"]
    assert "evidence" not in sources["M1"]
    assert sources["M1"]["evidence_ids"] == ["Q0:O1"]


def test_context_keeps_feedback_and_followup_advice_together():
    prefix = [{"role": "system", "content": "format"}, {"role": "user", "content": "goal"}]
    old = [{"role": "assistant", "content": "old query"}, {"role": "user", "content": "old result" * 500}]
    newest = [{"role": "assistant", "content": "new query"}, {"role": "user", "content": "SQL error"},
              {"role": "user", "content": "EGAB followup cites that error"}]
    result, omitted = actor_context(prefix + old + newest, 2, 600)
    assert result[-3:] == newest and omitted == len(old)


def test_single_wide_receipt_is_explicitly_truncated_without_mutating_host_history():
    prefix = [{"role": "system", "content": "format"}, {"role": "user", "content": "original goal"}]
    history = prefix + [{"role": "assistant", "content": "SELECT public data"},
                        {"role": "user", "content": "header\n" + "wide row\"\n" * 20000 + "\nlast row"}]
    original = deepcopy(history)
    result, omitted = actor_context(history, 2, 2000)
    assert len(json.dumps(result, ensure_ascii=False)) <= 2000 and omitted == 0
    assert result[:2] == prefix and result[-2]["content"] == "SELECT public data"
    assert "truncated" in result[-1]["content"] and "header" in result[-1]["content"]
    assert result[-1]["content"].endswith("last row")
    assert history == original


def test_oversized_goal_fails_closed_before_generating_sql(tmp_path, plan):
    plan["actor_history_chars"] = 500
    model = Model()
    session = DatabaseSession(model, plan, "baseline", 0, tmp_path)
    action, metadata = session.respond(query(0, "required task detail " * 1000))
    assert action == {"action": "ANSWER", "content": ""} and metadata == {"latency_timeout": True}
    assert session.current["host_limit"] == "actor_context_limit" and model.calls == []
