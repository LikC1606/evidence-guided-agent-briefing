"""Compare failures on successive attempts using only observed tool receipts."""

from copy import deepcopy
from dataclasses import dataclass


@dataclass(frozen=True)
class _Attempt:
    tool: str
    arguments: dict
    failure: str
    turn: int
    ref: str


class RetryFeedback:
    """Keep one previous tool receipt and advise once per repeated failure."""

    def __init__(self):
        self.previous = None
        self.advised = set()

    def observe(self, tool: str, arguments: dict, *, failure: str | None,
                turn: int, ref: str) -> str | None:
        previous = self.previous
        failure = " ".join(failure.split()) if failure else ""
        self.previous = _Attempt(tool, deepcopy(arguments), failure, turn, ref) if failure else None
        signature = (tool, failure)
        if (not failure or previous is None or previous.turn >= turn
                or (previous.tool, previous.failure) != signature or signature in self.advised):
            return None

        changed = sorted(key for key in previous.arguments.keys() | arguments.keys()
                         if key not in previous.arguments or key not in arguments
                         or previous.arguments[key] != arguments[key])
        if not changed:
            return None

        self.advised.add(signature)
        fields = ", ".join(changed)[:100]
        return (f"Tool receipts {previous.ref} and {ref} returned the same error "
                f"after changes to {fields}: {failure[:180]}. "
                "Before another retry, consider checking a premise shared by both attempts "
                "against a tool result or the tool documentation.")
