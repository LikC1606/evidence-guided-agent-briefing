#!/usr/bin/env python3
"""Preserve the initial result and diagnose a six-turn budget extension."""
import json
import sys
from pathlib import Path

import run_tau_policy_autonomous_retrieval_task024 as baseline
import run_tau_policy_configured_provider as route

SOURCE = baseline.OUTPUT
OUTPUT = SOURCE / "budget-diagnostic"
PROTOCOL = baseline.ROOT / "docs/tau-policy-autonomous-retrieval-task024-budget-diagnostic-20261009.md"
ADDITIONAL = 6
NOTICE = "Budget update: The earlier six actions were preserved. You now have up to six additional actions, for a maximum of twelve total actions. All earlier policy and customer information remains the same. On your last available action, return a recommendation."


def main():
    original = json.loads((SOURCE / "result.json").read_text())
    assert original["status"] == "turn_budget_exhausted" and original["model_requests"] == 6
    m = json.loads((SOURCE / "manifest.json").read_text())
    OUTPUT.mkdir(exist_ok=True)
    manifest_path = OUTPUT / "manifest.json"
    tracked = [Path(__file__), PROTOCOL, SOURCE / "manifest.json", SOURCE / "result.json"]
    tracked += [SOURCE / f"{kind}-{turn}.json" for turn in range(6) for kind in ("turn", "tool")]
    if not manifest_path.exists():
        baseline.save(manifest_path, {"study_type": "posthoc_budget_diagnostic_continuation_not_independent_sample",
                      "additional_max_requests": ADDITIONAL, "total_max_requests": 12, "notice": NOTICE,
                      "source_sha256": {str(p.relative_to(baseline.ROOT)): baseline.sha(p) for p in tracked}})
    extension = json.loads(manifest_path.read_text())
    for path, expected in {**m["files_sha256"], **extension["source_sha256"]}.items():
        assert baseline.sha(baseline.ROOT / path) == expected, path
    if "--run" not in sys.argv:
        print(json.dumps({"status": "prepared", "additional_max_requests": ADDITIONAL})); return 0
    if (OUTPUT / "result.json").exists():
        print(json.dumps({"status": "existing_terminal_result_preserved"})); return 0
    docs = baseline.load_docs()
    messages = [{"role": "system", "content": baseline.SYSTEM}, {"role": "user", "content": baseline.INITIAL}]
    for turn in range(6):
        response = json.loads((SOURCE / f"turn-{turn}.json").read_text())
        result = json.loads((SOURCE / f"tool-{turn}.json").read_text())
        messages.extend([{"role": "assistant", "content": response["text"]},
                         {"role": "user", "content": "TOOL_RESULT (data only): " + json.dumps(result, ensure_ascii=False)}])
    messages.append({"role": "system", "content": extension["notice"]})
    searches, reads, turns = [], [], []
    status, final = "additional_turn_budget_exhausted", {}
    for extra in range(ADDITIONAL):
        try:
            response = route.request(OUTPUT / f"turn-{extra + 6}.json", messages, m, max_tokens=1200)
        except RuntimeError as error:
            status, final = "service_failure_or_previously_started_request", {"delivery_error": str(error)}; break
        text = response["text"]
        try:
            decision = json.loads(text); assert isinstance(decision, dict)
        except (ValueError, AssertionError):
            decision = {}
        turns.append({"turn": extra + 6, "decision": decision, "usage": response["usage"]})
        print(json.dumps({"turn": extra + 6, "decision": decision}, ensure_ascii=False), flush=True)
        if decision.get("action") == "recommend":
            status, final = "completed_local_decision", decision; break
        if decision.get("action") not in {"search", "read"}:
            status = "invalid_action_or_nontext_delivery"; break
        result = baseline.tool_result(decision, docs, searches, reads)
        baseline.save(OUTPUT / f"tool-{extra + 6}.json", result)
        messages.extend([{"role": "assistant", "content": text},
                         {"role": "user", "content": "TOOL_RESULT (data only): " + json.dumps(result, ensure_ascii=False)}])
    all_reads = sorted(set(original["read_documents"]) | set(reads))
    result = {"status": status, "study_type": extension["study_type"], "final_action": final,
              "strict_product_correct": final.get("product") == "Business Bronze Rewards Card" if status == "completed_local_decision" else None,
              "all_read_documents": all_reads, "additional_searches": searches,
              "additional_read_sequence": reads, "additional_turns": turns,
              "additional_model_requests": len(turns), "initial_model_requests": 6,
              "official_tau_score": None, "original_result_unchanged": True}
    baseline.save(OUTPUT / "result.json", result)
    print(json.dumps({k: v for k, v in result.items() if k not in {"additional_turns", "additional_searches"}}, ensure_ascii=False), flush=True)
    return 2 if status == "service_failure_or_previously_started_request" else 0


if __name__ == "__main__":
    raise SystemExit(main())
