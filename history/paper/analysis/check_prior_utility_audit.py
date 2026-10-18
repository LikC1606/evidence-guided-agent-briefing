#!/usr/bin/env python3
"""Zero-call release check for the Prior Utility Audit protocol."""

from __future__ import annotations

import json
import hashlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MANUSCRIPT = ROOT / "paper" / "prior_material_analysis.md"
LEDGER = ROOT / "docs" / "prior-material-analysis-paper-claim-ledger.md"
EVIDENCE = ROOT / "paper" / "analysis" / "results" / "paper_evidence_manifest.json"
SELECTION = ROOT / "paper" / "analysis" / "results" / "prior_validity_selection.json"
PROTOCOL = ROOT / "docs" / "prior-utility-audit-protocol.md"


def main() -> None:
    manuscript = MANUSCRIPT.read_text()
    ledger = LEDGER.read_text()
    protocol = PROTOCOL.read_text()
    evidence = json.loads(EVIDENCE.read_text())
    required = {
        "manuscript_pua": ["Prior Utility Audit (PUA)", "G1: gap", "G2: leverage", "G3: utility"],
        "manuscript_controls": ["same-information deterministic", "common-valid", "universal structured-format", "Delta_all(c)", "principal", "shared failure cost"],
        "ledger_claim": ["| C59 |", "falsifiable audit contract"],
        "protocol": ["Required registration", "registration-ready", "Three gates", "Conditional utility estimand", "utility-unresolved", "Zero-call release check"],
    }
    checks = {name: all(term in text for term in terms)
              for name, (text, terms) in {
                  "manuscript_pua": (manuscript, required["manuscript_pua"]),
                  "manuscript_controls": (manuscript, required["manuscript_controls"]),
                  "ledger_claim": (ledger, required["ledger_claim"]),
                  "protocol": (protocol, required["protocol"]),
              }.items()}
    checks["six_tables"] = evidence.get("table_rows_verified") == 6
    checks["zero_call_reconstruction"] = evidence.get("status") == (
        "passed_zero_model_calls_zero_fits_zero_candidate_execution"
    )
    checks["current_manuscript"] = evidence.get("manuscript_sha256") == hashlib.sha256(MANUSCRIPT.read_bytes()).hexdigest()
    checks["selection_reconstructed"] = evidence.get("validity_selection_verified") is True
    checks["selection_audit"] = SELECTION.exists() and json.loads(SELECTION.read_text()).get("status") == "passed_zero_model_calls_zero_fits_zero_candidate_execution"
    checks["current_selection"] = SELECTION.exists() and evidence.get("source_hashes", {}).get(
        "paper/analysis/results/prior_validity_selection.json"
    ) == hashlib.sha256(SELECTION.read_bytes()).hexdigest()
    checks["release_files"] = all(path.exists() for path in (MANUSCRIPT, LEDGER, EVIDENCE, PROTOCOL, SELECTION))
    result = {
        "status": "passed" if all(checks.values()) else "failed",
        "checks": checks,
        "model_calls": 0,
        "fits": 0,
        "candidate_executions": 0,
    }
    print(json.dumps(result, sort_keys=True))
    if result["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
