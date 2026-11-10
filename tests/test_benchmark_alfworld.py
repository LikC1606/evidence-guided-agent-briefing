"""Optional collaboration must preserve main authority and shared budgets."""

from copy import deepcopy
import hashlib
import json
import sys
from types import SimpleNamespace

import pytest

from scripts.agent_model import ModelReply
from scripts.benchmark_alfworld import (ACTOR_CONVERSATION_MAX_CHARS,
                                        AUTO_HELP_RECENT_OUTPUTS, AUTO_HELP_THINK_STREAK,
                                        CHAT_TAIL, CHAT_TAIL_GROUNDED, CHAT_TAIL_PLAIN,
                                        CHAT_HISTORY_HEADER, NOTICE_POSITIONS, NOTICE_PRIMARY,
                                        FEEDBACK_PROPOSAL_MAX_CHARS,
                                        PUBLIC_DEMO_FAMILY_KEYS, BenchmarkLimit, ChatActor,
                                        CooperatingActor, GroundedActor, SharedGeneration,
                                        NoticePositionActor, SupportModel,
                                        analyze, command_feedback, demonstration_manifest, freeze,
                                        main, notice_position_prompt, verify_notice_position_receipt,
                                        observed_environment, public_demonstrations, resolve_host_action,
                                        same_requested_action)
from scripts.collaboration_agent import CollaborationConfig, EGAB


class Helper:
    def __init__(self, *outputs):
        self.outputs = iter(outputs)
        self.requests = []

    def generate(self, messages, *, timeout):
        self.requests.append(deepcopy(messages))
        return ModelReply(json.dumps({"tool": "respond_to_main_agent", "arguments": next(self.outputs)}))


class Generation:
    def __init__(self, *outputs):
        self.outputs = iter(outputs)
        self.prompts = []
        self.calls = []
        self.limit_reason = None

    def __call__(self, prompt, **kwargs):
        self.prompts.append(prompt)
        self.calls.append({"role": "actor", "status": "completed"})
        return next(self.outputs)


class ChatTokenizer:
    def __init__(self):
        self.requests = []

    def apply_chat_template(self, messages, *, tokenize, add_generation_prompt):
        assert tokenize is False and add_generation_prompt is True
        self.requests.append(deepcopy(messages))
        return "\n".join(item["role"] + ": " + item["content"] for item in messages)


class ChatGeneration(Generation):
    def __init__(self, *outputs):
        super().__init__(*outputs)
        self.plan = {"model": "shared-test-model", "egab_max_new_tokens": 256}
        self.tokenizer = ChatTokenizer()

    def __call__(self, prompt, **kwargs):
        result = super().__call__(prompt, **kwargs)
        self.calls[-1].update(role=kwargs["role"], prompt=prompt, prompt_tokens=len(prompt),
                              generated_tokens=3, max_new_tokens=kwargs.get("max_new_tokens", 100))
        return result


def public_prompt_fixture():
    return {f"{prefix}_{key}_{index}": f"\n {prefix} {key} 示例 {index}\n\n"
            for prefix in ("react", "act") for key in PUBLIC_DEMO_FAMILY_KEYS.values()
            for index in range(3)}


@pytest.mark.parametrize("family,key", [
    ("pick_and_place", "put"), ("look_at_obj", "examine"),
    ("pick_clean_then_place", "clean"), ("pick_heat_then_place", "heat"),
    ("pick_cool_then_place", "cool"), ("pick_two_obj", "puttwo"),
])
def test_two_public_demonstrations_match_the_actor_family_and_order(family, key):
    prompts = public_prompt_fixture()
    examples = public_demonstrations(prompts, family)
    assert examples == [{"id": f"react_{key}_{index}", "text": prompts[f"react_{key}_{index}"]}
                        for index in (1, 0)]
    assert demonstration_manifest(examples) == [
        {"id": item["id"], "sha256": hashlib.sha256(item["text"].encode("utf-8")).hexdigest()}
        for item in examples]


def test_support_reference_message_is_independent_and_never_mutates_or_accumulates():
    examples = public_demonstrations(public_prompt_fixture(), "pick_cool_then_place")
    expected = deepcopy(examples)
    generation = ChatGeneration("reply one", "reply two")
    support = SupportModel(generation, reference_examples=examples)
    examples[0]["text"] = "caller mutation"
    messages = [{"role": "system", "content": "SYSTEM"},
                {"role": "user", "content": "CURRENT EPISODE"}]
    original = deepcopy(messages)
    for _ in range(2):
        reply = support.generate(messages, timeout=3)
        rendered = generation.tokenizer.requests[-1]
        assert len(rendered) == 3 and rendered[0] == original[0] and rendered[2] == original[1]
        assert rendered[1]["role"] == "user"
        assert "other episodes" in rendered[1]["content"]
        assert "not observations or evidence about the current episode" in rendered[1]["content"]
        assert rendered[1]["content"].index(expected[0]["text"]) < rendered[1]["content"].index(expected[1]["text"])
        assert all(generation.prompts[-1].count(item["text"]) == 1 for item in expected)
        assert reply.usage["prompt_tokens"] == generation.calls[-1]["prompt_tokens"]
        assert reply.usage["completion_tokens"] == 3
        assert messages == original
    assert [call["role"] for call in generation.calls] == ["egab", "egab"]


@pytest.mark.parametrize("cap,reason", [("calls", "shared model-call"), ("tokens", "shared generated-token")])
def test_support_with_public_examples_uses_the_shared_episode_caps(cap, reason):
    plan = {"model": "shared-test-model", "egab_max_new_tokens": 256,
            "wall_seconds_per_episode": 10, "max_generation_calls_per_episode": 1 if cap == "calls" else 2,
            "max_actor_calls": 29, "max_generated_tokens": 3 if cap == "tokens" else 100}
    generation = SharedGeneration(None, ChatTokenizer(), plan, None)
    generation.calls = [{"role": "actor", "generated_tokens": 3}]
    support = SupportModel(generation, public_demonstrations(public_prompt_fixture(), "look_at_obj"))
    with pytest.raises(BenchmarkLimit, match=reason):
        support.generate([{"role": "system", "content": "task"}], timeout=3)
    assert len(generation.calls) == 1


def test_public_references_are_not_echoed_into_the_main_actor_conversation():
    response = json.dumps({"tool": "respond_to_main_agent",
                           "arguments": {"kind": "suggestion", "message": "Go to cabinet 1."}})
    helper_generation = ChatGeneration(response)
    session = EGAB(SupportModel(helper_generation, public_demonstrations(
        public_prompt_fixture(), "pick_and_place"))).start("Find the plate")
    generation = Generation("ask_egab: help", "go to cabinet 1")
    actor = CooperatingActor(generation, session, 4)
    assert actor.complete("UNCHANGED NATIVE PROMPT\n>") == "go to cabinet 1"
    assert generation.prompts[0] == "UNCHANGED NATIVE PROMPT\n>"
    assert "[BEGIN PUBLIC EXAMPLE react_put_1]" in helper_generation.prompts[0]
    assert all("[BEGIN PUBLIC EXAMPLE" not in prompt for prompt in generation.prompts)
    assert "public_demonstrations" not in json.dumps(actor.exchanges)


def test_freeze_pins_the_two_public_demo_hashes_for_every_family(tmp_path):
    pilot = tmp_path / "pilot"
    pilot.mkdir()
    tasks = [{"id": family, "family": family} for family in PUBLIC_DEMO_FAMILY_KEYS]
    previous = {"split": "valid_seen", "max_decisions": 29, "tasks": tasks,
                "paper": "test paper", "upstream_commit": "pinned", "model": "test model",
                "model_revision": "pinned", "train_eval": "eval_in_distribution"}
    (pilot / "pilot-plan.json").write_text(json.dumps(previous))
    prompts = public_prompt_fixture()
    for name in ("run_pilot.py", "upstream-base-config.yaml", "sag-upstream/SAG_alfworld.py",
                 "hf-pinned-tree.json", "model-path.txt"):
        path = pilot / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("frozen fixture")
    prompt_path = pilot / "sag-upstream/prompots/alfworld_3prompts_1.json"
    prompt_path.parent.mkdir(parents=True)
    prompt_path.write_text(json.dumps(prompts))
    plan = freeze(pilot, tmp_path / "campaign")
    assert plan["public_demonstrations"] == {
        task["id"]: demonstration_manifest(public_demonstrations(prompts, task["family"])) for task in tasks}
    assert "Both models receive the same two" in plan["information"]
    assert "not evidence about this episode" in plan["information"]
    assert plan["collaboration_interface_revision"] == 4
    assert set(plan["egab_auto_triggers"]) == {"stagnation", "low_actor_budget"}
    assert all("at most once per episode" in text
               for text in plan["egab_auto_triggers"].values())
    assert "continuation marker" in plan["egab_instruction_placement"]
    assert plan["egab_post_reply_action_required"] is False
    assert plan["egab_host_validation_feedback"] is False
    assert {"scripts/collaboration_domain.py", "scripts/collaboration_information.py"} <= set(plan["source_hashes"])
    # Revision 4 records the exact notice it froze, so a later run cannot
    # silently drift to different wording at the same revision number.
    assert plan["egab_notice_text"] == CHAT_TAIL.replace("{requests}", "<requests>")


def test_freeze_revision_5_switches_only_the_notice_text(tmp_path):
    pilot = tmp_path / "pilot"
    pilot.mkdir()
    tasks = [{"id": "pick_and_place", "family": "pick_and_place"}]
    previous = {"split": "valid_seen", "max_decisions": 29, "tasks": tasks,
                "paper": "test paper", "upstream_commit": "pinned", "model": "test model",
                "model_revision": "pinned", "train_eval": "eval_in_distribution"}
    (pilot / "pilot-plan.json").write_text(json.dumps(previous))
    prompts = public_prompt_fixture()
    for name in ("run_pilot.py", "upstream-base-config.yaml", "sag-upstream/SAG_alfworld.py",
                 "hf-pinned-tree.json", "model-path.txt"):
        path = pilot / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("frozen fixture")
    prompt_path = pilot / "sag-upstream/prompots/alfworld_3prompts_1.json"
    prompt_path.parent.mkdir(parents=True)
    prompt_path.write_text(json.dumps(prompts))
    four = freeze(pilot, tmp_path / "campaign4")
    five = freeze(pilot, tmp_path / "campaign5", revision=5)
    assert five["collaboration_interface_revision"] == 5
    assert five["egab_notice_text"] == CHAT_TAIL_PLAIN.replace("{requests}", "<requests>")
    assert "`think: <reasoning>`" not in five["egab_notice_text"]
    # Everything except the identity fields is shared with revision 4.
    differing = {key for key in four if four[key] != five[key]}
    assert differing == {"campaign", "collaboration_interface_revision", "egab_notice_text"}


def test_freeze_revision_6_records_every_new_switch(tmp_path):
    pilot = tmp_path / "pilot"
    pilot.mkdir()
    tasks = [{"id": "pick_and_place", "family": "pick_and_place"}]
    previous = {"split": "valid_seen", "max_decisions": 29, "tasks": tasks,
                "paper": "test paper", "upstream_commit": "pinned", "model": "test model",
                "model_revision": "pinned", "train_eval": "eval_in_distribution"}
    (pilot / "pilot-plan.json").write_text(json.dumps(previous))
    prompts = public_prompt_fixture()
    for name in ("run_pilot.py", "upstream-base-config.yaml", "sag-upstream/SAG_alfworld.py",
                 "hf-pinned-tree.json", "model-path.txt"):
        path = pilot / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("frozen fixture")
    prompt_path = pilot / "sag-upstream/prompots/alfworld_3prompts_1.json"
    prompt_path.parent.mkdir(parents=True)
    prompt_path.write_text(json.dumps(prompts))
    six = freeze(pilot, tmp_path / "campaign6", revision=6)
    assert six["collaboration_interface_revision"] == 6
    assert six["egab_notice_text"] == CHAT_TAIL_GROUNDED.replace("{requests}", "<requests>")
    # The trigger is no longer "once per episode": every repeated public step
    # counts, so the frozen text has to say so.
    assert "every time 2 identical" in six["egab_auto_triggers"]["stagnation"]
    assert "at most once per episode" in six["egab_auto_triggers"]["low_actor_budget"]
    assert "every K=2" in six["egab_loop_trigger"]
    assert six["egab_evidence_pack"] is True
    assert six["egab_reply_command_gate"] is True
    assert six["egab_reply_command_gate_max_attempts"] == 2
    assert set(six["egab_reply_command_gate_ungated_kinds"]) == {"question", "abstain"}
    assert six["egab_command_identity_guard"] is True
    assert six["egab_command_identity_guard_min_actor_calls_left"] == 4
    assert six["egab_command_identity_guard_max_refusals"] == 3
    assert set(six["egab_command_identity_guard_exempt_prefixes"]) == {
        "go to ", "look around", "inventory", "help", "put ", "move ", "drop "}
    assert six["egab_post_reply_action_required"] is True
    assert six["egab_host_validation_feedback"] is False
    with pytest.raises(ValueError, match="Unknown collaboration interface revision"):
        freeze(pilot, tmp_path / "campaign7", revision=7)


def test_freeze_records_the_hard_request_ceiling_as_its_own_switch(tmp_path):
    pilot = tmp_path / "pilot"
    pilot.mkdir()
    tasks = [{"id": "pick_and_place", "family": "pick_and_place"}]
    previous = {"split": "valid_seen", "max_decisions": 29, "tasks": tasks,
                "paper": "test paper", "upstream_commit": "pinned", "model": "test model",
                "model_revision": "pinned", "train_eval": "eval_in_distribution"}
    (pilot / "pilot-plan.json").write_text(json.dumps(previous))
    prompts = public_prompt_fixture()
    for name in ("run_pilot.py", "upstream-base-config.yaml", "sag-upstream/SAG_alfworld.py",
                 "hf-pinned-tree.json", "model-path.txt"):
        path = pilot / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("frozen fixture")
    prompt_path = pilot / "sag-upstream/prompots/alfworld_3prompts_1.json"
    prompt_path.parent.mkdir(parents=True)
    prompt_path.write_text(json.dumps(prompts))
    plain = freeze(pilot, tmp_path / "campaign", revision=5)
    bounded = freeze(pilot, tmp_path / "campaign-bounded", revision=5,
                     hard_request_ceiling=True)
    assert plain["egab_hard_request_ceiling"] is False
    assert bounded["egab_hard_request_ceiling"] is True
    # The bound is a host switch, not a prompt change: the notice is identical.
    assert bounded["egab_notice_text"] == plain["egab_notice_text"]
    differing = {key for key in plain if plain[key] != bounded[key]}
    assert differing == {"campaign", "egab_hard_request_ceiling"}


def _pilot_fixture(root, tasks):
    root.mkdir()
    previous = {"split": "valid_seen", "max_decisions": 29, "tasks": tasks,
                "paper": "test paper", "upstream_commit": "pinned", "model": "test model",
                "model_revision": "pinned", "train_eval": "eval_in_distribution"}
    (root / "pilot-plan.json").write_text(json.dumps(previous))
    for name in ("run_pilot.py", "upstream-base-config.yaml", "sag-upstream/SAG_alfworld.py",
                 "hf-pinned-tree.json", "model-path.txt"):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("frozen fixture")
    prompt_path = root / "sag-upstream/prompots/alfworld_3prompts_1.json"
    prompt_path.parent.mkdir(parents=True)
    prompt_path.write_text(json.dumps(public_prompt_fixture()))


def test_freeze_extends_the_pilot_only_additively_from_a_wider_pool(tmp_path):
    first = {"id": "pick_and_place-00", "family": "pick_and_place",
             "gamefile": "json_2.1.1/valid_seen/a/game.tw-pddl", "sha256": "a" * 64}
    second = {"id": "pick_and_place-01", "family": "pick_and_place",
              "gamefile": "json_2.1.1/valid_seen/b/game.tw-pddl", "sha256": "b" * 64}
    third = {"id": "pick_and_place-02", "family": "pick_and_place",
             "gamefile": "json_2.1.1/valid_seen/c/game.tw-pddl", "sha256": "c" * 64}
    pilot = tmp_path / "pilot"
    _pilot_fixture(pilot, [first, second])
    pool = tmp_path / "pool30-plan.json"
    pool.write_text(json.dumps({"split": "valid_seen", "train_eval": "eval_in_distribution",
                                "selection": "First five per family; no outcome filtering",
                                # A pool may annotate a carried-over task, but it
                                # may not restate any field the pilot froze.
                                "tasks": [dict(first, in_pilot12=True),
                                          dict(second, in_pilot12=True), third]}))
    plan = freeze(pilot, tmp_path / "campaign", revision=6, pool=pool)
    assert [task["id"] for task in plan["tasks"]] == ["pick_and_place-00", "pick_and_place-01",
                                                     "pick_and_place-02"]
    assert plan["tasks"][2] == third
    assert plan["tasks"][0]["in_pilot12"] is True
    assert plan["pool"] == {"path": str(pool), "sha256": hashlib.sha256(
        pool.read_bytes()).hexdigest(), "tasks": 3}
    assert "3 previously exposed tasks from the wider frozen pool" in plan["scope"]
    assert len(plan["schedule"]) == 6

    # A pool that quietly renames or re-hashes a pilot task is refused.
    renamed = dict(second, id="pick_and_place-09")
    pool.write_text(json.dumps({"split": "valid_seen", "train_eval": "eval_in_distribution",
                                "selection": "First five per family; no outcome filtering",
                                "tasks": [first, renamed, third]}))
    with pytest.raises(ValueError, match="Pool changed a pilot task"):
        freeze(pilot, tmp_path / "campaign-renamed", revision=6, pool=pool)

    # So is a pool that does not say its selection was outcome-blind.
    pool.write_text(json.dumps({"split": "valid_seen", "train_eval": "eval_in_distribution",
                                "selection": "First five per family",
                                "tasks": [first, second, third]}))
    with pytest.raises(ValueError, match="not recorded as outcome-blind"):
        freeze(pilot, tmp_path / "campaign-blind", revision=6, pool=pool)


def test_host_normalization_checks_raw_proposal_before_stripping_action_prefix():
    calls = []

    def canonicalize(text, valid):
        calls.append(text)
        return {"Action: open cabinet 1": "go to cabinet 2",
                "open cabinet 1": "examine cabinet 1"}.get(text)

    assert resolve_host_action("Action: open cabinet 1", [], canonicalize) == "go to cabinet 2"
    assert calls == ["Action: open cabinet 1"]
    calls.clear()
    assert resolve_host_action("action: open cabinet 1", [], canonicalize) == "examine cabinet 1"
    assert calls == ["action: open cabinet 1", "open cabinet 1"]


def test_post_help_rejects_fuzzy_mapping_to_wrong_destination_before_execution():
    helper = Helper({"kind": "suggestion", "message": "Place book 1 on desk 1."})
    session = EGAB(helper).start("Place two books on desk 1")
    generation = Generation("ask_egab: What next?", "move book 1 to desk 1", "go to desk 1")
    resolved = {"move book 1 to desk 1": "move book 1 to bed 1",
                "go to desk 1": "go to desk 1"}
    actor = CooperatingActor(generation, session, 4, resolve_action=resolved.get)
    assert actor.complete("TASK TRACE\n>") == "go to desk 1"
    followup = actor.exchanges[0]["followup"]
    assert followup["selected_action"] == "go to desk 1"
    assert followup["rejected_outputs"] == [{"proposal": "move book 1 to desk 1",
        "resolved_action": "move book 1 to bed 1", "reason": "normalized_to_different_action"}]
    assert "move book 1 to bed 1" in generation.prompts[-1]
    assert "first output go to <that location>" in generation.prompts[-1]
    assert "Choose the navigation or interaction command yourself" in generation.prompts[-1]
    assert same_requested_action("Action: GO  to  desk 1", "go to desk 1")
    assert not same_requested_action("examine cabinet 2", "examine cabinet 7")


def test_actor_can_act_without_requesting_help():
    helper = Helper()
    session = EGAB(helper).start("Put the blue box on the table")
    generation = Generation("take blue box 1 from shelf 1")
    actor = CooperatingActor(generation, session, 4)
    assert actor.complete("ORIGINAL PROMPT\n>") == "take blue box 1 from shelf 1"
    assert not helper.requests and not actor.exchanges
    assert generation.prompts == ["ORIGINAL PROMPT\n>"]


def actor_exchange(index, *, question=None, message=None, kind="suggestion", **reply_fields):
    return {"question": question or f"What next {index}?",
            "reply": {"reply_id": f"reply-{index}", "kind": kind,
                      "message": message or f"Inspect location {index}.", **reply_fields}}


def actor_prefix_json(prompt):
    marker = "YOUR EGAB CONVERSATION (advice, not executed actions):\n"
    _, found, body = prompt.partition(marker)
    assert found
    payload, end = json.JSONDecoder().raw_decode(body)
    return payload, body[end:]


def test_actor_prefix_excludes_large_evidence_costs_and_receipt_context():
    helper = Helper()
    session = EGAB(helper).start("Find the plate")
    generation = Generation("go to cabinet 1")
    actor = CooperatingActor(generation, session, 4)
    progress = {"completed": "Plate found.", "remaining": "Place the plate.", "evidence_ids": ["O2"]}
    exchange = actor_exchange(1, evidence=[{"observation": "EVIDENCE_TEXT" * 10000}],
                              cost={"usage": "TOKEN_COST" * 10000}, progress=progress)
    exchange.update(context={"previous_command_feedback": {"note": "HOST_FEEDBACK" * 10000}},
                    followup={"outcome": "FOLLOWUP_RECEIPT" * 10000},
                    recent_main_agent_outputs=["RAW_MODEL_OUTPUT" * 10000],
                    public_demonstrations=["DEMO_MANIFEST" * 10000])
    actor.exchanges = [exchange]
    original = deepcopy(exchange)
    native = "NATIVE TASK TRANSCRIPT\n>"
    assert actor.complete(native) == "go to cabinet 1"
    visible, suffix = actor_prefix_json(generation.prompts[-1])
    assert suffix == "\n\n" + native
    assert visible["omitted_exchanges"] == 0
    reply = visible["recent"][0]["reply"]
    assert set(visible["recent"][0]) == {"question", "reply"}
    assert set(reply) == {"reply_id", "kind", "message", "progress", "progress_note"}
    assert reply["progress"] == progress and "model interpretation" in reply["progress_note"]
    assert all(text not in generation.prompts[-1] for text in
               ("EVIDENCE_TEXT", "TOKEN_COST", "HOST_FEEDBACK", "FOLLOWUP_RECEIPT",
                "RAW_MODEL_OUTPUT", "DEMO_MANIFEST"))
    assert len(generation.prompts[-1]) < 1500 and not helper.requests
    assert exchange == original  # Audit receipts retain their complete contents.


def test_actor_prefix_omits_whole_old_turns_and_keeps_parseable_latest_advice():
    session = EGAB(Helper()).start("Find the plate")
    generation = Generation("go to cabinet 1", "go to cabinet 1")
    actor = CooperatingActor(generation, session, 4)
    latest = actor_exchange(4, question='Where is "plate"?\nNext step?',
                            message='Use the public "plate" observation.\nInspect 柜子 1.')
    actor.exchanges = [actor_exchange(index, message=f"OLD_{index} " * 1000)
                       for index in range(1, 4)] + [latest]
    for _ in range(2):
        assert actor.complete("NATIVE TASK TRANSCRIPT\n>") == "go to cabinet 1"
        visible, suffix = actor_prefix_json(generation.prompts[-1])
        assert visible == {"recent": [latest], "omitted_exchanges": 3}
        assert suffix == "\n\nNATIVE TASK TRANSCRIPT\n>"
        assert all(f"OLD_{index}" not in generation.prompts[-1] for index in range(1, 4))
        assert len(json.dumps(visible, ensure_ascii=False)) <= ACTOR_CONVERSATION_MAX_CHARS
    assert generation.prompts[0] == generation.prompts[1]


def test_actor_prefix_keeps_latest_and_linked_clarification_complete_even_over_target():
    session = EGAB(Helper()).start("Find the plate")
    generation = Generation("look around")
    actor = CooperatingActor(generation, session, 4)
    clarification = actor_exchange(2, kind="question", message="Which box does the task name?")
    latest = actor_exchange(3, question="The blue box. " * 300,
                            message="Complete latest advice. " * 150, in_reply_to="reply-2")
    actor.exchanges = [actor_exchange(1)] + [clarification, latest]
    assert actor.complete("NATIVE TASK TRANSCRIPT\n>") == "look around"
    visible, suffix = actor_prefix_json(generation.prompts[-1])
    assert visible == {"recent": [clarification, latest], "omitted_exchanges": 1}
    assert suffix == "\n\nNATIVE TASK TRANSCRIPT\n>"
    assert len(json.dumps(visible, ensure_ascii=False)) > ACTOR_CONVERSATION_MAX_CHARS


def test_voluntary_question_can_continue_after_public_environment_observation():
    helper = Helper({"kind": "question", "message": "Which box does the task name?"},
                    {"kind": "suggestion", "message": "Take the red box."})
    session = EGAB(helper).start("Put the blue box on the table")
    generation = Generation("ask_egab: Which box should I take?", "look around",
                            "ask_egab: I observed the blue box", "take blue box 1 from shelf 1")
    actor = CooperatingActor(generation, session, 4)
    assert actor.complete("PROMPT\n>") == "look around"
    question_id = actor.exchanges[0]["reply"]["reply_id"]
    session.observe(action="look around", observation="A blue box is on shelf 1")
    assert actor.complete("PROMPT with actual observation\n>") == "take blue box 1 from shelf 1"
    assert actor.exchanges[1]["reply"]["in_reply_to"] == question_id
    assert session.pending_question is None
    assert "A blue box is on shelf 1" in json.dumps(helper.requests[-1])
    assert len(generation.calls) == 4 and session.report()["model_calls"] == 2
    assert "Take the red box" in generation.prompts[-1]  # The main actor ignores it.
    first_visible, _ = actor_prefix_json(generation.prompts[1])
    assert first_visible["recent"][-1]["reply"]["kind"] == "question"
    assert first_visible["recent"][-1]["reply"]["message"] == "Which box does the task name?"
    second_visible, _ = actor_prefix_json(generation.prompts[-1])
    assert second_visible["recent"][-1]["reply"]["in_reply_to"] == question_id
    assert second_visible["recent"][0]["reply"]["message"] == "Which box does the task name?"


def test_two_normal_opening_thoughts_do_not_trigger_egab():
    helper = Helper({"kind": "suggestion", "message": "Go to cabinet 1."})
    session = EGAB(helper).start("Find the plate")
    generation = Generation("think: I should locate the plate first.",
                            "think: It may be in a cabinet.", "go to cabinet 1")
    actor = CooperatingActor(generation, session, 4)

    assert actor.complete("TASK TRACE\n>").startswith("think:")
    assert actor.complete("TASK TRACE\n>").startswith("think:")
    assert actor.complete("TASK TRACE\n>") == "go to cabinet 1"
    assert not helper.requests and not actor.exchanges
    assert generation.prompts == ["TASK TRACE\n>"] * 3


def test_four_thoughts_trigger_egab_and_keep_raw_reasoning_only_in_audit():
    assert AUTO_HELP_THINK_STREAK == 4
    assert AUTO_HELP_RECENT_OUTPUTS == 4
    helper = Helper({"kind": "suggestion", "message": "Go to cabinet 1 and inspect it."})
    session = EGAB(helper).start("Find the plate and place it in cabinet")
    thoughts = [f"think: maybe cabinet {i}" for i in range(1, 5)]
    generation = Generation(*thoughts, "go to cabinet 1")
    actor = CooperatingActor(generation, session, 4)

    for thought in thoughts:
        assert actor.complete("TASK TRACE\n>") == thought
    assert not helper.requests  # The fourth thought completes the streak.
    assert generation.prompts == ["TASK TRACE\n>"] * 4
    assert actor.complete("TASK TRACE\n>") == "go to cabinet 1"
    assert actor.exchanges[0]["trigger"] == "stagnation"
    assert len(helper.requests) == 1
    assert "consecutive thought-only turns" in json.dumps(helper.requests[0])
    audit = actor.exchanges[0]["recent_main_agent_outputs"]
    assert [item["text"] for item in audit] == thoughts
    assert all(item["verified"] is False for item in audit)
    assert "recent_main_agent_outputs" not in actor.exchanges[0]["context"]
    assert all(thought not in json.dumps(helper.requests[0]) for thought in thoughts)
    assert "recent_main_agent_outputs" not in generation.prompts[-1]
    assert "Output exactly one concrete environment command" in generation.prompts[-1]
    assert generation.prompts[-1].endswith("\n>")
    assert generation.prompts[-1].index("TASK TRACE") < generation.prompts[-1].index("EGAB has replied")


def test_after_help_actor_retries_thought_only_output_within_fixed_call_cap():
    helper = Helper({"kind": "suggestion", "message": "Go to cabinet 1 and inspect it."})
    session = EGAB(helper).start("Find the plate")
    generation = Generation("ask_egab: Where should I look?", "think: I should go there.",
                            "think: I will now inspect it.", "go to cabinet 1")
    actor = CooperatingActor(generation, session, 4)

    assert actor.complete("TASK TRACE\n>") == "go to cabinet 1"
    assert len(generation.calls) == 4  # One request plus at most three action retries.
    assert all("Output only that command/request" in prompt for prompt in generation.prompts[2:])
    assert actor.exchanges[0]["trigger"] == "voluntary"
    assert actor.exchanges[0]["recent_main_agent_outputs"] == [
        {"actor_call": 1, "text": "ask_egab: Where should I look?", "verified": False}
    ]
    assert "recent_main_agent_outputs" not in json.dumps(helper.requests[0])
    assert actor.exchanges[0]["followup"] == {
        "actor_calls": 3, "outcome": "environment_action", "last_output": "go to cabinet 1",
        "selected_action": "go to cabinet 1", "rejected_outputs": [], "public_steps_before": 0
    }


def test_post_help_rejects_proposal_that_normalizes_to_repeated_action_and_puts_advice_at_prompt_tail():
    helper = Helper({"kind": "suggestion", "message": "Check another cabinet or the dining table."})
    session = EGAB(helper).start("Put the cool plate in a cabinet")
    session.observe(action="examine cabinet 1", observation="The cabinet is empty.")
    session.observe(action="examine cabinet 1", observation="The cabinet is empty.")
    generation = Generation("open cabinet 1", "go to diningtable 1")

    def resolve(candidate):
        # Mirrors the frozen SAG canonicalizer's consequential fuzzy mapping.
        return {"open cabinet 1": "examine cabinet 1",
                "go to diningtable 1": "go to diningtable 1"}.get(candidate.strip())

    actor = CooperatingActor(generation, session, 4, resolve_action=resolve)
    assert actor.complete("NATIVE FEW-SHOT\nTASK TRACE\n>") == "go to diningtable 1"
    assert len(generation.calls) == 2
    first, retry = generation.prompts
    assert first.index("TASK TRACE") < first.index("EGAB has replied") < first.rindex("Check another cabinet")
    assert first.endswith("Choose a different command.\n>")
    assert "The last proposed command was rejected" in retry
    assert '"resolved_action": "examine cabinet 1"' in retry
    assert actor.exchanges[0]["followup"] == {
        "actor_calls": 2, "outcome": "environment_action", "last_output": "go to diningtable 1",
        "selected_action": "go to diningtable 1",
        "rejected_outputs": [{"proposal": "open cabinet 1", "resolved_action": "examine cabinet 1",
                              "reason": "repeats_same_action_and_observation"}], "public_steps_before": 2
    }


@pytest.mark.parametrize("resolved,reason", [
    ("examine cabinet 1", "repeats_same_action_and_observation"), (None, "not_resolvable")
])
def test_post_help_unresolvable_commands_never_reach_host_fuzzy_fallback(resolved, reason):
    helper = Helper({"kind": "suggestion", "message": "Check another location."})
    session = EGAB(helper).start("Find the plate")
    session.observe(action="examine cabinet 1", observation="The cabinet is empty.")
    session.observe(action="examine cabinet 1", observation="The cabinet is empty.")
    generation = Generation("open cabinet 1", "open cabinet 1", "open cabinet 1", "open cabinet 1")
    actor = CooperatingActor(generation, session, 4, resolve_action=lambda candidate: resolved)

    result = actor.complete("TASK TRACE\n>")
    assert result.startswith("think: No executable recovery command was selected")
    assert len(generation.calls) == 4
    assert actor.exchanges[0]["followup"]["outcome"] == "unresolved_output_budget_exhausted"
    assert len(actor.exchanges[0]["followup"]["rejected_outputs"]) == 4
    assert all(item["reason"] == reason
               for item in actor.exchanges[0]["followup"]["rejected_outputs"])


def test_shared_budget_exhaustion_preserves_rejected_followup_receipt():
    helper = Helper({"kind": "suggestion", "message": "Choose another action."})
    session = EGAB(helper).start("Find the plate")

    class CappedGeneration(Generation):
        def __call__(self, prompt, **kwargs):
            if len(self.calls) >= 2:
                self.limit_reason = "actor model-call cap reached"
                raise BenchmarkLimit(self.limit_reason)
            return super().__call__(prompt, **kwargs)

    generation = CappedGeneration("ask_egab: help", "not a command")
    actor = CooperatingActor(generation, session, 4, resolve_action=lambda candidate: None)
    with pytest.raises(BenchmarkLimit, match="actor model-call cap"):
        actor.complete("TASK TRACE\n>")
    followup = actor.exchanges[0]["followup"]
    assert followup["actor_calls"] == 1 and followup["outcome"] == "budget_during_followup"
    assert followup["rejected_outputs"] == [{"proposal": "not a command", "reason": "not_resolvable"}]


@pytest.mark.parametrize("next_trigger", ["voluntary", "low_actor_budget"])
def test_next_helper_request_sees_bounded_host_validation_without_private_fields(next_trigger):
    helper = Helper({"kind": "suggestion", "message": "Try cabinet 1."},
                    {"kind": "suggestion", "message": "Try cabinet 2 instead."})
    session = EGAB(helper).start("Find the plate")
    rejected = "bad command " * 100
    outputs = ["ask_egab: help", rejected, "go to cabinet 1"]
    if next_trigger == "voluntary":
        outputs.append("ask_egab: What should I try after that?")
    generation = Generation(*outputs, "go to cabinet 2")
    actor = CooperatingActor(generation, session, 4,
                             resolve_action=lambda text: text if text.startswith("go to cabinet") else None)
    assert actor.complete("TASK TRACE\n>") == "go to cabinet 1"
    assert "previous_command_feedback" not in actor.exchanges[0]["context"]
    first = actor.exchanges[0]
    first["followup"].update(last_output="PRIVATE_LAST_OUTPUT", reward=1, won=True,
                             info={"gamefile": "PRIVATE_GAME_FILE"})
    first["followup"]["rejected_outputs"][0]["info"] = "PRIVATE_REJECTION_INFO"
    session.observe(action="go to cabinet 1", observation="The cabinet is empty.")
    if next_trigger == "low_actor_budget":
        generation.calls.extend({"role": "actor", "status": "completed"} for _ in range(18))
    assert actor.complete("TASK TRACE WITH PUBLIC OBSERVATION\n>") == "go to cabinet 2"
    assert actor.exchanges[1]["trigger"] == next_trigger
    feedback = actor.exchanges[1]["context"]["previous_command_feedback"]
    assert feedback == command_feedback(first)
    assert feedback["source"] == "host_validation_feedback"
    assert "not an environment observation" in feedback["note"]
    assert feedback["reply_id"] == first["reply"]["reply_id"]
    assert feedback["outcome"] == "environment_action"
    assert feedback["selected_action"] == "go to cabinet 1"
    assert feedback["rejected_outputs"] == [
        {"proposal": rejected[:FEEDBACK_PROPOSAL_MAX_CHARS], "reason": "not_resolvable"}]
    request = json.dumps(helper.requests[-1])
    assert "host_validation_feedback" in request and "not_resolvable" in request
    assert "The cabinet is empty." in request
    assert all(secret not in request for secret in
               ("PRIVATE_LAST_OUTPUT", "PRIVATE_GAME_FILE", "PRIVATE_REJECTION_INFO"))
    assert "recent_main_agent_outputs" not in request
    assert len(helper.requests) == 2


def test_identical_public_action_outcomes_trigger_egab():
    helper = Helper({"kind": "suggestion", "message": "Try a different location."})
    session = EGAB(helper).start("Find the plate")
    session.observe(action="examine cabinet 1", observation="The cabinet is empty.")
    session.observe(action="examine cabinet 1", observation="The cabinet is empty.")
    generation = Generation("go to cabinet 2")
    actor = CooperatingActor(generation, session, 4)

    assert actor.complete("TASK TRACE\n>") == "go to cabinet 2"
    assert actor.exchanges[0]["trigger"] == "stagnation"
    assert "same public environment action" in json.dumps(helper.requests[0])


def test_last_eight_actor_calls_trigger_one_budget_check_in():
    helper = Helper({"kind": "suggestion", "message": "Prioritize remaining required subgoals."})
    session = EGAB(helper).start("Find two books and put them on the desk")
    generation = Generation("go to bed 1")
    generation.calls = [{"role": "actor", "status": "completed"} for _ in range(21)]
    actor = CooperatingActor(generation, session, 4, max_actor_calls=29)

    assert actor.complete("TASK TRACE\n>") == "go to bed 1"
    assert actor.exchanges[0]["trigger"] == "low_actor_budget"
    assert "actor_calls_remaining" in json.dumps(helper.requests[0])


def chat_exchange(question, status="ok", trigger="voluntary", **extra):
    reply = {"reply_id": "reply-000001", "status": status, "message": "Narrow finding.",
             "sources": [], "delivered_evidence": []}
    value = {"question": question, "trigger": trigger,
             "context": {"actor_calls_used": 1, "actor_calls_remaining": 28}, "reply": reply}
    value.update(extra)
    return value


def test_chat_actor_appends_its_notice_at_the_continuation_point():
    helper = Helper()
    session = EGAB(helper).start("Find the plate")
    native = "NATIVE TASK TRANSCRIPT\n[END PUBLIC EXAMPLE react_put_1]\n>"
    generation = Generation("go to cabinet 1")
    actor = ChatActor(generation, session, max_actor_calls=29, max_requests=4)
    assert actor.complete(native) == "go to cabinet 1"
    prompt = generation.prompts[0]
    assert prompt.startswith(native[:-1].rstrip() + "\n")
    assert prompt.endswith(CHAT_TAIL.format(requests=4) + "\n>")
    # Nothing is prepended: the demonstrations still sit at the prompt head.
    assert not prompt.startswith("OPTIONAL COLLABORATION TOOL:")
    assert prompt.index("[END PUBLIC EXAMPLE react_put_1]") < prompt.index(
        "OPTIONAL COLLABORATION TOOL:")
    assert not helper.requests and not actor.exchanges


def test_revision_5_notice_differs_from_revision_4_only_by_the_think_menu():
    helper = Helper()
    session = EGAB(helper).start("Find the plate")
    native = "NATIVE TASK TRANSCRIPT\n[END PUBLIC EXAMPLE react_put_1]\n>"
    generation = Generation("go to cabinet 1")
    actor = ChatActor(generation, session, max_actor_calls=29, max_requests=4, revision=5)
    assert actor.complete(native) == "go to cabinet 1"
    prompt = generation.prompts[0]
    assert prompt.endswith(CHAT_TAIL_PLAIN.format(requests=4) + "\n>")
    assert "`think: <reasoning>`" not in prompt
    assert "`ask_egab: <specific question>`" in prompt
    assert prompt.index("[END PUBLIC EXAMPLE react_put_1]") < prompt.index(
        "OPTIONAL COLLABORATION TOOL:")
    assert CHAT_TAIL_PLAIN == CHAT_TAIL.replace(
        "one of: `think: <reasoning>`, one household command", "one household command")


@pytest.mark.parametrize("message,command", [
    ("inventory", "inventory"), ("look.", "look"),
    ("Action: inventory", "inventory"), ("look around", "look around"),
])
def test_revision_6_delivers_legal_observation_commands_without_a_reask(message, command):
    helper = Helper({"message": message, "sources": []})
    session = EGAB(helper, config=CollaborationConfig(max_requests=4)).start("Find the plate")
    generation = Generation("ask_egab: What should I inspect?", command)
    actor = GroundedActor(generation, session, max_requests=4,
                          resolve_action=lambda proposal: proposal if proposal == command else None)
    assert actor.complete("TASK TRACE\n>") == command
    assert len(helper.requests) == len(actor.exchanges) == 1
    assert actor.exchanges[0]["advice_gate"]["outcome"] == "delivered"
    assert actor.exchanges[0]["reply"]["message"] == command


def test_hard_request_ceiling_stops_the_episode_instead_of_refusing_forever():
    replies = [{"message": "Advice %d." % i, "sources": []} for i in range(4)]
    session = EGAB(Helper(*replies), config=CollaborationConfig(max_requests=4)).start(
        "Find the plate")
    generation = Generation(*("ask_egab: question %d" % i for i in range(8)), "go to cabinet 1")
    actor = ChatActor(generation, session, max_actor_calls=29, max_requests=4,
                      hard_request_ceiling=True)
    # Four asks are delivered; the fifth would have been refused, so the episode
    # ends there instead of spending turns on refusals.
    with pytest.raises(BenchmarkLimit, match="request_ceiling_reached"):
        actor.complete("TASK TRACE\n>")
    assert len(actor.exchanges) == 4
    assert all(item["reply"]["status"] != "request_limit" for item in actor.exchanges)
    assert len(generation.calls) == 5

    # The same script without the bound spends every remaining turn on refusals.
    session = EGAB(Helper(*replies), config=CollaborationConfig(max_requests=4)).start(
        "Find the plate")
    generation = Generation(*("ask_egab: question %d" % i for i in range(8)), "go to cabinet 1")
    actor = ChatActor(generation, session, max_actor_calls=8, max_requests=4)
    with pytest.raises(BenchmarkLimit, match="actor_call_limit"):
        actor.complete("TASK TRACE\n>")
    # Nine exchanges: one low-budget check-in (the whole allowance sits inside the
    # final eight calls) plus eight voluntary asks. The check-in spends one of the
    # four deliveries, so five asks are refused, and five actor turns that could
    # have been environment actions are spent on refusals instead.
    assert len(actor.exchanges) == 9
    assert sum(item["reply"]["status"] == "request_limit" for item in actor.exchanges) == 5


def test_chat_actor_stagnation_and_budget_checks_are_each_bounded_once():
    helper = Helper({"message": "Go to cabinet 1.", "sources": []},
                    {"message": "Report the remaining steps.", "sources": []})
    session = EGAB(helper, config=CollaborationConfig(max_requests=4)).start(
        "Find the plate and place it in cabinet")
    generation = Generation("go to cabinet 2", "go to cabinet 2", "go to cabinet 2")
    # Two identical public steps are the stagnation signal; the count of actor
    # calls also puts the episode inside its final eight calls.
    session.observe(action="examine cabinet 1", observation="The cabinet is empty.")
    session.observe(action="examine cabinet 1", observation="The cabinet is empty.")
    generation.calls = [{"role": "actor", "status": "completed"} for _ in range(22)]
    actor = ChatActor(generation, session, max_actor_calls=29, max_requests=4)
    assert actor.complete("TASK TRACE\n>") == "go to cabinet 2"
    assert [item["trigger"] for item in actor.exchanges] == ["stagnation"]
    assert actor.exchanges[0]["context"]["automatic_trigger"] == "stagnation"

    assert actor.complete("TASK TRACE\n>") == "go to cabinet 2"
    assert [item["trigger"] for item in actor.exchanges] == ["stagnation", "low_actor_budget"]
    assert actor.exchanges[1]["context"]["automatic_trigger"] == "low_actor_budget"

    generation.calls.extend({"role": "actor", "status": "completed"} for _ in range(2))
    assert actor.complete("TASK TRACE\n>") == "go to cabinet 2"
    assert len(actor.exchanges) == 2  # Neither automatic trigger repeats.
    assert len(helper.requests) == 2


def test_chat_actor_voluntary_chat_continues_with_its_question_in_the_tail():
    helper = Helper({"message": "Take the red box.", "sources": []})
    session = EGAB(helper, config=CollaborationConfig(max_requests=4)).start(
        "Put the blue box on the table")
    generation = Generation("ask_egab: Which box should I take?", "take blue box 1 from shelf 1",
                            "take blue box 1 from shelf 1")
    actor = ChatActor(generation, session, max_actor_calls=29, max_requests=4)
    assert actor.complete("TASK TRACE\n>") == "take blue box 1 from shelf 1"
    assert [item["trigger"] for item in actor.exchanges] == ["voluntary"]
    assert "automatic_trigger" not in actor.exchanges[0]["context"]
    assert "Which box should I take?" in json.dumps(helper.requests[0])
    continuation = generation.prompts[1]
    assert "EGAB CHAT SO FAR" in continuation
    assert "Take the red box." in continuation
    assert "Requests left in this episode: 3." in continuation
    assert continuation.endswith("\n>")
    # Revisions 2 and 3 keep their frozen chat-only behaviour through this class.
    frozen = ChatActor(Generation("go to cabinet 1"), session, max_actor_calls=29)
    assert frozen.complete("TASK TRACE\n>") == "go to cabinet 1"
    assert not frozen.exchanges and len(helper.requests) == 1


def test_post_help_retries_stop_at_four_actor_calls():
    helper = Helper({"kind": "suggestion", "message": "Try the cabinet."})
    session = EGAB(helper).start("Find the plate")
    generation = Generation("ask_egab: help", "think: maybe", "think: again",
                            "think: still thinking", "think: final thought")
    actor = CooperatingActor(generation, session, 4)

    assert actor.complete("PROMPT\n>").startswith("think:")
    assert len(generation.calls) == 5
    assert len(helper.requests) == 1
    assert actor.exchanges[0]["followup"]["outcome"] == "thought_only_budget_exhausted"
    assert actor.exchanges[0]["followup"]["actor_calls"] == 4


def test_help_limit_does_not_turn_request_into_environment_action():
    helper = Helper({"kind": "information", "message": "Use visible observations."})
    session = EGAB(helper).start("task")
    actor = CooperatingActor(Generation("ask_egab: help", "ask_egab: again"), session, 1)
    assert actor.complete("PROMPT\n>").startswith("think:")
    assert len(helper.requests) == 1 and len(actor.exchanges) == 1


@pytest.mark.parametrize("calls,tokens,reason", [
    ([{"role": "actor", "generated_tokens": 2}], 50, "actor model-call"),
    ([{"role": "egab", "generated_tokens": 2}, {"role": "actor", "generated_tokens": 2}], 50, "shared model-call"),
    ([{"role": "egab", "generated_tokens": 50}], 50, "shared generated-token"),
])
def test_all_real_generation_roles_share_hard_caps_before_inference(calls, tokens, reason):
    plan = {"wall_seconds_per_episode": 10, "max_generation_calls_per_episode": 2,
            "max_actor_calls": 1, "max_generated_tokens": tokens}
    generation = SharedGeneration(None, None, plan, None)
    generation.calls = deepcopy(calls)
    with pytest.raises(BenchmarkLimit, match=reason):
        generation("Must not reach tokenizer or GPU")
    assert generation.calls == calls and reason in generation.limit_reason


def test_helper_native_steps_are_reported_once_and_private_scoring_is_not_forwarded():
    class Tracked:
        def __init__(self, env, max_steps, deadline):
            self.trace = []

        def step(self, actions):
            row = {"action": actions[0], "observation": "Public response", "reward": 1,
                   "won": True, "done": True, "within_wall_budget": True}
            self.trace.append(row)
            if len(self.trace) == 2:
                raise RuntimeError("native completion boundary")
            return row

    session = EGAB(Helper()).start("task")
    tracked = observed_environment(SimpleNamespace(TrackedEnvironment=Tracked), None,
                                   SimpleNamespace(deadline=10), {"native_step_limit": 50}, session)
    tracked.step(["go to table 1"])
    with pytest.raises(RuntimeError):
        tracked.step(["inventory"])
    visible = [event for event in session.events if event["event"] == "main_observation"]
    assert [event["action"] for event in visible] == ["go to table 1", "inventory"]
    assert "reward" not in json.dumps(visible) and "won" not in json.dumps(visible)


def test_real_support_inference_error_cannot_be_hidden_as_optional_unavailability():
    generation = Generation("ask_egab: help")

    class FailingHelper:
        def generate(self, messages, *, timeout):
            generation.calls.append({"role": "egab", "status": "error"})
            raise RuntimeError("device inference failed")

    session = EGAB(FailingHelper()).start("task")
    actor = CooperatingActor(generation, session, 1)
    with pytest.raises(RuntimeError, match="EGAB model inference failed"):
        actor.complete("PROMPT\n>")
    assert session.report()["model_calls"] == 1
    assert actor.exchanges[0]["reply"]["kind"] == "unavailable"


def paired_receipts(root):
    examples = public_demonstrations(public_prompt_fixture(), "pick_and_place")
    manifest = demonstration_manifest(examples)
    plan = {"scope": "synthetic verifier fixture", "tasks": [{"id": "task", "family": "pick_and_place"}],
            "public_demonstrations": {"task": manifest}, "egab_recent_main_agent_outputs": "audit_only",
            "egab_host_validation_feedback": True,
            "schedule": [{"task": "task", "arm": arm} for arm in ("react_baseline", "react_egab")],
            "native_step_limit": 50, "max_generation_calls_per_episode": 45,
            "max_actor_calls": 29, "egab_max_model_calls": 8, "max_generated_tokens": 4500,
            "egab_max_requests": 4, "actor_max_new_tokens": 100, "egab_max_new_tokens": 256}
    (root / "plan.json").write_text(json.dumps(plan))
    rows = []
    for arm in ("react_baseline", "react_egab"):
        helped = arm == "react_egab"
        row = {"task": "task", "arm": arm, "success": helped, "error": None,
               "steps": 1, "model_calls": 1, "actor_calls": 1, "egab_calls": 0,
               "generated_tokens": 3, "prompt_tokens": 10, "egab_requests": 0,
               "egab_auto_requests": 0, "egab_voluntary_requests": 0, "seconds": 1}
        receipt = {"row": row, "public_demonstrations": manifest,
                   "trace": [{"action": "look", "observation": "public",
                   "won": helped, "done": helped, "within_wall_budget": True}],
                   "model_calls": [{"status": "completed", "role": "actor", "generated_tokens": 3,
                                    "max_new_tokens": 100, "prompt_tokens": 10}],
                   "egab_events": [{"event": "main_observation", "action": "look", "observation": "public"}] if helped else [],
                   "egab_report": {"model_calls": 0} if helped else None,
                   "egab_exchanges": [], "initial_observation": "same visible task"}
        (root / f"task--{arm}.json").write_text(json.dumps(receipt))
        rows.append(row)
    (root / "rows.json").write_text(json.dumps(rows))


def test_analysis_rejects_a_receipt_with_a_different_public_demo_manifest(tmp_path):
    paired_receipts(tmp_path)
    path = tmp_path / "task--react_egab.json"
    receipt = json.loads(path.read_text())
    receipt["public_demonstrations"].reverse()
    path.write_text(json.dumps(receipt))
    with pytest.raises(AssertionError):
        analyze(tmp_path)


def test_analysis_verifies_the_actual_support_prompt_public_demo_text(tmp_path):
    paired_receipts(tmp_path)
    examples = public_demonstrations(public_prompt_fixture(), "pick_and_place")
    generation = ChatGeneration("helper answer")
    SupportModel(generation, examples).generate([{"role": "system", "content": "system"}], timeout=3)
    path = tmp_path / "task--react_egab.json"
    receipt = json.loads(path.read_text())
    receipt["model_calls"].insert(0, generation.calls[0])
    receipt["egab_exchanges"] = [{
        "trigger": "voluntary", "question": "help", "reply": {"reply_id": "reply-000001"},
        "context": {"actor_calls_used": 0, "actor_calls_remaining": 29},
        "recent_main_agent_outputs": [],
        "followup": {"actor_calls": 1, "outcome": "environment_action", "last_output": "look",
                     "selected_action": "look", "rejected_outputs": [], "public_steps_before": 0}}]
    receipt["row"].update(model_calls=2, egab_calls=1, generated_tokens=6,
                          prompt_tokens=10 + generation.calls[0]["prompt_tokens"],
                          egab_requests=1, egab_voluntary_requests=1)
    receipt["egab_report"]["model_calls"] = 1
    path.write_text(json.dumps(receipt))
    rows = json.loads((tmp_path / "rows.json").read_text())
    rows[-1] = receipt["row"]
    (tmp_path / "rows.json").write_text(json.dumps(rows))
    assert analyze(tmp_path)["receipts_verified"] == 2
    receipt["model_calls"][0]["prompt"] = receipt["model_calls"][0]["prompt"].replace(
        examples[0]["text"], "tampered public demonstration")
    path.write_text(json.dumps(receipt))
    with pytest.raises(AssertionError):
        analyze(tmp_path)


def test_analysis_uses_paired_native_success_and_rejects_forged_summary(tmp_path):
    paired_receipts(tmp_path)
    result = analyze(tmp_path)
    assert result["receipts_verified"] == 2 and result["paired"]["egab_wins"] == 1
    assert analyze(tmp_path) == result
    path = tmp_path / "task--react_baseline.json"
    receipt = json.loads(path.read_text())
    receipt["row"]["success"] = True
    path.write_text(json.dumps(receipt))
    with pytest.raises(AssertionError):
        analyze(tmp_path)


def test_revision_6_reask_executes_and_its_complete_receipt_can_be_analyzed(tmp_path):
    paired_receipts(tmp_path)
    plan_path = tmp_path / "plan.json"
    plan = json.loads(plan_path.read_text())
    plan.update(collaboration_interface_revision=6,
                egab_notice_text=CHAT_TAIL_GROUNDED.replace("{requests}", "<requests>"),
                egab_max_delivery_chars=12000, egab_command_identity_guard_max_refusals=3)
    plan_path.write_text(json.dumps(plan))
    command = "go to cabinet 1"
    replies = [{"message": "Consider the public observations carefully.", "sources": []},
               {"message": command, "sources": []}]
    generation = ChatGeneration("ask_egab: Where should I go?", *[
        json.dumps({"tool": "respond_to_main_agent", "arguments": reply}) for reply in replies
    ], command)
    examples = public_demonstrations(public_prompt_fixture(), "pick_and_place")
    session = EGAB(SupportModel(generation, examples), config=CollaborationConfig(max_requests=4)).start(
        "same visible task")
    actor = GroundedActor(generation, session, max_requests=4,
                          resolve_action=lambda proposal: proposal if proposal == command else None)
    assert actor.complete("TASK TRACE\n>") == command
    assert [item["trigger"] for item in actor.exchanges] == ["voluntary", "reply_gate_reask"]
    assert actor.exchanges[0]["superseded_by_reask"] is True
    assert "followup" not in actor.exchanges[0]
    assert actor.exchanges[1]["followup"]["selected_action"] == command
    session.observe(action=command, observation="public")

    path = tmp_path / "task--react_egab.json"
    receipt = json.loads(path.read_text())
    receipt.update(model_calls=generation.calls, egab_exchanges=actor.exchanges,
                   egab_events=session.events, egab_report=session.close())
    receipt["trace"][0]["action"] = command
    receipt["row"].update(model_calls=4, actor_calls=2, egab_calls=2,
                          generated_tokens=sum(call["generated_tokens"] for call in generation.calls),
                          prompt_tokens=sum(call["prompt_tokens"] for call in generation.calls),
                          egab_requests=2, egab_auto_requests=1, egab_voluntary_requests=1,
                          limit_reason=None)
    path.write_text(json.dumps(receipt))
    baseline_path = tmp_path / "task--react_baseline.json"
    baseline = json.loads(baseline_path.read_text())
    baseline["model_calls"][0]["prompt"] = "TASK TRACE\n>"
    baseline_path.write_text(json.dumps(baseline))
    rows = json.loads((tmp_path / "rows.json").read_text())
    rows[-1] = receipt["row"]
    (tmp_path / "rows.json").write_text(json.dumps(rows))
    assert analyze(tmp_path)["receipts_verified"] == 2

    # A missing follow-up is allowed only when the recorded next request is
    # actually the bounded re-ask; the flag alone cannot hide a lost receipt.
    receipt["egab_exchanges"][1]["question"] = "An unrelated question"
    path.write_text(json.dumps(receipt))
    with pytest.raises(AssertionError):
        analyze(tmp_path)


def test_analysis_scopes_the_revision_4_notice_check_to_the_egab_arm(tmp_path):
    plan = {"scope": "synthetic revision-4 notice fixture",
            "tasks": [{"id": "task", "family": "pick_and_place"}],
            "schedule": [{"task": "task", "arm": arm} for arm in ("react_baseline", "react_egab")],
            "collaboration_interface_revision": 4, "native_step_limit": 50,
            "max_generation_calls_per_episode": 45, "max_actor_calls": 29,
            "egab_max_model_calls": 8, "max_generated_tokens": 4500,
            "egab_max_requests": 4, "actor_max_new_tokens": 100, "egab_max_new_tokens": 256}
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    rows = []
    for arm in ("react_baseline", "react_egab"):
        helped = arm == "react_egab"
        # The frozen baseline host is unchanged by revision 4, so its actor
        # prompt never carries the optional-tool notice.
        prompt = "TASK TRACE\n" + (CHAT_TAIL.format(requests=4) + "\n" if helped else "") + ">"
        row = {"task": "task", "arm": arm, "success": helped, "error": None, "limit_reason": None,
               "steps": 1, "model_calls": 1, "actor_calls": 1, "egab_calls": 0,
               "generated_tokens": 3, "prompt_tokens": 10, "egab_requests": 0,
               "egab_auto_requests": 0, "egab_voluntary_requests": 0, "seconds": 1}
        receipt = {"row": row,
                   "trace": [{"action": "look", "observation": "public",
                              "won": helped, "done": helped, "within_wall_budget": True}],
                   "model_calls": [{"status": "completed", "role": "actor", "prompt": prompt,
                                    "generated_tokens": 3, "max_new_tokens": 100, "prompt_tokens": 10}],
                   "egab_events": [{"event": "main_observation", "action": "look",
                                    "observation": "public"}] if helped else [],
                   "egab_report": {"model_calls": 0, "requests": 0} if helped else None,
                   "egab_exchanges": [], "initial_observation": "same visible task"}
        (tmp_path / f"task--{arm}.json").write_text(json.dumps(receipt))
        rows.append(row)
    (tmp_path / "rows.json").write_text(json.dumps(rows))
    assert analyze(tmp_path)["receipts_verified"] == 2

    paths = {arm: tmp_path / f"task--{arm}.json" for arm in ("react_baseline", "react_egab")}
    originals = {arm: paths[arm].read_text() for arm in paths}
    notice = "OPTIONAL COLLABORATION TOOL:"
    # A baseline prompt may not carry the notice, and the egab prompt must carry
    # it exactly once at the continuation point.
    tampers = {"react_baseline": "TASK TRACE\n" + CHAT_TAIL.format(requests=4) + "\n>",
               "react_egab": "TASK TRACE\n" + CHAT_TAIL.format(requests=4) + "\n"
                             + CHAT_TAIL.format(requests=4) + "\n>"}
    for arm, prompt in tampers.items():
        tampered = json.loads(originals[arm])
        tampered["model_calls"][0]["prompt"] = prompt
        paths[arm].write_text(json.dumps(tampered))
        with pytest.raises(AssertionError):
            analyze(tmp_path)
        paths[arm].write_text(originals[arm])
    assert notice in json.loads(originals["react_egab"])["model_calls"][0]["prompt"]
    assert notice not in json.loads(originals["react_baseline"])["model_calls"][0]["prompt"]


def revision_4_ceiling_fixture(root):
    """One paired episode whose egab actor asks past the request ceiling."""
    plan = {"scope": "synthetic request-ceiling fixture",
            "tasks": [{"id": "task", "family": "pick_and_place"}],
            "schedule": [{"task": "task", "arm": arm} for arm in ("react_baseline", "react_egab")],
            "collaboration_interface_revision": 4, "native_step_limit": 50,
            "max_generation_calls_per_episode": 45, "max_actor_calls": 29,
            "egab_max_model_calls": 8, "max_generated_tokens": 4500,
            "egab_max_requests": 4, "actor_max_new_tokens": 100, "egab_max_new_tokens": 256,
            "egab_max_delivery_chars": 12000}
    (root / "plan.json").write_text(json.dumps(plan))

    def exchange(index, status):
        return {"question": f"question {index}", "trigger": "voluntary",
                "context": {"actor_calls_used": index, "actor_calls_remaining": 29 - index},
                "recent_main_agent_outputs": [],
                "reply": {"reply_id": f"reply-{index:06d}", "status": status,
                          "message": "advice", "sources": [], "delivered_evidence": []}}

    rows = []
    for arm in ("react_baseline", "react_egab"):
        helped = arm == "react_egab"
        prompt = "TASK TRACE\n" + (CHAT_TAIL.format(requests=1) + "\n" if helped else "") + ">"
        # Four delivered replies and two refused asks: six actor turns were spent
        # talking, but only four requests ever reached the tool.
        exchanges = [exchange(i, "ok") for i in range(4)] + [exchange(i, "request_limit")
                                                             for i in range(4, 6)] if helped else []
        row = {"task": "task", "arm": arm, "success": not helped, "error": None,
               "limit_reason": "actor_call_limit" if helped else None,
               "steps": 1, "model_calls": 1, "actor_calls": 1, "egab_calls": 0,
               "generated_tokens": 3, "prompt_tokens": 10, "egab_requests": len(exchanges),
               "egab_auto_requests": 0, "egab_voluntary_requests": len(exchanges), "seconds": 1}
        receipt = {"row": row,
                   "trace": [{"action": "look", "observation": "public",
                              "won": not helped, "done": not helped, "within_wall_budget": True}],
                   "model_calls": [{"status": "completed", "role": "actor", "prompt": prompt,
                                    "generated_tokens": 3, "max_new_tokens": 100, "prompt_tokens": 10}],
                   "egab_events": [{"event": "main_observation", "action": "look",
                                    "observation": "public"}] if helped else [],
                   "egab_report": {"model_calls": 0, "requests": 4} if helped else None,
                   "egab_exchanges": exchanges, "initial_observation": "same visible task"}
        (root / f"task--{arm}.json").write_text(json.dumps(receipt))
        rows.append(row)
    (root / "rows.json").write_text(json.dumps(rows))


def test_analysis_rejects_a_refusal_when_the_run_enforced_the_request_ceiling(tmp_path):
    revision_4_ceiling_fixture(tmp_path)
    plan = json.loads((tmp_path / "plan.json").read_text())
    plan["egab_hard_request_ceiling"] = True
    (tmp_path / "plan.json").write_text(json.dumps(plan))

    path = tmp_path / "task--react_egab.json"
    receipt = json.loads(path.read_text())
    # A bounded run never reaches the tool with an over-allowance ask: the
    # episode stops first, so the receipt carries four deliveries and no refusal.
    receipt["egab_exchanges"] = receipt["egab_exchanges"][:4]
    receipt["row"].update(egab_requests=4, egab_voluntary_requests=4,
                          limit_reason="request_ceiling_reached")
    path.write_text(json.dumps(receipt))
    rows = json.loads((tmp_path / "rows.json").read_text())
    for row in rows:
        if row["arm"] == "react_egab":
            row.update(egab_requests=4, egab_voluntary_requests=4,
                       limit_reason="request_ceiling_reached")
    (tmp_path / "rows.json").write_text(json.dumps(rows))
    assert analyze(tmp_path)["receipts_verified"] == 2

    # A refusal under the bound is a harness bug, not behaviour worth recording.
    receipt["egab_exchanges"][3]["reply"]["status"] = "request_limit"
    path.write_text(json.dumps(receipt))
    with pytest.raises(AssertionError):
        analyze(tmp_path)


def test_analysis_counts_refused_asks_as_attempts_not_deliveries(tmp_path):
    revision_4_ceiling_fixture(tmp_path)
    assert analyze(tmp_path)["receipts_verified"] == 2

    path = tmp_path / "task--react_egab.json"
    receipt = json.loads(path.read_text())
    # A fifth delivered reply breaks the request ceiling even though the attempt
    # count stays inside the actor-call allowance.
    receipt["egab_exchanges"][1]["reply"]["status"] = "ok"
    receipt["egab_exchanges"][4]["reply"]["status"] = "ok"
    receipt["egab_exchanges"].append(deepcopy(receipt["egab_exchanges"][0]))
    receipt["egab_exchanges"][-1]["reply"]["status"] = "ok"
    receipt["row"].update(egab_requests=7, egab_voluntary_requests=7)
    path.write_text(json.dumps(receipt))
    rows = json.loads((tmp_path / "rows.json").read_text())
    rows[-1] = receipt["row"]
    (tmp_path / "rows.json").write_text(json.dumps(rows))
    with pytest.raises(AssertionError):
        analyze(tmp_path)


def test_analysis_rejects_generated_token_overrun_even_with_matching_summary(tmp_path):
    paired_receipts(tmp_path)
    path = tmp_path / "task--react_egab.json"
    receipt = json.loads(path.read_text())
    receipt["model_calls"][0]["generated_tokens"] = 4501
    receipt["row"]["generated_tokens"] = 4501
    path.write_text(json.dumps(receipt))
    rows = json.loads((tmp_path / "rows.json").read_text())
    rows[-1]["generated_tokens"] = 4501
    (tmp_path / "rows.json").write_text(json.dumps(rows))
    with pytest.raises(AssertionError):
        analyze(tmp_path)


def test_notice_position_freeze_has_three_common_policy_arms_in_randomized_task_blocks(tmp_path):
    pilot = tmp_path / "pilot"
    tasks = [{"id": f"task-{index}", "family": "pick_and_place", "exposure": "held out"}
             for index in range(4)]
    _pilot_fixture(pilot, tasks)
    legacy = freeze(pilot, tmp_path / "legacy", revision=5)
    plan = freeze(pilot, tmp_path / "controlled", revision=5, notice_position_study=True)
    assert "notice_position_study" not in legacy and legacy["arms"] == ["react_baseline", "react_egab"]
    assert plan["arms"] == list(NOTICE_POSITIONS)
    assert plan["notice_positions"] == NOTICE_POSITIONS
    assert plan["primary_contrast"] == NOTICE_PRIMARY
    assert plan["egab_chat_placement"] == "before_native_transcript"
    assert plan["egab_notice_text"] == legacy["egab_notice_text"]
    assert plan["egab_auto_triggers"] == legacy["egab_auto_triggers"]
    assert plan["egab_hard_request_ceiling"] is False
    assert "previously exposed" not in plan["scope"] and plan["tasks"] == tasks
    for key in ("max_actor_calls", "max_generation_calls_per_episode", "max_generated_tokens",
                "native_step_limit", "actor_max_new_tokens", "egab_max_new_tokens",
                "egab_max_requests", "egab_max_model_calls", "wall_seconds_per_episode"):
        assert plan[key] == legacy[key]
    schedule = plan["schedule"]
    assert len(schedule) == 12
    for offset in range(0, len(schedule), 3):
        block = schedule[offset:offset + 3]
        assert len({item["task"] for item in block}) == 1
        assert {item["arm"] for item in block} == set(NOTICE_POSITIONS)
    assert {(item["task"], item["arm"]) for item in schedule} == {
        (task["id"], arm) for task in tasks for arm in NOTICE_POSITIONS}
    rerun = freeze(pilot, tmp_path / "controlled-again", revision=5, notice_position_study=True)
    assert rerun["schedule"] == schedule


@pytest.mark.parametrize("revision,ceiling", [(4, False), (6, False), (5, True)])
def test_notice_position_freeze_refuses_a_different_controller_or_request_policy(tmp_path, revision, ceiling):
    with pytest.raises(ValueError, match="requires revision 5 and no hard request ceiling"):
        freeze(tmp_path / "unused-pilot", tmp_path / "unused-campaign", revision=revision,
               hard_request_ceiling=ceiling, notice_position_study=True)
    assert not (tmp_path / "unused-campaign").exists()


def test_notice_position_cli_freezes_the_study_and_rejects_the_flag_outside_freeze(tmp_path, capsys):
    pilot, campaign = tmp_path / "pilot", tmp_path / "campaign"
    _pilot_fixture(pilot, [{"id": "task", "family": "pick_and_place"}])
    main(["--freeze", "--pilot-root", str(pilot), "--out", str(campaign),
          "--collaboration-revision", "5", "--notice-position-study"])
    assert json.loads(capsys.readouterr().out)["episodes"] == 3
    assert json.loads((campaign / "plan.json").read_text())["notice_position_study"] is True
    with pytest.raises(SystemExit) as error:
        main(["--analyze", "--out", str(campaign), "--notice-position-study"])
    assert error.value.code == 2


def test_notice_positions_change_only_notice_placement_and_keep_chat_before_native_transcript():
    native = "PUBLIC DEMONSTRATIONS\nUNCHANGED TASK TRANSCRIPT\n>"
    exchanged = [chat_exchange("What next?")]
    rendered = {}
    for position in NOTICE_POSITIONS.values():
        generation = Generation("go to cabinet 1")
        actor = NoticePositionActor(generation, EGAB(Helper()).start("task"), position)
        actor.exchanges = deepcopy(exchanged)
        assert actor.complete(native) == "go to cabinet 1"
        rendered[position] = generation.prompts[0]
        assert actor.prompt_records == [{"native_prompt": native, "exchange_count": 1, "requests_left": 3,
                                         "public_steps_before": 0}]
    notice = CHAT_TAIL_PLAIN.format(requests=3)
    common = rendered["absent"]
    assert common.startswith(CHAT_HISTORY_HEADER) and common.endswith(native)
    assert rendered["front"].replace(notice + "\n", "", 1) == common
    assert rendered["tail"].replace(notice + "\n", "", 1) == common
    assert len(rendered["front"].encode("utf-8")) == len(rendered["tail"].encode("utf-8"))
    assert rendered["front"].index(CHAT_HISTORY_HEADER) < rendered["front"].index(notice) < rendered["front"].index(native)
    assert rendered["tail"].index(CHAT_HISTORY_HEADER) < rendered["tail"].index("UNCHANGED TASK") < rendered["tail"].index(notice)
    assert "OPTIONAL COLLABORATION TOOL:" not in rendered["absent"]


@pytest.mark.parametrize("native", ["PUBLIC DEMOS\n任务的原始状态 \t\n>",
                                    "PUBLIC DEMOS\nTASK TRACE\n\n>", "\nPUBLIC DEMOS\nTASK TRACE\n>"])
@pytest.mark.parametrize("with_chat", [False, True])
def test_notice_position_preserves_identical_content_and_byte_length_except_position(native, with_chat):
    exchanges = [chat_exchange("What next?")] if with_chat else []
    notice = CHAT_TAIL_PLAIN.format(requests=3) + "\n"
    prompts = {position: notice_position_prompt(native, exchanges, position, 3)
               for position in NOTICE_POSITIONS.values()}
    absent = prompts["absent"]
    assert absent.endswith(native)
    for position in ("front", "tail"):
        assert prompts[position].count(notice) == 1
        assert prompts[position].replace(notice, "", 1).encode("utf-8") == absent.encode("utf-8")
        assert len(prompts[position].encode("utf-8")) == len(absent.encode("utf-8")) + len(notice.encode("utf-8"))
    assert len(prompts["front"]) == len(prompts["tail"])


@pytest.mark.parametrize("native", ["TASK TRACE>", "TASK TRACE\n> ", "TASK TRACE\n>\n"])
@pytest.mark.parametrize("position", NOTICE_POSITIONS.values())
def test_controlled_notice_renderer_rejects_nonstandard_marker_without_stripping(native, position):
    with pytest.raises(ValueError, match="continuation marker"):
        notice_position_prompt(native, [], position, 4)


def test_notice_actor_records_executed_public_steps_without_adding_them_to_model_prompt():
    session = EGAB(Helper()).start("task")
    generation = Generation("look", "think: consider the observation", "go to cabinet 1")
    actor = NoticePositionActor(generation, session, "front")
    native = "NATIVE TASK\n>"
    assert actor.complete(native) == "look"
    session.observe(action="look", observation="A cabinet is visible.")
    assert actor.complete(native).startswith("think:")
    assert actor.complete(native) == "go to cabinet 1"
    assert [item["public_steps_before"] for item in actor.prompt_records] == [0, 1, 1]
    assert generation.prompts == [notice_position_prompt(native, [], "front", 4)] * 3
    assert all("public_steps_before" not in prompt for prompt in generation.prompts)


def test_notice_study_keeps_legacy_chat_actor_default_and_tail_layout_unchanged():
    native = "NATIVE TASK TRANSCRIPT\n>"
    session = EGAB(Helper()).start("task")
    legacy = ChatActor(Generation(), session, max_requests=4, revision=5)
    study = NoticePositionActor(Generation(), session, "tail")
    assert legacy._actor_prompt(native) == study._actor_prompt(native)
    legacy.exchanges = [chat_exchange("What next?")]
    study.exchanges = deepcopy(legacy.exchanges)
    old_prompt, controlled = legacy._actor_prompt(native), study._actor_prompt(native)
    assert old_prompt.startswith("NATIVE TASK TRANSCRIPT\n" + CHAT_HISTORY_HEADER)
    assert controlled.startswith(CHAT_HISTORY_HEADER)
    assert old_prompt.endswith(CHAT_TAIL_PLAIN.format(requests=3) + "\n>")
    assert not hasattr(legacy, "prompt_records")


@pytest.mark.parametrize("position", NOTICE_POSITIONS.values())
def test_notice_absence_and_placement_keep_the_same_voluntary_tool_and_request_policy(position):
    helper = Helper({"message": "Go to cabinet 1.", "sources": []})
    session = EGAB(helper, config=CollaborationConfig(max_requests=1)).start("Find the plate")
    generation = Generation("ask_egab: Where?", "ask_egab: Anything else?", "go to cabinet 1")
    actor = NoticePositionActor(generation, session, position, max_requests=1)
    assert actor.complete("NATIVE TASK\n>") == "go to cabinet 1"
    assert len(helper.requests) == 1 and len(actor.exchanges) == 2
    assert actor.exchanges[1]["reply"]["status"] == "request_limit"
    assert [item["requests_left"] for item in actor.prompt_records] == [1, 0, 0]
    assert [item["exchange_count"] for item in actor.prompt_records] == [0, 1, 2]
    if position == "absent":
        assert generation.prompts[0] == "NATIVE TASK\n>"
        assert all("OPTIONAL COLLABORATION TOOL:" not in prompt for prompt in generation.prompts)
    assert generation.prompts[1].startswith(CHAT_HISTORY_HEADER)


def test_notice_position_arms_share_the_same_automatic_checkin_behavior():
    histories = []
    for position in NOTICE_POSITIONS.values():
        helper = Helper({"message": "Go to cabinet 1.", "sources": []})
        session = EGAB(helper, config=CollaborationConfig(max_requests=4)).start("Find the plate")
        generation = Generation(*(["think: locate the plate"] * 4), "go to cabinet 1")
        actor = NoticePositionActor(generation, session, position)
        for _ in range(4):
            assert actor.complete("NATIVE TASK\n>").startswith("think:")
        assert not helper.requests
        assert actor.complete("NATIVE TASK\n>") == "go to cabinet 1"
        assert actor.exchanges[0]["trigger"] == "stagnation"
        assert actor.exchanges[0]["reply"]["message"] == "Go to cabinet 1."
        histories.append((helper.requests, actor.exchanges))
    assert histories[0] == histories[1] == histories[2]


def test_notice_prompt_records_exclude_a_call_stopped_before_inference():
    class Exhausted(Generation):
        def __call__(self, prompt, **kwargs):
            raise BenchmarkLimit("shared generated-token cap reached")
    actor = NoticePositionActor(Exhausted(), EGAB(Helper()).start("task"), "front")
    with pytest.raises(BenchmarkLimit, match="generated-token"):
        actor.complete("NATIVE TASK\n>")
    assert actor.prompt_records == []


def notice_position_receipts(root):
    """Offline three-arm receipt fixture uses the real controller and shared helper adapter."""
    pilot, campaign, out = root / "pilot", root / "campaign", root / "run"
    _pilot_fixture(pilot, [{"id": "task", "family": "pick_and_place"}])
    plan = freeze(pilot, campaign, revision=5, notice_position_study=True)
    out.mkdir()
    (out / "plan.json").write_text(json.dumps(plan))
    examples = public_demonstrations(public_prompt_fixture(), "pick_and_place")
    native = "PUBLIC DEMONSTRATIONS\nsame visible task\n>"

    class RecordedGeneration(ChatGeneration):
        def __call__(self, prompt, **kwargs):
            output = super().__call__(prompt, **kwargs)
            self.calls[-1]["raw_response"] = output
            return output

    rows = []
    for scheduled in plan["schedule"]:
        arm = scheduled["arm"]
        outputs = (["ask_egab: Where?", json.dumps({"tool": "respond_to_main_agent", "arguments":
                    {"message": "Go to cabinet 1.", "sources": []}}), "go to cabinet 1"]
                   if arm == "notice_absent" else
                   ["go to cabinet 1"] if arm == "notice_front" else ["think: find the plate"])
        generation = RecordedGeneration(*outputs)
        session = EGAB(SupportModel(generation, examples), config=CollaborationConfig(max_requests=4)).start(
            "same visible task")
        actor = NoticePositionActor(generation, session, NOTICE_POSITIONS[arm])
        output = actor.complete(native)
        won = arm == "notice_front"
        trace = []
        if not output.startswith("think:"):
            session.observe(action=output, observation="public")
            trace = [{"action": output, "observation": "public", "won": won,
                      "done": won, "within_wall_budget": True}]
        row = {"task": "task", "family": "pick_and_place", "arm": arm, "success": won,
               "error": None, "limit_reason": "model context capacity reached" if not trace else None,
               "steps": len(trace), "model_calls": len(generation.calls),
               "actor_calls": sum(call["role"] == "actor" for call in generation.calls),
               "egab_calls": sum(call["role"] == "egab" for call in generation.calls),
               "egab_requests": len(actor.exchanges), "egab_auto_requests": 0,
               "egab_voluntary_requests": len(actor.exchanges), "seconds": 1,
               "generated_tokens": sum(call["generated_tokens"] for call in generation.calls),
               "prompt_tokens": sum(call["prompt_tokens"] for call in generation.calls)}
        receipt = {"row": row, "trace": trace, "model_calls": generation.calls,
                   "initial_observation": "same visible task", "egab_events": session.events,
                   "egab_exchanges": actor.exchanges, "egab_report": session.close(),
                   "public_demonstrations": demonstration_manifest(examples),
                   "notice_position": NOTICE_POSITIONS[arm], "actor_prompt_records": actor.prompt_records}
        (out / f"task--{arm}.json").write_text(json.dumps(receipt))
        rows.append(row)
    (out / "rows.json").write_text(json.dumps(rows))
    return out


def test_notice_analysis_reports_task_paired_primary_and_behavior_for_all_three_arms(tmp_path):
    out = notice_position_receipts(tmp_path)
    result = analyze(out)
    assert result["receipts_verified"] == 3 and set(result["arms"]) == set(NOTICE_POSITIONS)
    assert "paired" not in result
    assert result["primary"] == {"contrast": NOTICE_PRIMARY, "front_wins": 1, "front_losses": 0,
                                  "ties": 0, "exact_mcnemar_p": 1.0, "success_difference": 1.0}
    assert result["arms"]["notice_absent"]["behaviour"]["ask"] == 1
    assert result["arms"]["notice_tail"]["behaviour"] == {
        "think": 1, "ask": 0, "other": 0, "zero_environment_step_episodes": 1, "environment_steps": 0}
    assert analyze(out) == result


@pytest.mark.parametrize("steps", [[-1, 0], [1, 1], [0, 2], [0, 1, 0]])
def test_notice_analysis_rejects_invalid_public_step_history(tmp_path, steps):
    out = notice_position_receipts(tmp_path)
    plan = json.loads((out / "plan.json").read_text())
    receipt = json.loads((out / "task--notice_absent.json").read_text())
    assert len(receipt["trace"]) == 1
    if len(steps) == 3:
        receipt["actor_prompt_records"].append(deepcopy(receipt["actor_prompt_records"][-1]))
        receipt["model_calls"].append(deepcopy(receipt["model_calls"][-1]))
    for record, count in zip(receipt["actor_prompt_records"], steps):
        record["public_steps_before"] = count
    with pytest.raises(AssertionError):
        verify_notice_position_receipt(plan, receipt)


def test_notice_freeze_preflight_run_analyze_chain_uses_three_collaborating_arms_without_gpu(tmp_path, monkeypatch):
    from scripts import benchmark_alfworld as benchmark

    pilot, campaign = tmp_path / "pilot", tmp_path / "campaign"
    _pilot_fixture(pilot, [{"id": "task", "family": "pick_and_place", "gamefile": "task.json"}])
    (pilot / "hf-pinned-tree.json").write_text("[]")
    plan = freeze(pilot, campaign, revision=5, notice_position_study=True)
    resets = []

    class Environment:
        def reset(self):
            resets.append(builder.game_files[0])
            return ["HEADER\n\nsame visible task"], {"extra.gamefile": list(builder.game_files)}

        def close(self):
            pass

    builder = SimpleNamespace(game_files=[], init_env=lambda **kwargs: Environment())

    class Tracked:
        def __init__(self, env, max_steps, deadline):
            self.trace, self.success = [], False

        def step(self, actions):
            self.success = True
            self.trace.append({"action": actions[0], "observation": "public", "won": True,
                               "done": True, "within_wall_budget": True})

    namespace = {"GATE_CFG": {}, "SFT_CFG": {}, "DEMO_CFG": {}}

    def native_run(prompt, *, ob, **kwargs):
        action = namespace["llm"](prompt + ob + "\n>")
        namespace["env"].step([action])
        return None, [], None, None

    namespace["alfworld_run"] = native_run
    host = SimpleNamespace(TrackedEnvironment=Tracked, FAMILY_KEYS={"pick_and_place": "put"},
                           delimiter_stopping=None, environment_builder=lambda plan: (builder, {}),
                           load_upstream=lambda: SimpleNamespace(namespace=namespace),
                           EpisodeLimit=type("EpisodeLimit", (Exception,), {}),
                           EpisodeFinished=type("EpisodeFinished", (Exception,), {}))

    def checked_inputs(plan):
        benchmark.validate_notice_position_plan(plan)
        return host

    class GenerationWithoutInference(ChatGeneration):
        def __init__(self, model, tokenizer, plan, stopping):
            super().__init__("look")
            self.plan = plan
            self.deadline = benchmark.time.monotonic() + plan["wall_seconds_per_episode"]

        def __call__(self, prompt, **kwargs):
            output = super().__call__(prompt, **kwargs)
            self.calls[-1]["raw_response"] = output
            return output

    model = SimpleNamespace()
    model.to = lambda device: model
    model.eval = lambda: model
    tokenizer = SimpleNamespace(pad_token_id=0, eos_token_id=1)
    fake_torch = SimpleNamespace(__version__="test", float16="float16", manual_seed=lambda seed: None,
        backends=SimpleNamespace(cuda=SimpleNamespace(enable_cudnn_sdp=lambda enabled: None)),
        cuda=SimpleNamespace(get_device_name=lambda device: "offline fixture"))
    fake_transformers = SimpleNamespace(__version__="test",
        AutoModelForCausalLM=SimpleNamespace(from_pretrained=lambda *args, **kwargs: model),
        AutoTokenizer=SimpleNamespace(from_pretrained=lambda *args, **kwargs: tokenizer))
    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    monkeypatch.setitem(sys.modules, "transformers", fake_transformers)
    monkeypatch.setattr(benchmark, "verify_inputs", checked_inputs)
    monkeypatch.setattr(benchmark, "SharedGeneration", GenerationWithoutInference)

    preflight = benchmark.preflight(plan, tmp_path / "preflight.json")
    assert preflight["episodes_reset"] == 1 and preflight["model_calls"] == 0
    result = benchmark.run(plan, tmp_path / "run")
    assert result["receipts_verified"] == 3 and result["primary"]["ties"] == 1
    assert len(resets) == 4
    for arm, position in NOTICE_POSITIONS.items():
        receipt = json.loads((tmp_path / "run" / f"task--{arm}.json").read_text())
        assert receipt["egab_report"] is not None
        assert receipt["notice_position"] == position and len(receipt["actor_prompt_records"]) == 1
        assert len(receipt["egab_events"]) >= 1
    assert benchmark.analyze(tmp_path / "run") == result


@pytest.mark.parametrize("tamper", ["position", "chat", "notice_text", "initial_state", "duplicate_arm", "tokens"])
def test_notice_analysis_rejects_position_chat_state_schedule_and_budget_drift(tmp_path, tamper):
    out = notice_position_receipts(tmp_path)
    arm = "notice_absent" if tamper == "chat" else "notice_front"
    path = out / f"task--{arm}.json"
    receipt = json.loads(path.read_text())
    call = [item for item in receipt["model_calls"] if item["role"] == "actor"][-1]
    if tamper == "position":
        record = receipt["actor_prompt_records"][0]
        call["prompt"] = notice_position_prompt(record["native_prompt"], [], "tail", 4)
    elif tamper == "chat":
        prefix, native = call["prompt"].rsplit("\n\n", 1)
        call["prompt"] = native[:-1] + prefix + "\n>"
    elif tamper == "notice_text":
        call["prompt"] = call["prompt"].replace("one household command", "one invented action")
    elif tamper == "initial_state":
        receipt["initial_observation"] = "different task state"
    elif tamper == "duplicate_arm":
        plan = json.loads((out / "plan.json").read_text())
        plan["schedule"][-1] = plan["schedule"][0]
        (out / "plan.json").write_text(json.dumps(plan))
    elif tamper == "tokens":
        call["generated_tokens"] = 4501
        receipt["row"]["generated_tokens"] = sum(item["generated_tokens"] for item in receipt["model_calls"])
        rows = json.loads((out / "rows.json").read_text())
        for index, row in enumerate(rows):
            if row["arm"] == arm:
                rows[index] = receipt["row"]
        (out / "rows.json").write_text(json.dumps(rows))
    path.write_text(json.dumps(receipt))
    with pytest.raises(AssertionError):
        analyze(out)
