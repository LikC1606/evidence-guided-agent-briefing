#!/usr/bin/env python3
"""Render a standalone HTML preview for evidence-guided-agent-briefing frontend state."""

from __future__ import annotations

import argparse
import html
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def refresh_index(quest_root: Path) -> None:
    script = Path(__file__).resolve().parent / "generate_frontend_index.py"
    subprocess.run([sys.executable, str(script), str(quest_root), "--refresh", "--overwrite"], check=True)


def esc(value: Any) -> str:
    if value is None:
        return ""
    return html.escape(str(value), quote=True)


def badge(value: Any, extra: str = "") -> str:
    text = esc(value or "unknown")
    klass = "badge " + esc(str(value or "unknown").replace("_", "-").replace(" ", "-"))
    if extra:
        klass += " " + esc(extra)
    return f'<span class="{klass}">{text}</span>'


def rel_link(label: str, path: str | None) -> str:
    if not path:
        return f"<span class='muted'>{esc(label)}: missing</span>"
    return f"<a href='{esc(path)}'>{esc(label)}</a>"


def render_task_card(task: dict[str, Any]) -> str:
    stale = " stale" if task.get("agent_context_stale") else ""
    actions = ", ".join(esc(a) for a in task.get("enabled_actions", [])[:6])
    return f"""
    <article class="card{stale}">
      <div class="card-head">
        <h3>{esc(task.get('task_slug'))}</h3>
        {badge(task.get('status'))}
      </div>
      <p><strong>Profile:</strong> {badge(task.get('profile'))}</p>
      <p><strong>Next:</strong> {badge(task.get('recommended_next_skill'))}</p>
      <p><strong>Agent context:</strong> {'stale' if task.get('agent_context_stale') else 'fresh'}</p>
      <p><strong>Counts:</strong> {esc(json.dumps(task.get('counts', {}), ensure_ascii=False))}</p>
      <p><strong>Actions:</strong> <span class="muted">{actions or 'none'}</span></p>
      <p>{rel_link('Open task state', task.get('frontend_state'))}</p>
      <p>{rel_link('Review brief', task.get('task_root') + '/' + task.get('review_brief') if task.get('task_root') and task.get('review_brief') else None)}</p>
    </article>
    """


def render_aggregate(index: dict[str, Any]) -> str:
    aggregate = index.get("aggregate", {})
    status_rows = "".join(f"<li>{badge(key)} {esc(value)}</li>" for key, value in aggregate.get("by_status", {}).items())
    profile_rows = "".join(f"<li>{badge(key)} {esc(value)}</li>" for key, value in aggregate.get("by_profile", {}).items())
    return f"""
    <section class="summary">
      <div><strong>Tasks</strong><span>{esc(aggregate.get('task_count', 0))}</span></div>
      <div><strong>Ready</strong><span>{esc(aggregate.get('ready_for_downstream_stage', 0))}</span></div>
      <div><strong>Stale contexts</strong><span>{esc(aggregate.get('agent_context_stale', 0))}</span></div>
    </section>
    <section class="columns">
      <div><h2>Status</h2><ul>{status_rows or '<li class="muted">none</li>'}</ul></div>
      <div><h2>Profiles</h2><ul>{profile_rows or '<li class="muted">none</li>'}</ul></div>
    </section>
    """


def render_errors(index: dict[str, Any]) -> str:
    errors = index.get("errors", [])
    if not errors:
        return ""
    rows = "".join(f"<li><code>{esc(e.get('task_root'))}</code>: {esc(e.get('error'))}</li>" for e in errors)
    return f"<section class='errors'><h2>Index errors</h2><ul>{rows}</ul></section>"


def render_html(index: dict[str, Any]) -> str:
    cards = "".join(render_task_card(task) for task in index.get("tasks", []))
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Evidence-Guided Agent Briefing Preview - {esc(index.get('quest_id'))}</title>
<style>
:root {{ color-scheme: light dark; --border:#d0d7de; --muted:#667085; --bg:#f6f8fa; --card:#fff; --text:#1f2328; }}
@media (prefers-color-scheme: dark) {{ :root {{ --border:#30363d; --muted:#8b949e; --bg:#0d1117; --card:#161b22; --text:#e6edf3; }} }}
body {{ margin:0; font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background:var(--bg); color:var(--text); }}
main {{ max-width:1180px; margin:0 auto; padding:28px; }}
header {{ margin-bottom:24px; }}
h1 {{ margin:0 0 8px; font-size:30px; }}
h2 {{ margin:0 0 12px; font-size:18px; }}
h3 {{ margin:0; font-size:17px; }}
a {{ color:#0969da; text-decoration:none; }}
a:hover {{ text-decoration:underline; }}
code {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
.summary {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap:12px; margin-bottom:18px; }}
.summary div, .columns > div, .card, .errors {{ background:var(--card); border:1px solid var(--border); border-radius:14px; padding:16px; }}
.summary strong {{ display:block; color:var(--muted); font-size:13px; margin-bottom:6px; }}
.summary span {{ font-size:28px; font-weight:700; }}
.columns {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap:14px; margin-bottom:20px; }}
.cards {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(310px, 1fr)); gap:14px; }}
.card-head {{ display:flex; gap:10px; justify-content:space-between; align-items:flex-start; margin-bottom:12px; }}
.card p {{ margin:8px 0; }}
.card.stale {{ border-color:#d29922; }}
.badge {{ display:inline-block; padding:3px 8px; border-radius:999px; background:#eaeef2; color:#24292f; font-size:12px; font-weight:650; }}
.badge.human-brief-ready, .badge.public-mcp-rich {{ background:#fff8c5; color:#7d4e00; }}
.badge.agent-context-ready, .badge.ready-for-downstream-stage {{ background:#dafbe1; color:#116329; }}
.badge.under-human-review {{ background:#ddf4ff; color:#0550ae; }}
.badge.minimal-public-search {{ background:#ddf4ff; color:#0550ae; }}
.muted {{ color:var(--muted); }}
.errors {{ border-color:#cf222e; margin-bottom:20px; }}
ul {{ margin:0; padding-left:20px; }}
footer {{ margin-top:28px; color:var(--muted); font-size:13px; }}
</style>
</head>
<body>
<main>
<header>
  <h1>Evidence-Guided Agent Briefing Preview</h1>
  <p class="muted">Quest: <code>{esc(index.get('quest_id'))}</code> · Generated: {esc(now())}</p>
  <p class="muted">Source index: <code>frontend/literature_index.json</code></p>
</header>
{render_aggregate(index)}
{render_errors(index)}
<section>
  <h2>Literature Tasks</h2>
  <div class="cards">{cards or '<p class="muted">No literature tasks found.</p>'}</div>
</section>
<footer>
  This is a static diagnostic preview. The production frontend should read the same JSON entrypoints and invoke run_frontend_action.py for actions.
</footer>
</main>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("quest_root", type=Path)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--refresh", action="store_true", help="Refresh frontend index before rendering.")
    parser.add_argument("--overwrite", action="store_true", help="Accepted for consistency; preview is always refreshed.")
    args = parser.parse_args()

    if not args.quest_root.is_dir():
        raise SystemExit(f"quest_root not found: {args.quest_root}")
    quest_root = args.quest_root.resolve()
    if args.refresh:
        refresh_index(quest_root)
    index_path = quest_root / "frontend" / "literature_index.json"
    if not index_path.exists():
        refresh_index(quest_root)
    index = read_json(index_path)
    output = args.output or quest_root / "frontend" / "literature_preview.html"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render_html(index), encoding="utf-8")
    print(f"Wrote: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
