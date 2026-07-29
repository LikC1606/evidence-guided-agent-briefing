from __future__ import annotations

from scripts.open_prior_policy import validate_open_policy_trace


def packet(*, control: bool) -> dict[str, object]:
    claims: list[dict[str, object]] = []
    if not control:
        claims.append(
            {
                "claim_id": "C001",
                "source_locators": [
                    {
                        "source_id": "S001",
                        "evidence_id": "E001",
                        "path": "sources/S001/parsed.md",
                        "locator": "characters 0:10",
                    }
                ],
            }
        )
    return {"control": control, "claims": claims}


def trace(*, arm: str, prior_available: bool) -> dict[str, object]:
    return {
        "contract_version": "egab.open_prior_policy_trace.v1",
        "task_id": "fixture-task",
        "round": 1,
        "arm": arm,
        "proposal_space": "open",
        "prior_available": prior_available,
        "prior_read": prior_available,
        "decision": "adopted" if prior_available else "independent_route",
        "claim_ids_used": ["C001"] if prior_available else [],
        "evidence_ids_used": ["E001"] if prior_available else [],
        "deviation_reason": None,
    }


def test_treatment_trace_describes_open_generation_without_candidate_fields() -> None:
    payload = trace(arm="STATIC_EGAB", prior_available=True)

    assert validate_open_policy_trace(
        payload,
        packet=packet(control=False),
        task_id="fixture-task",
        round_index=1,
        arm="STATIC_EGAB",
    ) == []
    assert not any("candidate" in key or "selection" in key for key in payload)


def test_native_trace_cannot_claim_prior_use() -> None:
    payload = trace(arm="NATIVE", prior_available=False)
    payload["prior_read"] = True

    errors = validate_open_policy_trace(
        payload,
        packet=packet(control=True),
        task_id="fixture-task",
        round_index=1,
        arm="NATIVE",
    )

    assert "control arm cannot read or use a prior" in errors


def test_trace_rejects_claims_not_in_the_mounted_packet() -> None:
    payload = trace(arm="STATIC_EGAB", prior_available=True)
    payload["claim_ids_used"] = ["C999"]

    errors = validate_open_policy_trace(
        payload,
        packet=packet(control=False),
        task_id="fixture-task",
        round_index=1,
        arm="STATIC_EGAB",
    )

    assert "trace claim IDs must come from the mounted packet" in errors
