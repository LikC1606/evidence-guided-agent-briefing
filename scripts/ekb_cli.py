#!/usr/bin/env python3
"""EGAB Evidence Knowledge Base — interactive query CLI (Level 1: SQLite).

Usage:
  egab ekb stats                     Print database stats summary
  egab ekb search <query>            Full-text search across evidence cards
  egab ekb routes [--family <name>]  List route candidates (filtered by family)
  egab ekb evidence <route-id>       Show evidence supporting a route
  egab ekb route-mechanisms <route-id> Show route evidence-mechanism bindings
  egab ekb route-binding-quality <route-id> Score route evidence-mechanism binding quality
  egab ekb mechanisms [evidence-id]  Show evidence mechanism cards
  egab ekb pivots                    Show pivot rules
  egab ekb failures [<hint>]         Query failure modes
  egab ekb boundaries                Show claim boundaries
  egab ekb summary                   Show EKB summary
  egab ekb abstain                   Check if abstention is recommended
  egab ekb review                    Show pending review actions
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "ekb.db"

# ── helper ───────────────────────────────────────────────────────────────────


def _lookup_db() -> str:
    db = ROOT / "ekb.db"
    if db.exists():
        return str(db)
    print("ERROR: ekb.db not found. Run 'egab ekb build' first.", file=sys.stderr)
    raise SystemExit(1)


# ── dispatch table ───────────────────────────────────────────────────────────

CMD_TABLE: dict[str, str] = {}  # populated below


def _register(name: str):
    def deco(func):
        CMD_TABLE[name] = func
        return func
    return deco


# ── commands ─────────────────────────────────────────────────────────────────


@_register("stats")
def cmd_stats(_args) -> int:
    """Print row counts for every EKB table."""
    db_path = _lookup_db()
    from scripts.build_ekb import EKB

    ekb = EKB(db_path)
    summary = ekb.summary()
    ekb.close()

    print("┌────────────────────────┬───────────┐")
    print("│ Table                  │ Row count │")
    print("├────────────────────────┼───────────┤")
    mapping = [
        ("evidence_count", "Evidence cards"),
        ("evidence_mechanism_card_count", "Mechanism cards"),
        ("route_evidence_mechanism_binding_count", "Route bindings"),
        ("route_count", "Route clusters"),
        ("failure_mode_count", "Failure modes"),
        ("pivot_rule_count", "Pivot rules"),
        ("claim_boundary_count", "Claim boundaries"),
        ("abstaining", "Abstaining"),
    ]
    for key, label in mapping:
        val = summary.get(key, "[n/a]")
        print(f"│ {label:<22} │ {str(val):>9} │")
    print("└────────────────────────┴───────────┘")
    return 0


@_register("search")
def cmd_search(args) -> int:
    """Full-text search across evidence cards."""
    if not args.query:
        print("ERROR: query required", file=sys.stderr)
        return 1
    db_path = _lookup_db()
    from scripts.build_ekb import EKB

    ekb = EKB(db_path)
    results = ekb.search_evidence(args.query)
    ekb.close()

    if not results:
        print(f"No evidence matching '{args.query}'")
        return 0
    print(f"Found {len(results)} result(s):\n")
    for i, r in enumerate(results, 1):
        print(f"  [{i}] {r['evidence_id']}  ({r.get('evidence_type', '?')})")
        print(f"      {r.get('title', '')}")
        if r.get("url"):
            print(f"      {r['url']}")
        print()
    return 0


@_register("routes")
def cmd_routes(args) -> int:
    """List route candidates, optionally filtered by family."""
    db_path = _lookup_db()
    from scripts.build_ekb import EKB

    ekb = EKB(db_path)
    routes = ekb.get_route_candidates(
        family=args.family or None, min_score=0
    )
    ekb.close()

    if not routes:
        print("No routes found.")
        return 0
    print(f"{'Route ID':<45} {'Family':<20} {'Score':>7}")
    print("-" * 72)
    for r in routes:
        print(
            f"{r['route_id']:<45} {r.get('family', '?'):<20} {r.get('score', 0):>7.1f}"
        )
    return 0


@_register("evidence")
def cmd_evidence(args) -> int:
    """Show supporting evidence for a route."""
    if not args.route_id:
        print("ERROR: route-id required", file=sys.stderr)
        return 1
    db_path = _lookup_db()
    from scripts.build_ekb import EKB

    ekb = EKB(db_path)
    cards = ekb.get_supporting_evidence(args.route_id)
    mech = ekb.get_route_evidence(args.route_id)
    ekb.close()

    print(f"Route: {args.route_id}")
    print(f"  Mechanism evidence: {len(mech)} item(s)")
    print(f"  Supporting evidence cards: {len(cards)}")
    for c in cards:
        print(f"    - {c['evidence_id']}: {c.get('title', '')}  {c.get('url', '')}")
    return 0


@_register("pivots")
def cmd_pivots(_args) -> int:
    """Show pivot rules."""
    db_path = _lookup_db()
    from scripts.build_ekb import EKB

    ekb = EKB(db_path)
    rules = ekb.get_pivot_rules()
    ekb.close()

    if not rules:
        print("No pivot rules defined.")
        return 0
    for i, r in enumerate(rules, 1):
        print(f"  [{i}] {r['full_rule_text']}")
    return 0


@_register("failures")
def cmd_failures(args) -> int:
    """Query failure modes, optionally filtered by hint."""
    db_path = _lookup_db()
    from scripts.build_ekb import EKB

    ekb = EKB(db_path)
    fm = ekb.query_failure_modes(hint=args.hint or None)
    ekb.close()

    if not fm:
        print("No failure modes recorded.")
        return 0
    for i, f in enumerate(fm, 1):
        print(f"  [{i}] {f.get('failure_type', '?')}: {f.get('description', '')}")
    return 0


@_register("boundaries")
def cmd_boundaries(_args) -> int:
    """Show claim boundaries."""
    db_path = _lookup_db()
    from scripts.build_ekb import EKB

    ekb = EKB(db_path)
    b = ekb.check_claim_boundary()
    ekb.close()

    if not b:
        print("No claim boundaries set.")
        return 0
    for i, cb in enumerate(b, 1):
        desc = cb.get("boundary_desc", cb.get("description", ""))
        print(f"  [{i}] {desc}")
    return 0


@_register("summary")
def cmd_summary(_args) -> int:
    """Print EKB summary as formatted JSON."""
    db_path = _lookup_db()
    from scripts.build_ekb import EKB

    ekb = EKB(db_path)
    s = ekb.summary()
    ekb.close()

    print(json.dumps(s, indent=2, ensure_ascii=False))
    return 0


@_register("abstain")
def cmd_abstain(_args) -> int:
    """Check if abstention is recommended."""
    db_path = _lookup_db()
    from scripts.build_ekb import EKB

    ekb = EKB(db_path)
    yes, reason = ekb.is_abstaining()
    ekb.close()

    print(f"Abstaining: {'YES' if yes else 'no'}")
    if reason:
        print(f"Reason: {reason}")
    return 0


@_register("review")
def cmd_review(_args) -> int:
    """Show pending review actions."""
    db_path = _lookup_db()
    from scripts.build_ekb import EKB

    ekb = EKB(db_path)
    ri = ekb.review_info()
    ekb.close()

    print(json.dumps(ri, indent=2, ensure_ascii=False))
    return 0


@_register("route-mechanisms")
def cmd_route_mechanisms(args) -> int:
    """Show route evidence-mechanism bindings."""
    if not args.route_id:
        print("ERROR: route-id required", file=sys.stderr)
        return 1
    db_path = _lookup_db()
    from scripts.build_ekb import EKB

    ekb = EKB(db_path)
    rows = ekb.get_route_evidence_mechanism_bindings(args.route_id)
    ekb.close()

    if not rows:
        print(f"No route evidence-mechanism bindings found for {args.route_id}.")
        return 0
    print(f"Route: {args.route_id}")
    for row in rows:
        matched = row.get("matched_mechanisms_json") or []
        evidence_mechanisms = row.get("evidence_mechanisms_json") or []
        failures = row.get("failure_conditions_json") or []
        print(f"  - {row.get('evidence_id')}: matched={', '.join(str(item) for item in matched) or 'none'}")
        print(f"    evidence mechanisms: {', '.join(str(item) for item in evidence_mechanisms) or 'none'}")
        if row.get("metric_hypothesis"):
            print(f"    metric: {row['metric_hypothesis']}")
        if failures:
            print(f"    failure: {failures[0]}")
    return 0


@_register("route-binding-quality")
def cmd_route_binding_quality(args) -> int:
    """Score route evidence-mechanism binding quality."""
    if not args.route_id:
        print("ERROR: route-id required", file=sys.stderr)
        return 1
    db_path = _lookup_db()
    from scripts.build_ekb import EKB

    ekb = EKB(db_path)
    quality = ekb.get_route_binding_quality(args.route_id)
    ekb.close()

    print(f"Route: {quality.get('route_id')}")
    print(f"  status: {quality.get('status')}")
    print(f"  score: {quality.get('score')}")
    print(f"  evidence links: {quality.get('evidence_link_count')}")
    print(f"  matched links: {quality.get('matched_link_count')}")
    failures = quality.get("failures") if isinstance(quality.get("failures"), list) else []
    warnings = quality.get("warnings") if isinstance(quality.get("warnings"), list) else []
    if failures:
        print("  failures:")
        for item in failures:
            print(f"    - {item}")
    if warnings:
        print("  warnings:")
        for item in warnings:
            print(f"    - {item}")
    repair_actions = quality.get("repair_actions") if isinstance(quality.get("repair_actions"), list) else []
    if repair_actions:
        print("  repair actions:")
        for item in repair_actions:
            if isinstance(item, dict):
                print(f"    - {item.get('action')}: {item.get('target')} ({item.get('reason')})")
            else:
                print(f"    - {item}")
    return 0


@_register("mechanisms")
def cmd_mechanisms(args) -> int:
    """Show evidence mechanism cards, optionally filtered by evidence ID."""
    db_path = _lookup_db()
    from scripts.build_ekb import EKB

    ekb = EKB(db_path)
    if args.evidence_id:
        card = ekb.get_evidence_mechanism_card(args.evidence_id)
        cards = [card] if card else []
    else:
        cards = ekb.list_evidence_mechanism_cards(limit=args.limit)
    ekb.close()

    if not cards:
        print("No evidence mechanism cards found.")
        return 0
    for card in cards:
        mechanisms = card.get("mechanisms_json") or card.get("mechanisms") or []
        failures = card.get("failure_conditions_json") or card.get("failure_conditions") or []
        print(f"  - {card.get('evidence_id')}: mechanisms={', '.join(str(item) for item in mechanisms) or 'none'}")
        if card.get("metric_hypothesis"):
            print(f"    metric: {card['metric_hypothesis']}")
        if card.get("edit_surface_hint"):
            print(f"    surface: {card['edit_surface_hint']}")
        if failures:
            print(f"    failure: {failures[0]}")
    return 0


@_register("scores")
def cmd_scores(args) -> int:
    """Query evidence scoring log: show per-family pass rate and score distribution."""
    db_path = _lookup_db()
    import sqlite3

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row

    if args.family:
        rows = conn.execute(
            "SELECT evidence_id, family, score, selected, rank, reasons_json, scored_at FROM evidence_score_log WHERE family = ? ORDER BY score DESC",
            (args.family,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT evidence_id, family, score, selected, rank, reasons_json, scored_at FROM evidence_score_log ORDER BY score DESC",
        ).fetchall()

    if not rows:
        print("No evidence score log entries found.")
        conn.close()
        return 0

    # per-family stats
    stats = conn.execute(
        "SELECT family, COUNT(*) as total, SUM(selected) as sel, AVG(score) as avg_score FROM evidence_score_log GROUP BY family ORDER BY family"
    ).fetchall()

    meta_total = conn.execute("SELECT value FROM _meta WHERE key = 'ev_scores_total'").fetchone()
    meta_sel = conn.execute("SELECT value FROM _meta WHERE key = 'ev_scores_selected'").fetchone()
    conn.close()

    print(f"\nEvidence Score Log ({len(rows)} entries)")
    if meta_total or meta_sel:
        print(f"  Total scored: {meta_total['value'] if meta_total else 'N/A'}")
        print(f"  Total selected: {meta_sel['value'] if meta_sel else 'N/A'}")
    print("\nPer-family breakdown:")
    for s in stats:
        rate = (s["sel"] / s["total"] * 100) if s["total"] else 0
        print(f"  {s['family']}: {s['sel']}/{s['total']} selected ({rate:.0f}%), avg_score={s['avg_score']:.2f}")

    if args.detail:
        print("\nPer-entry details:")
        for r in rows:
            status = "✓" if r["selected"] else "✗"
            print(f"  [{status}] {r['evidence_id']} | {r['family']} | score={r['score']:.2f}")
            if r["reasons_json"] and r["reasons_json"] != "[]":
                try:
                    reasons = json.loads(r["reasons_json"])
                    if reasons:
                        print(f"       reasons: {', '.join(reasons)}")
                except json.JSONDecodeError:
                    pass
    return 0


@_register("calibrate")
def cmd_calibrate(_args) -> int:
    """Show outcome calibration data: predicted vs actual route success."""
    db_path = _lookup_db()
    import sqlite3

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row

    rows = conn.execute(
        "SELECT route_id, predicted_score, actual_success, mechanism, reliability FROM outcome_calibration ORDER BY route_id"
    ).fetchall()

    meta = conn.execute("SELECT value FROM _meta WHERE key = 'outcome_memory_count'").fetchone()
    summary = conn.execute("SELECT value FROM _meta WHERE key = 'outcome_memory_summary'").fetchone()
    conn.close()

    if not rows:
        print("No outcome calibration data found.")
        return 0

    print(f"\nOutcome Calibration ({len(rows)} records)")
    if meta:
        print(f"  Outcome memory entries: {meta['value']}")
    if summary and summary["value"]:
        print(f"  Summary: {summary['value']}")

    # compute calibration metrics
    deltas = [r["predicted_score"] - r["actual_success"] for r in rows if r["predicted_score"] is not None and r["actual_success"] is not None]
    if deltas:
        mae = sum(abs(d) for d in deltas) / len(deltas)
        bias = sum(deltas) / len(deltas)
        print(f"\n  MAE (predicted - actual): {mae:.3f}")
        print(f"  Bias (positive = overpredict): {bias:.3f}")

    print("\nPer-route details:")
    for r in rows:
        delta = r["predicted_score"] - r["actual_success"] if r["predicted_score"] is not None and r["actual_success"] is not None else None
        delta_str = f" (Δ={delta:+.2f})" if delta is not None else ""
        print(f"  {r['route_id']}: predicted={r['predicted_score']:.2f}, actual={r['actual_success']:.2f}{delta_str} | mechanism={r['mechanism']} | reliability={r['reliability']:.2f}")
    return 0


# ── cli ──────────────────────────────────────────────────────────────────────


def main() -> int:
    parser = argparse.ArgumentParser(prog="egab ekb", description="EKB CLI")
    subs = parser.add_subparsers(dest="command")

    subs.add_parser("stats", help="Table stats")

    sp = subs.add_parser("search", help="Search evidence")
    sp.add_argument("query")

    sp = subs.add_parser("routes", help="List route candidates")
    sp.add_argument("--family", default=None)

    sp = subs.add_parser("evidence", help="Show route evidence")
    sp.add_argument("route_id")

    sp = subs.add_parser("route-mechanisms", help="Show route evidence-mechanism bindings")
    sp.add_argument("route_id")

    sp = subs.add_parser("route-binding-quality", help="Score route evidence-mechanism binding quality")
    sp.add_argument("route_id")

    sp = subs.add_parser("mechanisms", help="Show evidence mechanism cards")
    sp.add_argument("evidence_id", nargs="?")
    sp.add_argument("--limit", type=int, default=50)

    subs.add_parser("pivots", help="Show pivot rules")

    sp = subs.add_parser("failures", help="Query failure modes")
    sp.add_argument("hint", nargs="?")

    subs.add_parser("boundaries", help="Show claim boundaries")
    subs.add_parser("summary", help="EKB summary")
    subs.add_parser("abstain", help="Check abstention")
    subs.add_parser("review", help="Pending review actions")

    sp = subs.add_parser("scores", help="Evidence scoring log")
    sp.add_argument("--family", default=None, help="Filter by route family")
    sp.add_argument("--detail", action="store_true", help="Show per-entry details")

    subs.add_parser("calibrate", help="Outcome calibration (predicted vs actual)")

    args = parser.parse_args()
    if args.command is None:
        parser.print_help()
        return 1

    func = CMD_TABLE.get(args.command)
    if not func:
        parser.print_help()
        return 1
    return func(args)


if __name__ == "__main__":
    raise SystemExit(main())
