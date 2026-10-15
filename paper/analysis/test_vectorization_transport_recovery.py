"""Exercise continuation opening guards without opening an endpoint."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from paper.analysis import manage_vectorization_transport_recovery as recovery


def setup_records(root):
    search = root / "search"
    process = root / "recovery"
    control = root / "control"
    for p in [search, process, control]:
        p.mkdir()
    record = {"search_root": str(search), "parent_recovery_root": str(root / "parent"),
              "planned_proposals": 288, "effective_proposal_provider": {"wall_deadline_seconds": 480}}
    for p in [process / "recovery_record.json", search / "execution_amendment.json"]:
        p.write_text(json.dumps(record))
    (search / "search_complete.json").write_text(json.dumps({
        "execution_amendment": {"sha256": recovery.sha256_file(search / "execution_amendment.json")},
        "transport_failure_slot_count": 0,
    }))
    return search, process, control


def test_failed_process_and_missing_requests_cannot_open_endpoint(tmp_path):
    search, process, control = setup_records(tmp_path)
    exit_record = process / "process_exit.json"
    with patch.object(recovery, "verify_recovery"), patch.object(recovery, "finalize") as opening:
        exit_record.write_text('{"returncode": 1}')
        with pytest.raises(ValueError, match="continuation failed"):
            recovery.finish(process, tmp_path / "materialized", tmp_path / "endpoint", control)
        exit_record.write_text('{"returncode": 0}')
        with pytest.raises(AssertionError):
            recovery.finish(process, tmp_path / "materialized", tmp_path / "endpoint", control)
        opening.assert_not_called()
    assert not (control / "transport_denominator_audit.json").exists()


def test_full_denominator_is_bound_before_opening_and_extra_attempt_is_rejected(tmp_path):
    search, process, control = setup_records(tmp_path)
    (process / "process_exit.json").write_text('{"returncode": 0}')
    for index in range(288):
        root = search / "runs" / f"slot-{index:03d}"
        root.mkdir(parents=True)
        (root / "request.json").write_text('{}')
        (root / "round_result.json").write_text('{}')
        (root / "proposal_attempts.json").write_text('{"maximum_attempts":1,"attempts":[{}]}')

    def open_endpoint(*args):
        audit = recovery.read_json(control / "transport_denominator_audit.json")
        assert audit["request_count"] == audit["completed_slot_count"] == 288
        assert audit["endpoint_opened"] is False
        return {"status": "complete"}

    with patch.object(recovery, "verify_recovery"), patch.object(recovery, "finalize", side_effect=open_endpoint) as opening:
        assert recovery.finish(process, tmp_path / "materialized", tmp_path / "endpoint", control)["status"] == "complete"
        opening.assert_called_once()
        (search / "runs/slot-000/proposal_attempts.json").write_text('{"maximum_attempts":2,"attempts":[{},{}]}')
        with pytest.raises(AssertionError):
            recovery.finish(process, tmp_path / "materialized", tmp_path / "endpoint", control)
        opening.assert_called_once()
