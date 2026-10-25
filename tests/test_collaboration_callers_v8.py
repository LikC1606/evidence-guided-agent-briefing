"""Two native caller adapters share explicit chat and passive public evidence."""

from copy import deepcopy
import json
from types import SimpleNamespace
import time

import pytest

from scripts.agent_model import ModelReply
from scripts.benchmark_database import (
    ACTOR_INSTRUCTIONS, CHAT_ACTIONS, DatabaseSession, SOURCE_FILES as DATABASE_SOURCES,
)
from scripts.benchmark_alfworld import (
    CHAT_TAIL, ChatActor, BenchmarkLimit, SOURCE_FILES as ALFWORLD_SOURCES,
    observed_environment,
)
from scripts.collaboration_agent import CollaborationConfig, EGAB


PUBLIC_REPLY_FIELDS = {"reply_id", "status", "message", "sources", "delivered_evidence"}
CHAT_PROJECTION_MARK = ("EGAB CHAT SO FAR (optional, unverified advice; "
                        "the public transcript is the evidence):\n")


def latest_chat_reply(prompt):
    """The newest projected reply, parsed from the prompt's tail instruction."""
    assert CHAT_PROJECTION_MARK in prompt
    rendered = prompt.split(CHAT_PROJECTION_MARK, 1)[1].splitlines()[0]
    return json.loads(rendered)["recent"][-1]["reply"]


def information(*ids):
    return {"tool": "respond_to_main_agent", "arguments": {
        "message": "The public receipt supports this narrow finding.", "sources": list(ids)}}


def need_observation():
    return {"tool": "respond_to_main_agent", "arguments": {
        "message": "Please inspect the current public state if useful.", "sources": []}}


def plan(**changes):
    value = {"protocol_revision": 8, "memory_max_facts": 48, "memory_max_chars": 8000,
             "helper_max_tokens": 512, "response_timeout_seconds": 60,
             "question_wall_seconds": 240, "actor_max_calls_per_question": 12,
             "actor_max_tokens": 512, "helper_calls_per_question": 6,
             "helper_requests_per_question": 3, "helper_steps_per_request": 2,
             "helper_timeout_seconds": 20, "helper_max_delivery_chars": 12000,
             "consolidation_calls_per_question": 0, "query_budget": 15,
             "semantic_assistance": False, "query_guard_arms": [],
             # Even legacy trigger configuration must not turn chat into auto-help.
             "helper_feedback_triggers": ["sql_error", "empty_result", "repeated_query"]}
    value.update(changes)
    return value


def query():
    return SimpleNamespace(prompt="Inspect the visible state and answer.", instance_id="public-task", instance_index=0,
                           metadata={"private_reference": "PRIVATE_REFERENCE"})


class ScriptedModel:
    def __init__(self, actors=(), helpers=()):
        self.actors, self.helpers = iter(actors), iter(helpers)
        self.calls, self.context = [], {}
        self.requests = []

    def generate(self, messages, *, role="helper", max_tokens=512, timeout=60):
        item = next(self.actors if role == "actor" else self.helpers)
        self.requests.append(deepcopy(messages))
        if isinstance(item, Exception):
            raise item
        record = {"call_id": len(self.calls) + 1, "role": role, "status": "completed",
                  "messages": deepcopy(messages), "seconds": 0,
                  "usage": {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3}}
        self.calls.append(record)
        return ModelReply(item if isinstance(item, str) else json.dumps(item), usage=record["usage"])


class Generation:
    def __init__(self, *outputs):
        self.outputs, self.prompts, self.calls = iter(outputs), [], []
        self.limit_reason = None

    def __call__(self, prompt, **kwargs):
        self.prompts.append(prompt)
        self.calls.append({"role": "actor", "status": "completed"})
        return next(self.outputs)


class DatabaseCaller:
    def __init__(self, root, actors, helpers=(), **changes):
        self.model = ScriptedModel(actors, helpers)
        self.host = DatabaseSession(self.model, plan(**changes), "egab_no_experience", 0, root)

    @property
    def session(self):
        return self.host.collaboration

    def complete(self):
        return self.host.respond(query())[0]

    def observe(self, action, body, *, terminal=False):
        self.host.executed_action, self.host.executed_metadata = action, {}
        self.host.observe(SimpleNamespace(content=body, instance_complete=terminal))

    @property
    def helper_calls(self):
        return [call for call in self.model.calls if call["role"] == "helper"]

    @property
    def actor_input(self):
        return next(call["messages"] for call in reversed(self.model.calls) if call["role"] == "actor")

    @property
    def delivered(self):
        return self.host.current["consultations"][-1]["reply"]


class HouseholdCaller:
    def __init__(self, root, actors, helpers=(), **changes):
        self.model = ScriptedModel(helpers=helpers)
        self.session = EGAB(self.model, config=CollaborationConfig(
            max_steps=changes.get("helper_steps_per_request", 2),
            max_requests=changes.get("helper_requests_per_question", 3),
            max_delivery_chars=changes.get("helper_max_delivery_chars", 12000))).start(
                "Inspect the visible state and answer.", environment_id="alfworld-public-v1",
                deadline=time.monotonic() + 240)
        self.generation = Generation(*actors)
        self.host = ChatActor(self.generation, self.session, max_actor_calls=12)

    def complete(self):
        return self.host.complete("NATIVE TASK TRANSCRIPT\n>")

    def observe(self, action, body, *, terminal=False):
        # The native wrapper emits only actual public action/observation fields.
        self.session.observe(action=action, observation=body)

    @property
    def helper_calls(self):
        return self.model.calls

    @property
    def actor_input(self):
        return self.generation.prompts[-1]

    @property
    def delivered(self):
        return self.host.exchanges[-1]["reply"]


@pytest.fixture(params=["database", "household"])
def caller(request, tmp_path):
    cls = DatabaseCaller if request.param == "database" else HouseholdCaller
    if request.param == "database":
        chat = lambda text: {"action": "ASK_EGAB", "content": text}
        action = {"action": "QUERY", "content": "SELECT visible FROM inventory"}
        final = {"action": "ANSWER", "content": "visible"}
    else:
        chat = lambda text: "ask_egab: " + text
        action, final = "look around", "think: I will decide from the observation."
    return cls, chat, action, final


def test_explicit_callers_advertise_chat_on_first_turn_without_invoking_helper(caller, tmp_path):
    cls, _, action, _ = caller
    host = cls(tmp_path, [action, action])
    assert host.complete() == action
    initial_input = json.dumps(host.actor_input)
    assert "ASK_EGAB" in initial_input or "ask_egab:" in initial_input
    assert not host.helper_calls
    host.observe(action, "Query result:\nERROR: no such column: absent")
    assert host.complete() == action
    assert not host.helper_calls  # An error and a repeated action do not consult.
    assert host.session.report()["requests"] == 0
    if isinstance(host, DatabaseCaller):
        assert host.host.evidence_slot_index is None
        assert not host.host.actor_sources and not host.host.pending_feedback
        assert host.actor_input[0]["content"] == ACTOR_INSTRUCTIONS + "\n" + CHAT_ACTIONS
    else:
        # The notice sits at the continuation point, after the untouched native
        # transcript, so it never precedes the public demonstrations.
        prompt = host.generation.prompts[0]
        assert prompt.startswith("NATIVE TASK TRANSCRIPT\n")
        assert prompt.count("OPTIONAL COLLABORATION TOOL:") == 1
        assert prompt.endswith(
            CHAT_TAIL.format(requests="unlimited") + "\n>")
        assert not prompt.startswith(CHAT_TAIL.split("\n")[0])


def test_explicit_chat_continues_after_passive_observation_without_link_ids(caller, tmp_path):
    cls, chat, action, final = caller
    host = cls(tmp_path, [chat("What remains unknown?"), action, chat("Please discuss the new observation."), final],
               [need_observation(), information("O1")])
    assert host.complete() == action
    assert len(host.helper_calls) == 1
    assert set(host.delivered) == PUBLIC_REPLY_FIELDS
    assert host.delivered["status"] == "ok" and host.delivered["sources"] == []
    assert host.session.pending_request is None
    public_body = "PUBLIC_OBSERVATION: the visible count is 12."
    host.observe(action, public_body)
    assert len(host.helper_calls) == 1  # Passive record, never auto-resume.
    assert host.complete() == final
    assert len(host.helper_calls) == 2
    second_helper = json.dumps(host.helper_calls[-1]["messages"])
    assert public_body in second_helper and "new_public_receipt_ids" in second_helper
    assert set(host.delivered) == PUBLIC_REPLY_FIELDS
    assert host.delivered["status"] == "ok" and host.delivered["sources"] == ["O1"]
    assert public_body in json.dumps(host.delivered["delivered_evidence"])
    assert json.dumps(host.delivered).count(public_body) == 1
    assert public_body in json.dumps(host.actor_input)
    assert len(json.dumps(host.delivered, ensure_ascii=False)) <= 12000
    assert not any(job.get("semantically_verified") is True for job in host.session.report()["jobs"])
    assert all(not job["observation_requests"] for job in host.session.report()["jobs"])
    assert host.session.pending_request is None and host.session.pending_question is None
    if isinstance(host, DatabaseCaller):
        assert set(action) == {"action", "content"}
        assert "response_to" not in host.host.receipts[0]
        assert host.host.pending_feedback is None and host.host.evidence_slot_index is None
        assert host.host.current["consultations"][-1]["actor_evidence_ids"] == ["O1"]


def test_selected_evidence_over_budget_is_not_delivered_as_a_truncated_reply(caller, tmp_path):
    cls, chat, action, final = caller
    host = cls(tmp_path, [action, chat("Interpret the receipt."), final], [information("O1")],
               helper_max_delivery_chars=2048, helper_steps_per_request=1)
    assert host.complete() == action
    host.observe(action, "PUBLIC_LARGE_BODY " * 1200)
    assert host.complete() == final
    assert set(host.delivered) == PUBLIC_REPLY_FIELDS
    assert host.delivered["status"] == "delivery_limit"
    assert host.delivered["delivered_evidence"] == []
    assert "narrow finding" not in host.delivered["message"]
    assert len(json.dumps(host.delivered, ensure_ascii=False)) <= 2048


def test_database_actor_can_pass_a_candidate_query_to_chat(tmp_path):
    candidate = {"action": "QUERY", "content": "SELECT 1"}
    host = DatabaseCaller(tmp_path, [
        {"action": "ASK_EGAB", "content": "Review this proposal.", "candidate": candidate},
        {"action": "ANSWER", "content": "unresolved"},
    ], [information()])
    assert host.complete() == {"action": "ANSWER", "content": "unresolved"}
    assert len(host.helper_calls) == 1
    assert host.host.current["consultations"][0]["candidate"] == candidate
    assert host.host.current["validation_errors"] == []


def test_household_ordinary_thoughts_and_actions_have_no_post_help_retry_policy(tmp_path):
    host = HouseholdCaller(tmp_path, ["ask_egab: help", "think: Still deciding.", "MOVE book 1 to desk 1"],
                           [information()])
    assert host.complete() == "think: Still deciding."
    assert len(host.generation.calls) == 2
    assert host.complete() == "MOVE book 1 to desk 1"
    assert len(host.helper_calls) == 1
    assert all("Output exactly one concrete environment command" not in prompt for prompt in host.generation.prompts)


def test_database_rejects_legacy_response_field_before_native_execution(tmp_path):
    host = DatabaseCaller(tmp_path, [{"action": "QUERY", "content": "SELECT 1", "response_to": "old-id"},
                                     {"action": "ANSWER", "content": "unresolved"}])
    assert host.complete() == {"action": "ANSWER", "content": "unresolved"}
    assert host.host.current["validation_errors"] and not host.helper_calls
    assert host.host.current["actions"] == [{"action": "ANSWER", "content": "unresolved"}]


def test_database_terminal_body_is_excluded_from_chat_and_retained_evidence(tmp_path):
    host = DatabaseCaller(tmp_path, [{"action": "ASK_EGAB", "content": "What is unknown?"},
                                     {"action": "ANSWER", "content": "unresolved"}], [need_observation()])
    action = host.complete()
    session = host.session
    host.observe(action, "PRIVATE_TERMINAL_GOLD", terminal=True)
    assert "PRIVATE_TERMINAL_GOLD" not in json.dumps(session.report()) + json.dumps(session.events)
    assert "PRIVATE_REFERENCE" not in json.dumps(host.model.calls)
    assert session.report()["closed"]


def test_household_actual_public_steps_are_recorded_without_scoring_fields():
    class Tracked:
        def __init__(self, env, max_steps, deadline):
            self.trace = []

        def step(self, actions):
            row = {"action": actions[0], "observation": "PUBLIC_NATIVE_OBSERVATION",
                   "reward": 1, "won": True, "done": True, "private_score": "PRIVATE_SCORING"}
            self.trace.append(row)
            return row

    helper = ScriptedModel()
    session = EGAB(helper).start("task", environment_id="alfworld-public-v1")
    tracked = observed_environment(SimpleNamespace(TrackedEnvironment=Tracked), None,
                                   SimpleNamespace(deadline=time.monotonic() + 10), {"native_step_limit": 50}, session)
    tracked.step(["look"])
    encoded = json.dumps(session.events)
    assert "PUBLIC_NATIVE_OBSERVATION" in encoded
    assert all(private not in encoded for private in ("reward", "won", "done", "private_score", "PRIVATE_SCORING"))
    assert session.report()["model_calls"] == 0


def test_both_freezes_snapshot_the_shared_chat_implementation():
    required = {"scripts/collaboration_domain.py", "scripts/collaboration_information.py"}
    assert required <= set(DATABASE_SOURCES) and required <= set(ALFWORLD_SOURCES)


def test_household_fatal_helper_error_remains_an_infrastructure_failure():
    generation = Generation("ask_egab: help")

    class FailingHelper:
        def generate(self, messages, *, timeout):
            generation.calls.append({"role": "egab", "status": "error"})
            raise RuntimeError("local inference failed")

    session = EGAB(FailingHelper()).start("task", environment_id="alfworld-public-v1")
    with pytest.raises(RuntimeError, match="EGAB model inference failed"):
        ChatActor(generation, session).complete("NATIVE\n>")
    assert session.report()["model_calls"] == 1


def test_database_fatal_helper_error_is_not_silently_advice(tmp_path):
    host = DatabaseCaller(tmp_path, [{"action": "ASK_EGAB", "content": "help"}], [RuntimeError("local inference failed")])
    with pytest.raises(RuntimeError, match="local inference failed"):
        host.complete()
    assert host.session.report()["model_calls"] == 1


def test_household_repeated_requests_use_actor_budget_without_exceeding_helper_budget():
    helper = ScriptedModel(helpers=[information()])
    session = EGAB(helper, config=CollaborationConfig(max_requests=1)).start("task", environment_id="alfworld-public-v1")
    generation = Generation("ask_egab: first", "ask_egab: second", "ask_egab: third")
    actor = ChatActor(generation, session, max_actor_calls=3)
    with pytest.raises(BenchmarkLimit, match="actor_call_limit"):
        actor.complete("NATIVE\n>")
    assert len(generation.calls) == 3 and len(helper.calls) == 1
    assert session.report()["requests"] == 1
    assert actor.exchanges[-1]["reply"]["status"] == "request_limit"
    assert actor.exchanges[-1]["reply"] == actor.exchanges[-2]["reply"]


def test_passive_database_observation_and_discussion_are_not_reported_as_verification():
    from scripts.benchmark_database import summarize_jobs

    jobs = [{"status": "discussed", "observation_requests": [
        {"status": "discussed", "response_evidence_ids": [], "semantically_verified": False}]}]
    report = summarize_jobs(jobs, explicit_chat=True)
    assert report["discussed"] == report["requested"] == report["unresolved"] == 1
    assert report["observed"] == report["model_supported"] == 0
    assert "Passive observations are not linked confirmations" in report["definition"]


def test_new_alfworld_analysis_accepts_explicit_chat_without_legacy_followup(tmp_path):
    from scripts.benchmark_alfworld import analyze

    value = {"collaboration_interface_revision": 2, "scope": "public synthetic analysis fixture",
             "tasks": [{"id": "public-task", "family": "pick_and_place"}],
             "schedule": [{"task": "public-task", "arm": arm} for arm in ("react_baseline", "react_egab")],
             "native_step_limit": 50, "max_generation_calls_per_episode": 45,
             "max_actor_calls": 29, "egab_max_model_calls": 8, "max_generated_tokens": 4500,
             "egab_max_requests": 4, "egab_max_delivery_chars": 12000,
             "actor_max_new_tokens": 100, "egab_max_new_tokens": 256}
    (tmp_path / "plan.json").write_text(json.dumps(value))
    rows = []
    for arm in ("react_baseline", "react_egab"):
        helped = arm == "react_egab"
        calls = [{"status": "completed", "role": "actor", "generated_tokens": 3,
                  "max_new_tokens": 100, "prompt_tokens": 10}]
        if helped:
            calls.extend([{"status": "completed", "role": "egab", "generated_tokens": 3,
                           "max_new_tokens": 256, "prompt_tokens": 10},
                          {"status": "completed", "role": "actor", "generated_tokens": 3,
                           "max_new_tokens": 100, "prompt_tokens": 10}])
        row = {"task": "public-task", "arm": arm, "success": False, "error": None,
               "steps": 1, "model_calls": len(calls), "actor_calls": 2 if helped else 1,
               "egab_calls": int(helped), "generated_tokens": len(calls) * 3,
               "prompt_tokens": len(calls) * 10, "egab_requests": int(helped),
               "egab_auto_requests": 0, "egab_voluntary_requests": int(helped), "seconds": 1}
        trace = [{"action": "look", "observation": "PUBLIC_OBSERVATION", "won": False,
                  "done": False, "within_wall_budget": True}]
        receipt = {"row": row, "trace": trace, "model_calls": calls,
                   "egab_events": [{"event": "main_observation", "action": "look", "observation": "PUBLIC_OBSERVATION"}] if helped else [],
                   "egab_report": {"model_calls": 1, "requests": 1} if helped else None,
                   "egab_exchanges": [{"trigger": "voluntary", "question": "help",
                                       "context": {"actor_calls_used": 1, "actor_calls_remaining": 28},
                                       "reply": {"reply_id": "reply-000001", "status": "ok", "message": "Narrow finding", "sources": [], "delivered_evidence": []}}] if helped else [],
                   "initial_observation": "same public task"}
        (tmp_path / f"public-task--{arm}.json").write_text(json.dumps(receipt))
        rows.append(row)
    (tmp_path / "rows.json").write_text(json.dumps(rows))
    assert analyze(tmp_path)["receipts_verified"] == 2


def test_each_exhausted_chat_returns_feedback_without_a_new_helper_job(caller, tmp_path):
    cls, chat, _, final = caller
    host = cls(tmp_path, [chat("first"), chat("second"), chat("third"), final], [information()],
               helper_requests_per_question=1)
    assert host.complete() == final
    assert len(host.helper_calls) == 1
    assert host.session.report()["requests"] == len(host.session.report()["jobs"]) == 1
    unavailable = [item for item in host.session.history if item["kind"] == "egab_reply"
                   and item["reply"]["status"] == "request_limit"]
    assert len(unavailable) == 1
    if isinstance(host, DatabaseCaller):
        consultations = host.host.current["consultations"]
        assert len(consultations) == 3
        assert [item["actor_delivery_new"] for item in consultations] == [True, True, False]
        delivered_messages = [message for message in host.host.messages
                              if message["content"].startswith("Optional EGAB advice")]
        assert len(delivered_messages) == 3
        assert host.actor_input[-1]["content"] == delivered_messages[-1]["content"]
        assert '"status": "request_limit"' in delivered_messages[-1]["content"]
        assert all(set(item["reply"]) == PUBLIC_REPLY_FIELDS for item in consultations)
    else:
        assert host.host.exchanges[-1]["reply"]["reply_id"] == host.host.exchanges[-2]["reply"]["reply_id"]
        latest = latest_chat_reply(host.generation.prompts[-1])
        assert latest["status"] == "request_limit"
        assert '"question": "third"' in host.generation.prompts[-1]
        assert '"question": "second"' in host.generation.prompts[-2]
        assert all(set(item["reply"]) == PUBLIC_REPLY_FIELDS for item in host.host.exchanges)


def test_budget_feedback_does_not_replay_a_previously_delivered_body(caller, tmp_path):
    cls, chat, action, final = caller
    host = cls(tmp_path, [action, chat("Read this receipt."), chat("Budget check two."),
                          chat("Budget check three."), final], [information("O1")],
               helper_requests_per_question=1)
    assert host.complete() == action
    marker = "PUBLIC_BODY_ONCE: the observed state is available."
    host.observe(action, marker)
    assert host.complete() == final
    assert len(host.helper_calls) == 1
    assert host.session.report()["requests"] == len(host.session.report()["jobs"]) == 1
    if isinstance(host, DatabaseCaller):
        exchanges = host.host.current["consultations"]
        actor_feedback = [json.loads(message["content"].split("\n", 1)[1])
                          for message in host.host.messages
                          if message["content"].startswith("Optional EGAB advice")]
        assert len(actor_feedback) == 3
        assert actor_feedback == [item["reply"] for item in exchanges]
        assert host.host.current["actions"] == [action, final]
    else:
        exchanges = host.host.exchanges
        actor_feedback = [latest_chat_reply(prompt) for prompt in host.generation.prompts[2:]]
        assert len(actor_feedback) == 3
        assert [item["question"] for item in exchanges] == [
            "Read this receipt.", "Budget check two.", "Budget check three."]
    assert [item["status"] for item in actor_feedback] == ["ok", "request_limit", "request_limit"]
    assert json.dumps(actor_feedback[0]).count(marker) == 1
    assert all(marker not in json.dumps(item) for item in actor_feedback[1:])
    assert actor_feedback[-1]["reply_id"] == actor_feedback[-2]["reply_id"]
    if isinstance(host, DatabaseCaller):
        assert all(set(item) == PUBLIC_REPLY_FIELDS for item in actor_feedback)
    else:
        # The actor projection drops empty optional fields but never adds any.
        assert all({"reply_id", "status", "message"} <= set(item) <= PUBLIC_REPLY_FIELDS
                   for item in actor_feedback)
