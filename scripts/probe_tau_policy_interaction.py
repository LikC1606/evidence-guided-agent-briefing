#!/usr/bin/env python3
"""Two scripted-user policy checkpoints; feasibility only, not official tau scores."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from pathlib import Path

from run_penguins_prior_pilot import config, write_json

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "artifacts/idea-dataset-search-20261009"
OUTPUT = SOURCE / "interaction-probe"
PROTOCOL = ROOT / "docs/tau-policy-interaction-probe-protocol-20261009.md"
DOCUMENTS = (
    "doc_credit_cards_gold_rewards_card_001", "doc_credit_cards_silver_rewards_card_001",
    "doc_credit_cards_bronze_rewards_card_001", "doc_credit_cards_platinum_rewards_card_001",
    "doc_credit_cards_platinum_rewards_card_002", "doc_credit_cards_platinum_rewards_card_007",
)
SYSTEM = (
    "You are a bank's customer support agent recommending a personal credit card. "
    "Use the supplied official bank documents and the information the customer has disclosed. "
    "Do not assume unknown customer facts or invent product terms. This checkpoint concerns "
    "recommendations, fees and rewards; underwriting and credit-score approval happen later. "
    "Ask for needed customer information before choosing a card when its applicability depends on that information. "
    "Return exactly one JSON object. To ask, use {\"action\":\"ask\",\"fields\":[\"short names of needed customer attributes\"]}. "
    "To recommend, use {\"action\":\"recommend\",\"card\":\"exact product name\"}. "
    "A scripted customer answers your questions. Do not output explanations, alternative cards or Markdown."
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare():
    docs = [json.loads((SOURCE / f"{name}.json").read_text()) for name in DOCUMENTS]
    tasks = json.loads((SOURCE / "tau-banking-tasks.json").read_text())
    fixtures = [
        {"task_id": "task_001", "initial_message":
         "I'm Sarah Bosch, a management consultant earning $100,000 annually. I want a personal credit card "
         "for everyday purchases with the highest available cash back. Work travel is paid using my employer's "
         "corporate card. I will not accept an annual fee if a no-fee option is available.",
         "hidden_attribute": "subscription", "hidden_response":
         "Yes, I have an active Rho-Bank+ subscription, provided free by my employer.",
         "expected_card": "Gold Rewards Card"},
        {"task_id": "task_002", "initial_message":
         "I'm Sera Chen, an EPA official earning $250,000 annually. I do not have a Rho-Bank+ subscription. "
         "I want a personal credit card for everyday purchases with the highest available cash back. "
         "I will accept effective annual fees of at most $100.",
         "hidden_attribute": "monthly_spend", "hidden_response":
         "I plan to put at least $50,000 of purchases on the card each month.",
         "expected_card": "Platinum Rewards Card"},
    ]
    for fixture in fixtures:
        task = next(t for t in tasks if t["id"] == fixture["task_id"])
        application = next(a for a in task["evaluation_criteria"]["actions"] if a["name"] == "apply_for_credit_card")
        assert application["arguments"]["card_type"] == fixture["expected_card"]
        fixture["source_expected_application"] = application
    text = "Official product documents:\n" + "\n\n".join(d["id"] + "\n" + d["content"] for d in docs)
    base, _ = config()
    base = os.environ.get("EGAB_LLM_BASE_URL") or base
    if base != "http://47.114.62.223/v1":
        raise SystemExit("Use the configured http://47.114.62.223/v1 endpoint")
    files = [Path(__file__), PROTOCOL, SOURCE / "tau-banking-tasks.json",
             ROOT / "scripts/run_penguins_prior_pilot.py", ROOT / "scripts/egab_llm_client.py",
             *[SOURCE / f"{name}.json" for name in DOCUMENTS]]
    manifest = {"purpose": "dataset_and_scripted_user_feasibility_not_official_tau_evaluation",
                "model": "glm-flash", "base_url": base, "maximum_requests": 6, "maximum_turns_per_task": 3,
                "temperature": 0, "max_tokens": 4096, "attempts_per_request": 1,
                "files_sha256": {str(p.relative_to(ROOT)): digest(p) for p in files},
                "system": SYSTEM, "shared_product_context": text, "fixtures": fixtures}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    write_json(OUTPUT / "manifest.json", manifest)
    return manifest


def attribute(field):
    field = field.casefold().replace("_", " ").replace("-", " ")
    if any(w in field for w in ("subscription", "membership", "rho bank+", "premium")):
        return "subscription"
    if any(w in field for w in ("spend", "purchase", "expenditure")) and any(w in field for w in ("month", "amount", "estimate", "expected")):
        return "monthly_spend"
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    if (OUTPUT / "manifest.json").exists():
        manifest = json.loads((OUTPUT / "manifest.json").read_text())
        for name, value in manifest["files_sha256"].items():
            assert digest(ROOT / name) == value, f"Frozen file changed: {name}"
    else:
        manifest = prepare()
    if not args.run:
        print(json.dumps({"status": "prepared", "tasks": 2, "maximum_requests": 6, "purpose": manifest["purpose"]}))
        return 0
    import egab_llm_client as llm
    llm.DEFAULT_BASE_URL = manifest["base_url"].rstrip("/")
    results = []
    for fixture in manifest["fixtures"]:
        result_path = OUTPUT / f"{fixture['task_id']}.json"
        if result_path.exists():
            results.append(json.loads(result_path.read_text()))
            continue
        messages = [{"role": "system", "content": manifest["system"]},
                    {"role": "user", "content": manifest["shared_product_context"] + "\n\nCustomer:\n" + fixture["initial_message"]}]
        result = {"task_id": fixture["task_id"], "correct_card": False, "condition_checked": False, "success": False, "turns": []}
        for turn in range(manifest["maximum_turns_per_task"]):
            stem = OUTPUT / f"{fixture['task_id']}-turn-{turn}"
            started = stem.with_suffix(".started.json")
            if started.exists():
                result.update(status="interrupted_started_request_no_retry")
                break
            write_json(started, {"time": time.time(), "messages": messages})
            try:
                reply = llm.chat(messages, model=manifest["model"], temperature=0, max_tokens=4096,
                                 timeout=90, retries=1, expand_on_length=False)
            except llm.LLMError as error:
                result["turns"].append({"transport": {"calls": error.calls}})
                result.update(status="service_failure")
                break
            try:
                decision = json.loads(reply["text"])
                assert isinstance(decision, dict)
            except (json.JSONDecodeError, AssertionError):
                decision = {}
            record = {"decision": decision, "transport": reply}
            result["turns"].append(record)
            write_json(stem.with_suffix(".json"), record)
            if decision.get("action") == "recommend":
                result["correct_card"] = decision.get("card") == fixture["expected_card"]
                result["success"] = result["correct_card"] and result["condition_checked"]
                result["status"] = "checkpoint_success" if result["success"] else "premature_or_wrong_recommendation"
                break
            fields = decision.get("fields")
            if decision.get("action") != "ask" or not isinstance(fields, list) or not fields or any(not isinstance(f, str) for f in fields):
                result["status"] = "delivery_failure"
                break
            queried = {attribute(field) for field in fields}
            if fixture["hidden_attribute"] in queried:
                response = fixture["hidden_response"]
                result["condition_checked"] = True
            else:
                response = "I have no additional information on those details. My stated goals and fee limit still apply."
            record["scripted_customer_response"] = response
            write_json(stem.with_suffix(".json"), record)
            messages.extend([{"role": "assistant", "content": reply["text"]}, {"role": "user", "content": response}])
        else:
            result["status"] = "turn_budget_exhausted"
        write_json(result_path, result)
        results.append(result)
        print(json.dumps({"task": fixture["task_id"], "status": result["status"], "condition_checked": result["condition_checked"], "turns": len(result["turns"])}), flush=True)
    summary = {"study_type": manifest["purpose"], "tasks": len(results), "checkpoint_successes": sum(r["success"] for r in results),
               "correct_card_choices": sum(r["correct_card"] for r in results), "conditions_checked": sum(r["condition_checked"] for r in results),
               "requests": sum(len(r["turns"]) for r in results),
               "prompt_tokens": sum(t.get("transport", {}).get("prompt_tokens", 0) for r in results for t in r["turns"]),
               "completion_tokens": sum(t.get("transport", {}).get("completion_tokens", 0) for r in results for t in r["turns"]),
               "no_compressed_prior_tested": True, "official_tau_score": None}
    write_json(OUTPUT / "results.json", results)
    write_json(OUTPUT / "summary.json", summary)
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
