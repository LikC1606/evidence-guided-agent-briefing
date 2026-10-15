#!/usr/bin/env python3
"""Explicit endpoint recovery; original tasks, raw failures and code stay fixed."""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path

import run_prior_condition_transfer as original

HERE = Path(__file__).resolve().parent
OLD = HERE / "results/prior_condition_transfer_raw"
OUT = HERE / "results/prior_condition_transfer_recovery_47_raw"
AMENDMENT = original.REPO / "docs/prior-condition-transfer-service-amendment.md"
BASE_URL = "http://47.114.62.223/v1"


def recovery_hashes():
    return {str(p.relative_to(original.REPO)): original.digest(p) for p in (Path(__file__), AMENDMENT)}


def freeze():
    if (OUT / "manifest.json").exists():
        raise RuntimeError("Recovery manifest exists; do not overwrite")
    m = json.loads((OLD / "manifest.json").read_text())
    old = original.rows(OLD / "runs.jsonl")
    assert len(old) == 120
    assert all(r["status"] == "transport_unknown" and len(r["reply"]["calls"]) == 1
               and r["reply"]["calls"][0].get("http_status") == 401 for r in old)
    assert m["source_hashes"] == original.source_hashes()
    recovered = copy.deepcopy(m)
    recovered.update(frozen_at=original.utc(), base_url=BASE_URL, transport_attempts=1,
                     recovery_source_hashes=recovery_hashes(),
                     service_amendment={"original_manifest_sha256": original.digest(OLD / "manifest.json"),
                                        "original_runs_sha256": original.digest(OLD / "runs.jsonl"),
                                        "original_failed_attempts": 120, "original_model_responses": 0,
                                        "corrected_gateway_max_attempts": 480,
                                        "combined_max_http_attempts": 600})
    for old_cell, new_cell in zip(m["cells"], recovered["cells"]):
        assert old_cell == new_cell
        assert new_cell["message_sha256"] == hashlib.sha256(original.canonical(new_cell["messages"])).hexdigest()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "manifest.json").write_text(json.dumps(recovered, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"frozen_cells": 480, "base_url": BASE_URL,
                      "unchanged_prompts": True, "manifest_sha256": original.digest(OUT / "manifest.json")}))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("freeze", "run", "summarize"))
    parser.add_argument("--through", type=int, default=120)
    args = parser.parse_args()
    if args.action == "freeze":
        freeze()
        return
    m = json.loads((OUT / "manifest.json").read_text())
    assert m["recovery_source_hashes"] == recovery_hashes(), "Recovery source changed"
    assert m["base_url"] == BASE_URL
    assert m["service_amendment"]["original_runs_sha256"] == original.digest(OLD / "runs.jsonl")
    if args.action == "run":
        key = os.environ.get("WESTLAKEHPC_API_KEY")
        if not key:
            raise RuntimeError("Missing previously verified gateway environment credential")
        os.environ["EGAB_LLM_API_KEY"] = key
        os.environ["EGAB_LLM_BASE_URL"] = BASE_URL
        original.run(OUT, args.through)
    else:
        original.summarize(OUT)


if __name__ == "__main__":
    main()
