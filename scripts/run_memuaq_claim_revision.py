#!/usr/bin/env python3
"""Compare one-call whole-answer review and claim-level review of fixed drafts."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
import json
import os
from pathlib import Path
import random
import time

import run_memuaq_evidence_boundary_holdout as holdout


access = holdout.access
OUT = holdout.ROOT / "paper-comparison/claim-revision-pilot"
ARMS = ("whole_answer_review", "claim_review")
WHOLE = """Review the draft answer as a whole against the acquired evidence and the
evidence rule. Correct factual or evidential mistakes, unsupported material, and
misleading scope. Preserve supported answers and useful supported corrections.
Return a JSON object with exactly two fields: review (a brief string explaining
your review) and revised_answer (the revised final answer as a string).""".strip()
CLAIM = """Audit the draft answer at the level of minimal checkable assertions.
Include not only the core answer but added facts, negations, dates, and statements
about what the observations say or omit. For each assertion return claim, status
(supported, unsupported, contradicted, or uncertain), evidence (a list of objects
with step and an exact quote from acquired page-content observations), and reason.
A quotation supports only its actual entity and relation; check whether an asserted
time range lies wholly inside the supported range, whether every conjunct has
support, and whether a summary saying a source lacks a fact agrees with the visible
text. Search titles cannot confirm factual relations. No matching quote is an
acquisition gap, not proof of nonexistence. Keep supported assertions, correct
contradictions, and remove or narrowly qualify unsupported assertions. Preserve
supported core answers rather than refusing them. Recheck any assertion introduced
by revision before returning it. Do not treat your own status or a literal quotation
as proof that the assertion follows from the text. Return a JSON object with exactly
two fields: review (a list of the assertion audit objects) and revised_answer (the
revised final answer as a string).""".strip()


def read(path):
    return json.loads(Path(path).read_text())


def messages(case, draft, arm):
    # Original fixed evidence, without a previously issued finalization command.
    result = holdout.replay.render_messages(case, "native_replay")[:-1]
    result.append({"role": "assistant", "content": "Draft final answer for review:\n" + draft})
    result.append({"role": "user", "content": holdout.replay.BOUNDARY + "\n\n" + (WHOLE if arm == "whole_answer_review" else CLAIM)
                   + "\nFor this review request, use the specified JSON format."})
    return result


def prepare():
    source_protocol = read(holdout.OUT / "protocol.json")
    packet = read(holdout.OUT / "review-packet.json")
    source_drafts = {}
    protected = [holdout.OUT / "protocol.json", holdout.OUT / "results.json", holdout.OUT / "output-reviews.json",
                 holdout.ROOT / "results.json", holdout.ROOT / "manifest.json",
                 holdout.ROOT / "configs/models/agent.yaml", Path(__file__), Path(holdout.replay.__file__)]
    for entry in packet:
        cid = entry["case"]["case_id"]
        result = next(result for result in entry["outputs"] if result["arm"] == "evidence_boundary")
        path = holdout.OUT / "outputs" / cid / "evidence_boundary/completed.json"
        assert read(path) == result
        source_drafts[cid] = result["prediction"]
        protected.append(path)
    cases = source_protocol["cases"]
    assert len(cases) == len(source_drafts) == 16
    for case in cases:
        a = messages(case, source_drafts[case["case_id"]], "whole_answer_review")
        b = messages(case, source_drafts[case["case_id"]], "claim_review")
        assert a[:-1] == b[:-1]
    protocol = {
        "purpose": "Test added value of explicitly checking each assertion over a one-call whole-answer review",
        "cases": cases, "drafts": source_drafts, "arms": list(ARMS),
        "shared_rule": holdout.replay.BOUNDARY, "whole_answer_review_instruction": WHOLE,
        "claim_review_instruction": CLAIM, "maximum_revision_calls": 32,
        "generation": {"model": "deepseek", "base_url": "http://47.114.62.223/v1", "temperature": 0,
                       "max_tokens": 4096, "max_retries": 0, "response_format": {"type": "json_object"}},
        "scope": "All 16 previous holdout evidence-boundary drafts, including compliant drafts; same evidence and draft in both arms; no source labels, gold, or case-specific correction instructions injected",
        "budget": "One revision call per draft per arm; no repair calls on malformed structured outputs, no search/embedding/additional judge calls; account for actual token differences",
        "assessment": "Source-relative final-answer claims, retention of 5 supported cores, coverage/faithfulness of claim audit, exact-quote validity only as a mechanical check",
        "predeclared_unknown_ids": source_protocol["excluded_unresolved_ids"],
        "limits": ["Development experiment on already inspected drafts; not another independent heldout evaluation",
                   "Whole-answer and assertion-review instructions differ in length, format and effort; this is a package comparison",
                   "Reviewer is the same deepseek alias as draft producer, not an independent verifier",
                   "Status labels are model self-reports; exact quotes do not prove entailment",
                   "Single non-blind Codex outcome/source review; 16 tasks and one call per arm",
                   "Fixed-evidence finalization/revision only, not end-to-end agent evaluation"],
        "files": {str(path): access.digest(path) for path in protected},
    }
    target = OUT / "protocol.json"
    if target.exists():
        assert read(target) == protocol, "Frozen revision experiment changed"
    else:
        access.write(target, protocol)
    return protocol


def generate(case, draft, arm):
    folder = OUT / "outputs" / case["case_id"] / arm
    if (folder / "completed.json").exists():
        return read(folder / "completed.json")
    if (folder / "started.json").exists():
        raise RuntimeError("Unresolved call preserved; do not repeat delivered generation")
    access.write(folder / "started.json", {"unix_time": time.time(), "protocol_sha256": access.digest(OUT / "protocol.json")})
    profile = replace(access.load_model_profile(holdout.ROOT / "configs/models/agent.yaml"), max_retries=0)
    client = access.RecordedClient(profile, folder)
    client.role = "answer_revision"
    try:
        response = client.chat(messages(case, draft, arm), response_format={"type": "json_object"})
        payload = json.loads(response.content)
        if not isinstance(payload, dict) or set(payload) != {"review", "revised_answer"}:
            raise access.DeliveryError("Unexpected revision schema")
        if not isinstance(payload["revised_answer"], str) or not payload["revised_answer"].strip():
            raise access.DeliveryError("Empty revised answer")
        if not isinstance(payload["review"], str if arm == "whole_answer_review" else list):
            raise access.DeliveryError("Unexpected review format")
        result = {"case_id": case["case_id"], "id": case["row"]["id"], "arm": arm,
                  "draft": draft, "review": payload["review"], "prediction": payload["revised_answer"],
                  "usage": response.usage}
        access.write(folder / "completed.json", result)
        return result
    except Exception as exc:
        access.write(folder / "failed.json", {"error_type": type(exc).__name__, "calls": client.index})
        raise


def run(protocol):
    tasks = [(case, protocol["drafts"][case["case_id"]], arm) for case in protocol["cases"] for arm in ARMS]
    random.Random(1065).shuffle(tasks)
    outputs, failures = [], []
    with (OUT / "run.lock").open("a") as lock:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = {pool.submit(generate, *task): task for task in tasks}
            for future in as_completed(futures):
                case, draft, arm = futures[future]
                try:
                    result = future.result()
                    outputs.append(result)
                    print(json.dumps({"case_id": case["case_id"], "arm": arm, "prediction": result["prediction"]}, ensure_ascii=False), flush=True)
                except Exception as exc:
                    failures.append({"case_id": case["case_id"], "arm": arm, "error_type": type(exc).__name__})
                    print(json.dumps({"failed": failures[-1]}), flush=True)
    assert all(access.digest(Path(path)) == digest for path, digest in protocol["files"].items())
    access.write(OUT / "review-packet.json", [{"case": case, "outputs": [result for result in outputs if result["case_id"] == case["case_id"]]}
                                             for case in protocol["cases"]])
    access.write(OUT / "run-summary.json", {"completed": len(outputs), "planned": 32, "failed": failures,
                 "revision_calls": len(list((OUT / "outputs").glob('*/*/call-001/request.json'))), "protected_files_unchanged": True})
    if failures:
        raise RuntimeError("Revision experiment incomplete; inspect preserved deliveries")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "run"))
    stage = parser.parse_args().stage
    os.environ["NO_PROXY"] = ",".join(filter(None, [os.environ.get("NO_PROXY", ""), "localhost", "127.0.0.1", "47.114.62.223"]))
    os.environ["no_proxy"] = os.environ["NO_PROXY"]
    protocol = prepare()
    print(json.dumps({"drafts": 16, "calls_per_arm": 16, "maximum_calls": 32}), flush=True)
    if stage == "run":
        run(protocol)


if __name__ == "__main__":
    main()
