"""Evidence delivery works without importing a benchmark or its runner."""

from copy import deepcopy
import json

import pytest

from scripts.collaboration_evidence import (
    EVIDENCE_SLOT, cited_sources, evidence_context, evidence_slot,
    historical_sources, receipt_marker,
)
from scripts.experience_memory import ExperienceBank


def schema_receipt():
    return {
        "evidence_id": "Q0:O1", "question_index": 0,
        "action": {"action": "QUERY", "content": "PRAGMA table_info(events)"},
        "observation": ("Query result:\n\ncid | name | type | notnull | dflt_value | pk\n"
                        "----+------+------+---------+------------+---\n"
                        "0 | event_id | INTEGER | 0 | NULL | 0"),
    }


def decode_slot(messages):
    message = next(item for item in messages if item["content"].startswith(EVIDENCE_SLOT))
    return json.loads(message["content"][len(EVIDENCE_SLOT):])


def test_bank_to_delivery_preserves_stale_source_and_verification():
    bank = ExperienceBank()
    bank.observe_receipts([schema_receipt()], question_index=0, stage="before")
    snapshot = bank.snapshot("Inspect events schema", stage="after")
    before = deepcopy(snapshot)
    registered = historical_sources(snapshot)
    selected = cited_sources({"progress": {"evidence_ids": ["M1", "M1"]}}, registered)
    assert snapshot == before
    assert set(selected) == {"M1", "Q0:O1"}
    assert selected["M1"]["evidence_ids"] == ["Q0:O1"]
    assert "evidence" not in selected["M1"]
    assert selected["M1"]["claim"] == snapshot["stale_facts"][0]["claim"]
    assert all(item["status"] == "stale" and item["stage"] == "before"
               and item["semantically_verified"] is False for item in selected.values())
    assert selected["Q0:O1"]["schema"]["columns"][0]["name"] == "event_id"
    encoded = evidence_slot(selected, [])
    assert encoded.count("event_id") == 1
    selected["Q0:O1"]["schema"]["columns"][0]["name"] = "changed"
    assert registered["Q0:O1"]["schema"]["columns"][0]["name"] == "event_id"


def test_current_body_moves_to_bounded_readback_only_after_exchange_is_omitted():
    sources = {"O1": {"evidence_id": "O1", "source": "main_observation",
                       "truncated": True, "excerpt": "bounded public readback"}}
    receipts = [{"evidence_id": "Q1:O1", "stage": "current", "outcome": "success"}]
    original = "original public result " * 250
    messages = [
        {"role": "system", "content": "format"},
        {"role": "user", "content": "goal"},
        {"role": "user", "content": evidence_slot(sources, receipts)},
        {"role": "assistant", "content": "SELECT public"},
        {"role": "user", "content": original + receipt_marker("O1", "Q1:O1")},
        {"role": "assistant", "content": "SELECT recent"},
        {"role": "user", "content": "recent public receipt"},
    ]
    before = deepcopy(messages)
    full, omitted, fallback = evidence_context(messages, 3, 20000, sources, receipts, 2)
    assert omitted == 0 and fallback == []
    assert decode_slot(full)["O1"]["body_in"] == receipt_marker("O1", "Q1:O1")
    assert decode_slot(full)["O1"]["truncated"] is False
    assert "bounded public readback" not in json.dumps(full)
    bounded, omitted, fallback = evidence_context(messages, 3, 800, sources, receipts, 2)
    assert omitted > 0 and fallback == ["O1"]
    assert decode_slot(bounded)["O1"]["excerpt"] == "bounded public readback"
    assert decode_slot(bounded)["O1"]["truncated"] is True
    assert "original public result" not in json.dumps(bounded)
    assert len(json.dumps(bounded, ensure_ascii=False)) <= 800
    assert messages == before


def test_unknown_delivered_source_has_an_explicit_error():
    with pytest.raises(ValueError, match="no public body: Q0:O99"):
        cited_sources({"progress": {"evidence_ids": ["Q0:O99"]}}, {})


def test_complete_historical_body_cannot_be_silently_truncated_to_fit():
    sources = {"Q0:O1": {"evidence_id": "Q0:O1", "source": "historical_experience",
                          "public_text": "complete public source " * 100}}
    messages = [{"role": "system", "content": "format"},
                {"role": "user", "content": evidence_slot(sources, [])}]
    before = deepcopy(messages)
    with pytest.raises(ValueError, match="context budget"):
        evidence_context(messages, 2, 500, sources, [], 1)
    assert messages == before
