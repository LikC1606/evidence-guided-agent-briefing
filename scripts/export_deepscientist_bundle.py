#!/usr/bin/env python3
"""Export evidence-guided-agent-briefing outputs as a DeepScientist-ready handoff bundle."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from literature_status_utils import canonical_review_path

DOWNSTREAM_SKILLS = {"scout", "baseline", "idea", "experiment", "write", "review", "figure-polish", "finalize"}


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def write_text(path: Path, content: str, overwrite: bool) -> bool:
    if path.exists() and not overwrite:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return True


def write_json(path: Path, payload: dict, overwrite: bool) -> bool:
    return write_text(path, json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", overwrite)


def task_slug(task_root: Path) -> str:
    return task_root.name


def stable_id(slug: str) -> str:
    digest = hashlib.sha1(slug.encode("utf-8")).hexdigest()[:8]
    return f"evidence-guided-agent-briefing-{digest}"


def section(text: str, heading_pattern: str) -> str:
    lines: list[str] = []
    in_section = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            heading = stripped.lstrip("#").strip()
            if in_section and lines:
                break
            in_section = bool(re.search(heading_pattern, heading, re.I))
            continue
        if in_section:
            lines.append(line)
    return "\n".join(lines).strip()


def list_items(text: str) -> list[str]:
    items: list[str] = []
    for line in text.splitlines():
        match = re.match(r"^(?:[-*+]\s+|\d+[.)]\s+)(.+)$", line.strip())
        if match:
            item = match.group(1).strip()
            if item and not re.fullmatch(r"<.*>", item):
                items.append(item)
    return items


def parse_quest_id(quest_root: Path | None) -> str:
    if not quest_root:
        return "<unregistered>"
    quest_yaml = quest_root / "quest.yaml"
    text = read_text(quest_yaml)
    match = re.search(r"^quest_id:\s*['\"]?([^'\"\n]+)", text, re.M)
    if match:
        return match.group(1).strip()
    return quest_root.name


def rel_or_abs(path: Path, base: Path | None = None) -> str:
    try:
        if base:
            return str(path.resolve().relative_to(base.resolve()))
    except ValueError:
        pass
    return str(path)


def existing(path: Path) -> bool:
    return path.exists() and path.stat().st_size > 0


def is_placeholder_file(path: Path) -> bool:
    text = read_text(path).strip()
    if not text:
        return True
    placeholder_markers = [
        "<one sentence>",
        "<baseline>",
        "<component>",
        "<constraint>",
        "<route>",
        "<step>",
        "<paper>",
        "<pending>",
    ]
    concrete_markers = [
        "## Approved baseline ranking",
        "## Recommended experiment order",
        "## Reusable method components",
    ]
    if any(marker in text for marker in placeholder_markers):
        # Template files may contain headings but no concrete content.
        non_placeholder_lines = [
            line.strip() for line in text.splitlines()
            if line.strip() and not line.strip().startswith("#") and "<" not in line and ">" not in line
        ]
        return len(non_placeholder_lines) < 3
    return False


def blocked_agent_context(path: Path) -> bool:
    if path.name != "agent_context.md":
        return False
    return "Downstream use: `blocked_until_reviewed`" in read_text(path)


def usable(path: Path) -> bool:
    return existing(path) and not is_placeholder_file(path) and not blocked_agent_context(path)


def collect_paths(task_root: Path) -> dict[str, str]:
    review_path = canonical_review_path(task_root)
    paths = {
        "review_memo": review_path,
        "legacy_literature_review_brief": task_root / "literature_review_brief.md",
        "human_review_decisions": task_root / "human_review_decisions.md",
        "agent_context": task_root / "agent_context.md",
        "agent_brief": task_root / "agent_brief.md",
        "agent_brief_v2": task_root / "agent_brief_v2.md",
        "literature_status": task_root / "literature_status.md",
        "shortlist": task_root / "shortlist.md",
        "paper_map": task_root / "paper_map.md",
        "search_plan": task_root / "search_plan.md",
        "profile_recommendation": task_root / "literature_status_profile.md",
        "multi_hop_verification": task_root / "multi_hop" / "verification_matrix.md",
        "mcp_results": task_root / "mcp_sources" / "mcp_results.md",
        "beaver_results": task_root / "zotero_library" / "beaver_results.md",
        "figure_status": task_root / "human_figures" / "figure_status.md",
    }
    return {key: str(path) for key, path in paths.items() if existing(path)}


def determine_status(task_root: Path) -> str:
    if usable(task_root / "agent_context.md"):
        return "agent_context_ready"
    if existing(canonical_review_path(task_root)):
        return "brief_ready"
    if existing(task_root / "shortlist.md"):
        return "triage_in_progress"
    if existing(task_root / "retrieval" / "candidates.md"):
        return "retrieval_candidates_ready"
    return "initialized"


def recommend_next_skill(task_root: Path, override: str | None = None) -> tuple[str, str]:
    if override:
        return override, f"explicit override `{override}` supplied"
    has_usable_context = usable(task_root / "agent_context.md")
    context = read_text(task_root / "agent_context.md") if has_usable_context else ""
    brief_path = canonical_review_path(task_root)
    brief = read_text(brief_path)
    if not has_usable_context:
        if existing(brief_path):
            return "scout", "human-review literature surface exists but compiled agent_context.md is not ready"
        return "scout", "evidence-guided agent briefing is initialized but not yet decision-useful"
    combined = f"{context}\n{brief}".lower()
    if re.search(r"baseline recommendation|approved baseline|baseline ranking", combined):
        return "baseline", "literature outputs contain baseline recommendation/ranking"
    if re.search(r"recommended experiment order|required checks|ablation", combined):
        return "experiment", "literature outputs contain experiment order or required checks"
    if re.search(r"method direction|reusable method|candidate direction", combined):
        return "idea", "literature outputs suggest method direction"
    if re.search(r"open questions|confidence\s*\n\s*`?low|too-thin|insufficient", combined):
        return "scout", "literature still has open questions or weak confidence"
    if existing(task_root / "human_figures" / "figure_status.md"):
        return "figure-polish", "human-facing figure workflow exists"
    if existing(brief_path):
        return "write", "review brief exists and can support writing"
    return "scout", "evidence-guided agent briefing is initialized but not yet decision-useful"


def summarize(task_root: Path) -> str:
    brief = read_text(canonical_review_path(task_root))
    status = determine_status(task_root)
    objective = section(brief, r"task objective") or "Literature bootstrap task"
    decision = section(brief, r"decision to support")
    parts = [objective.strip()]
    if decision:
        parts.append(f"Decision target: {decision.strip()}")
    parts.append(f"Status: {status}.")
    return " ".join(part.replace("\n", " ") for part in parts)[:1200]


def quality_gates(task_root: Path) -> dict[str, bool]:
    return {
        "has_search_plan": existing(task_root / "search_plan.md"),
        "has_shortlist": existing(task_root / "shortlist.md"),
        "has_review_brief": existing(canonical_review_path(task_root)),
        "has_human_review_decisions": existing(task_root / "human_review_decisions.md"),
        "has_agent_context": usable(task_root / "agent_context.md"),
        "has_paper_notes": any((task_root / "paper_notes").glob("*.md")) if (task_root / "paper_notes").is_dir() else False,
        "has_source_docs": any((task_root / "source_docs").iterdir()) if (task_root / "source_docs").is_dir() else False,
        "has_parsed_docs": any((task_root / "parsed_docs").iterdir()) if (task_root / "parsed_docs").is_dir() else False,
        "has_multi_hop_matrix": existing(task_root / "multi_hop" / "verification_matrix.md"),
        "has_mcp_results": existing(task_root / "mcp_sources" / "mcp_results.md"),
        "has_beaver_results": existing(task_root / "zotero_library" / "beaver_results.md"),
    }


def evidence_patch(task_root: Path) -> dict:
    review_path = canonical_review_path(task_root)
    brief = read_text(review_path)
    retained = list_items(section(brief, r"retained papers"))
    notes_dir = task_root / "paper_notes"
    note_paths = sorted(path for path in notes_dir.glob("*.md") if path.name != "TEMPLATE.md") if notes_dir.is_dir() else []
    items = []
    for index, item in enumerate(retained[:20], start=1):
        items.append(
            {
                "item_id": f"LIT-{index:03d}",
                "source": review_path.name,
                "claim_or_source": item,
                "status": "proposal_unmerged",
                "recommended_action": "verify against paper_notes/source_docs before adding to DeepScientist paper evidence ledger",
            }
        )
    for path in note_paths[:50]:
        items.append(
            {
                "item_id": f"NOTE-{len(items)+1:03d}",
                "source": str(path.relative_to(task_root)),
                "claim_or_source": path.stem,
                "status": "paper_note_available",
                "recommended_action": "inspect for paper evidence ledger inclusion if relevant to writing",
            }
        )
    return {
        "schema_version": 1,
        "kind": "literature_evidence_ledger_patch",
        "status": "proposal_unmerged",
        "items": items,
        "notes": "Do not auto-merge. DeepScientist write/review stages should verify source evidence first.",
        "updated_at": now(),
    }


def artifact_record(task_root: Path, quest_root: Path | None, next_skill: str | None) -> dict:
    slug = task_slug(task_root)
    artifact_id = stable_id(slug)
    recommended_skill, why = recommend_next_skill(task_root, next_skill)
    return {
        "kind": "evidence_guided_agent_briefing",
        "schema_version": 1,
        "artifact_id": artifact_id,
        "id": artifact_id,
        "quest_id": parse_quest_id(quest_root),
        "task_slug": slug,
        "created_at": now(),
        "updated_at": now(),
        "source": {"kind": "evidence-guided-agent-briefing-skill"},
        "status": determine_status(task_root),
        "summary": summarize(task_root),
        "recommended_next_skill": recommended_skill,
        "recommended_next_action": why,
        "source_paths": collect_paths(task_root),
        "key_outputs": {
            "agent_context": usable(task_root / "agent_context.md"),
            "agent_brief": usable(task_root / "agent_brief.md") or usable(task_root / "agent_brief_v2.md"),
            "review_memo": existing(canonical_review_path(task_root)),
            "paper_notes_count": len(list((task_root / "paper_notes").glob("*.md"))) if (task_root / "paper_notes").is_dir() else 0,
        },
        "quality_gates": quality_gates(task_root),
        "integration_notes": [
            "Pointer artifact only; raw retrieval outputs remain in literature task artifacts.",
            "Do not treat MCP/Beaver/GeAR/PaperVizAgent outputs as evidence without triage.",
            "Use agent_context.md for downstream execution guidance when present.",
        ],
    }


def render_handoff(record: dict, task_root: Path) -> str:
    lines = [
        "# DeepScientist Evidence-Guided Agent Briefing Handoff",
        "",
        f"- Artifact ID: `{record['artifact_id']}`",
        f"- Task slug: `{record['task_slug']}`",
        f"- Status: `{record['status']}`",
        f"- Recommended next skill: `{record['recommended_next_skill']}`",
        f"- Recommended next action: {record['recommended_next_action']}",
        "",
        "## Summary",
        "",
        record["summary"],
        "",
        "## Key files",
        "",
    ]
    for key, path in record.get("source_paths", {}).items():
        lines.append(f"- {key}: `{path}`")
    lines.extend([
        "",
        "## Quality gates",
        "",
    ])
    for key, value in record.get("quality_gates", {}).items():
        lines.append(f"- {key}: `{str(value).lower()}`")
    lines.extend([
        "",
        "## DeepScientist consumption order",
        "",
        "1. Read `agent_context.md` if present.",
        "2. Read the canonical review memo for nuance and human decisions.",
        "3. Inspect `paper_notes/` and `source_docs/` before citing evidence.",
        "4. Use `deepscientist/ds_evidence_ledger_patch.json` only as a proposal for write/review stages.",
        "",
        "## Guardrails",
        "",
        "- Do not compile raw retrieval, MCP, Beaver, GeAR, or PaperVizAgent outputs directly into claims.",
        "- Do not mutate DeepScientist route state from this handoff.",
        "- Re-export after human review changes the brief or decisions.",
    ])
    return "\n".join(lines) + "\n"


def render_next_actions(record: dict) -> str:
    skill = record["recommended_next_skill"]
    actions = {
        "scout": "Resolve open literature questions or run additional source routing before baseline selection.",
        "baseline": "Use approved baseline ranking and constraints from agent_context.md to select or attach baselines.",
        "idea": "Use reusable method components and rejected directions to formulate one concrete method idea.",
        "experiment": "Follow recommended experiment order and required checks from agent_context.md.",
        "write": "Use the reviewed brief and paper notes to draft related work or method rationale.",
        "review": "Audit the brief, retained papers, and evidence ledger patch before route promotion.",
        "figure-polish": "Inspect generated figure candidates and polish only evidence-backed figures.",
        "finalize": "Confirm literature evidence is fresh and all paper-facing claims have source support.",
    }
    return f"""# DeepScientist Next Actions

- Recommended skill: `{skill}`
- Action: {actions.get(skill, 'Review handoff and choose next route.')}
- Reason: {record['recommended_next_action']}

## Required checks before proceeding

- Confirm `agent_context.md` freshness if downstream execution depends on it.
- Confirm retained papers have paper notes or source evidence before citing.
- Confirm human review decisions are reflected if the brief was manually edited.
"""


def update_index(index_path: Path, index_record: dict, overwrite: bool) -> None:
    index_path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    if index_path.exists():
        for line in index_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                rows.append(line)
                continue
            if row.get("artifact_id") == index_record["artifact_id"]:
                if overwrite:
                    continue
                raise SystemExit(f"Artifact already indexed: {index_record['artifact_id']} (use --overwrite)")
            rows.append(row)
    rows.append(index_record)
    with index_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            if isinstance(row, str):
                handle.write(row.rstrip() + "\n")
            else:
                handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def register_to_quest(task_root: Path, quest_root: Path, record: dict, handoff: str, overwrite: bool) -> None:
    artifact_path = quest_root / "artifacts" / "evidence_guided_agent_briefing" / f"{record['artifact_id']}.json"
    handoff_path = quest_root / "handoffs" / f"evidence-guided-agent-briefing-{record['task_slug']}-handoff.md"
    write_json(artifact_path, record, overwrite)
    write_text(handoff_path, handoff, overwrite)
    index_record = {
        "artifact_id": record["artifact_id"],
        "kind": record["kind"],
        "status": record["status"],
        "quest_id": record["quest_id"],
        "path": str(artifact_path),
        "summary": record["summary"],
        "updated_at": record["updated_at"],
    }
    update_index(quest_root / "artifacts" / "_index.jsonl", index_record, overwrite)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--quest-root", type=Path, default=None)
    parser.add_argument("--register", action="store_true", help="Register compact artifact under --quest-root artifacts/ and handoffs/.")
    parser.add_argument("--next-skill", choices=sorted(DOWNSTREAM_SKILLS), default=None)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    if not args.task_root.is_dir():
        raise SystemExit(f"task_root not found: {args.task_root}")
    if args.register and not args.quest_root:
        raise SystemExit("--register requires --quest-root")
    if args.quest_root and not args.quest_root.is_dir():
        raise SystemExit(f"quest_root not found: {args.quest_root}")

    record = artifact_record(args.task_root, args.quest_root, args.next_skill)
    handoff = render_handoff(record, args.task_root)
    evidence = evidence_patch(args.task_root)
    ds_dir = args.task_root / "deepscientist"
    manifest = {
        "schema_version": 1,
        "generated_at": now(),
        "task_root": str(args.task_root),
        "quest_root": str(args.quest_root) if args.quest_root else None,
        "registered": bool(args.register),
        "files": {
            "handoff": str(ds_dir / "ds_handoff.md"),
            "artifact_record": str(ds_dir / "ds_artifact_record.json"),
            "evidence_ledger_patch": str(ds_dir / "ds_evidence_ledger_patch.json"),
            "next_actions": str(ds_dir / "ds_next_actions.md"),
        },
    }

    outputs = {
        ds_dir / "ds_handoff.md": handoff,
        ds_dir / "ds_artifact_record.json": json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        ds_dir / "ds_evidence_ledger_patch.json": json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        ds_dir / "ds_next_actions.md": render_next_actions(record),
        ds_dir / "ds_export_manifest.json": json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
    }
    for path, content in outputs.items():
        wrote = write_text(path, content, args.overwrite)
        print(f"{'Wrote' if wrote else 'Skipped existing file'}: {path}")

    if args.register and args.quest_root:
        register_to_quest(args.task_root, args.quest_root, record, handoff, args.overwrite)
        print(f"Registered DeepScientist artifact: {record['artifact_id']}")

    frontend_cmd = [
        sys.executable,
        str(Path(__file__).resolve().parent / "generate_frontend_state.py"),
        str(args.task_root),
        "--overwrite",
    ]
    if args.quest_root:
        frontend_cmd.extend(["--quest-root", str(args.quest_root)])
    subprocess.run(frontend_cmd, check=True)
    if args.quest_root:
        subprocess.run([
            sys.executable,
            str(Path(__file__).resolve().parent / "generate_frontend_index.py"),
            str(args.quest_root),
            "--overwrite",
        ], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
