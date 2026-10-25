"""Synthetic checks for the optional database ASK-entry control arm."""

from copy import deepcopy
import hashlib
import json
from types import SimpleNamespace

from scripts.agent_model import ModelReply
from scripts import benchmark_database as database


def plan(**changes):
    value = {
        "protocol_revision": 10,
        "memory_max_facts": 48,
        "memory_max_chars": 8000,
        "helper_max_tokens": 512,
        "response_timeout_seconds": 60,
        "question_wall_seconds": 240,
        "actor_max_calls_per_question": 12,
        "actor_max_tokens": 512,
        "helper_calls_per_question": 6,
        "helper_requests_per_question": 3,
        "helper_steps_per_request": 2,
        "helper_timeout_seconds": 20,
        "helper_max_delivery_chars": 12000,
        "consolidation_calls_per_question": 1,
        "consolidation_max_tokens": 768,
        "consolidation_timeout_seconds": 60,
        "query_budget": 15,
        "semantic_assistance": True,
        "query_guard_arms": [database.ENTRY_CONTROL_ARM],
    }
    value.update(changes)
    return value


def query():
    return SimpleNamespace(
        prompt="Answer using public observations.",
        instance_id="synthetic-question",
        instance_index=0,
        metadata={"gold": "private-gold", "reference_sql": "private-sql"},
    )


class ScriptedModel:
    def __init__(self, actors):
        self.actors = iter(actors)
        self.calls = []
        self.context = {}

    def generate(self, messages, *, role="actor", max_tokens=512, timeout=60):
        item = next(self.actors)
        text = item if isinstance(item, str) else json.dumps(item)
        self.calls.append({"role": role, "messages": deepcopy(messages), "text": text,
                           "usage": {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3},
                           "seconds": 0.1})
        return ModelReply(text, usage=self.calls[-1]["usage"])


def observe(session, action, body, *, terminal=False):
    session.executed_action = deepcopy(action)
    session.executed_metadata = {}
    session.observe(SimpleNamespace(content=body, instance_complete=terminal))


def test_control_and_treatment_have_identical_initial_and_no_ask_inputs(tmp_path):
    requests = {}
    for arm in (database.ENTRY_CONTROL_ARM, *database.ARMS[1:]):
        arm_output = tmp_path / arm
        arm_output.mkdir()
        model = ScriptedModel([
            {"action": "QUERY", "content": "SELECT 1"},
            {"action": "ANSWER", "content": "1"},
        ])
        session = database.DatabaseSession(model, plan(semantic_assistance=False), arm, 0, arm_output)
        first, _ = session.respond(query())
        observe(session, first, "Public synthetic result: 1")
        second, _ = session.respond(query())
        assert second == {"action": "ANSWER", "content": "1"}
        requests[arm] = [call["messages"] for call in model.calls]
        assert session.current["actor_calls"] == 2

    assert requests[database.ENTRY_CONTROL_ARM] == requests["egab_no_experience"]
    assert requests[database.ENTRY_CONTROL_ARM] == requests["egab_experience"]
    first = requests[database.ENTRY_CONTROL_ARM][0]
    assert first[0]["content"] == database.ACTOR_INSTRUCTIONS + "\n" + database.CHAT_ACTIONS


def test_repeated_asks_return_empty_information_without_egab_or_experience(tmp_path):
    ask = {"action": "ASK_EGAB", "content": "What should I inspect?"}
    answer = {"action": "ANSWER", "content": "unknown"}
    model = ScriptedModel([ask, ask, answer])
    session = database.DatabaseSession(model, plan(), database.ENTRY_CONTROL_ARM, 0, tmp_path)

    action, metadata = session.respond(query())

    assert action == answer and metadata == {}
    assert session.current["actor_calls"] == 3
    assert session.current["actions"] == [answer]
    replies = [item["reply"] for item in session.current["consultations"]]
    assert len(replies) == 2
    assert all(set(reply) == {"reply_id", "status", "message", "sources", "delivered_evidence"}
               for reply in replies)
    assert all(reply["status"] == "no_information" for reply in replies)
    assert all(reply["sources"] == [] and reply["delivered_evidence"] == [] for reply in replies)
    assert replies[0]["reply_id"] != replies[1]["reply_id"]
    assert [call["role"] for call in model.calls] == ["actor", "actor", "actor"]
    assert session.collaboration is None and session.helper is None
    assert session.query_guard() is False and session.semantic_assistance() is False
    assert session.current["experience_snapshot"] == {}
    assert session.current["retrieval_diagnostics"] == {}
    assert session.receipts == []
    assert all(item["context"]["queries_executed"] == 0 for item in session.current["consultations"])

    observe(session, answer, "PRIVATE_TERMINAL_FEEDBACK", terminal=True)

    assert session.current is None
    episode = session.episodes[0]
    assert "experience_extraction" not in episode and "host_extraction" not in episode
    assert "consolidation" not in episode and "collaboration_report" not in episode
    assert episode["experience_snapshot"] == {} and episode["retrieval_diagnostics"] == {}
    assert episode["bank_after"]["facts"] == []
    assert "PRIVATE_TERMINAL_FEEDBACK" not in json.dumps(model.calls)


def test_control_does_not_guard_failed_queries_or_spend_native_query_budget(tmp_path):
    repeated = {"action": "QUERY", "content": "SELECT absent FROM visible_table"}
    model = ScriptedModel([repeated, repeated])
    session = database.DatabaseSession(model, plan(), database.ENTRY_CONTROL_ARM, 0, tmp_path)
    first, _ = session.respond(query())
    observe(session, first, "ERROR: no such column: absent")
    second, metadata = session.respond(query())

    assert second == repeated and metadata == {}
    assert session.current["proposal_rejections"] == []
    assert session.current["consultations"] == []
    assert session.collaboration is None


def test_freeze_cli_enables_protocol_ten_control_only_when_requested(tmp_path, monkeypatch, capsys):
    upstream, assets, model_path = (tmp_path / name for name in ("upstream", "assets", "model"))
    upstream.mkdir()
    assets.mkdir()
    model_path.mkdir()
    upstream_data = upstream / "data" / "database_exploration"
    upstream_data.mkdir(parents=True)
    (upstream_data / "schema.json").write_text("{}")
    for name in ("products.db", "products_drifted.db"):
        (assets / name).write_bytes(name.encode())
    manifest = {"dataset_repository": "public/synthetic", "dataset_revision": "fixed",
                "files": [{"name": name, "sha256": hashlib.sha256((assets / name).read_bytes()).hexdigest()}
                          for name in ("products.db", "products_drifted.db")]}
    (assets / "manifest.json").write_text(json.dumps(manifest))
    (model_path / "weights.safetensors").write_bytes(b"synthetic weights")

    def upstream_git(args, **kwargs):
        if args[1] == "rev-parse":
            return database.UPSTREAM_COMMIT
        if args[1] == "status":
            return ""
        if args[1] == "ls-files":
            return b"data/database_exploration/schema.json\0"
        raise AssertionError(args)

    monkeypatch.setattr(database.subprocess, "check_output", upstream_git)
    result = database.main([
        "freeze", "--upstream", str(upstream), "--assets", str(assets),
        "--model-path", str(model_path), "--out", str(tmp_path / "campaign"), "--entry-control",
        "--assistance-mode", "chat",
    ])

    assert result == 0
    frozen = json.loads((tmp_path / "campaign" / "plan.json").read_text())
    assert frozen["protocol_revision"] == 10
    assert frozen["arms"] == [*database.ARMS, database.ENTRY_CONTROL_ARM]
    assert frozen["entry_control"]["enabled"] is True
    assert "shared ASK_EGAB entry prompt" in frozen["entry_control"]["purpose"]
    assert frozen["entry_control"]["system_prompt"].endswith("byte-identical to egab_no_experience and egab_experience")

    default_output = tmp_path / "campaign-default"
    result = database.main([
        "freeze", "--upstream", str(upstream), "--assets", str(assets),
        "--model-path", str(model_path), "--out", str(default_output),
        "--assistance-mode", "chat",
    ])
    assert result == 0
    default_plan = json.loads((default_output / "plan.json").read_text())
    assert default_plan["protocol_revision"] == 9
    assert default_plan["arms"] == list(database.ARMS)
    assert default_plan["entry_control"]["enabled"] is False


def test_analyze_keeps_three_arm_pairs_and_adds_control_result_and_cost_pairs(tmp_path):
    (tmp_path / "run").mkdir()
    arms = [*database.ARMS, database.ENTRY_CONTROL_ARM]
    (tmp_path / "plan.json").write_text(json.dumps({
        "run_indices": [0], "arms": arms, "scope": "public synthetic fixture"}))
    for arm_index, arm in enumerate(arms):
        calls = 40 + arm_index * 3
        roles = {"actor": 40 + arm_index, "helper": arm_index * 2}
        tokens = {"prompt_tokens": calls * 2, "completion_tokens": calls, "total_tokens": calls * 3}
        record = {
            "score": arm_index / 10,
            "metrics": {"correct": arm_index, "total_questions": 40, "total_queries": 20},
            "outcomes": [{"instance_id": f"public-{index}", "instance_index": index,
                          "reward": arm_index / 10, "success": arm_index > 0}
                         for index in range(40)],
            "cost": {"model_calls": calls, "by_role": roles, "tokens": tokens,
                     "usage_complete": True, "generation_seconds": calls / 10},
        }
        (tmp_path / "run" / f"{arm}--run-0--result.json").write_text(json.dumps(record))

    analysis = database.analyze(tmp_path)

    assert len(analysis["rows"]) == 4
    assert len(analysis["comparisons"]) == 5
    assert [(row.get("comparison"), row["test"], row["control"])
            for row in analysis["comparisons"][2:]] == [
                ("control_vs_baseline", database.ENTRY_CONTROL_ARM, "baseline"),
                ("B_vs_control", "egab_no_experience", database.ENTRY_CONTROL_ARM),
                ("C_vs_control", "egab_experience", database.ENTRY_CONTROL_ARM),
            ]
    comparison = analysis["comparisons"][2]
    assert len(comparison["paired"]) == 40
    assert comparison["cost"]["delta"]["model_calls"] == 9
    assert comparison["cost"]["delta"]["by_role"] == {"actor": 3, "helper": 6}
    assert comparison["cost"]["delta"]["tokens"]["total_tokens"] == 27
