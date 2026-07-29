#!/usr/bin/env python3
"""Run the frozen V14 analyzer with one audited metadata-location repair."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import scripts.analyze_pmlb_ordered_shape_v14_confirmatory as frozen


REPAIR_NAME = "ANALYSIS_REPAIR_PROTOCOL.json"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _install_metadata_repair() -> None:
    original_load = frozen._load

    def load_with_round_identity(path: Path) -> dict[str, Any]:
        payload = original_load(path)
        if path.name == "agent_report.json" and "environment_contract_sha256" not in payload:
            round_manifest = original_load(path.with_name("round_manifest.json"))
            digest = round_manifest.get("environment_contract_sha256")
            if not isinstance(digest, str) or len(digest) != 64:
                raise ValueError(f"round manifest environment hash is invalid: {path}")
            payload["environment_contract_sha256"] = digest
        return payload

    frozen._load = load_with_round_identity


def analyze_with_repair(
    *, experiment_root: Path, output: Path, markdown: Path | None
) -> dict[str, object]:
    root = experiment_root.expanduser().resolve()
    repair = _load(root / REPAIR_NAME)
    contract_path = root / frozen.CONTRACT_NAME
    if repair.get("status") != "frozen_before_recovery_analysis":
        raise ValueError("analysis repair protocol is not frozen")
    if repair.get("source_contract_sha256") != _sha256(contract_path):
        raise ValueError("confirmatory contract changed after analysis repair freeze")
    if repair.get("frozen_analyzer_sha256") != _sha256(Path(frozen.__file__)):
        raise ValueError("frozen analyzer changed after experiment execution")
    if repair.get("recovery_wrapper_sha256") != _sha256(Path(__file__)):
        raise ValueError("analysis recovery wrapper changed after repair freeze")
    if repair.get("permitted_change") != (
        "read environment_contract_sha256 from round_manifest.json when absent "
        "from agent_report.json"
    ):
        raise ValueError("analysis repair scope is invalid")
    if repair.get("metric_or_gate_change") is not False:
        raise ValueError("analysis repair may not alter metrics or gates")

    _install_metadata_repair()
    report = frozen.analyze(experiment_root=root, output=output)
    if markdown is not None:
        destination = markdown.expanduser().resolve()
        if destination.exists():
            raise FileExistsError(destination)
        destination.write_text(
            frozen._markdown(report), encoding="utf-8", newline="\n"
        )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--markdown", type=Path)
    args = parser.parse_args(argv)
    report = analyze_with_repair(
        experiment_root=args.experiment_root,
        output=args.output,
        markdown=args.markdown,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
