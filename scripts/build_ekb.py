#!/usr/bin/env python3
"""EGAB Knowledge Base (EKB) — persist compiler outputs as a queryable SQLite database.

Usage:
    python scripts/build_ekb.py <task_root>          # build ekb.db from compiler artifacts
    python scripts/build_ekb.py --export-json <db>   # dump ekb.db as JSON for inspection

The EKB is downstream-agent-facing: a research agent can query routes, evidence,
failure modes, pivot rules, and claim boundaries at runtime — instead of only
reading a static agent_brief.md at startup.

Schema:

    evidence_cards     — evidence_id, type, source, summary, full_text, families
    route_clusters     — route_id, family, rank, score, evidence_ids, description
    mechanism_evidence — route_id, mechanism, support_level, evidence_text
    pivot_rules        — from_route, failure_condition, to_route, priority
    failure_modes      — mode_id, description, detection_hint, suggested_action
    claim_boundaries   — boundary_id, constraint_text, scope
    avoid_list         — constraint_text
    task_profile       — benchmark, metric, budget, execution_mode, domain_pack
    review_actions     — review_type, source_files, required_edits, reviewer_comments
    abstention         — active, reason
    route_taxonomy     — mode, anchor_terms, route_families_json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
import textwrap
from pathlib import Path
from typing import Any

SCHEMA = textwrap.dedent("""\
    CREATE TABLE IF NOT EXISTS _meta (
        key     TEXT PRIMARY KEY,
        value   TEXT
    );

    CREATE TABLE IF NOT EXISTS evidence_cards (
        evidence_id     TEXT PRIMARY KEY,
        evidence_type   TEXT NOT NULL,
        source          TEXT NOT NULL,
        title           TEXT NOT NULL DEFAULT '',
        summary         TEXT NOT NULL DEFAULT '',
        url             TEXT NOT NULL DEFAULT '',
        families_json   TEXT NOT NULL DEFAULT '[]',
        full_entry_json TEXT NOT NULL DEFAULT '{}'
    );

    CREATE TABLE IF NOT EXISTS route_clusters (
        route_id          TEXT PRIMARY KEY,
        family            TEXT NOT NULL,
        label             TEXT NOT NULL DEFAULT '',
        rank              INTEGER NOT NULL DEFAULT 0,
        score             REAL NOT NULL DEFAULT 0.0,
        evidence_ids_json TEXT NOT NULL DEFAULT '[]',
        mechanisms_json   TEXT NOT NULL DEFAULT '[]',
        description       TEXT NOT NULL DEFAULT '',
        priority          TEXT NOT NULL DEFAULT 'medium',
        full_row_json     TEXT NOT NULL DEFAULT '{}'
    );

    CREATE TABLE IF NOT EXISTS mechanism_evidence (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        route_id        TEXT NOT NULL REFERENCES route_clusters(route_id),
        mechanism       TEXT NOT NULL,
        support_level   TEXT NOT NULL DEFAULT '',
        evidence_text   TEXT NOT NULL DEFAULT ''
    );

    CREATE TABLE IF NOT EXISTS evidence_mechanism_cards (
        evidence_id                 TEXT PRIMARY KEY,
        evidence_type               TEXT NOT NULL DEFAULT '',
        evidence_subtype            TEXT NOT NULL DEFAULT '',
        source                      TEXT NOT NULL DEFAULT '',
        title                       TEXT NOT NULL DEFAULT '',
        source_kind                 TEXT NOT NULL DEFAULT '',
        route_families_json         TEXT NOT NULL DEFAULT '[]',
        mechanisms_json             TEXT NOT NULL DEFAULT '[]',
        applicability_conditions_json TEXT NOT NULL DEFAULT '[]',
        metric_hypothesis           TEXT NOT NULL DEFAULT '',
        edit_surface_hint           TEXT NOT NULL DEFAULT '',
        failure_conditions_json     TEXT NOT NULL DEFAULT '[]',
        claim_boundary              TEXT NOT NULL DEFAULT '',
        full_card_json              TEXT NOT NULL DEFAULT '{}'
    );

    CREATE TABLE IF NOT EXISTS route_evidence_mechanism_bindings (
        id                      INTEGER PRIMARY KEY AUTOINCREMENT,
        route_id                TEXT NOT NULL,
        family                  TEXT NOT NULL DEFAULT '',
        evidence_id             TEXT NOT NULL,
        route_mechanisms_json   TEXT NOT NULL DEFAULT '[]',
        evidence_mechanisms_json TEXT NOT NULL DEFAULT '[]',
        matched_mechanisms_json TEXT NOT NULL DEFAULT '[]',
        metric_hypothesis       TEXT NOT NULL DEFAULT '',
        failure_conditions_json TEXT NOT NULL DEFAULT '[]',
        binding_status          TEXT NOT NULL DEFAULT '',
        full_binding_json       TEXT NOT NULL DEFAULT '{}'
    );

    CREATE TABLE IF NOT EXISTS operational_first_patch (
        id                      INTEGER PRIMARY KEY CHECK (id = 1),
        route_family            TEXT NOT NULL DEFAULT '',
        route_label             TEXT NOT NULL DEFAULT '',
        supporting_evidence_ids_json TEXT NOT NULL DEFAULT '[]',
        expected_artifact_parts_json TEXT NOT NULL DEFAULT '[]',
        prediction_fields_json  TEXT NOT NULL DEFAULT '[]',
        prediction_unit         TEXT NOT NULL DEFAULT '',
        split_names_json        TEXT NOT NULL DEFAULT '[]',
        evidence_actions_json   TEXT NOT NULL DEFAULT '[]',
        recipe_steps_json       TEXT NOT NULL DEFAULT '[]',
        scope_guard             TEXT NOT NULL DEFAULT '',
        claim_boundary          TEXT NOT NULL DEFAULT '',
        full_plan_json          TEXT NOT NULL DEFAULT '{}'
    );

    CREATE TABLE IF NOT EXISTS pivot_rules (
        id                  INTEGER PRIMARY KEY AUTOINCREMENT,
        from_route_id       TEXT REFERENCES route_clusters(route_id),
        failure_condition   TEXT NOT NULL,
        to_route_id         TEXT REFERENCES route_clusters(route_id),
        priority            INTEGER NOT NULL DEFAULT 0,
        full_rule_text      TEXT NOT NULL DEFAULT ''
    );

    CREATE TABLE IF NOT EXISTS failure_modes (
        mode_id           TEXT PRIMARY KEY,
        description       TEXT NOT NULL,
        detection_hint    TEXT NOT NULL DEFAULT '',
        suggested_action  TEXT NOT NULL DEFAULT ''
    );

    CREATE TABLE IF NOT EXISTS claim_boundaries (
        boundary_id   INTEGER PRIMARY KEY AUTOINCREMENT,
        constraint_text TEXT NOT NULL,
        scope         TEXT NOT NULL DEFAULT 'all_routes',
        source        TEXT NOT NULL DEFAULT ''
    );

    CREATE TABLE IF NOT EXISTS avoid_list (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        constraint_text TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS task_profile (
        key   TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS review_actions (
        key   TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS abstention (
        id      INTEGER PRIMARY KEY CHECK (id = 1),
        active  INTEGER NOT NULL DEFAULT 0,
        reason  TEXT NOT NULL DEFAULT ''
    );

    CREATE TABLE IF NOT EXISTS route_taxonomy (
        id                    INTEGER PRIMARY KEY CHECK (id = 1),
        mode                  TEXT NOT NULL DEFAULT '',
        lm_domain_pack_used   INTEGER NOT NULL DEFAULT 0,
        anchor_terms_json     TEXT NOT NULL DEFAULT '[]',
        route_families_json   TEXT NOT NULL DEFAULT '{}'
    );

    CREATE TABLE IF NOT EXISTS evidence_score_log (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        evidence_id     TEXT NOT NULL REFERENCES evidence_cards(evidence_id),
        family          TEXT NOT NULL DEFAULT '',
        score           REAL NOT NULL DEFAULT 0.0,
        selected        INTEGER NOT NULL DEFAULT 0,
        rank            INTEGER NOT NULL DEFAULT 0,
        reasons_json    TEXT NOT NULL DEFAULT '[]',
        scored_at       TEXT NOT NULL DEFAULT ''
    );

    CREATE TABLE IF NOT EXISTS outcome_calibration (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        route_id        TEXT NOT NULL REFERENCES route_clusters(route_id),
        predicted_score REAL NOT NULL DEFAULT 0.0,
        actual_success  REAL NOT NULL DEFAULT 0.0,
        mechanism       TEXT NOT NULL DEFAULT '',
        reliability     REAL NOT NULL DEFAULT 0.5,
        feedback_json   TEXT NOT NULL DEFAULT '{}'
    );

    CREATE INDEX IF NOT EXISTS idx_evidence_type ON evidence_cards(evidence_type);
    CREATE INDEX IF NOT EXISTS idx_route_family ON route_clusters(family);
    CREATE INDEX IF NOT EXISTS idx_route_rank ON route_clusters(rank);
    CREATE INDEX IF NOT EXISTS idx_mechanism_evidence_route ON mechanism_evidence(route_id);
    CREATE INDEX IF NOT EXISTS idx_route_evidence_mechanism_route ON route_evidence_mechanism_bindings(route_id);
    CREATE INDEX IF NOT EXISTS idx_route_evidence_mechanism_evidence ON route_evidence_mechanism_bindings(evidence_id);
    CREATE INDEX IF NOT EXISTS idx_pivot_from ON pivot_rules(from_route_id);
    CREATE INDEX IF NOT EXISTS idx_evidence_score_evidence ON evidence_score_log(evidence_id);
    CREATE INDEX IF NOT EXISTS idx_evidence_score_family ON evidence_score_log(family);
    CREATE INDEX IF NOT EXISTS idx_outcome_calibration_route ON outcome_calibration(route_id);
""")

REBUILD_TABLES = [
    "mechanism_evidence",
    "route_evidence_mechanism_bindings",
    "pivot_rules",
    "evidence_score_log",
    "outcome_calibration",
    "operational_first_patch",
    "evidence_mechanism_cards",
    "failure_modes",
    "claim_boundaries",
    "avoid_list",
    "task_profile",
    "review_actions",
    "abstention",
    "route_taxonomy",
    "route_clusters",
    "evidence_cards",
    "_meta",
]

# ---------------------------------------------------------------------------
# Builder
# ---------------------------------------------------------------------------

def _j(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)


def _jlist(items: list[str]) -> str:
    return _j(items)


def _row_count(cursor: sqlite3.Cursor, table: str) -> int:
    return cursor.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def reset_rebuild_tables(conn: sqlite3.Connection) -> None:
    for table in REBUILD_TABLES:
        conn.execute(f"DELETE FROM {table}")
    placeholders = ",".join("?" for _ in REBUILD_TABLES)
    conn.execute(f"DELETE FROM sqlite_sequence WHERE name IN ({placeholders})", REBUILD_TABLES)


def route_id_maps(policy_ir: dict[str, Any]) -> tuple[set[str], dict[str, str]]:
    ids: set[str] = set()
    family_to_id: dict[str, str] = {}
    for idx, rc in enumerate(policy_ir.get("route_clusters", [])):
        if not isinstance(rc, dict):
            continue
        family = str(rc.get("family") or "")
        route_id = str(rc.get("route_id") or f"{family or 'unknown'}_{idx}")
        ids.add(route_id)
        if family and family not in family_to_id:
            family_to_id[family] = route_id
    return ids, family_to_id


def evidence_card_ids(policy_ir: dict[str, Any]) -> set[str]:
    ids: set[str] = set()
    for ec in policy_ir.get("evidence_cards", []):
        if not isinstance(ec, dict):
            continue
        evidence_id = str(ec.get("evidence_id") or "").strip()
        if evidence_id:
            ids.add(evidence_id)
    return ids


def build_ekb(
    db_path: Path,
    policy_ir: dict[str, Any],
    task_context: dict[str, Any],
    ev_scores: list[dict[str, Any]] | None = None,
) -> None:
    """Create or replace ekb.db from compiler artefacts."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    reset_rebuild_tables(conn)
    valid_route_ids, family_route_ids = route_id_maps(policy_ir)
    valid_evidence_ids = evidence_card_ids(policy_ir)

    # -- _meta ----------------------------------------------------------------
    conn.execute(
        "INSERT OR REPLACE INTO _meta(key, value) VALUES (?, ?)",
        ("contract_version", policy_ir.get("contract_version", "unknown")),
    )
    conn.execute(
        "INSERT OR REPLACE INTO _meta(key, value) VALUES (?, ?)",
        ("task", policy_ir.get("task", "")),
    )

    # -- evidence_cards --------------------------------------------------------
    for ec in policy_ir.get("evidence_cards", []):
        conn.execute(
            """INSERT OR REPLACE INTO evidence_cards
               (evidence_id, evidence_type, source, title, summary, url, families_json, full_entry_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                ec.get("evidence_id", ""),
                ec.get("evidence_type", ""),
                ec.get("source", ""),
                ec.get("title", ""),
                ec.get("summary", ""),
                ec.get("url", ""),
                _jlist(ec.get("families", []) if isinstance(ec.get("families"), list) else []),
                _j(ec),
            ),
        )

    # -- route_clusters + mechanism_evidence ----------------------------------
    for idx, rc in enumerate(policy_ir.get("route_clusters", [])):
        route_id = rc.get("route_id") or f"{rc.get('family', 'unknown')}_{idx}"
        conn.execute(
            """INSERT OR REPLACE INTO route_clusters
               (route_id, family, label, rank, score, evidence_ids_json, mechanisms_json, description, priority, full_row_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                route_id,
                rc.get("family", ""),
                rc.get("label", ""),
                rc.get("rank", 0),
                rc.get("score", 0.0),
                _jlist(rc.get("supporting_evidence_ids", []) if isinstance(rc.get("supporting_evidence_ids"), list) else []),
                _jlist(rc.get("mechanisms", []) if isinstance(rc.get("mechanisms"), list) else []),
                rc.get("route", rc.get("description", "")),
                _cls_priority(rc.get("route_prior") or rc.get("score", 0.0)),
                _j(rc),
            ),
        )

        for me in rc.get("mechanism_evidence", []):
            if not isinstance(me, dict):
                continue
            conn.execute(
                """INSERT INTO mechanism_evidence (route_id, mechanism, support_level, evidence_text)
                   VALUES (?, ?, ?, ?)""",
                (
                    route_id,
                    me.get("mechanism", ""),
                    me.get("support_level", ""),
                    _join_evidence(me.get("evidence", [])),
                ),
            )

    # -- evidence_mechanism_cards --------------------------------------------
    for card in policy_ir.get("evidence_mechanism_cards", []):
        if not isinstance(card, dict):
            continue
        evidence_id = str(card.get("evidence_id") or "").strip()
        if not evidence_id:
            continue
        conn.execute(
            """INSERT OR REPLACE INTO evidence_mechanism_cards
               (evidence_id, evidence_type, evidence_subtype, source, title, source_kind,
                route_families_json, mechanisms_json, applicability_conditions_json,
                metric_hypothesis, edit_surface_hint, failure_conditions_json,
                claim_boundary, full_card_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                evidence_id,
                card.get("evidence_type", ""),
                card.get("evidence_subtype", ""),
                card.get("source", ""),
                card.get("title", ""),
                card.get("source_kind", ""),
                _jlist(card.get("route_families", []) if isinstance(card.get("route_families"), list) else []),
                _jlist(card.get("mechanisms", []) if isinstance(card.get("mechanisms"), list) else []),
                _jlist(card.get("applicability_conditions", []) if isinstance(card.get("applicability_conditions"), list) else []),
                card.get("metric_hypothesis", ""),
                card.get("edit_surface_hint", ""),
                _jlist(card.get("failure_conditions", []) if isinstance(card.get("failure_conditions"), list) else []),
                card.get("claim_boundary", ""),
                _j(card),
            ),
        )

    # -- route_evidence_mechanism_bindings -----------------------------------
    for binding in policy_ir.get("route_evidence_mechanism_bindings", []):
        if not isinstance(binding, dict):
            continue
        route_id = str(binding.get("route_id") or "").strip()
        family = str(binding.get("family") or "").strip()
        if not route_id:
            continue
        route_mechanisms = binding.get("route_mechanisms", []) if isinstance(binding.get("route_mechanisms"), list) else []
        for link in binding.get("evidence_links", []):
            if not isinstance(link, dict):
                continue
            evidence_id = str(link.get("evidence_id") or "").strip()
            if not evidence_id:
                continue
            conn.execute(
                """INSERT INTO route_evidence_mechanism_bindings
                   (route_id, family, evidence_id, route_mechanisms_json,
                    evidence_mechanisms_json, matched_mechanisms_json,
                    metric_hypothesis, failure_conditions_json,
                    binding_status, full_binding_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    route_id,
                    family,
                    evidence_id,
                    _jlist(route_mechanisms),
                    _jlist(link.get("mechanisms", []) if isinstance(link.get("mechanisms"), list) else []),
                    _jlist(link.get("matched_route_mechanisms", []) if isinstance(link.get("matched_route_mechanisms"), list) else []),
                    link.get("metric_hypothesis", ""),
                    _jlist(link.get("failure_conditions", []) if isinstance(link.get("failure_conditions"), list) else []),
                    binding.get("status", ""),
                    _j(binding),
                ),
            )

    # -- operational_first_patch ---------------------------------------------
    operational_plan = policy_ir.get("operational_first_patch")
    if isinstance(operational_plan, dict) and operational_plan:
        conn.execute(
            """INSERT OR REPLACE INTO operational_first_patch
               (id, route_family, route_label, supporting_evidence_ids_json,
                expected_artifact_parts_json, prediction_fields_json,
                prediction_unit, split_names_json, evidence_actions_json,
                recipe_steps_json, scope_guard, claim_boundary, full_plan_json)
               VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                str(operational_plan.get("route_family") or ""),
                str(operational_plan.get("route_label") or ""),
                _jlist(operational_plan.get("supporting_evidence_ids", []) if isinstance(operational_plan.get("supporting_evidence_ids"), list) else []),
                _jlist(operational_plan.get("expected_artifact_parts", []) if isinstance(operational_plan.get("expected_artifact_parts"), list) else []),
                _jlist(operational_plan.get("prediction_fields", []) if isinstance(operational_plan.get("prediction_fields"), list) else []),
                str(operational_plan.get("prediction_unit") or ""),
                _jlist(operational_plan.get("split_names", []) if isinstance(operational_plan.get("split_names"), list) else []),
                _jlist(operational_plan.get("evidence_actions", []) if isinstance(operational_plan.get("evidence_actions"), list) else []),
                _jlist(operational_plan.get("recipe_steps", []) if isinstance(operational_plan.get("recipe_steps"), list) else []),
                str(operational_plan.get("scope_guard") or ""),
                str(operational_plan.get("claim_boundary") or ""),
                _j(operational_plan),
            ),
        )

    # -- pivot_rules -----------------------------------------------------------
    for rule_text in policy_ir.get("pivot_rules", []):
        if not isinstance(rule_text, str) or not rule_text.strip():
            continue
        # heuristic parse: "If … → pivot to <next>"
        from_route_id: str | None = None
        to_route_id: str | None = None
        priority = 0
        text_lower = rule_text.lower()
        if "first" in text_lower and ("route" in text_lower or "candidate" in text_lower):
            priority = 10
        conn.execute(
            """INSERT INTO pivot_rules (from_route_id, failure_condition, to_route_id, priority, full_rule_text)
               VALUES (?, ?, ?, ?, ?)""",
            (from_route_id, rule_text, to_route_id, priority, rule_text),
        )

    # -- failure_modes ---------------------------------------------------------
    for fm in policy_ir.get("known_failure_modes", []):
        if isinstance(fm, dict):
            description = str(fm.get("mode") or fm.get("description") or fm.get("mode_id") or "").strip()
            if not description:
                continue
            mode_id = str(fm.get("mode_id") or "").strip()
            detection_hint = str(fm.get("detection_hint") or "").strip()
            suggested_action = str(fm.get("mitigation") or fm.get("suggested_action") or "").strip()
            if not mode_id:
                mode_id = f"FM_{hashlib.sha256(description.encode('utf-8')).hexdigest()[:10]}"
        elif isinstance(fm, str) and fm.strip():
            description = fm.strip()
            detection_hint = ""
            suggested_action = ""
            # attempt to extract mode id
            mode_id = None
            for prefix in ("E_", "FM_"):
                idx_start = description.find(prefix)
                if idx_start >= 0:
                    end = idx_start + len(prefix)
                    while end < len(description) and (description[end].isalnum() or description[end] in "_-"):
                        end += 1
                    candidate = description[idx_start:end].strip(",.;: ")
                    if len(candidate) >= 3:
                        mode_id = candidate
                        break
            if mode_id is None:
                mode_id = f"FM_{hashlib.sha256(description.encode('utf-8')).hexdigest()[:10]}"
        else:
            continue

        conn.execute(
            """INSERT OR REPLACE INTO failure_modes (mode_id, description, detection_hint, suggested_action)
               VALUES (?, ?, ?, ?)""",
            (mode_id, description, detection_hint, suggested_action),
        )

    # -- claim_boundaries ------------------------------------------------------
    for cb in policy_ir.get("claim_boundaries", []):
        if not isinstance(cb, str) or not cb.strip():
            continue
        conn.execute(
            "INSERT INTO claim_boundaries (constraint_text, scope, source) VALUES (?, ?, ?)",
            (cb, "all_routes", "policy_ir.claim_boundaries"),
        )

    # -- avoid_list -----------------------------------------------------------
    for item in policy_ir.get("avoid_list", []):
        if not isinstance(item, str) or not item.strip():
            continue
        conn.execute("INSERT INTO avoid_list (constraint_text) VALUES (?)", (item,))

    # -- task_profile ---------------------------------------------------------
    for key, value in (task_context or {}).items():
        conn.execute(
            "INSERT OR REPLACE INTO task_profile (key, value) VALUES (?, ?)",
            (str(key), str(value)[:2000]),
        )

    # -- review_actions --------------------------------------------------------
    ra = policy_ir.get("review_actions", {})
    if isinstance(ra, dict):
        for key in ("review_type", "review_surface", "reviewed_memo", "task_context",
                     "source_files", "required_edits", "reviewer_comments"):
            value = ra.get(key)
            if value is not None:
                conn.execute(
                    "INSERT OR REPLACE INTO review_actions (key, value) VALUES (?, ?)",
                    (key, str(value)[:2000]),
                )

    # -- abstention -----------------------------------------------------------
    abs_info = policy_ir.get("abstention", {})
    if isinstance(abs_info, dict):
        conn.execute(
            "INSERT OR REPLACE INTO abstention (id, active, reason) VALUES (1, ?, ?)",
            (1 if abs_info.get("no_strong_route_available") else 0, str(abs_info.get("reason", ""))),
        )

    # -- route_taxonomy --------------------------------------------------------
    rt = policy_ir.get("route_taxonomy", {})
    if isinstance(rt, dict):
        conn.execute(
            """INSERT OR REPLACE INTO route_taxonomy
               (id, mode, lm_domain_pack_used, anchor_terms_json, route_families_json)
               VALUES (1, ?, ?, ?, ?)""",
            (
                rt.get("mode", ""),
                1 if rt.get("lm_domain_pack_used") else 0,
                _j(rt.get("task_anchor_terms", []) if isinstance(rt.get("task_anchor_terms"), list) else []),
                _j(rt.get("route_families", {}) if isinstance(rt.get("route_families"), dict) else {}),
            ),
        )

    # -- evidence_score_log ---------------------------------------------------
    scored_at = policy_ir.get("scored_at", "")
    for es in (ev_scores or []):
        if not isinstance(es, dict):
            continue
        evidence_id = str(es.get("evidence_id", es.get("id", "")) or "")
        if evidence_id not in valid_evidence_ids:
            continue
        conn.execute(
            """INSERT INTO evidence_score_log
               (evidence_id, family, score, selected, rank, reasons_json, scored_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                evidence_id,
                es.get("family", es.get("route_family", "")),
                es.get("score", es.get("total_score", es.get("norm_score", 0.0))),
                1 if es.get("selected") else 0,
                es.get("rank", es.get("index", 0)),
                _j(es.get("reasons", []) if isinstance(es.get("reasons"), list) else []),
                scored_at,
            ),
        )

    # -- ev_scores meta -------------------------------------------------------
    if ev_scores:
        selected_count = sum(1 for s in ev_scores if isinstance(s, dict) and s.get("selected"))
        total_count = len(ev_scores)
        family_score_stats: dict[str, list[float]] = {}
        for es in ev_scores:
            if not isinstance(es, dict):
                continue
            fam = es.get("family", es.get("route_family", "unknown"))
            score = es.get("score", es.get("total_score", es.get("norm_score", 0.0)))
            family_score_stats.setdefault(fam, []).append(score)
        conn.execute(
            "INSERT OR REPLACE INTO _meta(key, value) VALUES (?, ?)",
            ("ev_scores_total", str(total_count)),
        )
        conn.execute(
            "INSERT OR REPLACE INTO _meta(key, value) VALUES (?, ?)",
            ("ev_scores_selected", str(selected_count)),
        )
        conn.execute(
            "INSERT OR REPLACE INTO _meta(key, value) VALUES (?, ?)",
            ("ev_scores_family_stats", _j(family_score_stats)),
        )

    # -- outcome_calibration (outcome memory feedback) ------------------------
    outcome_memory = policy_ir.get("outcome_memory", {})
    if isinstance(outcome_memory, dict) and outcome_memory.get("records"):
        for record in outcome_memory.get("records", []):
            if not isinstance(record, dict):
                continue
            raw_route_id = str(record.get("route_id") or "")
            route_id = raw_route_id if raw_route_id in valid_route_ids else family_route_ids.get(raw_route_id, "")
            if not route_id:
                continue
            conn.execute(
                """INSERT INTO outcome_calibration
                   (route_id, predicted_score, actual_success, mechanism, reliability, feedback_json)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    route_id,
                    record.get("predicted_score", record.get("score", 0.0)),
                    record.get("actual_success", record.get("success", 0.0)),
                    record.get("mechanism", ""),
                    record.get("reliability", record.get("mechanism_reliability", 0.5)),
                    _j(record),
                ),
            )
        # aggregate calibration stats
        conn.execute(
            "INSERT OR REPLACE INTO _meta(key, value) VALUES (?, ?)",
            ("outcome_memory_count", str(len(outcome_memory.get("records", [])))),
        )
        conn.execute(
            "INSERT OR REPLACE INTO _meta(key, value) VALUES (?, ?)",
            ("outcome_memory_summary", outcome_memory.get("summary", "")),
        )

    conn.commit()
    _print_summary(conn, db_path)
    conn.close()


def _join_evidence(evidence: list) -> str:
    """Flatten evidence items (which may be str or dict) into a single string."""
    parts: list[str] = []
    for item in evidence if isinstance(evidence, list) else [evidence]:
        if isinstance(item, str):
            parts.append(item)
        elif isinstance(item, dict):
            # Try common dict keys for evidence text
            text = item.get("text") or item.get("description") or item.get("summary") or json.dumps(item)
            parts.append(str(text))
        else:
            parts.append(str(item))
    return "\n".join(parts)


def _cls_priority(value: str | float) -> str:
    """Classify route priority label."""
    if isinstance(value, (int, float)):
        if value >= 0.8:
            return "high"
        if value >= 0.4:
            return "medium"
        return "low"
    v = str(value).lower()
    for label in ("high", "medium", "low"):
        if label in v:
            return label
    return "medium"


def binding_repair_actions(failures: list[str], warnings: list[str]) -> list[dict[str, str]]:
    actions: list[dict[str, str]] = []

    def add(action: str, reason: str, target: str) -> None:
        row = {"action": action, "reason": reason, "target": target}
        if row not in actions:
            actions.append(row)

    for failure in failures:
        lowered = failure.lower()
        if "no route evidence-mechanism bindings" in lowered:
            add("rebuild_route_evidence_mechanism_binding", failure, "route_evidence_mechanism_bindings.json")
        elif "binding_status" in lowered:
            add("repair_binding_status_or_rebuild_binding", failure, "route_evidence_mechanism_bindings.status")
        elif "missing evidence mechanisms" in lowered:
            add("derive_evidence_mechanisms_from_mechanism_card", failure, "evidence_mechanism_cards.mechanisms")
        else:
            add("inspect_binding_failure", failure, "route_evidence_mechanism_bindings")
    for warning in warnings:
        lowered = warning.lower()
        if "task_specific" in lowered:
            add("replace_keyword_overlap_with_transferable_mechanism_or_demote", warning, "evidence_mechanism_cards.mechanisms")
        elif "no matched route mechanisms" in lowered:
            add("align_route_and_evidence_mechanisms", warning, "matched_route_mechanisms")
        else:
            add("inspect_binding_warning", warning, "route_evidence_mechanism_bindings")
    return actions


def _print_summary(conn: sqlite3.Connection, db_path: Path) -> None:
    c = conn.cursor()
    print(f"\nEKB built: {db_path}")
    for table in (
        "evidence_cards", "evidence_mechanism_cards", "route_evidence_mechanism_bindings",
        "operational_first_patch",
        "route_clusters", "mechanism_evidence",
        "pivot_rules", "failure_modes", "claim_boundaries",
        "avoid_list", "task_profile", "review_actions",
        "evidence_score_log", "outcome_calibration",
    ):
        count = _row_count(c, table)
        print(f"  {table}: {count} row(s)")


# ---------------------------------------------------------------------------
# Query API  (lightweight — no external deps, usable by downstream agent)
# ---------------------------------------------------------------------------

class EKB:
    """Read-only query interface to an EGAB Knowledge Base."""

    def __init__(self, db_path: str | Path):
        self._conn = sqlite3.connect(str(db_path))
        self._conn.row_factory = sqlite3.Row

    # -- evidence ------------------------------------------------------------

    def search_evidence(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        """Full-text-like search across evidence summaries and titles."""
        pattern = f"%{query}%"
        rows = self._conn.execute(
            """SELECT evidence_id, evidence_type, source, title, summary, url
               FROM evidence_cards
               WHERE summary LIKE ? OR title LIKE ?
               ORDER BY evidence_id LIMIT ?""",
            (pattern, pattern, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_evidence_by_id(self, evidence_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM evidence_cards WHERE evidence_id = ?", (evidence_id,)
        ).fetchone()
        return dict(row) if row else None

    def evidence_by_type(self, evidence_type: str) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT evidence_id, source, title, summary FROM evidence_cards WHERE evidence_type = ?",
            (evidence_type,),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_evidence_mechanism_card(self, evidence_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM evidence_mechanism_cards WHERE evidence_id = ?", (evidence_id,)
        ).fetchone()
        if not row:
            return None
        result = dict(row)
        for key in ["route_families_json", "mechanisms_json", "applicability_conditions_json", "failure_conditions_json"]:
            try:
                result[key] = json.loads(result[key])
            except (json.JSONDecodeError, TypeError):
                result[key] = []
        return result

    def list_evidence_mechanism_cards(self, mechanism: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        if mechanism:
            rows = self._conn.execute(
                """SELECT evidence_id, evidence_type, source, title, route_families_json,
                          mechanisms_json, metric_hypothesis, edit_surface_hint,
                          failure_conditions_json, claim_boundary
                   FROM evidence_mechanism_cards
                   WHERE mechanisms_json LIKE ?
                   ORDER BY evidence_id LIMIT ?""",
                (f"%{mechanism}%", limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                """SELECT evidence_id, evidence_type, source, title, route_families_json,
                          mechanisms_json, metric_hypothesis, edit_surface_hint,
                          failure_conditions_json, claim_boundary
                   FROM evidence_mechanism_cards
                   ORDER BY evidence_id LIMIT ?""",
                (limit,),
            ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            result = dict(row)
            for key in ["route_families_json", "mechanisms_json", "failure_conditions_json"]:
                try:
                    result[key] = json.loads(result[key])
                except (json.JSONDecodeError, TypeError):
                    result[key] = []
            results.append(result)
        return results

    # -- routes --------------------------------------------------------------

    def get_route_candidates(
        self, family: str | None = None, min_score: float = 0.0, limit: int = 20
    ) -> list[dict[str, Any]]:
        """Get route clusters, optionally filtered by family."""
        if family:
            rows = self._conn.execute(
                """SELECT route_id, family, label, rank, score, description, priority
                   FROM route_clusters
                   WHERE family = ? AND score >= ?
                   ORDER BY rank ASC, score DESC LIMIT ?""",
                (family, min_score, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                """SELECT route_id, family, label, rank, score, description, priority
                   FROM route_clusters
                   WHERE score >= ?
                   ORDER BY rank ASC, score DESC LIMIT ?""",
                (min_score, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_route_evidence(self, route_id: str) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT mechanism, support_level, evidence_text FROM mechanism_evidence WHERE route_id = ?",
            (route_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_route_evidence_mechanism_bindings(self, route_id: str) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """SELECT route_id, family, evidence_id, route_mechanisms_json,
                      evidence_mechanisms_json, matched_mechanisms_json,
                      metric_hypothesis, failure_conditions_json, binding_status
               FROM route_evidence_mechanism_bindings
               WHERE route_id = ?
               ORDER BY evidence_id""",
            (route_id,),
        ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            result = dict(row)
            for key in ["route_mechanisms_json", "evidence_mechanisms_json", "matched_mechanisms_json", "failure_conditions_json"]:
                try:
                    result[key] = json.loads(result[key])
                except (json.JSONDecodeError, TypeError):
                    result[key] = []
            results.append(result)
        return results

    def get_route_binding_quality(self, route_id: str) -> dict[str, Any]:
        rows = self.get_route_evidence_mechanism_bindings(route_id)
        if not rows:
            return {
                "route_id": route_id,
                "status": "failed",
                "score": 0.0,
                "evidence_link_count": 0,
                "matched_link_count": 0,
                "failures": ["no route evidence-mechanism bindings found"],
                "warnings": [],
                "repair_actions": binding_repair_actions(["no route evidence-mechanism bindings found"], []),
            }
        failures: list[str] = []
        warnings: list[str] = []
        scores: list[float] = []
        matched_count = 0
        for row in rows:
            evidence_id = str(row.get("evidence_id") or "").strip() or "<missing>"
            route_mechanisms = row.get("route_mechanisms_json") if isinstance(row.get("route_mechanisms_json"), list) else []
            evidence_mechanisms = row.get("evidence_mechanisms_json") if isinstance(row.get("evidence_mechanisms_json"), list) else []
            matched = row.get("matched_mechanisms_json") if isinstance(row.get("matched_mechanisms_json"), list) else []
            status = str(row.get("binding_status") or "")
            link_score = 1.0
            if status != "ok":
                failures.append(f"{evidence_id}: binding_status={status or 'missing'}")
                link_score -= 0.3
            if not evidence_mechanisms:
                failures.append(f"{evidence_id}: missing evidence mechanisms")
                link_score -= 0.4
            if evidence_mechanisms == ["task_specific_mechanism"]:
                warnings.append(f"{evidence_id}: task_specific mechanism only")
                link_score -= 0.25
            if route_mechanisms and route_mechanisms != ["task_specific_mechanism"] and not matched:
                warnings.append(f"{evidence_id}: no matched route mechanisms")
                link_score -= 0.25
            if matched:
                matched_count += 1
            scores.append(max(0.0, link_score))
        score = round(sum(scores) / len(scores), 3) if scores else 0.0
        status = "ok" if score >= 0.75 and not failures and not warnings else "failed" if failures else "weak"
        return {
            "route_id": route_id,
            "status": status,
            "score": score,
            "evidence_link_count": len(rows),
            "matched_link_count": matched_count,
            "failures": failures,
            "warnings": warnings,
            "repair_actions": binding_repair_actions(failures, warnings),
        }

    def get_operational_first_patch(self) -> dict[str, Any]:
        row = self._conn.execute(
            """SELECT route_family, route_label, supporting_evidence_ids_json,
                      expected_artifact_parts_json, prediction_fields_json,
                      prediction_unit, split_names_json, evidence_actions_json,
                      recipe_steps_json, scope_guard, claim_boundary, full_plan_json
               FROM operational_first_patch WHERE id = 1"""
        ).fetchone()
        if not row:
            return {}
        result = dict(row)
        for key in [
            "supporting_evidence_ids_json",
            "expected_artifact_parts_json",
            "prediction_fields_json",
            "split_names_json",
            "evidence_actions_json",
            "recipe_steps_json",
        ]:
            try:
                result[key] = json.loads(result[key])
            except (json.JSONDecodeError, TypeError):
                result[key] = []
        try:
            result["full_plan_json"] = json.loads(result["full_plan_json"])
        except (json.JSONDecodeError, TypeError):
            result["full_plan_json"] = {}
        return result

    def get_supporting_evidence(self, route_id: str) -> list[dict[str, Any]]:
        """Resolve evidence_ids → full evidence card for a route."""
        row = self._conn.execute(
            "SELECT evidence_ids_json FROM route_clusters WHERE route_id = ?", (route_id,)
        ).fetchone()
        if not row:
            return []
        try:
            ids = json.loads(row["evidence_ids_json"])
        except (json.JSONDecodeError, TypeError):
            return []
        placeholders = ",".join("?" for _ in ids)
        rows = self._conn.execute(
            f"SELECT evidence_id, title, summary, url FROM evidence_cards WHERE evidence_id IN ({placeholders})",
            ids,
        ).fetchall()
        return [dict(r) for r in rows]

    # -- failure modes -------------------------------------------------------

    def query_failure_modes(self, hint: str = "", limit: int = 10) -> list[dict[str, Any]]:
        if hint:
            pattern = f"%{hint}%"
            rows = self._conn.execute(
                """SELECT mode_id, description, detection_hint, suggested_action
                   FROM failure_modes
                   WHERE description LIKE ? OR detection_hint LIKE ?
                   LIMIT ?""",
                (pattern, pattern, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT mode_id, description FROM failure_modes LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    # -- pivot rules ---------------------------------------------------------

    def get_pivot_rules(self, route_id: str | None = None) -> list[dict[str, Any]]:
        if route_id:
            rows = self._conn.execute(
                "SELECT * FROM pivot_rules WHERE from_route_id = ? OR from_route_id IS NULL ORDER BY priority DESC",
                (route_id,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM pivot_rules ORDER BY priority DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    # -- claim boundaries ----------------------------------------------------

    def check_claim_boundary(self, constraint_hint: str = "") -> list[dict[str, Any]]:
        if constraint_hint:
            pattern = f"%{constraint_hint}%"
            rows = self._conn.execute(
                "SELECT boundary_id, constraint_text, scope FROM claim_boundaries WHERE constraint_text LIKE ?",
                (pattern,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT boundary_id, constraint_text, scope FROM claim_boundaries"
            ).fetchall()
        return [dict(r) for r in rows]

    # -- meta ----------------------------------------------------------------

    def is_abstaining(self) -> tuple[bool, str]:
        row = self._conn.execute("SELECT active, reason FROM abstention WHERE id = 1").fetchone()
        if not row:
            return False, ""
        return bool(row["active"]), row["reason"]

    def task_context(self) -> dict[str, str]:
        rows = self._conn.execute("SELECT key, value FROM task_profile").fetchall()
        return {r["key"]: r["value"] for r in rows}

    def review_info(self) -> dict[str, str]:
        rows = self._conn.execute("SELECT key, value FROM review_actions").fetchall()
        return {r["key"]: r["value"] for r in rows}

    def summary(self) -> dict[str, Any]:
        c = self._conn.cursor()
        return {
            "evidence_count": _row_count(c, "evidence_cards"),
            "evidence_mechanism_card_count": _row_count(c, "evidence_mechanism_cards"),
            "route_evidence_mechanism_binding_count": _row_count(c, "route_evidence_mechanism_bindings"),
            "operational_first_patch_count": _row_count(c, "operational_first_patch"),
            "route_count": _row_count(c, "route_clusters"),
            "failure_mode_count": _row_count(c, "failure_modes"),
            "pivot_rule_count": _row_count(c, "pivot_rules"),
            "claim_boundary_count": _row_count(c, "claim_boundaries"),
            "abstaining": self.is_abstaining()[0],
        }

    def close(self):
        self._conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def cmd_build(args: argparse.Namespace) -> int:
    task_root: Path = args.task_root
    policy_ir_path = task_root / "policy_ir.json"
    if not policy_ir_path.is_file():
        print(f"ERROR: {policy_ir_path} not found — run `egab policy-bundle` first.", file=sys.stderr)
        return 1

    policy_ir = json.loads(policy_ir_path.read_text(encoding="utf-8"))

    # try to load task_context (if available)
    task_ctx_path = task_root / "task_context.json"
    task_ctx: dict[str, Any] = {}
    if task_ctx_path.is_file():
        try:
            task_ctx = json.loads(task_ctx_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass

    out_path = args.output or (task_root / "ekb.db")
    build_ekb(out_path, policy_ir, task_ctx)
    return 0


def cmd_query(args: argparse.Namespace) -> int:
    db = EKB(args.db)
    try:
        if args.search_evidence:
            results = db.search_evidence(args.search_evidence)
            print(json.dumps(results, ensure_ascii=False, indent=2))

        elif args.routes:
            results = db.get_route_candidates(family=args.routes if args.routes != "__all__" else None)
            print(json.dumps(results, ensure_ascii=False, indent=2))

        elif args.route_evidence:
            results = db.get_route_evidence(args.route_evidence)
            print(json.dumps(results, ensure_ascii=False, indent=2))

        elif args.route_mechanisms:
            results = db.get_route_evidence_mechanism_bindings(args.route_mechanisms)
            print(json.dumps(results, ensure_ascii=False, indent=2))

        elif args.route_binding_quality:
            results = db.get_route_binding_quality(args.route_binding_quality)
            print(json.dumps(results, ensure_ascii=False, indent=2))

        elif args.evidence_mechanisms:
            if args.evidence_mechanisms == "__all__":
                results = db.list_evidence_mechanism_cards()
            else:
                card = db.get_evidence_mechanism_card(args.evidence_mechanisms)
                results = card if card is not None else []
            print(json.dumps(results, ensure_ascii=False, indent=2))

        elif args.failure_modes:
            results = db.query_failure_modes(hint=args.failure_modes if args.failure_modes != "__all__" else "")
            print(json.dumps(results, ensure_ascii=False, indent=2))

        elif args.pivot_rules:
            results = db.get_pivot_rules(route_id=args.pivot_rules if args.pivot_rules != "__all__" else None)
            print(json.dumps(results, ensure_ascii=False, indent=2))

        elif args.claim_boundaries:
            results = db.check_claim_boundary(constraint_hint=args.claim_boundaries if args.claim_boundaries != "__all__" else "")
            print(json.dumps(results, ensure_ascii=False, indent=2))

        else:
            print(json.dumps(db.summary(), ensure_ascii=False, indent=2))
    finally:
        db.close()
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    """Export all EKB tables as JSON for inspection / MCP transport."""
    db = EKB(args.db)
    try:
        tables = [
            "evidence_cards", "evidence_mechanism_cards", "route_evidence_mechanism_bindings",
            "route_clusters", "mechanism_evidence",
            "pivot_rules", "failure_modes", "claim_boundaries",
            "avoid_list", "task_profile", "review_actions",
        ]
        result: dict[str, list[dict[str, Any]]] = {}
        for table in tables:
            rows = db._conn.execute(f"SELECT * FROM {table}").fetchall()
            result[table] = [dict(r) for r in rows]

        # Add meta
        meta_rows = db._conn.execute("SELECT key, value FROM _meta").fetchall()
        result["_meta"] = {r["key"]: r["value"] for r in meta_rows}

        abst_row = db._conn.execute("SELECT active, reason FROM abstention WHERE id = 1").fetchone()
        if abst_row:
            result["abstention"] = {"active": bool(abst_row["active"]), "reason": abst_row["reason"]}

        rt_row = db._conn.execute("SELECT * FROM route_taxonomy WHERE id = 1").fetchone()
        if rt_row:
            result["route_taxonomy"] = {
                "mode": rt_row["mode"],
                "lm_domain_pack_used": bool(rt_row["lm_domain_pack_used"]),
                "anchor_terms": json.loads(rt_row["anchor_terms_json"] or "[]"),
                "route_families": json.loads(rt_row["route_families_json"] or "{}"),
            }

        print(json.dumps(result, ensure_ascii=False, indent=2))
    finally:
        db.close()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="EGAB Knowledge Base (EKB) builder and query tool")
    sub = parser.add_subparsers(dest="command")

    # build
    p_build = sub.add_parser("build", help="Build ekb.db from compiler artifacts")
    p_build.add_argument("task_root", type=Path)
    p_build.add_argument("--output", "-o", type=Path, help="Output db path (default: <task_root>/ekb.db)")

    # query
    p_query = sub.add_parser("query", help="Query an existing ekb.db")
    p_query.add_argument("db", type=Path)
    p_query.add_argument("--search-evidence", type=str, metavar="TERM")
    p_query.add_argument("--routes", type=str, metavar="FAMILY", const="__all__", nargs="?")
    p_query.add_argument("--route-evidence", type=str, metavar="ROUTE_ID")
    p_query.add_argument("--route-mechanisms", type=str, metavar="ROUTE_ID")
    p_query.add_argument("--route-binding-quality", type=str, metavar="ROUTE_ID")
    p_query.add_argument("--evidence-mechanisms", type=str, metavar="EVIDENCE_ID", const="__all__", nargs="?")
    p_query.add_argument("--failure-modes", type=str, metavar="HINT", const="__all__", nargs="?")
    p_query.add_argument("--pivot-rules", type=str, metavar="ROUTE_ID", const="__all__", nargs="?")
    p_query.add_argument("--claim-boundaries", type=str, metavar="HINT", const="__all__", nargs="?")

    # export
    p_export = sub.add_parser("export", help="Export ekb.db as JSON")
    p_export.add_argument("db", type=Path)

    args = parser.parse_args()
    if args.command == "build":
        return cmd_build(args)
    elif args.command == "query":
        return cmd_query(args)
    elif args.command == "export":
        return cmd_export(args)
    else:
        parser.print_help()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
