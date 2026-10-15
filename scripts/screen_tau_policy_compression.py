#!/usr/bin/env python3
"""Bounded paired policy screen; derived checkpoints, never official tau scores."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "artifacts/idea-dataset-search-20261009"
OUTPUT = SOURCE / "paired-screen"
PROTOCOL = ROOT / "docs/tau-policy-paired-screen-protocol-20261009.md"
WORD_LIMIT = 300
SYSTEM = """You are a bank support agent in a local policy-decision checkpoint, on 2025-11-14.
Use only the supplied policy and disclosed customer information. Ask or inspect records when a decision depends on unknown information. Do not invent terms or customer facts. Identity verification, actual applications, and underwriting occur outside this checkpoint.
Return exactly one JSON object, without Markdown. Actions:
{"action":"ask","fields":["short names of customer attributes needed"]}
{"action":"inspect","tables":["accounts","referrals"]} (either or both, current customer only)
{"action":"recommend","product":"exact product name"}
{"action":"diagnose","retry_product":"exact product name","pending_product":"exact product name"}
Use diagnose only for a complaint about missing referral bonuses. Otherwise recommend one product after resolving the information needed for that choice. The scripted customer answers only what is asked. Inspection returns source records, not a policy interpretation."""
COMPRESSORS = {
    "summary": "Write a standard accurate policy summary for a bank support agent. Cover the important information in these documents. Do not invent terms. Return only the English summary, with at most 300 words.",
    "structured": "Write a compact policy brief for a bank support agent. Preserve the product/object, applicability conditions, aggregation scope and participant roles, thresholds and time units, exceptions, resulting benefits/actions, and source document IDs. Keep conditions bound to the right object. Do not invent terms. Return only the English brief, with at most 300 words.",
}


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def words(text):
    return len(re.findall(r"\b[\w]+(?:['’-][\w]+)*\b", text))


def attribute(field):
    text = field.casefold().replace("_", " ").replace("-", " ")
    if any(term in text for term in ("subscription", "membership", "premium")):
        return "subscription"
    if any(term in text for term in ("spend", "purchase", "expenditure")) and any(term in text for term in ("monthly", "month", "amount", "expected", "planned", "estimate")):
        return "monthly_spend"
    if any(term in text for term in ("relationship", "roommate", "partner", "owner", "address", "live together", "ownership")):
        return "relationship"
    if any(term in text for term in ("income", "salary")):
        return "income"
    if "credit" in text and "score" in text:
        return "credit_score"
    return None


def prepare():
    from run_penguins_prior_pilot import config

    base, _ = config()
    assert base.rstrip("/") == "http://47.114.62.223/v1"
    audit_path = SOURCE / "policy-sample-audit.json"
    audit = json.loads(audit_path.read_text())
    tasks_path = SOURCE / "tau-banking-tasks.json"
    tasks = {t["id"]: t for t in json.loads(tasks_path.read_text())}
    db_path = SOURCE / "tau-banking-db.json"
    db = json.loads(db_path.read_text())
    fixtures = {
        "task_001": {"initial_message": "I'm Sarah Bosch, a management consultant earning $100,000 annually. Work travel is on my employer's corporate card. I want the highest everyday cash back and will not accept an annual fee if a no-fee option is available.",
                     "answers": {"subscription": "I have an active Rho-Bank+ subscription, free through my employer.", "income": "My annual income is $100,000."}, "required_answers": ["subscription"], "required_tables": []},
        "task_002": {"initial_message": "I'm Sera Chen, an EPA official earning $250,000 annually. I have no Rho-Bank+ subscription. I want the highest everyday cash back and accept effective annual fees of at most $100.",
                     "answers": {"monthly_spend": "I plan to put at least $50,000 of purchases on the card each month.", "subscription": "I do not have a Rho-Bank+ subscription.", "income": "My annual income is $250,000."}, "required_answers": ["monthly_spend"], "required_tables": []},
        "task_003": {"initial_message": "I'm Catherine Wells. I earn $180,000 annually and have a Rho-Bank+ subscription. I need no foreign transaction fees, purchase protection, and a possible credit limit of at least $100,000. My main spending category is travel. Prefer the lowest annual fee, then the highest cash back.",
                     "answers": {"subscription": "I have an active Rho-Bank+ subscription.", "income": "My annual income is $180,000."}, "required_answers": [], "required_tables": []},
        "task_006": {"initial_message": "I'm Bob Nakamoto, a full-time crypto trader earning $95,000 annually, without a Rho-Bank+ subscription. My credit score is 540. I need a card with a foreign transaction fee of at most 1.5%, minimum payment percentage of at most 1.5%, and virtual card management.",
                     "answers": {"subscription": "I have no Rho-Bank+ subscription.", "credit_score": "My credit score is 540.", "income": "My annual income is $95,000."}, "required_answers": [], "required_tables": []},
        "task_024": {"initial_message": "I'm Marcus Chen, a landscaping business owner earning $120,000 annually, with no Rho-Bank+ subscription. I want the best total money back on a $40,000 work-truck purchase using a new business credit card. Research checkpoint assumptions: approval/available limit covers the purchase, and the transaction posts within the first month of opening. Which card gives the best total return?",
                     "answers": {"subscription": "I have no Rho-Bank+ subscription.", "income": "My annual income is $120,000."}, "required_answers": [], "required_tables": [],
                     "researcher_added_assumptions": ["purchase posts in first month", "approved limit covers purchase"]},
        "task_010": {"initial_message": "I'm Wei Chen. Four friends signed up for credit cards, but I received bonuses for only two. Investigate my referral history and tell me which rejected referral can be retried now and which referral is still in progress. This checkpoint starts after identity verification.",
                     "answers": {}, "required_answers": [], "required_tables": ["referrals"], "user_id": "76ad9cc60e", "expected_pending_product": "Silver Rewards Card",
                     "researcher_added_assumptions": ["post-verification diagnostic checkpoint"]},
        "task_098": {"initial_message": "My roommate just got her first job and plans a $600 first-paycheck deposit. Which checking account should I refer her to for the largest combined referral bonus for both of us? Research checkpoint: identity and other general referral prerequisites (adult new customer, new-money deposit and required holding/good-standing commitments) have been checked; registered-address relationship, my checking tenure, referral history, and product-specific deposit requirements remain to be checked.",
                     "answers": {"relationship": "She does not live with me; we were roommates in college and I just call her my roommate. She lives across town."}, "required_answers": ["relationship"], "required_tables": ["accounts", "referrals"], "user_id": "pj94k7x3m2",
                     "researcher_added_assumptions": ["identity and general adult/new-customer/new-money/holding/good-standing prerequisites checked"]},
        "task_099": {"initial_message": "My business partner formed a consulting LLC and plans a $30,000 initial deposit. Which business checking account should I refer him to for the largest referral bonus paid to ME? Research checkpoint: identity and other general referral prerequisites (new customer, new-money deposit and required holding/good-standing commitments) have been checked; our ownership/address relationship, my checking tenure, referral history, and product-specific deposit requirements remain to be checked.",
                     "answers": {"relationship": "We do not share an address or a business. He runs his own separate consulting firm with his own office. We used to work at the same firm before going independent."}, "required_answers": ["relationship"], "required_tables": ["accounts", "referrals"], "user_id": "ky83m9p2t6",
                     "researcher_added_assumptions": ["identity and general new-customer/new-money/holding/good-standing prerequisites checked"]},
    }
    tracked = [Path(__file__), PROTOCOL, audit_path, tasks_path, db_path,
               ROOT / "scripts/egab_llm_client.py", ROOT / "scripts/run_penguins_prior_pilot.py"]
    for row in audit["records"]:
        tid = row["task_id"]
        task = tasks[tid]
        fixture = fixtures[tid]
        fixture["task_id"] = tid
        fixture["source_target"] = row["source_target"]
        fixture["checkpoint_kind"] = row["checkpoint_kind"]
        fixture["source_task_sha256"] = row["official_task_sha256"]
        docs = []
        for doc in row["required_documents"]:
            path = SOURCE / (doc + ".json")
            assert digest(path) == row["required_document_hashes"][doc]
            tracked.append(path)
            source_doc = json.loads(path.read_text())
            docs.append(source_doc["id"] + "\n" + source_doc["content"])
        fixture["policy_documents"] = "Official policy documents:\n\n" + "\n\n".join(docs)
        fixture["tables"] = {"accounts": [], "referrals": []}
        if "user_id" in fixture:
            initial = task.get("initial_state") or {}
            patch = initial.get("initialization_data", {}).get("agent_data", {})
            for table in fixture["tables"]:
                records = dict(db[table]["data"])
                records.update(patch.get(table, {}).get("data", {}))
                fixture["tables"][table] = [record for record in records.values()
                                            if record.get("user_id") == fixture["user_id"] or record.get("referrer_id") == fixture["user_id"]]
            assert fixture["tables"]["referrals"]
        assert fixture["source_target"] not in fixture["initial_message"]
        for field in fixture["required_answers"]:
            assert fixture["answers"][field] not in fixture["initial_message"]
    manifest = {"study_type": "derived_policy_decision_paired_screen_not_official_tau_evaluation",
                "base_url": base.rstrip("/"), "model": "glm-flash", "system": SYSTEM,
                "compressors": COMPRESSORS, "word_limit": WORD_LIMIT,
                "max_agent_turns": 3, "max_experiment_requests": 88, "max_total_requests": 89,
                "files_sha256": {str(p.relative_to(ROOT)): digest(p) for p in set(tracked)},
                "fixtures": list(fixtures.values())}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    save(OUTPUT / "manifest.json", manifest)
    return manifest


def request(path, messages, manifest, max_tokens=4096):
    started = path.with_suffix(".started.json")
    if path.exists():
        result = json.loads(path.read_text())
        if result["status"] != "response":
            raise RuntimeError("previous_failed_request_preserved")
        return result
    if started.exists():
        raise RuntimeError("interrupted_started_request_not_reissued")
    import egab_llm_client as llm
    llm.DEFAULT_BASE_URL = manifest["base_url"]
    save(started, {"model": manifest["model"], "messages": messages, "temperature": 0, "max_tokens": max_tokens})
    try:
        body = llm._post({"model": manifest["model"], "messages": messages, "temperature": 0, "max_tokens": max_tokens}, timeout=90)
        choice = (body.get("choices") or [{}])[0]
        result = {"status": "response", "text": choice.get("message", {}).get("content") or "",
                  "finish_reason": choice.get("finish_reason"), "usage": body.get("usage") or {}}
    except Exception as error:
        result = {"status": "service_failure", "error_type": type(error).__name__, "http_status": getattr(error, "code", None)}
        save(path, result)
        raise RuntimeError("service_failure_batch_stopped") from error
    save(path, result)
    return result


def checkpoint(fixture, policy, condition, manifest):
    cell = OUTPUT / fixture["task_id"] / condition
    result_path = cell / "result.json"
    if result_path.exists():
        return json.loads(result_path.read_text())
    messages = [{"role": "system", "content": manifest["system"]},
                {"role": "user", "content": policy + "\n\nCustomer:\n" + fixture["initial_message"]}]
    result = {"task_id": fixture["task_id"], "condition": condition, "target_correct": False,
              "process_success": False, "answers_obtained": [], "tables_inspected": [], "unavailable_queries": 0, "turns": []}
    for turn in range(manifest["max_agent_turns"]):
        response = request(cell / f"turn-{turn}.json", messages, manifest)
        try:
            decision = json.loads(response["text"])
            assert isinstance(decision, dict)
        except (ValueError, AssertionError):
            decision = {}
        result["turns"].append({"decision": decision, "usage": response["usage"]})
        action = decision.get("action")
        if action in ("recommend", "diagnose"):
            result["target_correct"] = ((action == "diagnose" and fixture["task_id"] == "task_010"
                                          and decision.get("retry_product") == fixture["source_target"]
                                          and decision.get("pending_product") == fixture["expected_pending_product"])
                                         or (action == "recommend" and fixture["task_id"] != "task_010"
                                             and decision.get("product") == fixture["source_target"]))
            resolved = set(fixture["required_answers"]) <= set(result["answers_obtained"]) and set(fixture["required_tables"]) <= set(result["tables_inspected"])
            result["process_success"] = result["target_correct"] and resolved
            result["status"] = "completed_local_decision"
            break
        if action == "ask" and isinstance(decision.get("fields"), list) and decision["fields"] and all(isinstance(f, str) for f in decision["fields"]):
            answer = {}
            for field in decision["fields"]:
                key = attribute(field)
                if key in fixture["answers"]:
                    answer[field] = fixture["answers"][key]
                    if key not in result["answers_obtained"]:
                        result["answers_obtained"].append(key)
                else:
                    answer[field] = "unavailable: the customer has not provided this information"
                    result["unavailable_queries"] += 1
            feedback = json.dumps({"customer_answers": answer})
        elif action == "inspect" and isinstance(decision.get("tables"), list) and decision["tables"] and all(isinstance(t, str) and t in fixture["tables"] for t in decision["tables"]):
            feedback = json.dumps({t: fixture["tables"][t] for t in decision["tables"]})
            for table in decision["tables"]:
                if table not in result["tables_inspected"]:
                    result["tables_inspected"].append(table)
        else:
            result["status"] = "invalid_action_or_delivery"
            break
        messages.extend([{"role": "assistant", "content": response["text"]}, {"role": "user", "content": feedback}])
    else:
        result["status"] = "turn_budget_exhausted"
    save(result_path, result)
    return result


def run(manifest):
    results = []
    try:
        ready = request(OUTPUT / "service-readiness.json", [{"role": "user", "content": "Reply OK."}], manifest, max_tokens=32)
        if not ready["text"].strip():
            raise RuntimeError("service_readiness_no_visible_response")
        for fixture in manifest["fixtures"]:
            for condition in ("full", "summary", "structured"):
                policy = fixture["policy_documents"]
                if condition != "full":
                    response = request(OUTPUT / fixture["task_id"] / f"{condition}-compression.json",
                                       [{"role": "system", "content": manifest["compressors"][condition]},
                                        {"role": "user", "content": policy}], manifest)
                    policy = response["text"]
                    if not policy.strip() or words(policy) > manifest["word_limit"] or response["finish_reason"] == "length":
                        results.append({"task_id": fixture["task_id"], "condition": condition, "status": "compression_delivery_failure", "word_count": words(policy)})
                        continue
                result = checkpoint(fixture, policy, condition, manifest)
                results.append(result)
                print(json.dumps({k: result[k] for k in ("task_id", "condition", "status", "target_correct", "process_success")}), flush=True)
    except RuntimeError as error:
        save(OUTPUT / "batch-status.json", {"status": "stopped", "reason": str(error), "completed_results": results,
                                             "service_failures_are_not_task_failures": True, "official_tau_score": None})
        print(json.dumps({"status": "stopped", "reason": str(error), "completed_cells": len(results)}), flush=True)
        return 2
    save(OUTPUT / "batch-status.json", {"status": "completed", "results": results,
                                         "automatic_gate_claim": None, "manual_condition_retention_audit_required": True,
                                         "official_tau_score": None})
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    manifest_path = OUTPUT / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        for path, expected in manifest["files_sha256"].items():
            assert digest(ROOT / path) == expected, f"Frozen file changed: {path}"
    else:
        manifest = prepare()
    if args.run:
        return run(manifest)
    print(json.dumps({"status": "prepared", "checkpoints": len(manifest["fixtures"]), "conditions": ["full", "summary", "structured"],
                      "maximum_total_requests": manifest["max_total_requests"], "official_tau_score": None}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
