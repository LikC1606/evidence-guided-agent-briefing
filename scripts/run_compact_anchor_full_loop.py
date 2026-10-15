#!/usr/bin/env python3
"""Frozen, source-assisted compact-anchor versus no-prior complete-loop pair."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import tomllib

import run_browsecomp_plus_native as native
from run_complex_native_delivery_diagnostic import COMMON

legacy = native.legacy
ROOT = legacy.ROOT
SOURCE = ROOT / "artifacts/content-anchor-vs-candidate-20261011"
OUTPUT = ROOT / "artifacts/compact-anchor-full-loop-20261011"
read, write_new, require, now, sha = native.read, native.write_new, native.require, native.now, native.sha
PROMPT = COMMON + """
Call exactly one available native function per turn, without prose in message content. Choose searches and readings freely. Read returns 6000-character pages; use next_offset for later pages. Submit the final answer using answer with at most eight exact observed quotes, each at most 600 characters. Copy contiguous source text, never splice. Count the third nonempty verse line excluding title and metadata. Answer length limit is 300 characters. You have six search/read actions followed by an answer-only turn; early answers after an observation are allowed. If the observations do not establish the answer and identity conditions, submit null."""


def prepare():
    require(not OUTPUT.exists(), "Round directory already exists")
    previous = read(SOURCE / "protocol.json")
    index = Path(previous["index_path"])
    require(index.stat().st_size == previous["index_bytes"] and
            index.stat().st_mtime_ns == previous["index_mtime_ns"], "Corpus changed")
    tasks = read(SOURCE / "tasks.json")
    require(len(tasks) == 1 and set(tasks[0]) == {"query_id", "question"}, "Task differs")
    anchor = [{"collection_title": "Country of Air", "publication_year": 1986, "award": "Posner Award"}]
    require(len(json.dumps(anchor, ensure_ascii=False)) == 91, "Anchor serialization changed")
    facts = read(SOURCE / "private-source-facts.json")
    require(facts["candidate"] not in json.dumps(anchor) and
            facts["answer_from_source"] not in json.dumps(anchor), "Identity/endpoint in anchor")
    write_new(OUTPUT / "tasks.json", tasks)
    write_new(OUTPUT / "briefings/none.json", [])
    write_new(OUTPUT / "briefings/compact_anchor.json", anchor)
    # These audit witnesses are private and are never added to model messages.
    criteria = {"model_visible": False, "source_assisted": True,
        "answer_from_source": facts["answer_from_source"], "candidate": facts["candidate"],
        "historical_role_as_of_december_2023_independently_verified": False,
        "relations": [
            {"id": "birthplace", "docid": facts["biography_docid"],
             "fragments": ["born in London, England"]},
            {"id": "first_collection_year_prize", "docid": facts["biography_docid"],
             "fragments": ["His first collection of poetry, Country of Air (1986), won the Posner Award"]},
            {"id": "english_professor_affiliation", "docid": facts["faculty_docid"],
             "fragments": ["professor of English at DePaul University"]},
            {"id": "university_founding", "docid": facts["university_docid"],
             "fragments": ["Founded by the Vincentians in 1898"]},
            {"id": "poem_attribution", "docid": facts["poem_docid"],
             "fragments": ['Richard Jones, "How Did You Meet Your Wife?"']},
            {"id": "third_verse_line", "docid": facts["poem_docid"],
             "fragments": [facts["first_three_verse_lines"][2]],
             "required_observed_ordered_lines": facts["first_three_verse_lines"]}],
        "audit_rule": "Canonical archived witnesses; credit only actual tool observations and source-exact submitted quotes. Ordered first-three-line context is required for extraction. Document identity and observed affiliation link the university founding quote. Inspect the archived excerpts for semantic context; matching fragments alone is not historical verification."}
    write_new(OUTPUT / "private-review-criteria.json", criteria)
    fields = ("provider", "base_url", "credential_env", "model_alias", "temperature", "timeout_seconds",
              "thinking", "parallel_tool_calls", "history_reasoning_field", "limits",
              "index_path", "index_bytes", "index_mtime_ns")
    protocol = {**{k: previous[k] for k in fields}, "frozen_at_utc": now(),
        "stage": "Source-assisted complete-loop development pair", "prompt": PROMPT,
        "tools": native.TOOLS, "tool_choice": "auto", "max_tokens": 4096,
        "tool_choice_schedule": {"first": "forced search", "middle": "auto", "last": "forced answer"},
        "payload_adapter": "Unchanged native episode and recorder; the frozen local adapter sets explicit first-search and budget-terminal-answer tool_choice before recording/sending the request.",
        "episode_order": ["none", "compact_anchor"], "total_call_cap": 14,
        "independent_cases": 1, "corpus_documents": 100195,
        "source_assisted_and_previously_analyzed": True, "official_answer_known_from_previous_round": True,
        "historical_role_time_qualifier_independently_verified": False,
        "prior_serialized_characters": {"none": 2, "compact_anchor": 91},
        "thinking_control_effectiveness": "Unverified; retain reported reasoning tokens and failures.",
        "retry_policy": "Never reissue failed, truncated, invalid or started-but-incomplete requests; exact completed records may be resumed. No rescue, prior replacement, output-cap expansion or model change.",
        "stop_rule": "Stop an episode at first delivery failure, terminal answer or budget violation. HTTP 401/403/404 aborts both-arm batch. Stop after this pair and audit.",
        "claim_limit": "One known case, one run per arm, a correct source-selected anchor and unequal prior information. This pair is not independent benchmark evaluation, an efficacy estimate, a pure length effect or evidence of generalization.",
        "measures": ["delivery status", "endpoint correctness", "observed six-relation coverage",
                     "exact submitted citation coverage", "search/read choices", "tokens and elapsed time"]}
    write_new(OUTPUT / "protocol.json", protocol)
    inputs = [p for p in OUTPUT.rglob("*") if p.is_file()]
    code = [Path(__file__).resolve(), Path(native.__file__).resolve(), Path(legacy.__file__).resolve(),
            ROOT / "scripts/run_complex_native_delivery_diagnostic.py"]
    write_new(OUTPUT / "manifest.json", {"created_at_utc": now(),
        "sha256": {str(p.relative_to(OUTPUT)): sha(p) for p in inputs},
        "code_sha256": {str(p): sha(p) for p in code},
        "source_sha256": {str(SOURCE / n): sha(SOURCE / n)
                          for n in ("tasks.json", "protocol.json", "private-source-facts.json")}})
    print(json.dumps({"frozen": True, "arms": 2, "max_calls": 14, "max_tokens": 4096,
                      "model": protocol["model_alias"]}), flush=True)


def run():
    manifest = read(OUTPUT / "manifest.json")
    for name, expected in manifest["sha256"].items():
        require(sha(OUTPUT / name) == expected, "Frozen input changed: " + name)
    for group in ("code_sha256", "source_sha256"):
        for path, expected in manifest[group].items():
            require(sha(Path(path)) == expected, "Frozen code/source changed")
    protocol = read(OUTPUT / "protocol.json")
    index = Path(protocol["index_path"])
    require(index.stat().st_size == protocol["index_bytes"] and
            index.stat().st_mtime_ns == protocol["index_mtime_ns"], "Corpus changed")
    provider = tomllib.loads(legacy.CONFIG.read_text())["model_providers"][protocol["provider"]]
    require(provider["base_url"].rstrip("/") == protocol["base_url"] and
            provider["env_key"] == protocol["credential_env"], "Provider changed")
    key = os.environ.get(protocol["credential_env"])
    require(bool(key), "Configured credential missing")
    if not (OUTPUT / "credential-provenance.json").exists():
        write_new(OUTPUT / "credential-provenance.json", {"recorded_at_utc": now(),
            "base_url": protocol["base_url"], "credential_env": protocol["credential_env"], "key_recorded": False})
    original_generation, original_output = native.generation, native.OUTPUT

    def scheduled_generation(directory, number, payload, frozen, credential):
        request = dict(payload)
        if number == 0 or number == frozen["limits"]["tool_actions"]:
            name = "search" if number == 0 else "answer"
            request["tool_choice"] = {"type": "function", "function": {"name": name}}
        if not (directory / f"step-{number:02}/started.json").exists():
            require(len(list(OUTPUT.glob("**/started.json"))) < frozen["total_call_cap"], "Call cap exceeded")
        return original_generation(directory, number, request, frozen, credential)

    native.generation = scheduled_generation
    corpus = legacy.Corpus(index, protocol["limits"])
    results = []
    try:
        task = read(OUTPUT / "tasks.json")[0]
        for arm in protocol["episode_order"]:
            native.OUTPUT = OUTPUT / "runs" / arm
            visible = {**task, "provisional_briefing": read(OUTPUT / f"briefings/{arm}.json")}
            result = native.episode(visible, protocol, key, corpus)
            results.append({"arm": arm, **result})
            progress = {"updated_at_utc": now(), "completed_episodes": len(results), "planned_episodes": 2,
                "generation_attempts": len(list(OUTPUT.glob("**/started.json"))),
                "statuses": {r["arm"]: r["status"] for r in results}}
            (OUTPUT / "progress.json").write_text(json.dumps(progress, indent=2) + "\n")
            print(json.dumps(progress), flush=True)
            if result.get("abort_batch"):
                break
    finally:
        corpus.connection.close()
        native.generation, native.OUTPUT = original_generation, original_output
    if (OUTPUT / "results.json").exists():
        require(read(OUTPUT / "results.json") == results, "Existing results differ")
    else:
        write_new(OUTPUT / "results.json", results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "run"))
    prepare() if parser.parse_args().stage == "prepare" else run()
