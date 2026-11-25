"""Point from a tool catalogue to an available search of source contents."""

import re


_SOURCE = re.compile(
    r"\b(?:follow|consult|use|apply|check|according to|based on)\s+"
    r"(?P<source>(?:the|our|your|their)\s+(?:[\w'-]+\s+){0,5}?"
    r"(?:polic(?:y|ies)|procedures?|handbook|manual|runbook|playbook|guidelines?|rubric|SOPs?))\b",
    re.IGNORECASE,
)

_ACTION = re.compile(
    r"(?:^|[.!?]\s+|\bthen\s+)(?P<action>"
    r"(?:update|send|notify|reschedule|post|create|record|flag|log|set|schedule|write)"
    r"\b[^\n]+?)(?=[.!?](?:\s|$)|\n|$)",
    re.IGNORECASE,
)


class SourceDiscoveryFeedback:
    """Track catalogue searches before the actor reaches workspace evidence."""

    def __init__(self, objective, lookups):
        self.source = match["source"] if (match := _SOURCE.search(objective)) else None
        self.lookups = tuple(lookups)
        self.first_search_ref = None
        self.first_search_turn = None
        self.done = False

    def observe_data_read(self):
        self.done = True

    def observe_search(self, *, turn, ref):
        if not self.source or not self.lookups or self.done:
            return None
        if self.first_search_turn is None:
            self.first_search_turn = turn
            self.first_search_ref = ref
        if turn == self.first_search_turn:
            return None
        self.done = True
        options = "\n".join(f"- {lookup}" for lookup in self.lookups)
        return (
            f"Receipts {self.first_search_ref} and {ref} searched tool documentation. "
            f'The task refers to "{self.source}". If you still need its rules, '
            f"these public interfaces search workspace data by name or text:\n{options}"
        )


class SourceActionFeedback:
    """Connect a populated source receipt with an outstanding requested operation."""

    def __init__(self, objective):
        match = _ACTION.search(objective)
        self.action = match["action"].strip() if match else None
        self.done = False

    def observe_effect(self):
        self.done = True

    def observe_records(self, *, ref, fields):
        if self.done or not self.action:
            return None
        fields = [field.strip() for field in fields[:6] if isinstance(field, str) and field.strip()]
        if not fields:
            return None
        self.done = True
        return (
            f"Receipt {ref} returned source records with fields {', '.join(fields)[:140]}. "
            f'The request also says "{self.action[:150]}". '
            "Check which returned fields support the targets and values for that operation "
            "and what evidence you still need."
        )
