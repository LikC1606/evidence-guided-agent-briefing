"""Advice policy accepts explicit chat citations and legacy progress citations."""

from copy import deepcopy

import pytest

from scripts.benchmark_database import DatabaseSession


def session(tmp_path):
    host = DatabaseSession(None, {"memory_max_facts": 48, "memory_max_chars": 8000},
                           "egab_no_experience", 0, tmp_path)
    host.current = {"question_index": 0}
    return host


def validate(host, arguments, sources):
    return host.validate_advice(arguments, task="", question="", sources=sources,
                                context={}, prior_replies=[])


@pytest.mark.parametrize("citation_field", ["sources", "progress"])
@pytest.mark.parametrize("historical", [False, True])
def test_explicit_citations_support_only_the_observed_category(tmp_path, citation_field, historical):
    host = session(tmp_path)
    identifier = "M1" if historical else "O1"
    source = {"source": "historical_experience", "stage": host.stage, "status": "current",
              "knowledge": [{"kind": "categorical_profile", "table": "inventory",
                             "column": "category", "values": ["Musical Instruments", "Tools"]}]}
    if historical:
        sources = {"M1": {"source": "historical_experience", "stage": host.stage,
                          "status": "current", "evidence_ids": ["Q0:O1"]}, "Q0:O1": source}
    else:
        sources = {"O1": {"source": "main_observation",
                          "action": {"action": "QUERY", "content": "SELECT DISTINCT category FROM inventory"},
                          "observation": "Query result:\n\ncategory\n---\nMusical Instruments\nTools"}}
    arguments = {"message": "'inventory' contains observed category musical instruments."}
    arguments[citation_field] = [identifier] if citation_field == "sources" else {"evidence_ids": [identifier]}
    assert validate(host, arguments, sources) is None

    uncited = {"message": arguments["message"], "sources": []}
    assert validate(host, uncited, sources)
    assert validate(host, {**arguments, "message": "'inventory' contains observed category electronics."}, sources)


@pytest.mark.parametrize("ineligible", [{"status": "stale"}, {"stage": "old-stage"}])
def test_chat_citations_do_not_restore_ineligible_historical_support(tmp_path, ineligible):
    host = session(tmp_path)
    source = {"source": "historical_experience", "stage": host.stage, "status": "current",
              "knowledge": [{"kind": "categorical_profile", "table": "inventory",
                             "column": "category", "values": ["Musical Instruments"]}],
              **ineligible}
    arguments = {"message": "'inventory' contains observed category musical instruments.", "sources": ["Q0:O1"]}
    assert validate(host, arguments, {"Q0:O1": source})


@pytest.mark.parametrize("ids", [["O2", "O1"], ["O1", "O2"]])
def test_chat_citation_order_preserves_later_schema_confirmation(tmp_path, ids):
    host = session(tmp_path)
    sources = {
        "O1": {"source": "main_observation",
               "action": {"action": "QUERY", "content": "SELECT verified_purchase FROM inventory"},
               "observation": "Query result:\nERROR: no such column: verified_purchase"},
        "O2": {"source": "main_observation",
               "action": {"action": "QUERY", "content": "PRAGMA table_info(inventory)"},
               "observation": "Query result:\ncid | name | type | notnull | dflt_value | pk\n----+------+------\n0 | verified_purchase | INTEGER | 0 | NULL | 0"},
    }
    arguments = {"message": "The inventory table has verified_purchase.", "sources": ids}
    before = deepcopy(sources)
    assert validate(host, arguments, sources) is None
    assert validate(host, {**arguments, "sources": ["O1"]}, sources)
    assert sources == before
