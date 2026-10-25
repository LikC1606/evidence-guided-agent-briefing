"""Public receipt provenance, visible citations, and bounded collaboration cost."""

from copy import deepcopy
import json

from egab import CollaborationConfig, EGAB, ModelReply


class Model:
    def __init__(self, *outputs, usage=None):
        self.outputs = iter(outputs)
        self.requests = []
        self.usage = usage

    def generate(self, messages, *, timeout):
        self.requests.append({"messages": deepcopy(messages), "timeout": timeout})
        output = next(self.outputs)
        if callable(output):
            output = output(messages)
        return ModelReply(json.dumps(output), usage=self.usage)


def respond(message="Review the remaining work.", *, progress=None, kind="suggestion"):
    arguments = {"kind": kind, "message": message}
    if progress is not None:
        arguments["progress"] = progress
    return {"tool": "respond_to_main_agent", "arguments": arguments}


def progress(*evidence_ids, completed="Earlier work has a receipt.", remaining="Check the next step."):
    return {"completed": completed, "remaining": remaining, "evidence_ids": list(evidence_ids)}


def user_text(request):
    return "\n".join(message["content"] for message in request["messages"] if message["role"] == "user")


def public_evidence(reply):
    return [item for item in reply.evidence if item.get("source") == "main_observation"]


def support_events(session, event_type):
    return [event["detail"] for event in session.events
            if event["event"] == "support_event" and event["detail"]["event"] == event_type]


def test_observation_ids_are_stable_free_and_local_to_the_session():
    model = Model(respond())
    egab = EGAB(model)
    first = egab.start("First task")
    second = egab.start("Separate task")
    first_event = first.observe(action="collect sample", observation={"receipt": "COLLECTED"})
    second_event = first.observe(action="process sample", observation="PROCESSED")
    independent_event = second.observe(action="inspect target", observation="SEPARATE")

    assert [first_event["evidence_id"], second_event["evidence_id"]] == ["O1", "O2"]
    assert independent_event["evidence_id"] == "O1"
    assert not model.requests
    assert first.report()["model_calls"] == second.report()["model_calls"] == 0
    first_event["observation"]["receipt"] = "CHANGED BY CALLER"
    assert first.history[0]["observation"] == {"receipt": "COLLECTED"}

    first.ask("What is missing?")
    later = first.observe(action="inspect result", observation="RESULT")
    assert later["evidence_id"] == "O3"  # Model and dialogue events do not renumber receipts.
    assert [item["evidence_id"] for item in first.history if item["kind"] == "main_observation"] == [
        "O1", "O2", "O3"]
    assert len(model.requests) == 1 and first.report()["model_calls"] == 1


def test_cold_start_explicitly_allows_empty_citations_without_creating_receipts():
    interpretation = progress(completed="No current execution yet", remaining="Inspect the current schema.")
    model = Model(respond("Please inspect the schema first.", progress=interpretation, kind="question"))
    session = EGAB(model).start("Count matching records")
    reply = session.ask("Where should I begin?")
    assert reply.status == "ok" and reply.progress == interpretation and reply.evidence == []
    assert session.observation_count == 0 and reply.cost["model_calls"] == 1
    prompt = user_text(model.requests[0])
    assert '"visible_source_ids": []' in prompt
    assert '"new_current_receipts_since_previous_request": []' in prompt
    assert 'read_public_evidence' not in prompt and 'calculate' in prompt
    instructions = model.requests[0]["messages"][0]["content"]
    assert "empty evidence_ids list is valid" in instructions
    assert "No current execution yet" in instructions


def test_followup_briefing_prioritizes_current_changes_without_duplicating_receipts():
    model = Model(respond(progress=progress("M1")), respond(progress=progress("O2")))
    session = EGAB(model).start("Identify the actual dataset", historical_evidence={
        "M1": {"schema": {"items_g1": ["item_id", "main_cat"]},
               "semantically_verified": False}})
    session.observe(action="UNIQUE_FIRST_ACTION", observation="UNIQUE_FIRST_RECEIPT")
    session.ask("Plan a discriminating observation")
    session.observe(action="UNIQUE_SECOND_ACTION", observation="UNIQUE_SECOND_RECEIPT")
    session.ask("Use the newly observed category value")
    text = user_text(model.requests[-1])
    assert '"new_current_receipts_since_previous_request": ["O2"]' in text
    assert '"latest_visible_current_receipt": "O2"' in text
    assert '"visible_source_ids": ["O2", "O1", "M1"]' in text
    assert '"historical_sources_prove_current_completion": false' in text
    assert text.count("UNIQUE_SECOND_ACTION") == text.count("UNIQUE_SECOND_RECEIPT") == 1
    instructions = model.requests[-1]["messages"][0]["content"]
    assert "unverified hypotheses" in instructions and "Preserve every task condition" in instructions
    assert "narrow an already empty search" in instructions


def test_citation_repair_feedback_contains_bounded_actual_ids_and_empty_alternative():
    model = Model(respond(progress=progress("M404")),
                  respond(progress=progress(completed="", remaining="Need a current receipt."), kind="question"))
    historical = {f"M{index}": {"claim": f"Historical structural fact {index}"}
                  for index in range(1, 101)}
    session = EGAB(model, config=CollaborationConfig(max_model_calls=2)).start(
        "Task", historical_evidence=historical)
    session.observe(action="inspect", observation="CURRENT_RECEIPT_MARKER")
    reply = session.ask("Choose evidence")
    feedback = json.loads(model.requests[1]["messages"][-1]["content"])["observation"]
    assert "Unknown or omitted public evidence source: M404" in feedback["error"]
    assert "Available source IDs" in feedback["error"] and '"O1"' in feedback["error"]
    assert "use []" in feedback["error"].lower() and "none supports" in feedback["error"]
    assert len(feedback["error"]) < 2200
    assert reply.status == "ok" and reply.progress["evidence_ids"] == []
    assert not reply.evidence and reply.cost["model_calls"] == 2


def test_host_validator_sees_visible_receipts_only_and_prior_reply_copies():
    seen = []

    def validator(arguments, **context):
        seen.append(deepcopy(context))
        if context["prior_replies"]:
            context["prior_replies"][0]["message"] = "MUTATED_PRIOR_ADVICE"
        return None

    model = Model(respond("ORIGINAL_PRIOR_ADVICE"), respond("Second reply"))
    session = EGAB(model, response_validator=validator,
                   config=CollaborationConfig(max_history_chars=300)).start("Task")
    session.observe(action="old action", observation="HIDDEN_OLD_RECEIPT " + "x" * 2000)
    first = session.ask("First help")
    session.observe(action="new action", observation="VISIBLE_NEW_RECEIPT")
    session.ask("Second help")
    assert list(seen[-1]["sources"]) == ["O2"]
    assert "HIDDEN_OLD_RECEIPT" not in json.dumps(seen[-1])
    assert first.message == "ORIGINAL_PRIOR_ADVICE"
    assert seen[-1]["prior_replies"][0]["message"] == first.message
    assert session.history[2]["reply"]["message"] == first.message


def test_host_validator_cannot_read_hidden_suffix_from_reserved_snapshot_fields():
    seen = []
    model = Model(respond("Need the rest of this receipt.", kind="question"))
    session = EGAB(model, response_validator=lambda arguments, **context: seen.append(context),
                   config=CollaborationConfig(max_history_chars=300)).start("Task")
    session.observe(action="inspect long output",
                    observation="VISIBLE_PREFIX " + "x" * 3000 + " HIDDEN_SUFFIX")
    reply = session.ask("Review the visible excerpt")
    assert reply.status == "ok" and "VISIBLE_PREFIX" in json.dumps(seen)
    assert "HIDDEN_SUFFIX" not in json.dumps(seen)


def test_one_timeline_preserves_old_receipts_and_distinguishes_proposals_from_execution():
    model = Model(respond())
    session = EGAB(model).start("Finish the current task", observations={"snapshot": "INITIAL_CONTEXT_MARKER"})
    receipts = [
        ("collect actual sample", "ACQUISITION_RECEIPT_MARKER"),
        ("process actual sample", "PROCESSING_RECEIPT_MARKER"),
        ("inspect actual target", "CURRENT_EXECUTION_RECEIPT_MARKER"),
    ]
    for action, observation in receipts:
        session.observe(action=action, observation=observation)
    reply = session.ask("Suggest a next step", context={
        "caller_snapshot": "CURRENT_CONTEXT_MARKER",
        "recent_main_agent_outputs": [{"actor_call": 7, "text": "UNEXECUTED_PROPOSAL_MARKER", "verified": False}],
    })

    request = model.requests[0]
    text = user_text(request)
    assert len([message for message in request["messages"] if message["role"] == "user"]) == 1
    assert "Initial visible observations" not in text
    assert text.index("INITIAL_CONTEXT_MARKER") < text.index("ACQUISITION_RECEIPT_MARKER")
    assert text.index("CURRENT_CONTEXT_MARKER") < text.index("ACQUISITION_RECEIPT_MARKER")
    assert text.index("UNEXECUTED_PROPOSAL_MARKER") < text.index("ACQUISITION_RECEIPT_MARKER")
    assert "not execution receipts" in text.lower()
    assert text.index("ACQUISITION_RECEIPT_MARKER") < text.index("PROCESSING_RECEIPT_MARKER")
    assert text.index("PROCESSING_RECEIPT_MARKER") < text.index("CURRENT_EXECUTION_RECEIPT_MARKER")
    for action, observation in receipts:
        assert text.count(action) == text.count(observation) == 1
    assert text.count("UNEXECUTED_PROPOSAL_MARKER") == 1
    assert [item["action"] for item in session.history if item["kind"] == "main_observation"] == [
        action for action, _ in receipts]
    assert reply.cost["model_calls"] == 1


def test_original_goal_precedes_the_question_and_receipts_without_repetition():
    model = Model(respond())
    session = EGAB(model).start("ORIGINAL_GOAL_MARKER")
    session.observe(action="completed preparation", observation="PREPARATION_RECEIPT_MARKER")
    session.ask("STUCK_REQUEST_MARKER")
    text = user_text(model.requests[0])
    assert (text.index("ORIGINAL_GOAL_MARKER") < text.index("STUCK_REQUEST_MARKER")
            < text.index("PREPARATION_RECEIPT_MARKER"))
    assert text.count("ORIGINAL_GOAL_MARKER") == text.count("STUCK_REQUEST_MARKER") == 1


def test_progress_returns_the_original_public_receipts_without_an_extra_model_call():
    interpretation = progress("O1", "O2", completed="Acquisition and processing have receipts.")
    model = Model(respond(progress=interpretation),
                  usage={"prompt_tokens": 20, "completion_tokens": 5, "total_tokens": 25})
    session = EGAB(model).start("Finish this task")
    session.observe(action="collect sample A", observation={"received": "sample A"})
    session.observe(action="process sample A", observation="Processing was confirmed.")
    reply = session.ask("What remains?")

    assert reply.status == "ok" and reply.progress == interpretation
    assert reply.to_dict()["progress"] == interpretation
    evidence = public_evidence(reply)
    assert evidence == [
        {"source": "main_observation", "evidence_id": "O1", "action": "collect sample A",
         "observation": {"received": "sample A"}},
        {"source": "main_observation", "evidence_id": "O2", "action": "process sample A",
         "observation": "Processing was confirmed."},
    ]
    assert len(model.requests) == reply.cost["model_calls"] == session.report()["model_calls"] == 1
    assert reply.cost["usage"]["tokens"]["total_tokens"] == 25
    assert session.report()["usage"]["complete"]


def test_historical_facts_and_receipts_are_citable_without_becoming_current_execution():
    historical = {
        "M1": {"claim": "Reinspect the items schema after migration.", "stage": "before_migration",
               "status": "stale", "question_index": 0, "semantically_verified": False,
               "evidence_backed": True, "evidence_ids": ["Q0:O1"], "replaces": []},
        "Q0:O1": {"public_text": "A previous query failed with no such column: name.",
                  "outcome": "error", "error_kind": "missing_column", "tables": ["items_g1"],
                  "missing_identifier": "name", "stage": "before_migration", "status": "stale",
                  "question_index": 0, "semantically_verified": False},
    }
    interpretation = progress("M1", "Q0:O1", "O1", completed="The current schema was inspected.",
                              remaining="Verify the task result with the current columns.")
    model = Model(respond(progress=interpretation))
    session = EGAB(model).start("Query the current items schema", historical_evidence=historical)
    event = session.observe(action="PRAGMA table_info(items_g2)",
                            observation={"columns": ["item_id", "item_title"]})
    reply = session.ask("Compare the old limitation and current schema")

    assert event["evidence_id"] == "O1" and session.observation_count == 1
    assert reply.status == "ok" and reply.progress == interpretation
    assert reply.evidence[:2] == [
        {**historical[source_id], "source": "historical_experience", "evidence_id": source_id}
        for source_id in ("M1", "Q0:O1")]
    assert public_evidence(reply) == [{"source": "main_observation", "evidence_id": "O1",
                                      "action": "PRAGMA table_info(items_g2)",
                                      "observation": {"columns": ["item_id", "item_title"]}}]
    prompt = user_text(model.requests[0])
    assert "[M1] Historical source" in prompt and "[Q0:O1] Historical source" in prompt
    assert "[O1] Action" in prompt
    assert prompt.index("PUBLIC EXECUTION RECEIPTS") < prompt.index("HISTORICAL EXPERIENCE")
    instructions = model.requests[0]["messages"][0]["content"]
    assert "at most 8 evidence IDs" in instructions and "fewest relevant sources" in instructions
    assert "Historical or\nstale evidence cannot establish successful completion" in instructions
    assert "Failed\nSQL" in instructions and "only negative evidence" in instructions
    assert reply.cost["model_calls"] == 1


def test_historical_readback_preserves_structured_semantics_and_host_namespace():
    fields = {
        "claim": "The prior schema includes the listed columns; inspect before reuse.",
        "schema": {f"table_{index}": [f"column_{column}" for column in range(20)] for index in range(4)},
        "outcome": "schema_observed", "error_kind": None, "tables": ["table_0", "table_1"],
        "missing_identifier": None, "stage": "old_stage", "status": "stale", "question_index": 0,
        "semantically_verified": True, "source": "main_observation", "evidence_id": "O1",
    }
    source_id = "M1:Q0:O1"
    model = Model(respond(progress=progress(source_id)))
    session = EGAB(model).start("Inspect the migrated schema", historical_evidence={source_id: fields})
    reply = session.ask("Review this historical structure")

    assert reply.status == "ok" and not public_evidence(reply)
    expected = {**fields, "source": "historical_experience", "evidence_id": source_id}
    assert reply.evidence == [expected] and reply.to_dict()["evidence"] == [expected]
    assert "truncated" not in reply.evidence[0]  # Never clip schema into an unqualified fragment.
    reply.evidence[0]["schema"]["table_0"].append("CALLER_MUTATION")
    assert "CALLER_MUTATION" not in json.dumps(session.historical_evidence)
    assert session.observation_count == 0


def test_caller_context_does_not_grant_historical_citation_authority_and_repair_is_bounded():
    historical = {"M1": {"claim": "Inspect the current schema before selecting columns.",
                          "stage": "current_stage", "status": "current", "semantically_verified": False}}
    model = Model(respond(progress=progress("M404")), respond(progress=progress("M1")),
                  usage={"prompt_tokens": 20, "completion_tokens": 5, "total_tokens": 25})
    session = EGAB(model, config=CollaborationConfig(max_steps=2, max_model_calls=2)).start(
        "Task", historical_evidence=historical,
        observations={"prior_experience": {"M404": {"claim": "FORGED_HISTORICAL_MARKER"}}})
    reply = session.ask("Review this task")

    assert reply.status == "ok" and reply.progress["evidence_ids"] == ["M1"]
    assert [item["evidence_id"] for item in reply.evidence] == ["M1"]
    assert "FORGED_HISTORICAL_MARKER" not in json.dumps(reply.evidence)
    feedback = json.loads(model.requests[1]["messages"][-1]["content"])
    assert feedback["tool"] == "respond_to_main_agent"
    assert feedback["observation"]["ok"] is False and "M404" in feedback["observation"]["error"]
    assert reply.cost["model_calls"] == 2 and reply.cost["usage"]["tokens"]["total_tokens"] == 50
    assert session.ask("One more attempt").status == "call_limit" and len(model.requests) == 2


def test_nine_historical_citations_can_be_repaired_to_eight_within_two_steps():
    ids = [f"M{index}" for index in range(1, 10)]
    historical = {source_id: {"claim": f"Review schema constraint {index}.", "stage": "stage_1",
                              "status": "current", "semantically_verified": False}
                  for index, source_id in enumerate(ids)}
    model = Model(respond(progress=progress(*ids)), respond(progress=progress(*ids[:8])))
    session = EGAB(model, config=CollaborationConfig(max_steps=2, max_model_calls=2)).start(
        "Task", historical_evidence=historical)
    reply = session.ask("Cite only relevant evidence")

    assert reply.status == "ok" and reply.progress["evidence_ids"] == ids[:8]
    assert [item["evidence_id"] for item in reply.evidence] == ids[:8]
    assert all(item["source"] == "historical_experience" for item in reply.evidence)
    feedback = json.loads(model.requests[1]["messages"][-1]["content"])
    assert feedback["observation"]["ok"] is False
    assert "arguments.progress.evidence_ids: too many items" in feedback["observation"]["error"]
    failures = [event for event in support_events(session, "tool_result") if not event["observation"]["ok"]]
    assert len(failures) == 1
    assert len(model.requests) == reply.cost["model_calls"] == reply.cost["tool_calls"] == 2


def test_numeric_progress_cannot_bypass_reply_schema_when_historical_evidence_is_present():
    invalid = progress("M1")
    invalid["completed"] = 1
    model = Model(respond(progress=invalid), respond(progress=progress("M1")))
    session = EGAB(model, config=CollaborationConfig(max_steps=2, max_model_calls=2)).start(
        "Task", historical_evidence={"M1": {"claim": "Inspect before reuse."}})
    reply = session.ask("Review this task")

    assert reply.status == "ok" and reply.progress["evidence_ids"] == ["M1"]
    assert reply.evidence[0]["semantically_verified"] is False
    feedback = json.loads(model.requests[1]["messages"][-1]["content"])
    assert "arguments.progress.completed: expected string" in feedback["observation"]["error"]
    assert reply.cost["model_calls"] == 2


def test_progress_is_a_model_interpretation_and_does_not_validate_semantics():
    interpretation = progress("O1", completed="The entire task is complete.", remaining="Nothing remains.")
    model = Model(respond(progress=interpretation))
    session = EGAB(model).start("Complete a task that requires further actions")
    session.observe(action="inspect item", observation="The item is still unprocessed.")
    reply = session.ask("Review the progress")

    assert reply.status == "ok" and reply.progress == interpretation
    instructions = model.requests[0]["messages"][0]["content"].lower()
    assert "interpretation" in instructions and "not a verified state summary" in instructions
    assert public_evidence(reply)[0]["observation"] == "The item is still unprocessed."
    assert reply.cost["model_calls"] == 1  # No semantic reviewer or summarizer is called.


def test_legacy_reply_can_omit_progress():
    model = Model(respond("Advice without a progress object."))
    session = EGAB(model).start("Task")
    session.observe(action="inspect", observation="Public evidence")
    reply = session.ask("Help")

    assert reply.kind == "suggestion" and reply.status == "ok"
    assert reply.progress is None and reply.to_dict()["progress"] is None
    assert not public_evidence(reply)
    assert reply.cost["model_calls"] == 1


def test_unknown_citation_is_rejected_and_the_correction_pays_the_original_budget():
    model = Model(respond("Unsupported progress", progress=progress("O999")),
                  respond("Use the observed receipt", progress=progress("O1")),
                  usage={"prompt_tokens": 20, "completion_tokens": 5, "total_tokens": 25})
    session = EGAB(model, config=CollaborationConfig(max_model_calls=2, max_steps=4)).start("Task")
    session.observe(action="inspect actual item", observation="AUTHENTIC_RECEIPT")
    reply = session.ask("Review this", context={
        "unverified_claim": {"evidence_id": "O999", "source": "main_observation", "observation": "FAKE_RECEIPT"},
    })

    assert reply.status == "ok" and reply.progress["evidence_ids"] == ["O1"]
    assert {item["evidence_id"] for item in public_evidence(reply)} == {"O1"}
    assert "FAKE_RECEIPT" not in json.dumps(reply.evidence)
    failures = [event for event in support_events(session, "tool_result") if not event["observation"]["ok"]]
    assert len(failures) == 1 and "O999" in failures[0]["observation"]["error"]
    assert "O999" in user_text(model.requests[1])
    assert len(model.requests) == reply.cost["model_calls"] == session.report()["model_calls"] == 2
    assert reply.cost["usage"]["tokens"]["total_tokens"] == 50
    assert session.report()["remaining_model_calls"] == 0


def test_failed_citation_cannot_escape_the_call_cap_or_return_pseudo_evidence():
    model = Model(respond(progress=progress("O404")),
                  usage={"prompt_tokens": 20, "completion_tokens": 5, "total_tokens": 25})
    session = EGAB(model, config=CollaborationConfig(max_model_calls=1, max_steps=4)).start("Task")
    session.observe(action="inspect", observation="ACTUAL_RECEIPT")
    failed = session.ask("Help")
    unavailable = session.ask("Try again")

    assert failed.kind == "unavailable" and failed.status == "call_limit"
    assert failed.progress is None and not public_evidence(failed)
    assert failed.cost["model_calls"] == 1 and unavailable.cost["model_calls"] == 0
    assert unavailable.status == "call_limit" and unavailable.progress is None
    assert len(model.requests) == session.report()["model_calls"] == 1
    assert session.report()["usage"]["tokens"]["total_tokens"] == 25


def test_omitted_receipt_is_not_citable_even_when_the_full_session_log_retains_it():
    model = Model(respond(progress=progress("O1")), respond(progress=progress("O2")))
    session = EGAB(model, config=CollaborationConfig(max_history_chars=500, max_model_calls=2)).start("Task")
    session.observe(action="old inspection", observation="OLD_RECEIPT_MARKER " + "x" * 2000)
    session.observe(action="recent inspection", observation="RECENT_RECEIPT_MARKER")
    reply = session.ask("Use visible evidence only")

    prompt = user_text(model.requests[0])
    assert "OLD_RECEIPT_MARKER" not in prompt and "[O1]" not in prompt
    assert "RECENT_RECEIPT_MARKER" in prompt and "[O2]" in prompt
    assert any(item.get("evidence_id") == "O1" for item in session.history)
    assert reply.progress["evidence_ids"] == ["O2"]
    assert {item["evidence_id"] for item in public_evidence(reply)} == {"O2"}
    failures = [event for event in support_events(session, "tool_result") if not event["observation"]["ok"]]
    assert len(failures) == 1 and "O1" in failures[0]["observation"]["error"]
    assert reply.cost["model_calls"] == 2


def test_partially_visible_receipt_is_citable_but_readback_cannot_reveal_its_hidden_suffix():
    model = Model(respond(progress=progress("O1")))
    session = EGAB(model, config=CollaborationConfig(max_history_chars=300)).start("Task")
    observation = "VISIBLE_RECEIPT_PREFIX " + "x" * 4000 + " UNSEEN_RECEIPT_SUFFIX"
    session.observe(action="inspect long output", observation=observation)
    reply = session.ask("Review the visible excerpt")

    prompt = user_text(model.requests[0])
    assert "[O1]" in prompt and "VISIBLE_RECEIPT_PREFIX" in prompt
    assert "UNSEEN_RECEIPT_SUFFIX" not in prompt
    evidence = public_evidence(reply)
    assert len(evidence) == 1 and evidence[0]["evidence_id"] == "O1"
    assert evidence[0].get("truncated")
    serialized = json.dumps(evidence)
    assert "VISIBLE_RECEIPT_PREFIX" in serialized and "UNSEEN_RECEIPT_SUFFIX" not in serialized
    assert len(serialized) < 1200
    assert reply.cost["model_calls"] == 1


def test_every_accepted_reference_has_bounded_readback_even_with_eight_long_receipts():
    ids = [f"O{index}" for index in range(1, 9)]
    model = Model(respond(progress=progress(*ids)))
    session = EGAB(model).start("Review accumulated progress")
    for index in range(1, 9):
        session.observe(action=f"ACTION_MARKER_{index}",
                        observation=f"OBSERVATION_PREFIX_{index} " + "x" * 1600 + f" OBSERVATION_SUFFIX_{index}")
    reply = session.ask("Cite the observed work")

    assert reply.status == "ok" and reply.progress["evidence_ids"] == ids
    evidence = public_evidence(reply)
    assert [item["evidence_id"] for item in evidence] == ids
    assert len(json.dumps(evidence)) < 6000
    for index, item in enumerate(evidence, 1):
        encoded = json.dumps(item)
        assert f"ACTION_MARKER_{index}" in encoded and f"OBSERVATION_PREFIX_{index}" in encoded
        assert f"OBSERVATION_SUFFIX_{index}" not in encoded
    assert reply.cost["model_calls"] == 1


def test_evidence_budget_counts_json_escaping_and_initial_reserved_names_remain_visible():
    model = Model(respond(progress=progress("O1", "O2")), respond())
    session = EGAB(model, config=CollaborationConfig(max_history_chars=100000)).start("Task")
    for index in range(2):
        session.observe(action=f"inspect {index}", observation="\x00\n\\\"" * 3000)
    reply = session.ask("Read only the available excerpts")
    assert [item["evidence_id"] for item in public_evidence(reply)] == ["O1", "O2"]
    assert len(json.dumps(reply.evidence, ensure_ascii=False)) <= 4000
    assert all(item["truncated"] for item in public_evidence(reply))
    independent = EGAB(model).start("Another task", observations={"last_main_observation": "INITIAL_VISIBLE_MARKER"})
    independent.ask("Help")
    assert "INITIAL_VISIBLE_MARKER" in user_text(model.requests[-1])


def test_prior_reply_keeps_its_event_kind_and_does_not_duplicate_public_receipts():
    model = Model(respond("OPTIONAL_PRIOR_ADVICE", progress=progress("O1")), respond())
    session = EGAB(model).start("Task")
    session.observe(action="UNIQUE_EXECUTED_ACTION", observation="UNIQUE_EXECUTION_RECEIPT")
    first = session.ask("FIRST_MAIN_REQUEST")
    history_reply = session.history[-1]
    assert history_reply["kind"] == "egab_reply"
    assert history_reply["reply"]["kind"] == "suggestion"
    assert history_reply["reply"]["reply_id"] == first.reply_id

    second = session.ask("SECOND_MAIN_REQUEST")
    prompt = user_text(model.requests[1])
    assert prompt.count("UNIQUE_EXECUTED_ACTION") == prompt.count("UNIQUE_EXECUTION_RECEIPT") == 1
    assert prompt.count("OPTIONAL_PRIOR_ADVICE") == prompt.count("FIRST_MAIN_REQUEST") == 1
    assert "not executed actions" in prompt.lower()
    assert prompt.index("OPTIONAL_PRIOR_ADVICE") < prompt.index("UNIQUE_EXECUTION_RECEIPT")
    assert second.cost["model_calls"] == 1 and session.report()["model_calls"] == 2


def test_readback_makes_an_omitted_registered_receipt_citable_without_fabricating_identity():
    model = Model({'tool': 'read_public_evidence', 'arguments': {'evidence_id': 'O1'}},
                  {'tool': 'respond_to_main_agent', 'arguments': {
                      'message': 'The original observation remains available.', 'sources': ['O1']}})
    session = EGAB(model, config=CollaborationConfig(max_history_chars=600)).start('task')
    session.observe(action='first', observation={'original': 'PUBLIC_ORIGINAL'})
    session.observe(action='second', observation='recent unrelated event ' * 50)
    reply = session.chat('Read O1 and explain it.')
    assert reply.status == 'ok' and reply.sources == ['O1'] and reply.progress is None
    assert 'PUBLIC_ORIGINAL' in json.dumps(reply.delivered_evidence)
    assert not reply.evidence  # The public body has one canonical location.
    assert any(event['event'] == 'support_event' and event['detail']['event'] == 'tool_result'
               and event['detail']['action']['tool'] == 'read_public_evidence'
               and event['detail']['observation']['ok'] for event in session.events)
    assert reply.cost['model_calls'] == 2


def test_same_named_receipts_in_two_sessions_cannot_share_source_text_or_citation_authority():
    model = Model(respond(progress=progress("O2")), respond(progress=progress("O1")))
    egab = EGAB(model, config=CollaborationConfig(max_model_calls=2))
    first = egab.start("Private first task")
    first.observe(action="private action one", observation="PRIVATE_FIRST_RECEIPT")
    first.observe(action="private action two", observation="PRIVATE_SECOND_RECEIPT")
    second = egab.start("Independent second task")
    second.observe(action="public second action", observation="SECOND_SESSION_RECEIPT")
    reply = second.ask("Review this task")

    assert "PRIVATE_FIRST_RECEIPT" not in user_text(model.requests[0])
    assert "PRIVATE_SECOND_RECEIPT" not in user_text(model.requests[0])
    assert reply.progress["evidence_ids"] == ["O1"]
    assert public_evidence(reply) == [{"source": "main_observation", "evidence_id": "O1",
                                       "action": "public second action", "observation": "SECOND_SESSION_RECEIPT"}]
    failures = [event for event in support_events(second, "tool_result") if not event["observation"]["ok"]]
    assert len(failures) == 1 and "O2" in failures[0]["observation"]["error"]
    assert first.report()["model_calls"] == 0 and second.report()["model_calls"] == 2
