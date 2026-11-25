"""Report a tool outcome using an explicitly declared success field."""

import re


_FAILURE_CONTRACT = re.compile(
    r"\btrue if\b[^.]{0,80}\bsuccessful\b[^.]{0,20}\bfalse (?:if failed|otherwise)\b",
    re.IGNORECASE,
)


def declared_negative_outcome(values, fields):
    """Return an unambiguous unsuccessful field from a public response schema."""
    if not isinstance(values, dict):
        return None
    failed = [
        name for name, schema in fields.items()
        if values.get(name) is False and schema.get("type") in {"bool", "boolean"}
        and _FAILURE_CONTRACT.search(schema.get("description", ""))
    ]
    if len(failed) == 1:
        return failed[0]
    return None


def outcome_note(operation, reference, field):
    return (
        f"[EGAB] {reference} returned `{field} = false` for `{operation}`. "
        "The response contract defines this as an unsuccessful outcome. "
        "Use that receipt to check the prerequisite if the operation is still needed."
    )
