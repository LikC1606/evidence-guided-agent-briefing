from pathlib import Path
import sys

import pytest

from scripts import benchmark_appworld_agent
from scripts.benchmark_appworld_agent import (
    can_reuse_page_review,
    cell_observation,
    commit_feedback,
    compile_page_projection,
    email_search_page,
    identity_check_event,
    missing_read_sources,
    named_read_sources,
    page_action_effect,
    pagination_evidence,
    read_page_prefix,
    search_scope_feedback,
    search_scope_queries,
)


def test_action_preview_changes_only_the_observation_given_the_same_evidence():
    observed = [{"id": 1, "state": "pending"}, {"id": 2, "state": "done"}]
    successor = [{"id": 3, "state": "pending"}]
    request_indices = []

    def read(index):
        request_indices.append(index)
        return successor

    select = compile_page_projection(
        "[item['id'] for item in rows if item['state'] == wanted]", {"wanted": "pending"},
    )
    new_rows, effect = page_action_effect(2, {0: observed}.get, read, select)
    assert request_indices == [1]
    assert new_rows == successor and len(observed) == 2
    result = {"observation": "same raw evidence", "page_action_previews": [
        effect | {"cursor": "p1", "endpoint": "app.list"},
    ]}
    evidence = cell_observation(result)
    with_change = cell_observation(result | {"show_page_action_effect": True})
    assert with_change.startswith(evidence)
    assert "observed prefix: [1]" in with_change
    assert "adding the new page: [1, 3]" in with_change
    assert "[1, 3]" not in evidence


def test_action_preview_does_not_probe_when_no_observed_prefix():
    def unexpected_read(_):
        pytest.fail("Preview issued a read without an observed prefix")

    with pytest.raises(ValueError, match="no observed prefix"):
        page_action_effect(2, {}.get, unexpected_read, compile_page_projection("len(rows)", {}))


@pytest.mark.parametrize("expression", [
    "rows.append({'id': 5})",
    "apis.supervisor.complete_task(answer=len(rows))",
])
def test_action_preview_cannot_mutate_records_or_call_apis(expression):
    with pytest.raises(ValueError):
        compile_page_projection(expression, {})


@pytest.mark.parametrize(
    ("mode", "flags", "expected"),
    [
        ("selective-page-receipts", [], (True, True)),
        ("selective-page-receipts", ["--no-reuse-supervisor-reads", "--no-reuse-rejected-writes"], (False, False)),
        ("selective-page-receipts", ["--search-scope-review", "receipts"], (True, False)),
        ("commit-page-check-receipt", ["--guided", "--review-on-page-gap"], (False, False)),
    ],
)
def test_receipt_preset_defaults_preserve_review_experiments(monkeypatch, tmp_path, mode, flags, expected):
    observed = []
    monkeypatch.setattr(benchmark_appworld_agent, "run", observed.append)
    monkeypatch.setattr(sys, "argv", [
        "benchmark_appworld_agent.py", "--root", str(tmp_path),
        "--prompt", str(tmp_path / "prompt.txt"), "--out", str(tmp_path / "run"),
        "--mode", mode, *flags,
    ])

    benchmark_appworld_agent.main()

    (args,) = observed
    assert (args.reuse_supervisor_reads, args.reuse_rejected_writes) == expected


def test_source_review_uses_the_documented_collections_and_successful_reads():
    scoped_read = {
        "method": "GET",
        "description": "Read this collection from the user's account.",
        "parameters": [{"name": "access_token", "required": True}, {"name": "page_index"}],
    }
    docs = {("music", name): scoped_read for name in (
        "show_song_library", "show_album_library", "show_playlist_library", "show_liked_albums",
    )}
    request = 'Report the tracks from my Music song, album and playlist libraries as "All liked albums".'
    sources = named_read_sources(request, docs)
    assert {source["endpoint"] for source in sources} == {
        "music.show_song_library", "music.show_album_library", "music.show_playlist_library",
    }
    fallback = {"app": "music", "api": "search_songs", "method": "get", "status": 200, "list_length": 5}
    library = fallback | {"api": "show_song_library"}
    failed = library | {"status": 401}
    assert missing_read_sources(sources, [failed, fallback], competing_reads=[fallback]) == sources
    assert not missing_read_sources(sources, [library, fallback], competing_reads=[fallback])
    assert [source["endpoint"] for source in missing_read_sources(
        sources, [library], proposed=[("music", "show_playlist_library")],
    )] == ["music.show_album_library"]


def test_search_scope_review_binds_the_full_scope_and_keeps_credentials_out_of_feedback():
    endpoint = ("spotify", "search_songs")
    docs = {endpoint: {"method": "GET", "parameters": [{"name": "query"}]}}
    page = {"app": endpoint[0], "api": endpoint[1], "path": "/spotify/songs/search",
            "scope": "a" * 10, "scope_digest": "a" * 64, "limit": 5}
    key = (*endpoint, page["path"], page["scope_digest"])
    bound_reads = {key: {"query": "original title", "access_token": "hidden credential"},
                   (*endpoint, page["path"], "a" * 63 + "b"): {"query": "another search"}}
    queries = search_scope_queries([page, page | {"path": "/another/path"}], bound_reads, docs)
    assert queries == [{"endpoint": "spotify.search_songs", "scope": "a" * 10,
                        "limit": 5, "query": "original title"}]
    instruction = search_scope_feedback("instruction", queries)
    receipt = search_scope_feedback("receipts", queries)
    assert instruction and receipt.startswith(instruction)
    assert "original title" not in instruction and "original title" in receipt
    assert "hidden credential" not in receipt
    assert search_scope_feedback("receipts", []) == ""


def test_identity_receipts_distinguish_exact_matches_across_query_pages():
    endpoint = {"app": "venmo", "api": "search_users"}
    cases = [
        ("first", "first@example.com", [{"email": "another@example.com"}]),
        ("second", "second@example.com", [{"email": "another@example.com"}]),
        ("second", "second@example.com", [{"email": "Second@Example.com"}]),
        ("third", "third@example.com", []),
        ("fourth", "A person's name", [{"email": "another@example.com"}]),
        ("fifth", "fifth@example.com", [{"no_email": "unknown schema"}]),
    ]
    pages = [email_search_page(endpoint | {"scope": scope}, query, items)
             for scope, query, items in cases]
    assert pages[-2:] == [None, None]
    result = {"complete": False, "remaining_apis": 795, "observation": "[]", "identity_searches": pages[:4]}
    advised = identity_check_event(result, set(), "instruction")
    with_receipts = identity_check_event(result, set(), "receipts")
    assert with_receipts["reports"] == [{
        "endpoint": "venmo.search_users", "query_scopes": 3,
        "scopes_with_candidates_and_no_exact_email": 1, "positions_in_first_call_order": [1],
    }]
    instruction_text = cell_observation(result | {"identity_check": advised})
    receipt_text = cell_observation(result | {"identity_check": with_receipts})
    assert instruction_text.startswith("Output:\n") and "Check identity" in instruction_text
    assert receipt_text.startswith(instruction_text + "\nObserved email matches")
    assert "@example.com" not in receipt_text
    assert identity_check_event(result, {"venmo.search_users"}, "receipts") is None
    assert identity_check_event(result | {"complete": True}, set(), "receipts") is None


def test_cursor_reuses_observed_rows_and_reads_through_the_empty_successor():
    observed = {0: [1, 2], 1: [3, 4]}
    reads = []

    def read(index):
        reads.append(index)
        return []

    assert read_page_prefix(2, 1, observed.get, read) == {
        "items": [1, 2, 3, 4], "complete": True, "next_page": None,
    }
    assert reads == [2]


def test_cursor_stops_at_a_gap_then_resumes_without_skipping_pages():
    observed = {0: [1, 2], 3: [7]}
    reads = []

    def read(index):
        reads.append(index)
        observed[index] = [index * 2 + 1, index * 2 + 2]
        return observed[index]

    assert read_page_prefix(2, 1, observed.get, read) == {
        "items": [1, 2, 3, 4], "complete": False, "next_page": 2,
    }
    assert read_page_prefix(2, 1, observed.get, read) == {
        "items": [1, 2, 3, 4, 5, 6, 7], "complete": True, "next_page": None,
    }
    assert reads == [1, 2]


def test_cursor_does_not_turn_an_exhausted_budget_or_api_error_into_a_short_page():
    observed = {0: [1, 2]}
    assert read_page_prefix(2, 1, observed.get, lambda _: None) == {
        "items": [1, 2], "complete": False, "next_page": 1,
    }
    with pytest.raises(RuntimeError, match="did not return a list"):
        read_page_prefix(2, 1, observed.get, lambda _: {"message": "read failed"})


def page(size, index=0, limit=5, scope="original", path="/phone/contacts"):
    return {
        "app": "phone", "api": "search_contacts", "path": path, "method": "get", "status": 200,
        "scope": scope, "page_index": index, "page_limit": limit, "list_length": size,
    }


def page_gaps(*receipts):
    docs = {
        ("phone", "search_contacts"): {
            "parameters": [{"name": "page_index", "default": 0}, {"name": "page_limit", "default": 5}],
        },
    }
    return [(record["limit"], record["unread_after_full_page"])
            for record in pagination_evidence(receipts, docs, merge_page_sizes=True)
            if record["unread_after_full_page"]]


def test_a_wider_read_covers_a_narrow_successor_but_leaves_its_own_gap():
    assert page_gaps(page(5), page(20, limit=20)) == [(20, [1])]
    assert page_gaps(page(5), page(6, limit=20)) == []
    assert page_gaps(page(5), page(6, limit=6)) == [(5, [1]), (6, [1])]


def test_a_wider_read_cannot_close_a_gap_from_another_query_or_world_state():
    assert page_gaps(page(5), page(6, limit=20, scope="other")) == [(5, [1])]
    assert page_gaps(page(5), page(6, limit=20, path="/phone/other")) == [(5, [1])]
    assert page_gaps(page(5), {"method": "post"}, page(6, limit=20)) == [(5, [1])]


def test_page_history_preserves_the_review_except_for_successor_indices():
    docs = {("phone", "search_contacts"): {
        "parameters": [{"name": "page_index", "default": 0}, {"name": "page_limit", "default": 5}],
    }}
    review = "write", "Message every matching contact.", "send_messages(matches)", [page(5)], docs
    receipt = commit_feedback("commit-page-check-receipt", *review)
    history = commit_feedback("commit-page-check-history", *review)
    assert '"last_pages": {"0": 5}' in history
    assert ', "unobserved_next_pages": [1]' in receipt
    assert history == receipt.replace(', "unobserved_next_pages": [1]', '')


def test_page_review_reuse_keeps_review_for_changed_evidence_or_failed_writes():
    docs = {
        ("phone", "search_contacts"): {
            "parameters": [{"name": "page_index", "default": 0}, {"name": "page_limit", "default": 5}],
        },
        ("phone", "send_text_message"): {"method": "POST"},
    }
    write = {"app": "phone", "api": "send_text_message", "method": "post", "status": 200}
    reviewed = pagination_evidence([page(5)], docs)
    new_gap = pagination_evidence([page(5, scope="new")], docs)
    submit = "apis.supervisor.complete_task()"
    assert can_reuse_page_review(submit, reviewed, reviewed, [write], docs)
    assert not can_reuse_page_review(submit, new_gap, reviewed, [write], docs)
    assert not can_reuse_page_review(submit, reviewed, reviewed, [write, page(5)], docs)
    assert not can_reuse_page_review(submit, reviewed, reviewed, [write, write | {"status": 422}], docs)
    assert not can_reuse_page_review(submit, reviewed, reviewed, [], docs)
    assert not can_reuse_page_review(
        "apis.supervisor.complete_task(answer=value)", reviewed, reviewed, [write], docs,
    )


def test_followup_audit_matches_exact_successful_reads_before_the_action(monkeypatch):
    analysis_dir = Path(__file__).resolve().parents[1] / "paper" / "analysis"
    monkeypatch.syspath_prepend(str(analysis_dir))
    from appworld_cross_model_results import read_before_action

    docs = {("phone", "search_contacts"): {
        "parameters": [{"name": "page_index", "default": 0}, {"name": "page_limit", "default": 5}],
    }}
    target = ("phone", "search_contacts", "/phone/contacts", "original", 1, 5)
    auth = {"app": "phone", "api": "login", "method": "post", "status": 200}
    write = {"app": "phone", "api": "send_text_message", "method": "post", "status": 400}
    reads = [
        auth, page(1, index=1, scope="different"), page(3, index=1, limit=10),
        page(2, index=1) | {"status": 404}, page(0, index=1),
        write, page(3, index=1),
    ]
    assert read_before_action([{"api_calls": reads}], {target}, benchmark_appworld_agent, docs) == (
        {target: 0}, "write", 4,
    )
