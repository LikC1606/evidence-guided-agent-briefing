#!/usr/bin/env python3
"""Recover unsupported-account errors using the configured Westlake provider."""
from __future__ import annotations

import datetime as dt
import os
import tomllib
from pathlib import Path

import run_bird_binding_holdout as run
from run_penguins_prior_pilot import codex_dir

FAILED = run.OUTPUT
RECOVERY = run.ROOT / "artifacts/bird-binding-holdout-westlake-20261010"


def westlake_credential(base_url):
    directory = codex_dir()
    config_path = directory / "config.toml"
    config = tomllib.loads(config_path.read_text())
    provider = config["model_providers"]["westlakeHPC"]
    run.require(provider["base_url"].rstrip("/") == base_url.rstrip("/") == "http://47.114.62.223/v1",
                "Westlake provider endpoint differs from the frozen endpoint")
    env_name = provider["env_key"]
    key = os.environ.get(env_name)
    run.require(bool(key), "Existing Westlake provider environment credential missing")
    return key, {"config_path": str(config_path), "provider": "westlakeHPC",
                 "credential_source": "configured_provider.env_key:" + env_name,
                 "endpoint": base_url}


def main():
    manifest = run.read(run.FROZEN / "manifest.json")
    failed = run.read(FAILED / "results.json")
    run.require(len(failed) == len(manifest["cells"]) == 24, "Unexpected failed batch size")
    run.require({r["cell_id"] for r in failed} == {r["cell_id"] for r in manifest["cells"]}, "Failed cohort differs")
    for row in failed:
        run.require(row["status"] == "service_failure" and row.get("http_status") == 404,
                    "Only unsupported-model service failures may be recovered")
        error = run.read(FAILED / row["cell_id"] / "error-response.raw.txt")
        run.require(error.get("error", {}).get("type") == "model_not_found", "Unexpected failure mechanism")
    RECOVERY.mkdir(exist_ok=True)
    amendment_path = RECOVERY / "technical-amendment.json"
    if not amendment_path.exists():
        run.write_new(amendment_path, {
            "recorded_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "reason": "The selected Codex account does not route glm-flash; every request returned model_not_found without model output",
            "failed_results_sha256": run.sha(FAILED / "results.json"),
            "failed_manifest_sha256": run.sha(FAILED / "manifest.json"),
            "frozen_manifest_sha256": run.sha(run.FROZEN / "manifest.json"),
            "recovery_wrapper_sha256": run.sha(Path(__file__)),
            "provider_discovery": {"operation": "GET /models", "provider": "westlakeHPC", "http_status": 200,
                                   "model_ids": ["Qwen", "Qwen_claude", "deepseek", "deepseek-flash", "glm", "glm-flash"],
                                   "model_generation_calls": 0},
            "change": "Use the existing configured westlakeHPC env_key at the identical endpoint",
            "unchanged": ["all request payloads", "24 cells and order", "model alias", "temperature", "token limit",
                          "database", "questions", "variants", "scoring rules"],
            "planned_recovery_attempts": 24, "attempts_per_cell_in_recovery": 1,
            "failed_batch_preserved": True, "failed_batch_is_not_model_reasoning_results": True,
            "total_generation_endpoint_attempts_if_complete": 48,
        })
    amendment = run.read(amendment_path)
    run.require(amendment["recovery_wrapper_sha256"] == run.sha(Path(__file__)), "Recovery wrapper changed")
    run.OUTPUT = RECOVERY
    run.credential = westlake_credential
    run.main()


if __name__ == "__main__":
    main()
