import json
from pathlib import Path

from scripts.discover_task_prior_sources import (
    audit_retrieval_coverage,
    discover_candidates,
    production_provider_searchers,
    write_discovery_artifacts,
)
from scripts.run_search_plan import github_query
from scripts.select_task_prior_sources import (
    audit_selection_decisions,
    normalize_selection,
)


def query_plan() -> dict[str, object]:
    buckets = ["benchmark", "baseline", "method", "implementation", "failure", "recent"]
    return {
        "contract_version": "egab.task_prior_queries.v1",
        "queries": [
            {
                "query_id": f"Q{index}",
                "bucket": bucket,
                "query": f"fixed benchmark {bucket}",
                "success_signal": f"Find {bucket}",
            }
            for index, bucket in enumerate(buckets, start=1)
        ],
    }


def test_discovery_assigns_stable_ids_and_writes_all_query_attempts(tmp_path: Path) -> None:
    def fake_provider(query: dict[str, str]) -> list[dict[str, object]]:
        return [
            {
                "provider": "fixture",
                "provider_rank": 1,
                "title": f"Result for {query['query_id']}",
                "url": f"https://example.org/{query['query_id']}",
                "pdf_url": "",
                "source_type": "scholarly",
            }
        ]

    candidates, log = discover_candidates(
        query_plan(),
        provider_searchers={"fixture": fake_provider},
        max_candidates=30,
    )
    assert [row["candidate_id"] for row in candidates] == [
        f"C{index:03d}" for index in range(1, 7)
    ]
    assert [row["query_id"] for row in log] == [f"Q{index}" for index in range(1, 7)]
    assert all(row["status"] == "ok" for row in log)

    write_discovery_artifacts(tmp_path, query_plan(), candidates, log)
    assert json.loads((tmp_path / "search" / "candidates.json").read_text(encoding="utf-8")) == candidates
    log_rows = [
        json.loads(line)
        for line in (tmp_path / "search" / "retrieval_log.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert log_rows == log


def test_discovery_deduplicates_doi_and_records_provider_failure() -> None:
    def first_provider(query: dict[str, str]) -> list[dict[str, object]]:
        return [
            {
                "provider_rank": 1,
                "title": "Shared paper",
                "doi": "10.1000/SHARED",
                "url": "https://first.example/shared",
                "pdf_url": "",
                "source_type": "scholarly",
            }
        ]

    def second_provider(query: dict[str, str]) -> list[dict[str, object]]:
        if query["query_id"] == "Q2":
            raise TimeoutError("fixture timeout")
        return [
            {
                "provider_rank": 1,
                "title": "Duplicate paper",
                "doi": "https://doi.org/10.1000/shared",
                "url": "https://second.example/shared",
                "pdf_url": "",
                "source_type": "scholarly",
            }
        ]

    candidates, log = discover_candidates(
        query_plan(),
        provider_searchers={"first": first_provider, "second": second_provider},
        max_candidates=30,
    )
    assert len(candidates) == 1
    assert candidates[0]["provider"] == "first"
    failed = [row for row in log if row["status"] == "failed"]
    assert len(failed) == 1
    assert failed[0] == {
        "query_id": "Q2",
        "provider": "second",
        "status": "failed",
        "result_count": 0,
        "error_class": "TimeoutError",
        "elapsed_seconds": failed[0]["elapsed_seconds"],
    }
    assert failed[0]["elapsed_seconds"] >= 0

    coverage = audit_retrieval_coverage(
        query_plan(),
        [{"query_id": f"Q{index}"} for index in range(1, 7)],
        log,
        expected_providers=["first", "second"],
    )
    assert coverage["status"] == "partial"
    assert coverage["usable_for_exploratory_prior"] is True
    assert coverage["confirmatory_ready"] is False
    assert coverage["failed_attempts"] == ["Q2:second"]


def test_retrieval_coverage_requires_a_candidate_for_every_query() -> None:
    plan = query_plan()
    candidates, log = discover_candidates(
        plan,
        provider_searchers={"empty": lambda query: []},
        max_candidates=30,
    )

    coverage = audit_retrieval_coverage(
        plan,
        candidates,
        log,
        expected_providers=["empty"],
    )

    assert coverage["status"] == "failed"
    assert coverage["usable_for_exploratory_prior"] is False
    assert coverage["queries_without_candidates"] == [
        "Q1",
        "Q2",
        "Q3",
        "Q4",
        "Q5",
        "Q6",
    ]


def test_discovery_candidate_cap_preserves_query_coverage() -> None:
    def crowded_provider(query: dict[str, str]) -> list[dict[str, object]]:
        return [
            {
                "provider_rank": rank,
                "title": f"{query['query_id']} result {rank}",
                "url": f"https://example.org/{query['query_id']}/{rank}",
                "pdf_url": "",
                "source_type": "scholarly",
            }
            for rank in range(1, 6)
        ]

    candidates, _ = discover_candidates(
        query_plan(),
        provider_searchers={"fixture": crowded_provider},
        max_candidates=6,
    )

    assert [row["query_id"] for row in candidates] == [f"Q{index}" for index in range(1, 7)]


def test_discovery_prefers_task_relevance_over_provider_rank() -> None:
    plan = query_plan()
    for row in plan["queries"]:
        row["query"] = f"metallic glass {row['bucket']}"
        row["success_signal"] = f"Find metallic glass {row['bucket']} evidence"

    def noisy_provider(query: dict[str, str]) -> list[dict[str, object]]:
        return [
            {
                "provider_rank": 1,
                "title": "Unrelated clinical record",
                "abstract": "No domain overlap.",
                "url": f"https://example.org/noise/{query['query_id']}",
                "pdf_url": "",
                "source_type": "scholarly",
                "retrieval_score": 30.0,
            },
            {
                "provider_rank": 2,
                "title": f"Metallic glass {query['bucket']} study",
                "abstract": f"A direct {query['bucket']} result.",
                "url": f"https://example.org/relevant/{query['query_id']}",
                "pdf_url": "https://example.org/relevant.pdf",
                "source_type": "scholarly",
                "retrieval_score": 20.0,
            },
        ]

    candidates, _ = discover_candidates(
        plan,
        provider_searchers={"fixture": noisy_provider},
        max_candidates=6,
    )

    assert all("relevant" in str(row["url"]) for row in candidates)
    assert all(float(row["task_relevance_score"]) > 0.0 for row in candidates)


def test_discovery_deduplication_keeps_the_open_arxiv_copy() -> None:
    plan = query_plan()

    def metadata_provider(query: dict[str, str]) -> list[dict[str, object]]:
        return [
            {
                "provider_rank": 1,
                "title": "Fixed benchmark method paper",
                "doi": "10.1000/example",
                "url": "https://doi.org/10.1000/example",
                "pdf_url": "",
                "source_type": "scholarly",
                "retrieval_score": 30.0,
            }
        ]

    def arxiv_provider(query: dict[str, str]) -> list[dict[str, object]]:
        return [
            {
                "provider_rank": 2,
                "title": "Fixed benchmark method paper",
                "doi": "10.1000/example",
                "url": "https://arxiv.org/abs/2401.00001",
                "pdf_url": "https://arxiv.org/pdf/2401.00001",
                "source_type": "scholarly",
                "retrieval_score": 20.0,
            }
        ]

    candidates, _ = discover_candidates(
        plan,
        provider_searchers={
            "metadata": metadata_provider,
            "arxiv": arxiv_provider,
        },
        max_candidates=30,
    )

    assert len(candidates) == 1
    assert candidates[0]["provider"] == "arxiv"
    assert candidates[0]["pdf_url"] == "https://arxiv.org/pdf/2401.00001"


def test_production_provider_mapping_reuses_all_existing_providers() -> None:
    assert list(production_provider_searchers(per_query=3, timeout=5, mailto="")) == [
        "openalex",
        "crossref",
        "arxiv",
        "semantic-scholar",
        "github",
    ]


def test_selection_audit_requires_one_reasoned_decision_per_candidate() -> None:
    candidates = [
        {"candidate_id": "C001"},
        {"candidate_id": "C002"},
    ]
    selected = [{"candidate_id": "C001"}]
    proposal = {
        "selected": selected,
        "decisions": [
            {
                "candidate_id": "C001",
                "decision": "retain",
                "reason": "Direct task evidence.",
            },
            {
                "candidate_id": "C002",
                "decision": "reject",
                "reason": "Different benchmark regime.",
            },
        ],
    }

    audit = audit_selection_decisions(candidates, proposal, selected)

    assert audit["status"] == "complete"
    assert audit["missing_candidate_ids"] == []


def test_selection_audit_marks_legacy_selected_only_output_incomplete() -> None:
    candidates = [{"candidate_id": "C001"}, {"candidate_id": "C002"}]

    audit = audit_selection_decisions(
        candidates,
        {"selected": [{"candidate_id": "C001"}]},
        [{"candidate_id": "C001"}],
    )

    assert audit["status"] == "incomplete"
    assert audit["missing_candidate_ids"] == ["C001", "C002"]


def test_github_query_preserves_exact_public_project_identifier() -> None:
    query = github_query("opt_for_pinns")

    assert query == "opt_for_pinns"
    assert "transformer" not in query.casefold()
    assert "language:" not in query.casefold()


def test_selection_is_bounded_and_inherits_candidate_metadata() -> None:
    candidates = [
        {
            "candidate_id": "C1",
            "source_type": "scholarly",
            "bucket": "benchmark",
            "provider": "openalex",
            "title": "Benchmark paper",
            "url": "https://example.org/p1",
            "pdf_url": "https://example.org/p1.pdf",
        },
        {
            "candidate_id": "C2",
            "source_type": "implementation",
            "bucket": "implementation",
            "provider": "github",
            "title": "example/repo",
            "url": "https://github.com/example/repo",
            "pdf_url": "",
        },
        {
            "candidate_id": "C3",
            "source_type": "scholarly",
            "bucket": "failure",
            "provider": "crossref",
            "title": "Failure paper",
            "url": "https://example.org/p3",
            "pdf_url": "https://example.org/p3.pdf",
        },
    ]
    proposal = {
        "selected": [
            {
                "candidate_id": "C1",
                "source_id": "S001",
                "acquisition_kind": "paper",
                "retain_reason": "benchmark",
                "include_paths": [],
                "url": "https://model-invented.invalid",
            },
            {
                "candidate_id": "C2",
                "source_id": "S002",
                "acquisition_kind": "repository",
                "retain_reason": "implementation",
                "include_paths": ["README.md", "src"],
            },
            {
                "candidate_id": "C3",
                "source_id": "S003",
                "acquisition_kind": "paper",
                "retain_reason": "failure",
                "include_paths": [],
            },
        ]
    }
    result = normalize_selection(candidates, proposal, max_sources=15)
    assert [row["source_id"] for row in result] == ["S001", "S002", "S003"]
    assert result[0]["url"] == "https://example.org/p1"
    assert result[0]["provider"] == "openalex"


def test_selection_does_not_replace_the_audited_candidate() -> None:
    candidates = [
        {
            "candidate_id": "C1",
            "source_type": "scholarly",
            "bucket": "method",
            "provider": "openalex",
            "title": "A Direct Method Paper",
            "url": "https://doi.org/10.1000/example",
            "pdf_url": "https://publisher.example/paper.pdf",
        },
        {
            "candidate_id": "C2",
            "source_type": "scholarly",
            "bucket": "method",
            "provider": "openalex",
            "title": "A direct method paper",
            "url": "https://arxiv.org/abs/2401.00001",
            "pdf_url": "https://arxiv.org/pdf/2401.00001",
        },
    ]
    proposal = {
        "selected": [
            {
                "candidate_id": "C1",
                "source_id": "S001",
                "acquisition_kind": "paper",
                "retain_reason": "direct method evidence",
                "include_paths": [],
            }
        ]
    }

    result = normalize_selection(candidates, proposal, max_sources=15)

    assert isinstance(result, list)
    assert result[0]["candidate_id"] == "C1"
    assert result[0]["pdf_url"] == "https://publisher.example/paper.pdf"
    assert result[0]["source_id"] == "S001"


def test_selection_rejects_unknown_candidate_and_duplicate_source_id() -> None:
    errors = normalize_selection(
        [
            {
                "candidate_id": "C1",
                "source_type": "scholarly",
                "bucket": "method",
                "url": "https://example.org",
                "pdf_url": "",
            }
        ],
        {
            "selected": [
                {
                    "candidate_id": "C1",
                    "source_id": "S001",
                    "acquisition_kind": "page",
                    "retain_reason": "one",
                    "include_paths": [],
                },
                {
                    "candidate_id": "C404",
                    "source_id": "S001",
                    "acquisition_kind": "page",
                    "retain_reason": "two",
                    "include_paths": [],
                },
            ]
        },
        max_sources=15,
    )
    assert errors == ["duplicate source_id: S001", "unknown candidate_id: C404"]


def test_selection_rejects_unsafe_include_path_and_bad_url_scheme() -> None:
    errors = normalize_selection(
        [
            {
                "candidate_id": "C1",
                "source_type": "implementation",
                "bucket": "implementation",
                "url": "ssh://private.example/repo",
                "pdf_url": "",
            }
        ],
        {
            "selected": [
                {
                    "candidate_id": "C1",
                    "source_id": "S001",
                    "acquisition_kind": "repository",
                    "retain_reason": "implementation",
                    "include_paths": ["../secret"],
                }
            ]
        },
        max_sources=15,
    )
    assert errors == [
        "invalid include_path for S001: ../secret",
        "unsupported URL scheme for C1: ssh",
    ]


def test_non_repository_include_paths_are_canonicalized_to_empty() -> None:
    result = normalize_selection(
        [
            {
                "candidate_id": "C1",
                "source_type": "scholarly",
                "bucket": "method",
                "url": "https://arxiv.org/abs/2004.02322",
                "pdf_url": "https://arxiv.org/pdf/2004.02322",
            }
        ],
        {
            "selected": [
                {
                    "candidate_id": "C1",
                    "source_id": "S001",
                    "acquisition_kind": "paper",
                    "retain_reason": "method evidence",
                    "include_paths": ["/"],
                }
            ]
        },
        max_sources=15,
    )

    assert not isinstance(result[0], str)
    assert result[0]["include_paths"] == []


def test_selection_rejects_raw_file_as_repository() -> None:
    errors = normalize_selection(
        [
            {
                "candidate_id": "C1",
                "source_type": "implementation",
                "bucket": "implementation",
                "url": "https://raw.githubusercontent.com/example/repo/main/solver.py",
                "pdf_url": "",
            }
        ],
        {
            "selected": [
                {
                    "candidate_id": "C1",
                    "source_id": "S001",
                    "acquisition_kind": "repository",
                    "retain_reason": "implementation",
                    "include_paths": ["solver.py"],
                }
            ]
        },
        max_sources=15,
    )

    assert errors == ["repository acquisition cannot use raw content URL for C1"]


def test_selection_rejects_source_id_that_can_escape_source_root() -> None:
    errors = normalize_selection(
        [
            {
                "candidate_id": "C1",
                "source_type": "scholarly",
                "bucket": "method",
                "url": "https://example.org/paper",
                "pdf_url": "",
            }
        ],
        {
            "selected": [
                {
                    "candidate_id": "C1",
                    "source_id": "../escape",
                    "acquisition_kind": "page",
                    "retain_reason": "method",
                    "include_paths": [],
                }
            ]
        },
        max_sources=15,
    )
    assert errors == ["invalid source_id: ../escape"]
