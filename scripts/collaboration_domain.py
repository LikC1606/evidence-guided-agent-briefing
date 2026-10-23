"""Internal interpretation of public receipts for existing EGAB callers.

Database extraction is deliberately narrow. Other environments retain their
public action/observation JSON without treating SQLite rules as general learning.
The session owns receipt identities and storage; adapters interpret that data.
"""

from __future__ import annotations

from copy import deepcopy
import json

from .database_evidence import annotate_receipt
from .experience_memory import ExperienceBank


def _query_json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def _bounded_query_value(value, limit):
    encoded = _query_json(value)
    return value if len(encoded) <= limit else {"truncated": True, "excerpt": encoded[:limit]}


class DatabaseEvidenceAdapter:
    """Keep SQLite interpretation and its run-local experience together."""

    domain = "database"
    automatic_extraction_supported = True

    def __init__(self, *, experience, config, bank=None):
        self.experience_enabled = experience
        self.config = config
        self.bank = bank if experience else None

    def start(self, stage):
        if self.experience_enabled:
            if self.bank is None or not self.config.retain_experience:
                self.bank = ExperienceBank(self.config.memory_max_facts, self.config.memory_max_chars)
            self.bank.advance_stage(stage)

    def annotate(self, action, observation):
        return annotate_receipt(action, observation)

    def snapshot(self, query, stage):
        return self.bank.snapshot(query, stage) if self.bank is not None else {}

    def prepare_experience(self, task, question, candidate, receipts, stage):
        """Retrieve from public request fields without exposing query assembly."""
        if self.bank is None:
            return {}
        recent = [{"action": item["action"], "observation": item["observation"]}
                  for item in receipts[-3:]]
        query = _query_json({
            "question": question[:4000], "candidate": _bounded_query_value(candidate, 2000),
            "recent_observations": _bounded_query_value(recent, 5000), "task": task[:4000],
        })
        return self.snapshot(query, stage)

    @property
    def retrieval_diagnostics(self):
        """Detached accounting for the most recent retrieval, outside its budget."""
        return self.bank.retrieval_diagnostics if self.bank is not None else {}

    def observe_receipts(self, receipts, *, question_index, stage):
        if self.bank is None:
            return None
        # Arbitrary JSON still belongs to the session registry. Only the actual
        # database input shapes are candidates for narrow automatic extraction.
        database_receipts = [receipt for receipt in receipts
                             if isinstance(receipt.get("action"), dict)
                             and isinstance(receipt.get("observation"), str)]
        return self.bank.observe_receipts(database_receipts, question_index=question_index, stage=stage)


class GenericEvidenceAdapter:
    """Preserve public JSON without claiming unsupported automatic learning."""

    domain = "generic"
    automatic_extraction_supported = False
    bank = None

    def __init__(self, *, experience, config, bank=None):
        self.experience_enabled = experience

    def start(self, stage):
        pass

    def annotate(self, action, observation):
        # These detached values fit the same receipt merge used for database
        # annotations. Do not infer a domain, success or terminal state from text.
        return {"action": deepcopy(action), "observation": deepcopy(observation)}

    def snapshot(self, query, stage):
        return {"stage": stage, "facts": [], "stale_facts": [],
                "automatic_extraction_supported": False,
                "experience_enabled": self.experience_enabled}

    def prepare_experience(self, task, question, candidate, receipts, stage):
        return self.snapshot("", stage)

    @property
    def retrieval_diagnostics(self):
        return {}

    def observe_receipts(self, receipts, *, question_index, stage):
        return {"added_count": 0, "rejected_count": 0, "errors": [],
                "automatic_extraction_supported": False,
                "experience_enabled": self.experience_enabled}


def make_evidence_adapter(environment_id, experience, config, bank=None):
    """Select only existing domains; never guess from SQL-like task content.

    ``collaboration-v1`` plus experience preserves the original Python/stdio
    SQLite behavior. A different explicit environment gets generic evidence.
    """
    database = environment_id == "clbench-database" or (
        environment_id == "collaboration-v1" and experience)
    adapter = DatabaseEvidenceAdapter if database else GenericEvidenceAdapter
    return adapter(experience=experience, config=config, bank=bank)
