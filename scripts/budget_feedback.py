"""Offer a short advisory when the host is approaching an execution limit."""


def budget_note(remaining: int, limit: int, unit: str) -> str | None:
    if not 0 < remaining <= limit // 3:
        return None
    return (
        f"[EGAB] The host has {remaining} of {limit} {unit} left. "
        "Use the results already observed to identify the one remaining check "
        "most likely to change the outcome, or finish if they already support it."
    )
