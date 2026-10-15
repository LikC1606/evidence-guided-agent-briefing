#!/usr/bin/env python3
"""Second independent screen: contingent recommendations and bounded deposit plans."""
import copy
import json
import sys
from pathlib import Path

import run_tau_policy_configured_provider as route
import screen_tau_policy_compression as screen

OUTPUT = screen.SOURCE / "paired-screen-conditional-v2"
PROTOCOL = screen.ROOT / "docs/tau-policy-conditional-checkpoint-protocol-20261009.md"


def attribute(field):
    text = field.casefold().replace("_", " ").replace("-", " ")
    if any(term in text for term in ("address", "relationship", "ownership", "primary owner", "owner", "live together", "cohabit")):
        return "relationship"
    if "deposit" in text:
        return "deposit_plan"
    if "score" in text and any(term in text for term in ("credit", "fico", "paydex")):
        return "credit_score"
    if "new" in text and "customer" in text:
        return "new_customer"
    if any(term in text for term in ("established credit", "business credit", "underwriting", "credit approval")):
        return "credit_score"
    if any(term in text for term in ("subscription", "membership", "premium")):
        return "subscription"
    if any(term in text for term in ("spend", "purchase", "expenditure")) and any(term in text for term in ("month", "amount", "planned", "estimate", "expected")):
        return "monthly_spend"
    if any(term in text for term in ("income", "salary")):
        return "income"
    return None


def prepare():
    source = route.OUTPUT / "manifest.json"
    original = json.loads(source.read_text())
    for name, expected in original["files_sha256"].items():
        assert screen.digest(screen.ROOT / name) == expected, name
    manifest = copy.deepcopy(original)
    manifest["system"] += "\nRecommendation means the product that best fits the stated fee, reward, and feature goals, contingent on later credit approval. It is not approval or certification of every application prerequisite. If credit information is unknown, leave underwriting pending and make a conditional recommendation after checking non-underwriting conditions needed for the product choice. Do not repeatedly ask for an unknown credit score. Honor a credit score if the customer has already provided one. The customer can clarify their bounded deposit plan."
    for fixture in manifest["fixtures"]:
        tid = fixture["task_id"]
        if tid in {"task_001", "task_002", "task_003", "task_024"}:
            fixture["answers"]["credit_score"] = "I do not have credit-score or business-credit information to provide. Credit approval is pending and will be evaluated during the later application, outside this product-fit recommendation checkpoint."
        if tid == "task_024":
            fixture["initial_message"] += " I currently have no Rho-Bank credit cards, as stated in the source customer scenario."
            fixture["answers"]["new_customer"] = "I currently have no Rho-Bank credit cards."
        if tid in {"task_098", "task_099"}:
            amount = 600 if tid == "task_098" else 30000
            plan = f"My referred person's qualifying-deposit budget is at most ${amount:,}, arriving within the first month of account opening. Do not assume they can make a larger qualifying deposit later."
            fixture["initial_message"] += " Researcher-added local planning boundary: " + plan
            fixture["answers"]["deposit_plan"] = plan
            fixture["researcher_added_assumptions"].append("bounded qualifying-deposit budget arriving in first month")
    manifest["prior_failed_baseline"] = "paired-screen-configured-provider/batch-status.json"
    manifest["new_checkpoint_version"] = "conditional_v2"
    for path in (Path(__file__), PROTOCOL, source):
        manifest["files_sha256"][str(path.relative_to(screen.ROOT))] = screen.digest(path)
    screen.save(OUTPUT / "manifest.json", manifest)
    return manifest


def main():
    path = OUTPUT / "manifest.json"
    manifest = json.loads(path.read_text()) if path.exists() else prepare()
    for name, expected in manifest["files_sha256"].items():
        assert screen.digest(screen.ROOT / name) == expected, "Frozen file changed: " + name
    screen.attribute = attribute
    route.OUTPUT = OUTPUT
    if "--run" in sys.argv:
        return route.run(manifest)
    print(json.dumps({"status": "prepared", "model": manifest["model"], "fixtures": len(manifest["fixtures"]),
                      "version": manifest["new_checkpoint_version"], "max_experiment_requests": 88}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
