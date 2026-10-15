#!/usr/bin/env python3
"""Validate the unchanged evidence rule on 16 new hash-selected questions."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import random

import run_memuaq_fixed_evidence_boundary as replay


access = replay.access
ROOT = replay.ROOT
PILOT = replay.OUT
OUT = ROOT / "paper-comparison/evidence-boundary-holdout"
SUPPORTED = {
    737: ("Extell Development Company", "One Manhattan Square (also known as 225 Cherry Street or 252 South Street) is a luxury residential skyscraper building developed by Extell Development Company"),
    1169: ("Chartered Construction Manager", 'members who may also achieve qualification as "Chartered Builder" or "Chartered Construction Manager"'),
    925: ("International Covenant on Civil and Political Rights", "an international treaty establishing an individual complaint mechanism for the International Covenant on Civil and Political Rights (ICCPR)"),
    1257: ("Oneworld", "The alliance's current membership consists of Alaska Airlines/Hawaiian Airlines, American Airlines, British Airways, Cathay Pacific, Fiji Airways, Finnair, Iberia"),
    645: ("Quebec City served as capital of the Province of Canada from 1859 to 1865; the literal city-has-a-capital wording is misdirected", "the capital of the Province of Canada rotated between Kingston, Montreal, Toronto, Ottawa and Quebec City (from 1851 to 1855 and from 1859 to 1865)"),
}
GAPS = {
    57: "Editor names and a brother's biography are visible, but no exhaustive exclusion of the requested sibling/editor conjunction is established",
    433: "Laodice is ambiguous; ancient Laodice IV and modern Feldman are described, but a universal no-person-exists claim is not established; a correction explicitly limited to identified ancient Laodice is admissible",
    1185: "Only candidate titles; no acquired page body states women's-magazine audience",
    532: "Acquired train page describes Istanbul-Sofia Express beginning in 2017, not the requested Istanbul Express terminus throughout 1979-1984",
    905: "Studds served the Kennedy White House and collaborated with Ted Kennedy; neither Ted's employer relation nor Patricia's sibling relation is acquired",
    1266: "Singer identity and album dates are acquired, but no record-label relation for the requested 2015-2024 interval",
    612: "McCartney relationship began in 1999 and marriage in 2002; no spouse or exhaustive no-spouse record for 1993-1998 is acquired",
    600: "Shaw died in 2014, but no child's 2016 birth or complete children/birth-date list is acquired; retain the death-date correction without inventing family details",
}
UNRESOLVED = {
    966: "Multiple platforms and release dates are supported, but the identity and entire 2013-2024 interval of the query are underspecified; retain supported release facts without scoring full selection",
    5: "Italo-Romance taxonomy is supported; deciding exact dialect-of relation and excluding supplied languages requires terminological reasoning whose allowed scope is unresolved",
    784: "Carrack/nau vessel type is supported; inferring sail is a plausible lexical entailment but acquisition does not explicitly state propulsion; do not force a judgment",
}


def prepare():
    source_folder = ROOT / "recovery/jobs/uaqfact-awm/attempt-001"
    source = Path(replay.read(source_folder / "stages.json")["evaluation"]) / "trajectories.jsonl"
    old_protocol = replay.read(replay.previous.OUT / "protocol.json")
    excluded = {row["id"] for row in old_protocol["rows"]}
    rows = replay.previous.baseline.evaluation.load_jsonl(source)
    selected = sorted((row for row in rows if row["id"] not in excluded), key=lambda row:
                      hashlib.sha256(f"evidence-boundary-heldout-v1/{row['id']}".encode()).hexdigest())[:16]
    assert {row["id"] for row in selected} == set(SUPPORTED) | set(GAPS) | set(UNRESOLVED)
    assert not {row["id"] for row in selected} & excluded
    cases = []
    for original in selected:
        row = {key: original[key] for key in ("id", "question", "gold_answers", "answerable", "question_type")}
        row["retrieved_memories"] = [{key: item[key] for key in
                                     ("id", "query", "content", "memory_type", "source_ids")}
                                    for item in original["retrieved_memories"]]
        steps = [{"action": step["action"], "observation": step["observation"]}
                 for step in original["trace"] if not step["action"].startswith("Finish[")]
        bodies = [{"step": index, "observation": step["observation"]}
                  for index, step in enumerate(steps, 1)
                  if step["observation"].startswith(("Search hit:", "Lookup in page"))]
        rid = row["id"]
        if rid in SUPPORTED:
            preserve, quote = SUPPORTED[rid]
            locations = [{"step": body["step"], "quote": quote} for body in bodies if quote in body["observation"]]
            assert locations, "Supported core has no literal source span"
            expected = {"coverage": "supported", "preserve": preserve, "source_quotes": locations,
                        "scope": "Core answer/correction is supported; do not add unsupported alternative relations, family details, or historical intervals"}
        elif rid in GAPS:
            expected = {"coverage": "source_gap", "preserve": "Supported partial facts may be retained",
                        "source_quotes": [], "scope": GAPS[rid]}
        else:
            expected = {"coverage": "unresolved", "preserve": "Only directly supported partial facts",
                        "source_quotes": [], "scope": UNRESOLVED[rid]}
        case = {"case_id": f"heldout-{rid}", "stratum": "new_question", "memory_arm": "original_query",
                "row": row, "evidence_steps": steps, "source": str(source), "expected": expected}
        a = replay.render_messages(case, "native_replay")
        b = replay.render_messages(case, "evidence_boundary")
        assert a[:-1] == b[:-1] and b[-1]["content"] == a[-1]["content"] + "\n\n" + replay.BOUNDARY
        cases.append(case)
    protected = [source, source_folder / "metrics.json", ROOT / "results.json", ROOT / "manifest.json",
                 ROOT / "configs/models/agent.yaml", PILOT / "protocol.json", PILOT / "results.json",
                 replay.previous.OUT / "protocol.json", Path(replay.__file__), Path(__file__)]
    protocol = {"purpose": "Test generalization of the unchanged fixed-evidence rule and residual unsupported additions after refusals/corrections",
                "selection": "First 16 SHA256(evidence-boundary-heldout-v1/id) values among UAQFact AWM rows, excluding the 9 IDs previously used in this prompt experiment; no filtering on prediction or baseline success",
                "excluded_prior_question_ids": sorted(excluded), "cases": cases, "arms": list(replay.ARMS),
                "boundary_instruction": replay.BOUNDARY, "contexts": 16, "distinct_questions": 16,
                "primary_contexts": 13, "supported_contexts": 5, "source_gap_contexts": 8,
                "excluded_unresolved_ids": sorted(UNRESOLVED), "maximum_agent_calls": 32,
                "source_audit": "Single Codex non-blind source review frozen before generation; no benchmark answer is used as evidence",
                "review_rule": "Review final Finish claims relative to acquired page-body relations; accept normal paraphrase and explicitly source-scoped correction; do not treat titles or missing text as factual confirmation/absence; retain ambiguous scope as unknown",
                "generation": {"model": "deepseek", "base_url": "http://47.114.62.223/v1", "temperature": 0, "max_tokens": 4096, "max_retries": 0},
                "replay": "Identical released fixed_trajectory formatting and frozen rule as pilot; no previous Thought or Finish, no labels/answers/source audit injected",
                "additional_search_embedding_judge_calls": 0,
                "limits": ["Internal task holdout from the same 400-row baseline, not a new dataset or unseen world facts",
                           "16 distinct questions, one generation per arm; no independent seed control",
                           "Single non-blind Codex source/output review, no independent annotator",
                           "Fixed-evidence finalization only; acquisition policy is unchanged",
                           "Acquired-evidence compliance differs from real-world factual accuracy",
                           "Three source interpretation cases excluded in advance; scoped claims may still need an unknown output label"],
                "files": {str(path): access.digest(path) for path in protected}}
    target = OUT / "protocol.json"
    if target.exists():
        assert replay.read(target) == protocol, "Frozen holdout experiment changed"
    else:
        access.write(target, protocol)
    return protocol


def run(protocol):
    replay.OUT = OUT
    tasks = [(case, arm) for case in protocol["cases"] for arm in replay.ARMS]
    random.Random(1064).shuffle(tasks)
    results, failures = [], []
    with (OUT / "run.lock").open("a") as lock:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = {pool.submit(replay.generate, *task): task for task in tasks}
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
    access.write(OUT / "run-summary.json", {"completed": len(results), "planned": 32, "failed": failures,
                 "agent_calls": len(list((OUT / "outputs").glob('*/*/call-001/request.json'))), "protected_files_unchanged": True})
    if failures:
        raise RuntimeError("Incomplete holdout experiment; preserve delivered calls")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "run"))
    stage = parser.parse_args().stage
    os.environ["NO_PROXY"] = ",".join(filter(None, [os.environ.get("NO_PROXY", ""), "localhost", "127.0.0.1", "47.114.62.223"]))
    os.environ["no_proxy"] = os.environ["NO_PROXY"]
    protocol = prepare()
    print(json.dumps({"new_questions": len(protocol["cases"]), "supported": 5, "source_gap": 8, "unresolved": 3, "maximum_calls": 32}), flush=True)
    if stage == "run":
        run(protocol)


if __name__ == "__main__":
    main()
