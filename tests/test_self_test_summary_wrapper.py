#!/usr/bin/env python3

from __future__ import annotations

from scripts.run_self_test_with_summary import render_summary_line


def test_render_summary_line_lists_failed_checks() -> None:
    payload = {
        "status": "failed",
        "summary": {
            "total": 10,
            "passed": 8,
            "failed": 2,
            "failed_checks": ["doc_links", "release_safety"],
        },
    }

    assert render_summary_line(payload) == (
        "EGAB self-test summary: passed=8/10 failed=2 failed_checks=doc_links,release_safety"
    )


def test_render_summary_line_handles_missing_summary() -> None:
    assert render_summary_line({"status": "failed"}) == (
        "EGAB self-test summary: passed=?/? failed=? failed_checks=none"
    )
