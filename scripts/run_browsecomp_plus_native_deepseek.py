#!/usr/bin/env python3
"""Reuse the native harness with an independently frozen DeepSeek delivery gate."""
import json
from pathlib import Path
import shutil
import sys

import run_browsecomp_plus_native as native

PARENT = native.OUTPUT
native.OUTPUT = native.ROOT / "artifacts/browsecomp-plus-native-deepseek-20261011"


def freeze():
    require, read, write_new, sha = native.require, native.read, native.write_new, native.sha
    require(not (native.OUTPUT / "protocol.json").exists(), "DeepSeek native protocol already frozen")
    require(not read(PARENT / "gate-result.json")["can_expand"], "Unexpected parent gate status")
    native.OUTPUT.mkdir(exist_ok=True)
    for name in ("tasks.json", "private-reference.json", "private-obligations.json", "preparation.json"):
        shutil.copyfile(PARENT / name, native.OUTPUT / name)
    protocol = {**read(PARENT / "protocol.json"), "frozen_at_utc": native.now(), "model_alias": "deepseek-flash",
        "stage": "DeepSeek native tool delivery gate and conditional development baseline",
        "model_selection_reason": "GLM native prefix gate failed on one task; explicitly selecting search also exhausted 8192 reasoning tokens without a tool call. Use an already authorized model to establish a usable baseline; not a model efficacy comparison.",
        "parent_run": str(PARENT), "explicit_search_probe": str(native.ROOT / "artifacts/browsecomp-plus-native-choice-probe-20261011"),
        "thinking_control_confirmed": False,
        "continuation_limit": "If this prefix gate fails, stop this delivery-diagnostic turn without another automatic model/configuration trial."}
    write_new(native.OUTPUT / "protocol.json", protocol)
    write_new(native.OUTPUT / "manifest.json", {"created_at_utc": native.now(), "sha256": {
        n: sha(native.OUTPUT / n) for n in ("protocol.json", "tasks.json", "private-reference.json", "private-obligations.json", "preparation.json")},
        "code_sha256": {str(p): sha(p) for p in (Path(__file__).resolve(), Path(native.__file__).resolve(),
            Path(native.legacy.__file__).resolve(), native.ROOT / "scripts/analyze_browsecomp_plus_baseline.py")}})
    print(json.dumps({"frozen": True, "model_alias": protocol["model_alias"], "gate_questions": 3, "gate_attempt_cap": 6}), flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "freeze":
        freeze()
    else:
        native.main()
