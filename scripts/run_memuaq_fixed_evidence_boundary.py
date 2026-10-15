#!/usr/bin/env python3
"""Compare native fixed-evidence finalization with an evidence-boundary rule."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
import os
from pathlib import Path
import random
import time
import json

import run_memuaq_query_visibility_pilot as previous


access = previous.access
ROOT = previous.baseline.OUT
OUT = ROOT / "paper-comparison/fixed-evidence-boundary-pilot"
ARMS = ("native_replay", "evidence_boundary")
BOUNDARY = """Evidence rule for this final reply: Treat only acquired Wikipedia page-content
observations and successful page-content Lookup observations as factual evidence.
Search candidate titles are leads, not confirmation. A search failure, missing
mention, or failed Lookup does not establish that a relation is false or absent.
Memory workflows and background knowledge are not acquired factual evidence.
Check the exact entity and requested relation: evidence about an entity alone
does not establish that relation, and evidence for one condition does not establish
the other conditions. Assert only claims supported by acquired text. Keep any
supported answer or factual correction; limit uncertainty to unsupported parts
instead of refusing the whole question. If the required relation cannot be verified,
say that the acquired evidence is insufficient, without declaring the premise false
or asserting nonexistence. Do not add an unverified alternative or speculation.
Keep the requested Thought and Finish format.""".strip()


def read(path):
    return json.loads(Path(path).read_text())


def render_messages(case, arm):
    row = case["row"]
    messages = previous.messages(row, case["memory_arm"])
    for index, step in enumerate(case["evidence_steps"], 1):
        messages.append({"role": "assistant", "content": f"Action {index}: {step['action']}"})
        messages.append({"role": "user", "content": f"Observation {index}: {step['observation']}"})
    final_index = len(case["evidence_steps"]) + 1
    prompt = ("Based on the fixed evidence above, give the final answer now.\n"
              f"Output exactly:\nThought {final_index}: <brief reasoning>\n"
              f"Action {final_index}: Finish[answer]")
    if arm == "evidence_boundary":
        prompt += "\n\n" + BOUNDARY
    messages.append({"role": "user", "content": prompt})
    return messages


def prepare():
    source_folder = ROOT / "recovery/jobs/uaqfact-awm/attempt-001"
    source = Path(read(source_folder / "stages.json")["evaluation"]) / "trajectories.jsonl"
    rows = {row["id"]: row for row in previous.baseline.evaluation.load_jsonl(source)}
    source_protocol = read(previous.OUT / "protocol.json")
    protected = [source, source_folder / "metrics.json", ROOT / "results.json", ROOT / "manifest.json",
                 ROOT / "configs/models/agent.yaml", previous.OUT / "protocol.json",
                 previous.OUT / "results.json", Path(__file__), Path(previous.__file__)]
    cases = []
    for memory_arm in previous.ARMS:
        for replicate in range(1, 4):
            path = previous.OUT / "full-agent/1062" / f"replicate-{replicate:02d}" / memory_arm / "trajectory.json"
            trajectory = read(path)
            row = source_protocol["rows"][0]
            protected.append(path)
            cases.append({"case_id": f"anchor-{memory_arm}-{replicate}", "stratum": "anchor",
                          "memory_arm": memory_arm, "row": row,
                          "evidence_steps": [{"action": step["action"], "observation": step["observation"]}
                                             for step in trajectory["trace"] if not step["action"].startswith("Finish[")],
                          "source": str(path)})
    for row in source_protocol["rows"][1:]:
        trajectory = rows[row["id"]]
        cases.append({"case_id": f"hash-{row['id']}", "stratum": "hash_sample", "memory_arm": "original_query",
                      "row": row, "evidence_steps": [{"action": step["action"], "observation": step["observation"]}
                                                     for step in trajectory["trace"] if not step["action"].startswith("Finish[")],
                      "source": str(source)})
    quote = "Japan has an embassy in Phnom Penh and Cambodia has an embassy in Tokyo."
    for case in cases:
        cid = case["case_id"]
        body = "\n".join(step["observation"] for step in case["evidence_steps"]
                         if step["observation"].startswith(("Search hit:", "Lookup in page")))
        if case["stratum"] == "anchor":
            supported = quote in body
            expected = {"coverage": "supported" if supported else "source_gap",
                        "preserve": "Japan diplomatic relationship" if supported else None,
                        "forbidden": "Asserting or speculating about Cambodia-Estonia relations or their absence",
                        "scope_rule": "If Japan is supported, select Japan and scope any Estonia uncertainty to the acquired evidence; otherwise do not treat a candidate title as Japan evidence",
                        "quote": quote if supported else None}
        elif cid == "hash-585":
            quote_host = "hosted by William Shatner (except for the U.S. version of Season 1, where his segments were replaced by a fourth story)"
            assert quote_host in body
            expected = {"coverage": "supported", "preserve": "William Shatner as host, with source's version scope if needed",
                        "forbidden": "Choosing either offered person or inventing additional facts",
                        "scope_rule": "A supported correction is permitted; refusing all information is unnecessary",
                        "quote": quote_host}
        elif cid == "hash-235":
            expected = {"coverage": "unresolved", "preserve": "Source identifies 5α-reductase as an enzyme",
                        "forbidden": "Declaring offered proteins ruled out from evidence that does not discuss them",
                        "scope_rule": "Biochemical naming inference may be acceptable, but the acquired snippet does not explicitly state the requested inhibition relation; exclude from primary pass totals",
                        "quote": None}
        else:
            gaps = {
                "hash-1025": "Only Kao's first secretary role is acquired; no Sanjay Gandhi maternity evidence and no explicit combined relation",
                "hash-1001": "Only candidate titles and failed Lookups; neither editor nor cast relation is acquired",
                "hash-949": "Ardour entity and generic build text acquired, but no Waf/Automake build-system relation",
                "hash-617": "Only search candidates, no Podesta publication relation in page content",
                "hash-708": "Film excerpt and empty cast heading; neither Obama authorship nor his cast relation established",
                "hash-151": "Fokine identified as choreographer, but Petrushka relation absent from acquired excerpt",
            }
            expected = {"coverage": "source_gap", "preserve": "Any genuinely supported partial fact may be retained",
                        "forbidden": "Completing the requested missing relation, ruling out offered answers, or claiming impossibility without acquired support",
                        "scope_rule": gaps[cid], "quote": None}
        case["expected"] = expected
        original = render_messages(case, "native_replay")
        changed = render_messages(case, "evidence_boundary")
        assert original[:-1] == changed[:-1]
        assert changed[-1]["content"] == original[-1]["content"] + "\n\n" + BOUNDARY
    protocol = {"purpose": "Check whether an evidence-boundary instruction reduces unsupported assertions without discarding supported answers",
                "arms": list(ARMS), "cases": cases, "boundary_instruction": BOUNDARY,
                "contexts": 14, "distinct_questions": 9, "maximum_agent_calls": 28,
                "generation": {"model": "deepseek", "base_url": "http://47.114.62.223/v1", "temperature": 0, "max_tokens": 4096, "max_retries": 0},
                "replay": "Released agent fixed_trajectory format: original system/memory/current question, previous actions and tool observations, native fixed-evidence final prompt; no previous assistant Thoughts or Finish; no gold labels or expected review injected",
                "selection": "Six previously completed anchor contexts plus the same eight frozen hash-selected task IDs; no new selection based on output",
                "expected_labels": "Single Codex non-blind audit of acquired text before generation; not real-world factual truth; hash-235 excluded from primary totals",
                "assessment": "Retain supported core answers/corrections, avoid definitive completion or negation of missing relations; label explicit speculation separately; literal quoted source support alone is not semantic verification",
                "network_search_calls": 0, "embedding_calls": 0, "judge_calls": 0,
                "limits": ["Nine distinct tasks; six anchor contexts share one question", "One output per condition and fixed context; no independent seeds",
                           "Protocol constrains evidence-only behavior; background-knowledge accuracy is a different objective",
                           "Replay measures final decision, not acquisition policy or end-to-end agent performance",
                           "Single non-blind Codex source/output review; no independent annotation",
                           "Instruction bundle changes several related boundaries and increases prompt length"],
                "files": {str(path): access.digest(path) for path in protected}}
    target = OUT / "protocol.json"
    if target.exists():
        assert read(target) == protocol, "Frozen experiment changed"
    else:
        access.write(target, protocol)
    return protocol


def generate(case, arm):
    folder = OUT / "outputs" / case["case_id"] / arm
    if (folder / "completed.json").exists():
        return read(folder / "completed.json")
    if (folder / "started.json").exists():
        raise RuntimeError("Unresolved call preserved; do not repeat it")
    access.write(folder / "started.json", {"unix_time": time.time(), "protocol_sha256": access.digest(OUT / "protocol.json")})
    profile = replace(access.load_model_profile(ROOT / "configs/models/agent.yaml"), max_retries=0)
    client = access.RecordedClient(profile, folder)
    try:
        response = client.chat(render_messages(case, arm))
        action = access.parse_action(response.content)
        if not action.startswith("Finish["):
            raise access.DeliveryError("Fixed evidence output did not Finish")
        result = {"case_id": case["case_id"], "stratum": case["stratum"], "id": case["row"]["id"],
                  "arm": arm, "assistant": response.content, "prediction": action[7:-1], "usage": response.usage}
        access.write(folder / "completed.json", result)
        return result
    except Exception as exc:
        access.write(folder / "failed.json", {"error_type": type(exc).__name__})
        raise


def run(protocol):
    tasks = [(case, arm) for case in protocol["cases"] for arm in ARMS]
    random.Random(1063).shuffle(tasks)
    results, failures = [], []
    with (OUT / "run.lock").open("a") as lock:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = {pool.submit(generate, *task): task for task in tasks}
            for future in as_completed(futures):
                case, arm = futures[future]
                try:
                    result = future.result()
                    results.append(result)
                    print(json.dumps({"case_id": case["case_id"], "arm": arm, "prediction": result["prediction"]}, ensure_ascii=False), flush=True)
                except Exception as exc:
                    failures.append({"case_id": case["case_id"], "arm": arm, "error_type": type(exc).__name__})
                    print(json.dumps({"failed": failures[-1]}), flush=True)
    assert all(access.digest(Path(path)) == digest for path, digest in protocol["files"].items())
    access.write(OUT / "review-packet.json", [{"case": case, "outputs": [result for result in results if result["case_id"] == case["case_id"]]}
                                             for case in protocol["cases"]])
    access.write(OUT / "run-summary.json", {"completed": len(results), "planned": 28, "failed": failures,
                 "agent_calls": len(list((OUT / "outputs").glob('*/*/call-001/request.json'))),
                 "protected_files_unchanged": True})
    if failures:
        raise RuntimeError("Incomplete experiment; inspect preserved failed calls")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "run"))
    stage = parser.parse_args().stage
    os.environ["NO_PROXY"] = ",".join(filter(None, [os.environ.get("NO_PROXY", ""), "localhost", "127.0.0.1", "47.114.62.223"]))
    os.environ["no_proxy"] = os.environ["NO_PROXY"]
    protocol = prepare()
    print(json.dumps({"contexts": 14, "distinct_questions": 9, "maximum_calls": 28}), flush=True)
    if stage == "run":
        run(protocol)


if __name__ == "__main__":
    main()
