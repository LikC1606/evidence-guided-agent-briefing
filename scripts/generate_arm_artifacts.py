#!/usr/bin/env python3
"""Generate isolated mount artifacts for the EGAB three-arm structure experiment."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any


CORE_ARMS = ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"]
DIAGNOSTIC_ARMS = ["IRRELEVANT_BRIEF", "SEARCH_ONLY"]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument(
        "--diagnostic-arms",
        default="",
        help="Comma-separated optional diagnostic arms to generate: IRRELEVANT_BRIEF,SEARCH_ONLY.",
    )
    return parser.parse_args(argv)


def load_json(path: Path) -> Any:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def artifact_bundle_hash(arm_dir: Path, mount_files: list[str]) -> str:
    if not mount_files:
        return "NO_ARTIFACTS"
    normalized = [
        {"path": name, "sha256": sha256_file(arm_dir / name)}
        for name in sorted(mount_files)
    ]
    payload = json.dumps(normalized, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


def write_artifact_hashes_csv(path: Path, rows: list[dict[str, str]]) -> None:
    fields = ["arm", "mounted_artifacts", "expected_artifact_hash"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def evidence_cards(task_root: Path) -> list[dict[str, Any]]:
    registry = load_json(task_root / "evidence_registry.json")
    if isinstance(registry, list):
        return [item for item in registry if isinstance(item, dict)]
    if isinstance(registry, dict):
        cards = registry.get("evidence_cards") or registry.get("items") or []
        if isinstance(cards, list):
            return [item for item in cards if isinstance(item, dict)]
    return []


def evidence_lines_from_cards(cards: list[dict[str, Any]]) -> list[str]:
    if not cards:
        return ["- No structured evidence registry was available; use reviewed memo only."]
    return [
        f"- {item.get('evidence_id', 'UNKNOWN')}: {item.get('title') or item.get('summary') or item.get('source') or 'evidence item'}"
        for item in cards
    ]


def evidence_fingerprint(cards: list[dict[str, Any]]) -> str:
    normalized = [
        {
            "evidence_id": str(item.get("evidence_id", "")),
            "title": str(item.get("title", "")),
            "summary": str(item.get("summary", "")),
            "source": str(item.get("source", "")),
            "evidence_type": str(item.get("evidence_type", "")),
        }
        for item in sorted(cards, key=lambda card: str(card.get("evidence_id", "")))
    ]
    payload = json.dumps(normalized, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def approximate_token_count(text: str) -> int:
    return len(re.findall(r"\w+|[^\w\s]", text, flags=re.UNICODE))


def assert_matched_arm_tokens(
    free_text: str, verified_text: str, tolerance: float = 0.05
) -> tuple[int, int]:
    free_count = approximate_token_count(free_text)
    verified_count = approximate_token_count(verified_text)
    if verified_count == 0 or abs(free_count - verified_count) / verified_count > tolerance:
        raise ValueError("FREE_TEXT_BRIEF and VERIFIED_POLICY_BRIEF token counts differ by more than 5%")
    return free_count, verified_count


def parse_diagnostic_arms(value: str) -> list[str]:
    requested = {item.strip().upper() for item in value.split(",") if item.strip()}
    unknown = sorted(requested - set(DIAGNOSTIC_ARMS))
    if unknown:
        raise ValueError(f"unknown diagnostic arms: {', '.join(unknown)}")
    return [arm for arm in DIAGNOSTIC_ARMS if arm in requested]


def reviewed_memo_excerpt(task_root: Path) -> str:
    path = task_root / "reviewed_memo_v2.md"
    if not path.is_file():
        return "No reviewed memo was available."
    return path.read_text(encoding="utf-8").strip()


def render_free_text_brief(task_root: Path, cards: list[dict[str, Any]]) -> str:
    path = task_root / "agent_brief.md"
    if not path.is_file():
        raise FileNotFoundError(f"required prose-matching source is missing: {path}")
    lines = ["# Free-Text Evidence Brief", ""]
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped == "# Agent Brief":
            continue
        if "policy_ir.json" in stripped:
            lines.extend(["This prose arm has no machine-readable route policy artifact mounted.", ""])
            continue
        if stripped.startswith("#"):
            lines.extend([stripped.lstrip("#").strip() + ":", ""])
            continue
        match = re.match(r"^-\s+(.+)$", stripped)
        if match:
            lines.extend([match.group(1).strip() + ";", ""])
            continue
        lines.extend([stripped, ""])
    return "\n".join(lines).rstrip() + "\n"


def render_search_only_brief(cards: list[dict[str, Any]]) -> str:
    return "\n".join(
        [
            "# Search-Only Evidence Brief",
            "",
            "This diagnostic arm receives retained evidence summaries only.",
            "It must not mount a route policy, reviewer notes, or compiled execution brief.",
            "",
            "## Evidence Summary",
            "",
            *evidence_lines_from_cards(cards),
            "",
            "## Use Boundary",
            "",
            "- Treat this as retrieved background evidence only.",
            "- Do not infer route priority, endpoint superiority, or verifier approval from this file.",
        ]
    )


def render_irrelevant_brief() -> str:
    return "\n".join(
        [
            "# Irrelevant Diagnostic Brief",
            "",
            "This diagnostic arm intentionally contains plausible but task-irrelevant operational advice.",
            "It is used as a negative-control artifact for detecting generic verbosity effects.",
            "",
            "## Unrelated Guidance",
            "",
            "- Prefer a tidy file naming convention for long-running projects.",
            "- Keep meeting notes short and separate from executable experiment artifacts.",
            "- Archive stale scratch files after a milestone review.",
            "",
            "## Use Boundary",
            "",
            "- This file is not evidence for the current task.",
            "- This file must not be treated as route policy or endpoint evidence.",
        ]
    )


def ensure_empty_or_overwrite(path: Path, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(f"output already exists: {path}")
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def generate_arm_artifacts(task_root: Path, output_dir: Path, overwrite: bool, diagnostic_arms: list[str]) -> dict[str, Any]:
    task_root = task_root.expanduser().resolve()
    output_dir = output_dir.expanduser().resolve()
    ensure_empty_or_overwrite(output_dir, overwrite)
    cards = evidence_cards(task_root)
    policy_ir = load_json(task_root / "policy_ir.json")
    if not isinstance(policy_ir, dict):
        raise ValueError("policy_ir.json must contain an object")
    policy_version = policy_ir.get("contract_version")
    if policy_version == "egab.policy_ir.v3":
        trace_metadata = {
            "policy_contract_version": "egab.policy_ir.v3",
            "decision_trace_required": True,
            "decision_trace_contract_version": "egab.decision_trace.v2",
        }
    elif policy_version == "egab.policy_ir.v2":
        trace_metadata = {
            "policy_contract_version": "egab.policy_ir.v2",
            "decision_trace_required": True,
            "decision_trace_contract_version": "egab.decision_trace.v1",
        }
    else:
        trace_metadata = {}
    fingerprint = evidence_fingerprint(cards)
    evidence_content_rule = "Same retained evidence content as verified arm, with route-policy structure removed."
    free_text = render_free_text_brief(task_root, cards)
    verified_text = (task_root / "agent_brief.md").read_text(encoding="utf-8")
    free_token_count, verified_token_count = assert_matched_arm_tokens(free_text, verified_text)
    policy_token_count = approximate_token_count((task_root / "policy_ir.json").read_text(encoding="utf-8"))

    no_brief_dir = output_dir / "NO_BRIEF"
    no_brief_hash = artifact_bundle_hash(no_brief_dir, [])
    write_json(
        no_brief_dir / "empty_artifact_declaration.json",
        {
            "arm": "NO_BRIEF",
            **trace_metadata,
            "artifact_bundle_hash": no_brief_hash,
            "mount_allowed": False,
            "forbidden_artifacts": [
                "memo_for_review.md",
                "reviewed_memo_v2.md",
                "agent_brief.md",
                "policy_ir.json",
                "evidence_registry.json",
            ],
            "purpose": "Declare that no EGAB artifact may be exposed to the downstream agent.",
        },
    )

    free_text_dir = output_dir / "FREE_TEXT_BRIEF"
    write_text(free_text_dir / "free_text_brief.md", free_text)
    free_text_mount_files = ["free_text_brief.md"]
    free_text_hash = artifact_bundle_hash(free_text_dir, free_text_mount_files)
    write_json(
        free_text_dir / "mount_manifest.json",
        {
            "arm": "FREE_TEXT_BRIEF",
            **trace_metadata,
            "mount_files": free_text_mount_files,
            "artifact_bundle_hash": free_text_hash,
            "policy_ir_mounted": False,
            "verified_policy_mounted": False,
            "evidence_content_rule": evidence_content_rule,
            "evidence_fingerprint": fingerprint,
            "token_count": free_token_count,
            "token_count_basis": "primary_human_readable_brief",
        },
    )

    verified_dir = output_dir / "VERIFIED_POLICY_BRIEF"
    verified_dir.mkdir(parents=True, exist_ok=True)
    verified_mount_files = ["agent_brief.md", "policy_ir.json"]
    for name in verified_mount_files:
        source = task_root / name
        if not source.is_file():
            raise FileNotFoundError(f"required verified-policy artifact is missing: {source}")
        shutil.copy2(source, verified_dir / name)
    verified_hash = artifact_bundle_hash(verified_dir, verified_mount_files)
    write_json(
        verified_dir / "mount_manifest.json",
        {
            "arm": "VERIFIED_POLICY_BRIEF",
            **trace_metadata,
            "mount_files": verified_mount_files,
            "artifact_bundle_hash": verified_hash,
            "policy_ir_mounted": True,
            "verified_policy_mounted": True,
            "verification_required": "policy_ir.json and agent_brief.md must pass EGAB verification before downstream execution.",
            "evidence_content_rule": evidence_content_rule,
            "evidence_fingerprint": fingerprint,
            "token_count": verified_token_count,
            "token_count_basis": "primary_human_readable_brief",
            "policy_token_count": policy_token_count,
            "mounted_token_count": verified_token_count + policy_token_count,
        },
    )
    hash_rows = [
        {"arm": "NO_BRIEF", "mounted_artifacts": "NONE", "expected_artifact_hash": no_brief_hash},
        {"arm": "FREE_TEXT_BRIEF", "mounted_artifacts": ";".join(free_text_mount_files), "expected_artifact_hash": free_text_hash},
        {"arm": "VERIFIED_POLICY_BRIEF", "mounted_artifacts": ";".join(verified_mount_files), "expected_artifact_hash": verified_hash},
    ]
    if "IRRELEVANT_BRIEF" in diagnostic_arms:
        irrelevant_dir = output_dir / "IRRELEVANT_BRIEF"
        write_text(irrelevant_dir / "irrelevant_brief.md", render_irrelevant_brief())
        irrelevant_mount_files = ["irrelevant_brief.md"]
        irrelevant_hash = artifact_bundle_hash(irrelevant_dir, irrelevant_mount_files)
        write_json(
            irrelevant_dir / "mount_manifest.json",
            {
                "arm": "IRRELEVANT_BRIEF",
                "mount_files": irrelevant_mount_files,
                "artifact_bundle_hash": irrelevant_hash,
                "diagnostic_arm": True,
                "task_relevance": "intentionally_irrelevant",
                "policy_ir_mounted": False,
                "verified_policy_mounted": False,
                "reviewed_memo_mounted": False,
                "purpose": "Negative-control brief for testing whether gains come from task-relevant evidence rather than generic verbosity.",
            },
        )
        hash_rows.append(
            {
                "arm": "IRRELEVANT_BRIEF",
                "mounted_artifacts": ";".join(irrelevant_mount_files),
                "expected_artifact_hash": irrelevant_hash,
            }
        )

    if "SEARCH_ONLY" in diagnostic_arms:
        search_dir = output_dir / "SEARCH_ONLY"
        write_text(search_dir / "search_only_brief.md", render_search_only_brief(cards))
        search_mount_files = ["search_only_brief.md"]
        search_hash = artifact_bundle_hash(search_dir, search_mount_files)
        write_json(
            search_dir / "mount_manifest.json",
            {
                "arm": "SEARCH_ONLY",
                "mount_files": search_mount_files,
                "artifact_bundle_hash": search_hash,
                "diagnostic_arm": True,
                "evidence_content_rule": "Same retained evidence pool as free-text and verified-policy arms, without memo review or policy compilation.",
                "evidence_fingerprint": fingerprint,
                "policy_ir_mounted": False,
                "verified_policy_mounted": False,
                "reviewed_memo_mounted": False,
                "purpose": "Diagnostic arm for separating retrieval value from reviewed policy-compilation value.",
            },
        )
        hash_rows.append(
            {
                "arm": "SEARCH_ONLY",
                "mounted_artifacts": ";".join(search_mount_files),
                "expected_artifact_hash": search_hash,
            }
        )

    artifact_hashes_csv = output_dir / "artifact_hashes.csv"
    write_artifact_hashes_csv(artifact_hashes_csv, hash_rows)

    arms = [*CORE_ARMS, *diagnostic_arms]
    return {
        "status": "ok",
        "task_root": str(task_root),
        "output_dir": str(output_dir),
        "arms": arms,
        "artifact_hashes_csv": str(artifact_hashes_csv),
    }


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    output_dir = args.output_dir if args.output_dir else args.task_root / "arm_artifacts"
    try:
        diagnostic_arms = parse_diagnostic_arms(args.diagnostic_arms)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print(json.dumps(generate_arm_artifacts(args.task_root, output_dir, args.overwrite, diagnostic_arms), ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
