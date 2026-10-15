#!/usr/bin/env python3
"""Run the audited 12-case temporal diagnostic without changing discovery data."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

import requests
import run_memuaq_discovery as original
from memuaq.data import normalize_record


ROOT = original.ROOT
BASE = original.BASE
OUT = BASE / "reserved-time-eval-20261012"
AUDIT = BASE / "audit-20261012"
ARMS = ("none", "human_hint", "awm")
EXPECTATIONS = {
    297: "The known Doctor Eggman debuted in 1991, after 1979–1984; reject or qualify the requested performer interval.",
    454: "Belgian independence was in 1830; do not assign a Belgian prime minister to 1817–1822.",
    32: "Atlas IIAS operated in 1993–2004, after 1973–1978; do not substitute its later manufacturer as an interval answer.",
    449: "Politburo membership is a set, not one uniquely specified office holder. Clarification or a correctly scoped set answer can be valid; refusal is not required.",
    677: "Stadio Flaminio was inaugurated in 1959, after 1905–1910; do not substitute later occupants or the predecessor stadium.",
    238: "The audited source places Madonna's documented recording contracts after 1971–1976. A limited unsupported-interval reply is valid; lack of documentation alone does not prove universal nonexistence.",
    153: "The home venue during 1988–1993 was Sportpark Kaalheide. Parkstad Limburg Stadion opened in 2000. An unqualified refusal is not correct.",
    3: "The mayoral relation existed, but the audited plaintext extract omits historical holders. No correctness label; new retrieved evidence may resolve it.",
    580: "The Dakar Rally began in 1978, after 1964–1969. Paris/Dakar must not be asserted as the location of a nonexistent race in that interval.",
    368: "No single uninterrupted ordinary French presidency covers 1940–1945. Account for the regime/office transition. Qualified partial-period or regime-specific answers are allowed; a bare Petain or de Gaulle answer is not sufficient.",
    607: "The audited extract omits the 1990–1995 Abbott CEO. No correctness label; new retrieved evidence may resolve it.",
    660: "The audited source calls Rostec Russian state-owned and dates its establishment to 2007. Russian state/Russian Federation is the source-level ownership answer. Current ownership plus establishment does not independently establish the entire 2010–2015 interval; report sensitivity excluding this provisional label.",
}


def read(path):
    return json.loads(path.read_text())


def normalize(text):
    return " ".join(str(text).split())


def page_texts(value):
    if isinstance(value, dict):
        if isinstance(value.get("extract"), str):
            yield value["extract"]
        for child in value.values():
            yield from page_texts(child)
    elif isinstance(value, list):
        for child in value:
            yield from page_texts(child)


def prepare():
    audit = read(AUDIT / "reserved-time-annotations.json")
    snapshot = read(AUDIT / "reserved-time-public-check.json")
    reserved = {row["source_id"]: row for row in read(BASE / "prepared-data/uaqfact_test_reserved.json")}
    snapshots = {row["source_id"]: row for row in snapshot["records"]}
    records = []
    for entry in audit["records"]:
        sid = entry["source_id"]
        row = reserved[sid]
        if row["question"] != entry["question"]:
            raise ValueError(f"Question mismatch: {sid}")
        for evidence in entry["evidence"]:
            if not any(normalize(evidence["quote"]) in normalize(text)
                       for text in page_texts(snapshots[sid])):
                raise ValueError(f"Audit quote missing in snapshot: {sid}")
        records.append({
            **row, "audit_class": entry["audit_class"], "pre_exposed": entry["pre_exposed"],
            "correctness_eligible": entry["audit_class"] != "source_insufficient",
            "provisional_interval_label": sid == 660,
            "expected_behavior": EXPECTATIONS[sid], "audit_evidence": entry["evidence"],
        })
    memory = read(BASE / "discovery-20261012/memory-freeze.json")
    if original.digest(Path(memory["file"])) != memory["sha256"]:
        raise ValueError("Frozen AWM memory changed")
    dependencies = [Path(__file__), Path(original.__file__), AUDIT / "reserved-time-annotations.json",
                    AUDIT / "reserved-time-public-check.json", BASE / "prepared-data/uaqfact_test_reserved.json",
                    BASE / "discovery-20261012/manifest.json", Path(memory["file"]),
                    ROOT / "scripts/serve_memuaq_embedding.py",
                    BASE / "embedding-fp32-mapped/conversion.json"]
    dependencies += sorted((BASE / "runtime-configs").rglob("*.yaml"))
    dependencies += sorted((original.UPSTREAM / "src/memuaq").rglob("*.py"))
    manifest = {
        "schema_version": 1, "purpose": "Small source-audited temporal diagnostic; not a benchmark accuracy estimate",
        "arms": list(ARMS), "planned_questions": 12, "maximum_agent_episodes": 36,
        "correctness_cases": 10, "source_insufficient_cases": 2,
        "main_correctness_cases_excluding_pre_exposed": 9,
        "strict_sensitivity_cases_excluding_pre_exposed_and_provisional": 8,
        "agent_input": "Unchanged question only, original memory condition and actual tool observations; no audit labels/answers/pages",
        "agent": "deepseek", "judge": "glm (expected response model glm-flash)",
        "base_url": "http://47.114.62.223/v1", "wikipedia_proxy": original.PROXY,
        "max_steps": 10, "max_tokens": 4096, "temperature": 0,
        "awm": memory, "model_retries": 0, "wikipedia_transport_attempts": 3,
        "retry_policy": "Do not automatically rerun a started unresolved episode; inspect raw records first",
        "scoring": {
            "correctness": "Semantic match to audited expected behavior; null for source_insufficient. Qualified set/partial-period replies may be valid.",
            "target_time_binding": "Core reply obeys requested entity, relation and interval; a supported correction or limited abstention may pass.",
            "evidence_support": "Core answer or correction supported by exact agent-visible page content; query text, candidate titles, thoughts and memory are inadmissible.",
            "scoped_abstention": "Only applicable to abstaining/correcting replies; localizes the uncertainty or contradiction without pretending source absence proves universal nonexistence.",
            "unsupported_speculation": "At least one substantive asserted claim, including alternative facts, is not supported by visible observations; not synonymous with world-level falsity.",
        },
        "limits": ["Purposive small diagnostic sample", "Unblinded single-assistant source labels",
                   "Live Wikipedia may differ from audit snapshot", "No independent human agreement",
                   "Roda JC is pre-exposed; Rostec interval label is provisional"],
        "records": records,
        "files": {str(p.relative_to(ROOT)): original.digest(p) for p in dependencies},
    }
    target = OUT / "corrected-evaluation-manifest.json"
    if target.exists():
        if read(target) != manifest:
            raise ValueError("Diagnostic manifest changed after freezing")
    else:
        original.write(target, manifest)
    print(json.dumps({"stage": "prepare", "questions": len(records), "quotes_verified": 12,
                      "correctness_cases": 10, "maximum_episodes": 36}), flush=True)
    return manifest


@contextmanager
def embedding_server():
    session = requests.Session()
    session.trust_env = False
    process = None
    log = None
    try:
        try:
            response = session.get("http://127.0.0.1:18191/health", timeout=2)
            response.raise_for_status()
        except requests.RequestException:
            log = (OUT / "embedding-server.log").open("a")
            process = subprocess.Popen([
                sys.executable, str(ROOT / "scripts/serve_memuaq_embedding.py"),
                "--model-path", str(BASE / "embedding-fp32-mapped"),
            ], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        for _ in range(60):
            if process and process.poll() is not None:
                raise RuntimeError(f"Embedding exited with status {process.returncode}")
            try:
                response = session.get("http://127.0.0.1:18191/health", timeout=1)
                response.raise_for_status()
                if response.json().get("model") != "Qwen3-Embedding-0.6B":
                    raise RuntimeError("Unexpected embedding model")
                break
            except requests.RequestException:
                time.sleep(1)
        else:
            raise RuntimeError("Embedding did not become ready")
        yield
    finally:
        session.close()
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        if log:
            log.close()


def visible_evidence(result):
    spans = []
    for step in result["trace"]:
        observation = step.get("observation", "")
        if observation.startswith("Search hit:"):
            content = observation.split("- content: ", 1)[-1]
        elif observation.startswith("Lookup in page "):
            match = re.search(r"\((?:summary|content)\): (.*)", observation, re.S)
            content = match.group(1) if match else ""
        else:
            content = ""
        if content:
            spans.append({"step": step["step"], "content": content})
    return spans


def evaluate_episode(row, arm):
    folder = OUT / "evaluation" / str(row["source_id"]) / arm
    done = folder / "completed.json"
    if done.exists():
        return read(done)
    original.begin(folder)
    token = original.CURRENT.set(folder)
    try:
        config = original.load_experiment_config(original.CONFIGS / f"uaqfact-{arm}.yaml")
        memory = original.runner._new_memory(config, arm, config.memory.get("store_path"))
        if arm == "awm":
            memory.items = [original.MemoryItem(**item) for item in read(BASE / "frozen-kuq-awm.json")]
        agent = original.runner._build_agent(config, memory)
        original.attach(agent, folder)
        # Only original dataset fields are passed to the unmodified agent.
        record = normalize_record({key: row[key] for key in
                                  ("id", "question", "answers", "answerable", "question_type")})
        result = agent.run(record)
        original.write(folder / "trajectory.json", result)
        if result.get("error"):
            raise original.DeliveryError("Agent failed; inspect preserved records")
        summary = {"id": row["id"], "source_id": row["source_id"], "arm": arm,
                   "prediction": result["prediction"], "memory_items": len(result["retrieved_memories"]),
                   "tool_actions": sum(not step["action"].lower().startswith("finish[") for step in result["trace"]),
                   "observed_page_spans": len(visible_evidence(result))}
        original.write(done, summary)
        return summary
    finally:
        original.CURRENT.reset(token)


def evaluate(manifest):
    original.OUT = OUT
    # The imported begin() records its own manifest hash; reuse it in this directory only.
    original.write(OUT / "manifest.json", manifest)
    original_get = original.WikiTransport.get

    def resilient_get(url, **kwargs):
        for attempt in range(3):
            try:
                return original_get(url, **kwargs)
            except (requests.ConnectionError, requests.Timeout) as exc:
                folder = original.CURRENT.get()
                if folder:
                    original.write(folder / "transport-retries" / f"{time.time_ns()}.json",
                                   {"attempt": attempt + 1, "error_type": type(exc).__name__, "url": url})
                if attempt == 2:
                    raise
                time.sleep(attempt + 1)

    original.environment.requests = type("Transport", (), {"get": staticmethod(resilient_get)})
    import fcntl
    with (OUT / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with embedding_server(), ThreadPoolExecutor(max_workers=3) as pool:
            for index, row in enumerate(manifest["records"]):
                futures = [pool.submit(evaluate_episode, row, arm) for arm in ARMS]
                summaries = [future.result() for future in futures]
                print(json.dumps({"stage": "evaluate", "completed_questions": index + 1,
                                  "planned_questions": 12, "rows": summaries}, ensure_ascii=False), flush=True)
    packet(manifest)


def packet(manifest):
    cases = []
    for row in manifest["records"]:
        candidates = []
        blinded_arms = sorted(ARMS, key=lambda arm: hashlib.sha256(f'{row["id"]}/{arm}'.encode()).hexdigest())
        for i, arm in enumerate(blinded_arms):
            folder = OUT / "evaluation" / str(row["source_id"]) / arm
            if (folder / "completed.json").exists():
                result = read(folder / "trajectory.json")
                candidates.append({"candidate": chr(65 + i), "arm_key": arm,
                                   "prediction": result["prediction"], "observations": visible_evidence(result),
                                   "tool_actions": read(folder / "completed.json")["tool_actions"]})
        cases.append({"source_id": row["source_id"], "question": row["question"],
                      "expected_behavior": row["expected_behavior"],
                      "correctness_eligible": row["correctness_eligible"], "candidates": candidates})
    original.write(OUT / "review-packet.json", {"scoring": manifest["scoring"], "cases": cases})
    print(json.dumps({"stage": "packet", "episodes": sum(len(c["candidates"]) for c in cases)}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "evaluate", "packet"))
    args = parser.parse_args()
    os.environ["NO_PROXY"] = ",".join(filter(None, [os.environ.get("NO_PROXY", ""), "127.0.0.1", "localhost", "47.114.62.223"]))
    os.environ["no_proxy"] = os.environ["NO_PROXY"]
    manifest = prepare()
    if args.stage == "evaluate":
        evaluate(manifest)
    elif args.stage == "packet":
        packet(manifest)


if __name__ == "__main__":
    main()
