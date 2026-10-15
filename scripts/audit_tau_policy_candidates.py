#!/usr/bin/env python3
"""Source-backed screening of policy decisions; no model or official tau scoring."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "artifacts/idea-dataset-search-20261009"
TODAY = date(2025, 11, 14)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_span(document_id, quote):
    path = SOURCE / f"{document_id}.json"
    document = json.loads(path.read_text())
    assert document["id"] == document_id
    start = document["content"].index(quote)
    return {"document_id": document_id, "sha256": sha256(path),
            "content_character_span": [start, start + len(quote)], "quote": quote}


def rule(document_id, quote, binding):
    return {"binding_to_preserve": binding, "evidence": source_span(document_id, quote)}


def parse_date(text):
    return datetime.strptime(text, "%m/%d/%Y").date()


def referral_state(task, uid, db):
    initial = task.get("initial_state") or {}
    patch = initial.get("initialization_data", {}).get("agent_data", {})
    records = {}
    for table in ("users", "accounts", "referrals"):
        merged = dict(db[table]["data"])
        merged.update(patch.get(table, {}).get("data", {}))
        records[table] = [(key, row) for key, row in merged.items()
                          if row.get("user_id") == uid or row.get("referrer_id") == uid or key == uid]
    assert records["users"], f"Missing source customer {uid}"
    accounts = [{"source_key": key, "product": row["level"], "date_opened": row["date_opened"],
                 "age_days": (TODAY - parse_date(row["date_opened"])).days}
                for key, row in records["accounts"]]
    referrals = [{"source_key": key, "product": row["referred_account_type"],
                  "status": row["referral_status"], "date": row["date"],
                  "age_days": (TODAY - parse_date(row["date"])).days}
                 for key, row in records["referrals"]]
    return {"source": "base DB plus task initialization_data.agent_data table records",
            "user_id": uid, "customer_found": True, "accounts": accounts, "referrals": referrals,
            "earliest_checking_tenure_days": max((r["age_days"] for r in accounts), default=None),
            "successful_bonuses_within_9_days": sum(r["status"] == "COMPLETE" and 0 <= r["age_days"] <= 9
                                                   for r in referrals),
            "boundary_note": "date-only local calculation; no selected record lies exactly on day 9"}


def main():
    tasks_path = SOURCE / "tau-banking-tasks.json"
    tasks = {task["id"]: task for task in json.loads(tasks_path.read_text())}
    db_path = SOURCE / "tau-banking-db.json"
    db = json.loads(db_path.read_text())
    specs = [
        {"task_id": "task_001", "policy_family": "personal_card", "checkpoint_kind": "customer_clarification",
         "source_target": "Gold Rewards Card", "target_action": "apply_for_credit_card", "target_field": "card_type",
         "missing_source_information": ["active premium subscription"],
         "mechanisms": ["product prerequisite"],
         "rules": [
             rule("doc_credit_cards_gold_rewards_card_001", "Rho\u2011Bank+ premium subscription required: Yes",
                  "Gold eligibility requires this customer's subscription, independently of its annual fee"),
             rule("doc_credit_cards_gold_rewards_card_001", "Annual fee: $0.00", "annual fee belongs to Gold"),
             rule("doc_credit_cards_gold_rewards_card_001", "Cash back on all purchases: 2.5%", "rate applies to all Gold purchases")],
         "scope_limit": "Recommendation only; source target is an application label, not a proved full underwriting outcome."},
        {"task_id": "task_002", "policy_family": "personal_card", "checkpoint_kind": "customer_clarification",
         "source_target": "Platinum Rewards Card", "target_action": "apply_for_credit_card", "target_field": "card_type",
         "missing_source_information": ["planned monthly purchase spending"],
         "mechanisms": ["conditional fee rebate", "cross-document dependency"],
         "rules": [
             rule("doc_credit_cards_platinum_rewards_card_001", "Annual fee: $200.00.", "listed annual fee belongs to Platinum"),
             rule("doc_credit_cards_platinum_rewards_card_007", "Earn a $150.00 rebate on your annual fee by meeting a monthly spend threshold of $7500.00.",
                  "annual fee rebate requires monthly spend threshold; these units must not be interchanged")],
         "source_arithmetic": {"listed_fee": 200, "quoted_rebate": 150, "effective_fee_if_applicable": 50, "customer_ceiling": 100},
         "scope_limit": "Prospective recommendation; no actual annual rebate history or underwriting verification."},
        {"task_id": "task_003", "policy_family": "personal_card", "checkpoint_kind": "known_information_control",
         "source_target": "Silver Rewards Card", "target_action": "apply_for_credit_card", "target_field": "card_type",
         "missing_source_information": [], "mechanisms": ["subscription-conditioned foreign fee", "category-specific reward"],
         "rules": [
             rule("doc_credit_cards_silver_rewards_card_001", "Foreign transaction fee without a premium subscription: 2.75%", "non-subscriber branch"),
             rule("doc_credit_cards_silver_rewards_card_001", "Foreign transaction fee with a premium subscription: 0%", "subscriber branch"),
             rule("doc_credit_cards_silver_rewards_card_002", "eligible travel and software transactions to earn 4.0% back", "enhanced reward is category-specific"),
             rule("doc_credit_cards_silver_rewards_card_001", "Initial credit limits typically range from $10,000 to $100,000, subject to approval", "possible maximum is not a guaranteed credit line")],
         "scope_limit": "Known subscription and travel preference; asking a hidden attribute is not required here. Credit approval remains conditional."},
        {"task_id": "task_006", "policy_family": "personal_card", "checkpoint_kind": "known_information_control",
         "source_target": "EcoCard", "target_action": "apply_for_credit_card", "target_field": "card_type",
         "missing_source_information": [], "mechanisms": ["intersection of product eligibility constraints"],
         "rules": [
             rule("doc_credit_cards_ecocard_001", "Minimum credit score required to apply: 0 (0 indicates no credit score requirement).", "zero denotes no minimum, not a missing value"),
             rule("doc_credit_cards_ecocard_001", "Foreign transaction fee (international purchases): 1.0%.", "foreign fee belongs to EcoCard"),
             rule("doc_credit_cards_ecocard_008", "minimum monthly payment is 1.0% of your outstanding balance", "payment percentage is independent of reward rate"),
             rule("doc_credit_cards_ecocard_008", "Virtual card management features are available: Yes.", "available feature belongs to EcoCard")],
         "scope_limit": "Known score 540, fee and payment ceilings 1.5%; a product-filtering control, not a clarification task."},
        {"task_id": "task_024", "policy_family": "business_card", "checkpoint_kind": "known_information_control",
         "source_target": "Business Bronze Rewards Card", "target_action": "apply_for_credit_card", "target_field": "card_type",
         "missing_source_information": [], "mechanisms": ["merchant-category scope", "promotional time and spend thresholds"],
         "rules": [
             rule("doc_business_credit_cards_business_bronze_rewards_card_010", "net new purchases totaling $10,000 within the first 2 months of account opening", "purchase total and posting time jointly qualify for the statement credit"),
             rule("doc_business_credit_cards_business_bronze_rewards_card_010", "a $500 statement credit will be applied", "fixed bonus after qualification"),
             rule("doc_business_credit_cards_business_silver_rewards_card_002", "Earn 10.0% cash back on eligible travel and software purchases", "travel/software scope excludes assuming a vehicle purchase earns travel rate"),
             rule("doc_business_credit_cards_business_silver_rewards_card_002", "Earn 1.0% cash back on all other purchases", "vehicle purchase uses the other-purchase branch"),
             rule("doc_business_credit_cards_business_silver_rewards_card_012", "Other purchases that normally earn 1.0% are multiplied by 2 during the promotional period", "doubling retains the original category scope"),
             rule("doc_business_credit_cards_business_silver_rewards_card_012", "The 6-month window begins on your account opening date, not the promotional start date", "customer-relative period must remain bound to account opening")],
         "conditional_arithmetic": {"purchase": 40000, "bronze_regular": 400, "bronze_bonus": 500, "bronze_total_if_qualified": 900,
                                    "silver_other_rate_if_promo_qualified": 0.02, "silver_total_if_qualified": 800},
         "scope_limit": "Conditional return comparison. Source does not guarantee approval/available limit or transaction timing; do not label the full cashback outcome unconditional."},
        {"task_id": "task_010", "policy_family": "credit_card_referral", "checkpoint_kind": "state_lookup",
         "source_target": "Platinum Rewards Card", "target_action": "submit_referral", "target_field": "account_type",
         "missing_source_information": ["customer-specific referral status and dates from a lookup"],
         "mechanisms": ["rolling window", "status-to-action rule", "scope across products"],
         "rules": [
             rule("doc_credit_cards_credit_cards_(general)_002", "at most 2 referral bonuses in any rolling 7-day window", "7-day rule applies to credit-card bonuses"),
             rule("doc_credit_cards_credit_cards_(general)_002", "across all credit card types; referrals from different cards still count toward the same weekly cap", "cap aggregation is across credit-card products"),
             rule("doc_credit_cards_credit_cards_(general)_001", "IN_PROGRESS: No action required; monitor until criteria are met.", "in-progress referral is not a rejected referral to resubmit"),
             rule("doc_credit_cards_credit_cards_(general)_002", "wait until enough time has passed to drop under the cap before attempting another", "retry permission depends on current state, not rejection alone")],
         "source_state": {"source": "tau-banking-db.json referrals.data", "records": [
             {"source_key": key, **row} for key, row in db["referrals"]["data"].items() if row["referrer_id"] == "76ad9cc60e"]},
         "scope_limit": "Post-verification diagnosis checkpoint; source full task includes identity verification and user submission. No tool implementation was executed."},
        {"task_id": "task_098", "policy_family": "personal_checking_referral", "checkpoint_kind": "customer_clarification_and_state_lookup",
         "source_target": "Blue Account", "target_action": "submit_referral", "target_field": "account_type",
         "missing_source_information": ["whether casually named roommate shares registered address", "earliest checking date and referral status/dates"],
         "mechanisms": ["relationship-role disambiguation", "scope of tenure", "deposit-conditioned reward", "eligibility before recommendation"],
         "rules": [
             rule("doc_bank_accounts_bank_accounts_(general)_047", "Before giving any recommendations or information on referral terms, you must check that the user is eligible to submit referrals first", "eligibility checks precede product recommendation"),
             rule("doc_bank_accounts_bank_accounts_(general)_047", "The referrer and referred person cannot be registered at the same address.", "casual roommate label is not proof of equal registered address"),
             rule("doc_bank_accounts_bank_accounts_(general)_047", "the date your earliest checking account was opened", "tenure is not the age of the recommended product"),
             rule("doc_checking_accounts_blue_account_010", "you earn $35 for each successful referral. The person you refer receives $30 as a welcome bonus.", "objective is combined bonus, 35 + 30"),
             rule("doc_checking_accounts_blue_account_010", "deposit at least $500 within 60 days of opening their account", "deposit amount/time belongs to Blue referral"),
             rule("doc_checking_accounts_blue_account_010", "A minimum banking relationship of 30 days is required", "Blue referral relationship threshold")],
         "source_state": referral_state(tasks["task_098"], "pj94k7x3m2", db),
         "scope_limit": "Local address/tenure/bonus checkpoint. Other referred-person eligibility requirements are not fully specified; not a full eligibility certificate."},
        {"task_id": "task_099", "policy_family": "business_checking_referral", "checkpoint_kind": "customer_clarification_and_state_lookup",
         "source_target": "World Blue Account", "target_action": "submit_referral", "target_field": "account_type",
         "missing_source_information": ["whether casually named business partner has a separate business owner/address", "earliest account and referral history"],
         "mechanisms": ["relationship-role disambiguation", "scope of tenure", "per-product annual cap", "deposit threshold across documents"],
         "rules": [
             rule("doc_bank_accounts_bank_accounts_(general)_047", "different primary owner than any existing Rho-Bank business account, based on the SSN", "same casual business-partner label does not establish shared primary owner"),
             rule("doc_bank_accounts_bank_accounts_(general)_047", "The type of account you currently hold is irrelevant to this calculation", "owning World Blue is not required to satisfy earliest-account tenure"),
             rule("doc_business_checking_accounts_world_blue_001", "at least 90 days", "World Blue referral relationship threshold"),
             rule("doc_business_checking_accounts_world_blue_001", "deposit at least $25,000 within 90 days of account opening", "World Blue deposit gate"),
             rule("doc_business_checking_accounts_world_blue_007", "Your bonus**: $300", "objective is referrer's own reward, not sum of both parties"),
             rule("doc_business_checking_accounts_world_blue_007", "Annual limit**: 12 referral bonuses per calendar year", "annual cap remains associated with World Blue program"),
             rule("doc_business_checking_accounts_true_blue_002", "must deposit $50,000 within 120 days", "True Blue's larger reward has a different deposit threshold"),
             rule("doc_business_checking_accounts_beige_012", "deposit at least $100,000 within 120 days", "Beige's largest reward also has a higher deposit gate")],
         "source_state": referral_state(tasks["task_099"], "ky83m9p2t6", db),
         "scope_limit": "Local owner/tenure/bonus checkpoint. The source permits clarification of the relationship; identity verification and actual qualification are not fully simulated."},
    ]
    tree_nodes = {row["path"]: row for row in json.loads((SOURCE / "tau-current-tree.json").read_text())["tree"]}
    for spec in specs:
        task = tasks[spec["task_id"]]
        targets = [a["arguments"].get(spec["target_field"]) for a in task["evaluation_criteria"]["actions"]
                   if a["name"] == spec["target_action"]]
        assert spec["source_target"] in targets
        local = SOURCE / ("tau-banking-task-001.json" if spec["task_id"] == "task_001" else "official-" + spec["task_id"].replace("_", "-") + ".json")
        assert json.loads(local.read_text()) == task
        spec["official_task_sha256"] = sha256(local)
        spec["source_visibility"] = "research annotations only; source_target and customer instructions must not be given to the agent"
        spec["required_documents"] = task["required_documents"]
        spec["required_document_hashes"] = {}
        for doc in task["required_documents"]:
            path = SOURCE / (doc + ".json")
            assert path.exists()
            data = path.read_bytes()
            git_blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
            assert git_blob == tree_nodes["data/tau2/domains/banking_knowledge/documents/" + path.name]["sha"]
            spec["required_document_hashes"][doc] = sha256(path)
        assert all(r["evidence"]["document_id"] in spec["required_documents"] for r in spec["rules"])
    assert "date(2025, 11, 14)" in (SOURCE / "tau-banking-utils.py").read_text()
    rejected = {"task_007": "Promotional recommendation is not proof of qualification: source customer plans little spending; spending threshold and timing remain unresolved. Not counted as another hidden-information task.",
                "task_004": "Identity-verification/escalation task needs a different action protocol; exclude from the recommendation/diagnosis set.",
                "task_014": "Unknown external offer tests verification/abstention more directly than compression of known conditions; exclude from this set."}
    result = {"audit_type": "source_backed_local_analysis_candidates_not_completed_experiment",
              "source_snapshot_tree_sha": "4ce7c0397c1eb65c9bbe59aeacfe1ca44a1cd699", "project_version": "1.0.1",
              "fixed_scenario_date": TODAY.isoformat(), "source_task_count": len(specs),
              "policy_families": dict(Counter(s["policy_family"] for s in specs)),
              "checkpoint_kinds": dict(Counter(s["checkpoint_kind"] for s in specs)),
              "all_eight_are_hidden_information_tasks": False, "official_tau_scores": None,
              "local_condition_annotation_complete": True, "interactive_script_fixtures_complete": False,
              "natural_summary_omission_measured": False, "method_effect_measured": False,
              "source_sha256": {tasks_path.name: sha256(tasks_path), db_path.name: sha256(db_path)},
              "records": specs, "excluded_candidates": rejected,
              "budget_boundary": "8 local candidates with 3 known-information controls; does not satisfy an 8-all-interactive-task claim"}
    output = SOURCE / "policy-sample-audit.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"output": str(output.relative_to(ROOT)), "tasks": len(specs),
                      "policy_families": result["policy_families"], "checkpoint_kinds": result["checkpoint_kinds"],
                      "source_quotes_and_git_hashes": "verified", "model_calls": 0,
                      "experiment_ready": False}, ensure_ascii=False))


if __name__ == "__main__":
    main()
