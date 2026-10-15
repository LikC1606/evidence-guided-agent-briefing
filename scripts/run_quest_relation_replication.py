#!/usr/bin/env python3
"""Replicate observed filming-relation support gaps on four source-vetted queries."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import tomllib

import run_quest_natural_pilot as pilot

ROOT = pilot.ROOT
OUTPUT = ROOT / "artifacts/quest-relation-replication-20261011"
PREVIOUS = ROOT / "artifacts/quest-natural-agent-pilot-20261011"
read, write_new, require, sha, now = pilot.read, pilot.write_new, pilot.require, pilot.sha, pilot.now
SELECTED = ["val-265", "train-69", "train-606", "train-778"]
EXCLUSIONS = {
    "val-156": "At least one reference has no direct European filming support; available filming context instead names Easter Island.",
    "val-245": "At least two reference articles describe US story settings or co-production without establishing filming there. Territory scope also requires care.",
    "train-67": "One reference article has no direct filming-location passage; festival and theatrical venues cannot establish filming location.",
    "train-242": "One reference article has no direct filming-location passage. A UK story setting is insufficient.",
    "train-698": "At least two reference articles have no direct European filming-location support. Story travel and nationality do not establish filming.",
    "train-735": "Filming relation is documented, but one reference opens with American nationality while the query requires British; do not silently certify all other constraints.",
    "train-1014": "Filming relation is documented, but one reference is explicitly released in 2000 while query requires 21st century; century-boundary ambiguity excluded before calls.",
}
SUPPORT = {
    "2787": ["filmed in Buckinghamshire, England"],
    "1429": ["Scenes set in Sherwood Forest were filmed at various locations in England"],
    "80593": ["It was shot in Visakhapatnam, Araku and Kumararama temple in Samarlakota."],
    "99754": ["The film was shot in Hyderabad and in and around Andhra Pradesh and Telangana."],
    "85585": ["Other filming locations in the Atlanta metropolitan area included", "Filming locations in Germany included the Olympic Stadium in Berlin"],
    "96803": ["and continued in Atlanta, Los Angeles, and New York City.", "filming, which concluded in Berlin in October 2016."],
    "133467": ["Principal photography began in Cleveland, Ohio on October 21, 2019."],
    "129164": ["The movie was filmed mostly in Cleveland, Ohio."],
}


def freeze():
    require(not (OUTPUT / "protocol.json").exists(), "Relation protocol already frozen")
    candidates = read(OUTPUT / "private-candidate-screen.json")
    require({c["candidate_id"] for c in candidates} == set(SELECTED) | set(EXCLUSIONS), "Unaccounted screened candidates")
    previous_preparation = read(PREVIOUS / "preparation.json")
    corpus_meta = previous_preparation["corpus"]
    index = Path(corpus_meta["index_path"])
    require(index.stat().st_size == corpus_meta["index_bytes"] and index.stat().st_mtime_ns == corpus_meta["index_mtime_ns"], "Complete corpus changed")
    tasks, references, audits = [], [], []
    for number, cid in enumerate(SELECTED, 1):
        c = next(c for c in candidates if c["candidate_id"] == cid)
        qid = f"R{number:02}"
        tasks.append({"query_id": qid, "question": c["question"]})
        documents = []
        for d in c["documents"]:
            spans = []
            for text in SUPPORT[d["docid"]]:
                offset = d["text"].find(text)
                require(offset >= 0, "Audited relation span is not in archived source")
                spans.append({"text": text, "source_offset": offset, "exact_source_match": True,
                    "context_offset": max(0, offset - 200), "context": d["text"][max(0, offset - 200):offset + len(text) + 300]})
            documents.append({"docid": d["docid"], "title": d["title"], "text": d["text"],
                "attributions": [], "filming_support": spans})
        reference = {"query_id": qid, "candidate_id": cid, "split": c["split"], "row_index": c["row_index"],
            "domain": "films", "category_arity": 3 if "also both" in c["original_query"] else 2,
            "question": c["question"], "original_query": c["original_query"], "gold_titles": c["gold_titles"], "documents": documents}
        references.append(reference)
        audits.append({"query_id": qid, "filming_relation_source_available": True,
            "documents": [{"docid": d["docid"], "filming_support": d["filming_support"]} for d in documents],
            "limits": ["Screening concerns filming relation, not certification of every other genre/time/category constraint.",
                "For R02, one article establishes filming at cities in the requested state; geographic containment is an auxiliary inference, not a direct literal state mention."] if qid == "R02" else
                ["Screening concerns filming relation, not certification of every other genre/time/category constraint."]})
    write_new(OUTPUT / "private-tasks.json", tasks)
    write_new(OUTPUT / "private-reference.json", references)
    write_new(OUTPUT / "private-source-audit.json", {"audited_at_utc": now(), "model_calls_at_audit": 0,
        "assessment": "Operator source review; no independent semantic judge. Every selected gold article has subject-linked filming passages.",
        "queries": audits, "excluded_candidates": EXCLUSIONS})
    preparation = {"prepared_at_utc": now(), "corpus": corpus_meta,
        "selection": {"screened_queries": len(candidates), "selected_queries": len(tasks), "excluded_queries": len(EXCLUSIONS),
            "rule": "All previously unrun train/val positive-conjunction paraphrased queries with explicit shot/filmed/shooting and 2-5 gold titles; inspect full archived articles, retain all four with direct filming relation support for each gold title and no conspicuous other-constraint conflict. No model-output screening or substitution.",
            "split_counts": dict(Counter(r["split"] for r in references)), "sampling": "All four source-qualified queries, not a random sample",
            "development_only": True, "other_constraints_not_certified": True},
        "gold_titles": sum(len(r["gold_titles"]) for r in references),
        "source_split_sha256": {split: sha(pilot.SOURCE / f"private-quest-{split}.jsonl") for split in ["train", "val"]}}
    write_new(OUTPUT / "preparation.json", preparation)
    protocol = read(PREVIOUS / "protocol.json")
    protocol.update(frozen_at_utc=now(), stage="Source-vetted natural filming-relation replication; exploratory, no intervention comparison",
        limits={**protocol["limits"], "tool_actions": 12}, prompt=protocol["prompt"].replace("At most 20 search/read", "At most 12 search/read"),
        max_model_requests=52, planned_queries=4,
        delivery_gate="Finish first two selected episodes; run remaining two only if first two generations in each episode are valid native calls. Stop on HTTP 401/403/404. Retain all failures without retries.",
        method_entry_rule="At least three distinct NEW queries exhibit a clear submitted-entity filming-relation gap in all actually observed materials. Never add the previous Q08 to the replication count. A gap is not proof of factual falsehood or internal relation conflation.",
        primary_diagnostic="For every final entity, audit all observations for an actual completed filming-location relation, including alternate evidence and geographic containment. Topic/setting/nationality/venue/co-production alone, or an unfulfilled filming plan, is insufficient. Exact gold-span absence is not a gap criterion.",
        annotation_caveat="Filming-support screening does not certify all other categories. Reference negatives may have valid corpus support. Source-qualified selection and shorter budget prevent direct performance comparisons to the previous eight queries.",
        evaluation="Official title-set scores for all four selections, failures/unrun as empty; all-entity observed-relation audit separately, same-operator descriptive judgments, no gold repair.")
    write_new(OUTPUT / "protocol.json", protocol)
    write_new(OUTPUT / "manifest.json", {"created_at_utc": now(), "sha256": {name: sha(OUTPUT / name) for name in [
        "need-map.json", "private-candidate-screen.json", "private-tasks.json", "private-reference.json", "private-source-audit.json", "preparation.json", "protocol.json"]},
        "code_sha256": {str(p): sha(p) for p in [Path(__file__).resolve(), Path(pilot.__file__).resolve(), Path(pilot.native.__file__).resolve(), Path(pilot.legacy.__file__).resolve()]}})
    print(json.dumps({"frozen": True, "source_screened": len(candidates), "selected": len(tasks), "request_cap": 52}), flush=True)


def run():
    manifest, protocol = read(OUTPUT / "manifest.json"), read(OUTPUT / "protocol.json")
    for name, digest in manifest["sha256"].items():
        require(sha(OUTPUT / name) == digest, "Frozen input changed: " + name)
    for path, digest in manifest["code_sha256"].items():
        require(sha(Path(path)) == digest, "Frozen runner changed")
    index = Path(protocol["index_path"])
    require(index.stat().st_size == protocol["index_bytes"] and index.stat().st_mtime_ns == protocol["index_mtime_ns"], "Corpus changed")
    provider = tomllib.loads(pilot.legacy.CONFIG.read_text())["model_providers"][protocol["provider"]]
    require(provider["base_url"].rstrip("/") == protocol["base_url"] and provider["env_key"] == protocol["credential_env"], "Provider changed")
    key = os.environ.get(protocol["credential_env"])
    require(bool(key), "Configured Westlake key unavailable")
    if not (OUTPUT / "credential-provenance.json").exists():
        write_new(OUTPUT / "credential-provenance.json", {"base_url": protocol["base_url"], "credential_env": protocol["credential_env"], "key_recorded": False})
    pilot.OUTPUT = OUTPUT
    pilot.native.native_action = pilot.parse
    corpus, results = pilot.Corpus(index, protocol["limits"]), []
    tasks = read(OUTPUT / "private-tasks.json")
    for task in tasks:
        if len(results) == 2 and not all(r["first_two_native_calls_valid"] for r in results):
            break
        result = pilot.episode(task, protocol, key, corpus)
        results.append(result)
        progress = {"updated_at_utc": now(), "completed_episodes": len(results), "planned_episodes": len(tasks),
            "generation_attempts": sum(r["generation_attempts"] for r in results), "statuses": dict(Counter(r["status"] for r in results))}
        (OUTPUT / "progress.json").write_text(json.dumps(progress, indent=2) + "\n")
        print(json.dumps(progress), flush=True)
        if result.get("abort_batch"):
            break
    corpus.connection.close()
    if not (OUTPUT / "private-results.json").exists():
        write_new(OUTPUT / "private-results.json", results)


def analyze():
    pilot.OUTPUT = OUTPUT
    pilot.analyze()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["freeze", "run", "analyze"])
    globals()[parser.parse_args().stage]()
