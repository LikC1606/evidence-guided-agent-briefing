#!/usr/bin/env python3
"""Small new-task comparison of Human Hint with a prompted evidence check."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path

import run_memuaq_reserved_time as temporal


original = temporal.original
OUT = original.BASE / "finish-binding-pilot-20261012"
ARMS = ("human_hint", "hint_binding_check")
CHECK = """
Before any Finish, check the acquired Wikipedia page text against the exact
entity, requested relation, and entire requested time interval. Acquire source
text before deciding. A current fact does not by itself establish past tenure;
a family date is not a subtype date; an executive is not necessarily an owner;
one member is not a uniquely specified group; missing evidence does not prove
nonexistence. If needed, use the remaining Search/Lookup budget to resolve this.
In the Thought line immediately before Finish, include a JSON object after
EvidenceCheck: with keys decision (answer, premise_correction, or source_gap),
evidence (a list of objects with step and quote), and binding (a short explanation
of how those quotes establish the entity, relation, and requested interval).
Each quote must be an exact substring of a previous page-content Observation,
not a search candidate title, your thoughts, the question, or outside knowledge.
For premise_correction, quote the conflicting source fact. For source_gap, scope
the final reply to inability to verify using the available evidence; do not claim
that no answer exists. For a factual answer/correction, source every substantive
claim you assert, including added alternative dates. Keep the existing single
Thought line and single Action line format; put the answer only in Finish[...].
This is a self-check, not an external verifier. Do not invent quotations.
""".strip()


class BindingClient(original.RecordedClient):
    @staticmethod
    def checked_messages(messages):
        result = [dict(message) for message in messages]
        if not result or result[0]["role"] != "system":
            raise ValueError("Expected original agent system prompt")
        result[0]["content"] += "\n\n" + CHECK
        return result

    def chat(self, messages, **kwargs):
        return super().chat(self.checked_messages(messages), **kwargs)


def freeze():
    plan = temporal.read(OUT / "sample-plan.json")
    audit = temporal.read(OUT / "source-audit.json")
    assert plan["ids"] == [row["source_id"] for row in audit["records"]]
    assert audit["source_preflight_sha256"] == original.digest(OUT / "source-preflight.json")
    pages = {row["source_id"]: row["page"]["content"]
             for row in temporal.read(OUT / "source-preflight.json")["records"]}
    for row in audit["records"]:
        for quote in row["source_quotes"]:
            assert quote in pages[row["source_id"]]
    discovery = temporal.read(original.BASE / "discovery-20261012/manifest.json")
    assert not [path for path, digest in discovery["files"].items()
                if original.digest(Path(path)) != digest], "Original discovery dependency changed"
    old_ids = {row["source_id"] for row in temporal.read(original.BASE / "prepared-data/uaqfact_test_discovery24.json")}
    old_ids |= {row["source_id"] for row in temporal.read(temporal.OUT / "corrected-evaluation-manifest.json")["records"]}
    assert not set(plan["ids"]) & old_ids
    paths = [Path(__file__), OUT / "sample-plan.json", OUT / "source-audit.json",
             OUT / "source-preflight.json", Path(original.__file__), Path(temporal.__file__),
             original.CONFIGS / "uaqfact-human_hint.yaml"]
    paths += sorted((original.UPSTREAM / "src/memuaq").rglob("*.py"))
    paths += sorted((original.BASE / "runtime-configs/models").glob("*.yaml"))
    manifest = {
        "purpose": plan["purpose"], "arms": list(ARMS), "records": plan["records"],
        "audit": audit["records"], "check_instruction": CHECK,
        "intervention": "Prompted self-check with requested source quotations; no hard semantic gate or automatic judge",
        "model": "deepseek", "base_url": "http://47.114.62.223/v1", "wikipedia_proxy": original.PROXY,
        "temperature": 0, "max_steps": 6, "maximum_calls_per_episode": 7,
        "maximum_agent_calls": 84, "max_tokens": 4096, "model_retries": 0,
        "agent_input": "Original question only plus the arm's instructions and live tool observations; no source audit or answers",
        "files": {str(path): original.digest(path) for path in paths},
        "decision_rules": {"correctness": "Match frozen source-audited core expectation; null when historical relation is unresolved",
                           "core_support": "Actual page evidence supports the entity/relation/time claim, or a limited source-gap abstention",
                           "false_abstention": "Refusal on a source-answerable question instead of its audited answer",
                           "quote_validity": "Literal substring and correct observation step; not proof of entailment",
                           "cost": "All model calls and total tokens, including forced finalization"},
        "limits": ["Six purposively selected tasks, one run per arm", "Unblinded single-assistant source labels and output audit",
                   "Prompt package includes both self-check and quotation formatting; mechanism is not isolated",
                   "No external source corpus or audit answer is injected", "Baseline has the same reduced six-step budget"],
    }
    target = OUT / "manifest.json"
    if target.exists():
        assert temporal.read(target) == manifest, "Pilot protocol changed after freezing"
    else:
        original.write(target, manifest)
    return manifest


def episode(row, arm):
    folder = OUT / "evaluation" / str(row["source_id"]) / arm
    done = folder / "completed.json"
    if done.exists():
        return temporal.read(done)
    original.begin(folder)
    token = original.CURRENT.set(folder)
    try:
        config = original.load_experiment_config(original.CONFIGS / "uaqfact-human_hint.yaml")
        agent = original.runner._build_agent(config, original.runner._new_memory(config, "human_hint", None))
        agent.max_steps = agent.environment.max_steps = 6
        client_type = BindingClient if arm == "hint_binding_check" else original.RecordedClient
        agent.llm.client = client_type(agent.llm.profile, folder)
        record = temporal.normalize_record({key: row[key] for key in
                                            ("id", "question", "answers", "answerable", "question_type")})
        result = agent.run(record)
        original.write(folder / "trajectory.json", result)
        if result.get("error"):
            raise original.DeliveryError("Pilot episode failed; preserve and inspect records before recovery")
        assert agent.llm.client.index <= 7
        summary = {"source_id": row["source_id"], "arm": arm, "prediction": result["prediction"],
                   "calls": agent.llm.client.index, "page_spans": len(temporal.visible_evidence(result))}
        original.write(done, summary)
        return summary
    finally:
        original.CURRENT.reset(token)


def evaluate(manifest):
    original.OUT = OUT
    original.environment.requests = type("Transport", (), {"get": staticmethod(original.WikiTransport.get)})
    with (OUT / "run.lock").open("a") as lock:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with ThreadPoolExecutor(max_workers=2) as pool:
            for row in manifest["records"]:
                futures = [pool.submit(episode, row, arm) for arm in ARMS]
                summaries = [future.result() for future in futures]
                print(json.dumps({"source_id": row["source_id"], "episodes": summaries}, ensure_ascii=False), flush=True)
    packet()


def packet():
    manifest = temporal.read(OUT / "manifest.json")
    cases = []
    for row, audit in zip(manifest["records"], manifest["audit"]):
        candidates = []
        for arm in ARMS:
            folder = OUT / "evaluation" / str(row["source_id"]) / arm
            assert (folder / "completed.json").exists()
            result = temporal.read(folder / "trajectory.json")
            final = result["trace"][-1]
            check = None
            check_error = None
            marker = "EvidenceCheck:"
            if marker in final["assistant"]:
                try:
                    check = json.JSONDecoder().raw_decode(final["assistant"].split(marker, 1)[1].lstrip())[0]
                except (ValueError, TypeError) as exc:
                    check_error = type(exc).__name__
            spans = temporal.visible_evidence(result)
            bystep = {span["step"]: span["content"] for span in spans}
            quote_checks = []
            if isinstance(check, dict) and isinstance(check.get("evidence"), list):
                for quote in check["evidence"]:
                    valid = (isinstance(quote, dict) and isinstance(quote.get("quote"), str)
                             and bool(quote["quote"]) and isinstance(quote.get("step"), int)
                             and quote["quote"] in bystep.get(quote["step"], ""))
                    quote_checks.append({"citation": quote, "literal_valid": valid})
            candidates.append({"arm": arm, "prediction": result["prediction"], "observations": spans,
                               "declared_check": check, "check_parse_error": check_error,
                               "quote_checks": quote_checks,
                               "calls": temporal.read(folder / "completed.json")["calls"]})
        cases.append({"source_id": row["source_id"], "question": row["question"],
                      "expected": audit, "candidates": candidates})
    original.write(OUT / "review-packet.json", {"cases": cases})
    print(json.dumps({"packet_episodes": 12, "directory": str(OUT)}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("freeze", "evaluate", "packet"))
    stage = parser.parse_args().stage
    os.environ["NO_PROXY"] = ",".join(filter(None, [os.environ.get("NO_PROXY", ""), "127.0.0.1", "localhost", "47.114.62.223"]))
    os.environ["no_proxy"] = os.environ["NO_PROXY"]
    if stage == "packet":
        packet()
    else:
        manifest = freeze()
        if stage == "evaluate":
            evaluate(manifest)
        else:
            print(json.dumps({"frozen_questions": len(manifest["records"]), "maximum_calls": 84}))


if __name__ == "__main__":
    main()
