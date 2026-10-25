"""Independent local helper models over public, disposable transport fixtures.

No real weights are loaded and no SQL or benchmark evaluator runs here.
"""

from copy import deepcopy
import json

import pytest

from scripts.agent_model import ModelReply
from scripts import benchmark_database as database
from tests.test_database_baseline_reuse import campaigns, read_json
from tests.test_database_brief_v11 import (
    ANSWER, BAD_QUERY, ERROR, advice, following_query, plan, remember_public_schema,
)
from tests.test_database_entry_control_v10 import observe, query


class LocalClient:
    """A PipeModel-shaped transport with its own raw call IDs and JSONL log."""

    def __init__(self, model, replies, log_path, *, usage, seconds):
        self.model, self.replies = model, iter(replies)
        self.calls, self.context = [], {}
        self.usage, self.seconds = usage, seconds
        self.closed = False
        self._log = log_path.open("x", encoding="utf-8")

    def generate(self, messages, *, role="actor", max_tokens=512, timeout=60):
        item = next(self.replies)
        failed = isinstance(item, Exception)
        record = {
            "call_id": len(self.calls) + 1, **deepcopy(self.context), "role": role,
            "messages": deepcopy(messages), "max_tokens": max_tokens,
            "request_timeout_seconds": timeout, "status": "error" if failed else "ok",
            "usage": None if failed else deepcopy(self.usage), "seconds": self.seconds,
        }
        if failed:
            record["error_type"] = type(item).__name__
        else:
            record["text"] = item if isinstance(item, str) else json.dumps(item)
        self.calls.append(record)
        self._log.write(json.dumps(record) + "\n")
        self._log.flush()
        if failed:
            raise item
        return ModelReply(record["text"], usage=record["usage"], model=self.model)

    def close(self):
        self.closed = True
        self._log.close()


def clients(tmp_path, actors, helpers):
    actor = LocalClient("fixture/actor", actors, tmp_path / "actor-calls.jsonl",
                        usage={"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5}, seconds=0.2)
    helper = LocalClient("fixture/helper", helpers, tmp_path / "helper-calls.jsonl",
                         usage={"prompt_tokens": 7, "completion_tokens": 4, "total_tokens": 11}, seconds=0.4)
    return database.RoleRoutedModel(actor, helper, tmp_path / "calls.jsonl"), actor, helper


def jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_roles_share_one_ordered_ledger_including_failed_attempts(tmp_path):
    model, actor, helper = clients(tmp_path, ["first", "preflight", "last"], [
        "advice", "consolidation", "helper preflight", database.ModelRequestError("RequestTimeoutError")])
    roles = ["actor", "helper", "consolidation", "helper_preflight", "helper", "preflight", "custom"]
    expected_models = [actor.model, helper.model, helper.model, helper.model,
                       helper.model, actor.model, actor.model]
    actor.context = helper.context = {"stale_context": True}
    try:
        assert model.model == actor.model and model.helper_model_name == helper.model
        for role in ("helper", "consolidation"):
            assert database.RoleModel(model, role, 17).model == helper.model
        assert database.RoleModel(model, "actor", 17).model == actor.model
        model.context = {"arm": "synthetic", "nested": {"index": 0}}
        for index, (role, expected_model) in enumerate(zip(roles, expected_models), 1):
            model.context.update(question_id=f"question-{index}")
            model.context["nested"]["index"] = index
            messages = [{"role": "user", "content": f"Public request {index}"}]
            options = {"role": role, "max_tokens": 16 + index, "timeout": 0.25 + index}
            if index == 5:
                with pytest.raises(database.ModelRequestError, match="RequestTimeoutError"):
                    model.generate(messages, **options)
            else:
                assert model.generate(messages, **options).model == expected_model
            record = model.calls[-1]
            assert record["question_id"] == f"question-{index}"
            assert record["nested"] == {"index": index}
            assert "stale_context" not in record
            assert record["messages"] == messages
            assert record["max_tokens"] == options["max_tokens"]
            assert record["request_timeout_seconds"] == options["timeout"]
        model.context["nested"]["index"] = 99
        assert model.calls[0]["nested"] == {"index": 1}
        assert [call["call_id"] for call in model.calls] == list(range(1, 8))
        assert [call["role"] for call in model.calls] == roles
        assert [call["model"] for call in model.calls] == expected_models
        assert model.calls[4]["status"] == "error"
        assert jsonl(tmp_path / "calls.jsonl") == model.calls
        for client, name in ((actor, "actor"), (helper, "helper")):
            assert [call["call_id"] for call in client.calls] == list(range(1, len(client.calls) + 1))
            assert jsonl(tmp_path / f"{name}-calls.jsonl") == client.calls
        costs = database.summarize_calls(model.calls)
        assert costs["model_calls"] == 7
        assert costs["by_role"] == {"actor": 1, "helper": 2, "consolidation": 1,
                                    "helper_preflight": 1, "preflight": 1, "custom": 1}
        assert costs["tokens"] == {"prompt_tokens": 30, "completion_tokens": 18, "total_tokens": 48}
        assert costs["usage_complete"] is False
        assert costs["generation_seconds"] == pytest.approx(2.2)
    finally:
        model.close()
    assert actor.closed and helper.closed and model._log.closed
    assert actor._log.closed and helper._log.closed


@pytest.mark.parametrize("helper_succeeds", [True, False])
def test_real_brief_uses_other_client_and_global_question_costs(tmp_path, helper_succeeds):
    reply = advice() if helper_succeeds else database.ModelRequestError("RequestTimeoutError")
    model, actor, helper = clients(tmp_path, ["{}", BAD_QUERY, ANSWER], ["{}", reply])
    try:
        # Startup calls establish different global and per-client IDs. They
        # belong to the campaign, but must not enter the question's costs.
        preflight = [{"role": "user", "content": "Public synthetic startup check."}]
        model.generate(preflight, role="preflight", max_tokens=1, timeout=1)
        model.generate(preflight, role="helper_preflight", max_tokens=1, timeout=1)
        session = database.DatabaseSession(model, plan(), "egab_no_experience", 0, tmp_path)
        native = following_query()
        first, _ = session.respond(native)
        assert first == BAD_QUERY
        assert actor.calls[1]["messages"] == [
            {"role": "system", "content": database.ACTOR_INSTRUCTIONS},
            {"role": "user", "content": query().prompt}]
        assert session.helper_model.model == helper.model
        remember_public_schema(session)
        observe(session, first, ERROR)
        second, metadata = session.respond(native)
        assert second == ANSWER and metadata == {}
        assert [call["role"] for call in model.calls] == [
            "preflight", "helper_preflight", "actor", "helper", "actor"]
        assert [call["model"] for call in model.calls] == [
            actor.model, helper.model, actor.model, helper.model, actor.model]
        assert helper.calls[-1]["call_id"] == 2
        assert model.calls[3]["call_id"] == 4
        assert all(call["question_id"] == native.instance_id for call in model.calls[2:])
        if helper_succeeds:
            consultation = session.current["consultations"][0]
            assert consultation["trigger"] == "brief" and consultation["call_ids"] == [4]
            assert consultation["delivery_after_actor_calls"] == 1
            assert any(message["content"].startswith(database.ADVICE_PREFIX)
                       for message in actor.calls[-1]["messages"])
        else:
            assert session.current["consultations"] == []
            assert session.current["brief_attempts"][0]["call_ids"] == [4]
            assert all(not message["content"].startswith(database.ADVICE_PREFIX)
                       for message in actor.calls[-1]["messages"])
        observe(session, ANSWER, "PRIVATE_TERMINAL_FEEDBACK", terminal=True)
        episode = session.episodes[0]
        assert episode["cost"]["model_calls"] == 3
        assert episode["cost"]["by_role"] == {"actor": 2, "helper": 1}
        assert episode["cost"]["tokens"]["total_tokens"] == (21 if helper_succeeds else 10)
        assert episode["cost"]["usage_complete"] is helper_succeeds
        assert episode["cost"]["generation_seconds"] == pytest.approx(0.8)
        support = [event["detail"] for event in episode["collaboration_events"]
                   if event.get("event") == "support_event"]
        assert any(event["event"] == "started" and event["model"] == helper.model for event in support)
        if helper_succeeds:
            assert any(event["event"] == "model_response" and event["model"] == helper.model
                       for event in support)
        serialized = json.dumps(model.calls)
        assert "private-gold" not in serialized and "private-sql" not in serialized
        assert "PRIVATE_TERMINAL_FEEDBACK" not in serialized
        assert jsonl(tmp_path / "calls.jsonl") == model.calls
    finally:
        model.close()


@pytest.fixture
def helper_path(campaigns):
    path = campaigns.root / "helper-model"
    path.mkdir()
    (path / "weights.safetensors").write_bytes(b"different public synthetic helper weights")
    (path / "config.json").write_text('{"synthetic_helper": true}')
    (path / "tokenizer.txt").write_text("public synthetic helper tokenizer")
    return path


@pytest.mark.parametrize("context_tokens", [None, 8192])
def test_freeze_records_helper_identity_and_verifies_both_models(campaigns, helper_path, context_tokens):
    target = campaigns.root / "independent-helper"
    frozen = database.freeze(
        campaigns.upstream, campaigns.assets, campaigns.model, target,
        helper_model_path=helper_path, helper_model_name="fixture/helper",
        helper_model_revision="helper-fixture-v2", helper_context_tokens=context_tokens)

    assert frozen["helper_model"] == {
        "model": "fixture/helper", "model_path": str(helper_path.resolve()),
        "model_revision": "helper-fixture-v2", "context_tokens": context_tokens or 24576,
        "model_hashes": {path.name: database.digest(path) for path in helper_path.iterdir()},
    }
    historical = read_json(campaigns.historical / "plan.json")
    for key in ("model", "model_path", "model_revision", "model_hashes", "context_tokens"):
        assert frozen[key] == historical[key]
    assert database.verify_snapshot(target) == frozen


@pytest.mark.parametrize("changed_file", ["weights.safetensors", "config.json", "tokenizer.txt"])
def test_verify_snapshot_rejects_changed_helper_inputs(campaigns, helper_path, changed_file):
    target = campaigns.root / "changed-helper"
    database.freeze(campaigns.upstream, campaigns.assets, campaigns.model, target,
                    helper_model_path=helper_path, helper_model_name="fixture/helper")
    path = helper_path / changed_file
    path.write_bytes(path.read_bytes() + b"changed public fixture")
    with pytest.raises(ValueError, match="Helper model changed"):
        database.verify_snapshot(target)


def test_default_freeze_omits_independent_helper_configuration(campaigns):
    target = campaigns.root / "same-worker-default"
    frozen = database.freeze(campaigns.upstream, campaigns.assets, campaigns.model, target)
    assert "helper_model" not in frozen
    assert "helper_model" not in read_json(campaigns.historical / "plan.json")
    assert database.verify_snapshot(target) == frozen


@pytest.mark.parametrize("helper_name", [None, "", " "])
def test_helper_path_requires_explicit_model_name(campaigns, helper_path, helper_name):
    with pytest.raises(ValueError, match="helper_model_name"):
        database.freeze(campaigns.upstream, campaigns.assets, campaigns.model,
                        campaigns.root / "invalid-helper", helper_model_path=helper_path,
                        helper_model_name=helper_name)


@pytest.mark.parametrize("options", [
    {"helper_model_name": "fixture/helper"},
    {"helper_model_revision": "helper-fixture-v2"},
    {"helper_context_tokens": 8192},
])
def test_other_helper_options_require_a_model_path(campaigns, options):
    with pytest.raises(ValueError, match="helper_model_path"):
        database.freeze(campaigns.upstream, campaigns.assets, campaigns.model,
                        campaigns.root / "invalid-helper", **options)


@pytest.mark.parametrize("context_tokens", [0, -1, True, 1.5])
def test_helper_context_must_be_a_positive_integer(campaigns, helper_path, context_tokens):
    with pytest.raises(ValueError, match="helper_context_tokens"):
        database.freeze(campaigns.upstream, campaigns.assets, campaigns.model,
                        campaigns.root / "invalid-helper", helper_model_path=helper_path,
                        helper_model_name="fixture/helper", helper_context_tokens=context_tokens)


def test_new_helper_configuration_reuses_compatible_historical_baseline(campaigns, helper_path):
    historical = read_json(campaigns.historical / "plan.json")
    assert "helper_model" not in historical
    target = campaigns.root / "new-helper-reused-baseline"
    frozen = database.freeze(
        campaigns.upstream, campaigns.assets, campaigns.model, target,
        baseline_from=campaigns.historical, entry_control=True,
        helper_model_path=helper_path, helper_model_name="fixture/helper",
        helper_model_revision="helper-fixture-v2", helper_context_tokens=8192)

    assert frozen["helper_model"]["model"] == "fixture/helper"
    reused = target / frozen["baseline_reuse"]["results"]["0"]["path"]
    assert reused.read_bytes() == campaigns.result_path.read_bytes()
    assert frozen["actor_prompt_sha256"] == historical["actor_prompt_sha256"]
    assert frozen["model_hashes"] == historical["model_hashes"]
    assert database.verify_snapshot(target) == frozen
