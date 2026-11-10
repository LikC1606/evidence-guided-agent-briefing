"""EGAB cooperates with an existing main agent through a small session API."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict, dataclass, field
import json
import math
import re
import time
from typing import Any, Callable
from uuid import uuid4

from .agent import Agent, AgentConfig
from .agent_tools import Tool, workspace_tools
from .operation_memory import validate_bank
from .collaboration_domain import make_evidence_adapter
from .collaboration_information import public_tools
from .collaboration_reply import RESPOND as _RESPOND, ReplyContract
from .collaboration_legacy import LegacyConsultation, ObservationRequest
from .collaboration_evidence import bounded_source as _bounded_source, prepare_delivery, present_source, public_reply


_HISTORICAL_ID = re.compile(
    r"(?:M[1-9][0-9]*(?::Q(?:0|[1-9][0-9]*):O[1-9][0-9]*)?|Q(?:0|[1-9][0-9]*):O[1-9][0-9]*)"
)

def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def _bounded(value, limit):
    encoded = _json(value)
    return value if len(encoded) <= limit else {"truncated": True, "excerpt": encoded[:limit]}


def _text(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a nonempty string")
    return value


def _historical_sources(evidence):
    if evidence is None:
        return {}
    if not isinstance(evidence, dict):
        raise ValueError("historical_evidence must be a dictionary")
    sources = {}
    for source_id, fields in evidence.items():
        if not isinstance(source_id, str) or not _HISTORICAL_ID.fullmatch(source_id):
            raise ValueError("historical_evidence IDs must use historical M or Qn:Om namespaces, not current On IDs")
        if not isinstance(fields, dict):
            raise ValueError("historical_evidence values must be dictionaries of public fields")
        if "semantically_verified" in fields and type(fields["semantically_verified"]) is not bool:
            raise ValueError("historical_evidence semantically_verified must be a boolean")
        source = deepcopy(fields)
        # Only the host's mapping grants citation authority. A payload cannot
        # rename itself or impersonate a current task's execution receipt.
        source.update(evidence_id=source_id, source="historical_experience")
        source.setdefault("semantically_verified", False)
        sources[source_id] = source
    _json(sources)
    return sources


@dataclass(frozen=True)
class CollaborationConfig:
    max_steps: int = 6
    max_model_calls: int = 30
    timeout: float = 60.0
    max_history_chars: int = 24000
    max_requests: int | None = None
    memory_max_facts: int = 48
    memory_max_chars: int = 8000
    retain_experience: bool = True
    max_delivery_chars: int = 12000

    def __post_init__(self):
        if self.max_requests is not None and (type(self.max_requests) is not int or self.max_requests <= 0):
            raise ValueError("max_requests must be a positive integer or None")
        if type(self.retain_experience) is not bool:
            raise ValueError("retain_experience must be a boolean")
        if type(self.max_delivery_chars) is not int or self.max_delivery_chars < 2048:
            raise ValueError("max_delivery_chars must be an integer of at least 2048")
        if type(self.memory_max_facts) is not int or self.memory_max_facts <= 0:
            raise ValueError("memory_max_facts must be a positive integer")
        if type(self.memory_max_chars) is not int or self.memory_max_chars < 256:
            raise ValueError("memory_max_chars must be an integer of at least 256")
        for name in ("max_steps", "max_model_calls", "max_history_chars"):
            if type(getattr(self, name)) is not int or getattr(self, name) <= 0:
                raise ValueError(f"{name} must be a positive integer")
        if (isinstance(self.timeout, bool) or not isinstance(self.timeout, (int, float))
                or not math.isfinite(self.timeout) or self.timeout <= 0):
            raise ValueError("timeout must be positive and finite")


@dataclass
class CollaborationReply:
    reply_id: str
    kind: str
    message: str
    status: str
    cost: dict[str, Any]
    evidence: list[dict[str, Any]] = field(default_factory=list)
    in_reply_to: str | None = None
    progress: dict[str, Any] | None = None
    job_id: str | None = None
    request: ObservationRequest | None = None
    scope: str | None = None
    unknowns: list[str] = field(default_factory=list)
    delivered_evidence: list[dict[str, Any]] = field(default_factory=list)
    delivery: dict[str, Any] = field(default_factory=dict)
    sources: list[str] = field(default_factory=list)
    _legacy: bool = field(default=False, repr=False)

    def to_dict(self):
        return self.audit_dict() if self._legacy else public_reply(vars(self))

    def audit_dict(self):
        """Detailed accounting and compatibility data, for host diagnostics."""
        value = asdict(self)
        value.pop("_legacy")
        return value


class EGAB:
    """Create isolated, budgeted collaboration sessions for existing agents.

    Only list/read tools are exposed when a knowledge directory is supplied.
    Custom tools are explicit capabilities supplied by the caller; the main
    agent's environment tools are never copied into EGAB automatically.
    """

    def __init__(self, model, *, knowledge=None, tools: list[Tool] | None = None,
                 config: CollaborationConfig | None = None, memory_bank=None, event_sink=None,
                 response_validator: Callable[..., str | None] | None = None, experience: bool = False):
        self.model, self.config = model, config or CollaborationConfig()
        if type(experience) is not bool:
            raise ValueError("experience must be a boolean")
        self.experience_enabled, self.experience = experience, None
        self._session_index = 0
        self._active_session = None
        selected = []
        if knowledge is not None:
            selected = [tool for tool in workspace_tools(knowledge)
                        if tool.name in ("list_files", "read_file")]
        selected.extend(tools or [])
        self.tools = {tool.name: tool for tool in selected}
        self._supplied_tool_names = set(self.tools)
        if len(selected) != len(self.tools) or _RESPOND in self.tools:
            raise ValueError("Knowledge tools must have unique, non-reserved names")
        if memory_bank is not None:
            validate_bank(memory_bank)
        self.memory_bank = deepcopy(memory_bank)
        self.event_sink = event_sink
        if response_validator is not None and not callable(response_validator):
            raise ValueError("response_validator must be callable or None")
        self.response_validator = response_validator

    def start(self, task: str, *, task_id=None, task_group_id=None,
              environment_id="collaboration-v1", observations=None,
              historical_evidence: dict[str, dict] | None = None,
              environment: str | None = None, question_index: int | None = None, deadline: float | None = None):
        """Start with optional host-bounded public historical facts or evidence.

        Explicit M/Q namespace keys grant citation authority; caller context
        alone does not. Historical structure and qualifications survive readback
        intact, while current O IDs can only come from this session's observe.
        """
        task = _text(task, "task")
        task_id = _text(task_id, "task_id") if task_id is not None else f"task-{uuid4().hex}"
        group = _text(task_group_id, "task_group_id") if task_group_id is not None else task_id
        _text(environment_id, "environment_id")
        if observations is not None and not isinstance(observations, dict):
            raise ValueError("observations must be a dictionary")
        _json(observations)
        if question_index is not None and (type(question_index) is not int or question_index < 0):
            raise ValueError("question_index must be a nonnegative integer")
        if deadline is not None and (isinstance(deadline, bool) or not isinstance(deadline, (int, float))
                                     or not math.isfinite(deadline)):
            raise ValueError("deadline must be a finite monotonic time")
        stage = _text(environment, "environment") if environment is not None else environment_id
        historical_sources = _historical_sources(historical_evidence)
        if self.experience_enabled:
            if self._active_session is not None and not self._active_session.closed:
                raise ValueError("Close the previous experience session before starting another")
        domain = make_evidence_adapter(environment_id, self.experience_enabled, self.config, bank=self.experience)
        domain.start(stage)
        if domain.domain == "database":
            self.experience = domain.bank
        session = CollaborationSession(self, task, task_id, group, environment_id, observations or {}, historical_sources)
        session.domain = domain
        session.stage, session.deadline = stage, deadline
        session.question_index = self._session_index if question_index is None else question_index
        self._session_index = max(self._session_index, session.question_index + 1)
        self._active_session = session
        return session


class CollaborationSession:
    """Serial conversation for one main task; all entry points share its resources."""

    def __init__(self, egab, task, task_id, group, environment, observations, historical_evidence):
        self.egab, self.config = egab, egab.config
        self.task, self.task_id = task, task_id
        self.task_group_id, self.environment_id = group, environment
        self.started = time.monotonic()
        self.events, self.history, self.sink_errors = [], [], []
        self.observations = deepcopy(observations)
        self.historical_evidence = deepcopy(historical_evidence)
        self.model_calls = self.tool_calls = self.requests = 0
        self.observation_count = 0
        self.information_count = 0
        self.assistance_elapsed_s = 0.0
        self.usage = {"tokens": {key: None for key in (
            "prompt_tokens", "completion_tokens", "total_tokens")},
            "calls_with_token_counts": {key: 0 for key in (
                "prompt_tokens", "completion_tokens", "total_tokens")},
            "total_calls": 0, "complete": True}
        self.pending_question = None
        self.closed = False
        self.stage, self.deadline, self.question_index = environment, None, 0
        self.public_receipts = []
        self.experience_snapshot = {}
        # Retrieval accounting is deliberately separate from the bounded
        # snapshot delivered to the helper.  The adapter owns its shape and
        # callers only receive a detached diagnostic copy in reports/events.
        self.retrieval_diagnostics = {}
        self.experience_extraction = None
        self._explicit_historical = deepcopy(historical_evidence)
        self.source_registry = deepcopy(historical_evidence)
        self.tools = {tool.name: tool for tool in public_tools(self.source_registry)}
        self.tools.update(egab.tools)
        self._delivery_sources = {}
        self._visible_sources = {}
        self.jobs = []
        self.active_job = None
        self.pending_observation = None
        self._last_reply = None
        self._reply_sequence = 0
        self._chat_observation_cursor = 0
        self._briefed_states = set()
        self._discussed_historical = set()
        self._investigation = None
        self._legacy = LegacyConsultation(self)
        self._emit("started", task=task, task_id=task_id, task_group_id=group,
                   environment_id=environment, observations=observations,
                   historical_evidence=self.historical_evidence, config=asdict(self.config))

    def _emit(self, kind, **data):
        event = {"event": kind, "sequence": len(self.events) + 1,
                 "elapsed_s": round(time.monotonic() - self.started, 6), **deepcopy(data)}
        self.events.append(event)
        if self.egab.event_sink is not None:
            try:
                self.egab.event_sink(deepcopy(event))
            except Exception as exc:
                # Logging failures must not interrupt assistance or lose its cost.
                event["sink_error_type"] = type(exc).__name__
                self.sink_errors.append({"sequence": event["sequence"],
                                         "error_type": type(exc).__name__})
        return deepcopy(event)

    def _open(self):
        if self.closed:
            raise ValueError("Collaboration session is closed")

    def cancel(self, reason="The main agent declined this request."):
        """End the current consultation without resetting task budgets or evidence."""
        self._open()
        reason = _text(reason, "reason")
        job_id = self.active_job["job_id"] if self.active_job else None
        if self.active_job and self.active_job["status"] in {
                "running", "waiting_observation", "observation_received", "waiting_answer"}:
            self.active_job.update(status="declined", reason=reason)
            if self.pending_observation:
                self.active_job["observation_requests"][-1].update(status="declined", reason=reason)
        self.pending_observation = self.pending_question = self.active_job = None
        self._investigation = None
        self._delivery_sources.clear()
        return self._emit("consultation_cancelled", job_id=job_id, reason=reason)

    def observe(self, *, action=None, observation=None, context=None, response_to=None):
        self._open()
        response_job, response_record = self._legacy.response_record(response_to)
        _json({"action": action, "observation": observation})
        self._context(context)
        self.observations["last_main_action"] = deepcopy(action)
        self.observations["last_main_observation"] = deepcopy(observation)
        self.observation_count += 1
        evidence_id = f"O{self.observation_count}"
        event = self._emit("main_observation", evidence_id=evidence_id,
                           action=action, observation=observation, context=context, response_to=response_to)
        self.history.append({"kind": "main_observation", "evidence_id": evidence_id, "action": deepcopy(action),
                             "observation": deepcopy(observation), "context": deepcopy(context)})
        receipt = {"evidence_id": f"Q{self.question_index}:{evidence_id}",
            "question_index": self.question_index, "stage": self.stage,
            "action": deepcopy(action), "observation": deepcopy(observation), "instance_complete": False,
            **self.domain.annotate(action, observation)}
        self.public_receipts.append(receipt)
        self.source_registry[evidence_id] = {**deepcopy(receipt), "evidence_id": evidence_id,
                                           "source": "main_observation"}
        if response_to is not None:
            self._legacy.observe_response(response_job, response_record, evidence_id)
        return event

    def _refresh_experience(self, question, candidate):
        self.historical_evidence.clear()
        self.historical_evidence.update(deepcopy(self._explicit_historical))
        if not self.egab.experience_enabled:
            self.experience_snapshot = {}
            self.retrieval_diagnostics = {}
            self.source_registry.update(deepcopy(self.historical_evidence))
            return
        from .collaboration_evidence import historical_sources
        # Retrieval preparation is a domain seam.  Keeping query construction
        # in the adapter prevents database-specific truncation and receipt
        # projection from leaking into the general session implementation.
        self.experience_snapshot = self.domain.prepare_experience(
            self.task, question, candidate, self.public_receipts, self.stage,
            investigation=self._investigation)
        self.retrieval_diagnostics = deepcopy(self.domain.retrieval_diagnostics)
        dynamic = _historical_sources(historical_sources(self.experience_snapshot))
        self.historical_evidence.update(dynamic)
        self.source_registry.update(deepcopy(self.historical_evidence))
        self._emit("experience_retrieved", snapshot=self.experience_snapshot,
                   source_ids=list(self.historical_evidence),
                   retrieval_diagnostics=self.retrieval_diagnostics)

    def _context(self, context):
        if context is not None:
            if not isinstance(context, dict):
                raise ValueError("context must be a dictionary")
            _json(context)
            self.observations.update(deepcopy(context))

    def _history(self):
        selected, size = [], 0
        # The current request and snapshot have their own place in the briefing.
        # Past advice needs its message/evidence, not duplicated usage receipts.
        history = []
        for item in self.history[:-1]:
            if item["kind"] == "main_request":
                item = {key: value for key, value in item.items() if key != "context"}
            elif item["kind"] == "egab_reply":
                reply = item["reply"]
                item = {"kind": "egab_reply", "reply": {key: reply[key] for key in
                        ("reply_id", "kind", "message", "sources", "progress", "in_reply_to")}}
                # Refer back to public receipts instead of copying their full
                # action/outcome into both the dialogue and the timeline.
                item["reply"]["delivered_evidence"] = [
                    {"evidence_id": entry["evidence_id"], "source": entry["source"]}
                    if entry.get("source") in {"main_observation", "historical_experience"} else entry
                    for entry in reply["delivered_evidence"] or reply["evidence"]]
            history.append(item)
        for item in reversed(history):
            # Budget the same reversible presentation that the helper sees;
            # retain original strings for source validation and readback.
            encoded = _json(present_source(item))
            if size + len(encoded) > self.config.max_history_chars:
                if not selected:
                    # Retain the identity of a partially visible observation;
                    # its excerpt is explicitly incomplete and stays citable.
                    selected.append({"kind": item["kind"], "truncated": True,
                                     "evidence_id": item.get("evidence_id"),
                                     "excerpt": encoded[:self.config.max_history_chars]})
                break
            selected.append(deepcopy(item))
            size += len(encoded)
        return {"recent": list(reversed(selected)), "omitted_events": len(history) - len(selected)}

    def _prepare_turn(self, question, previous, contract, candidate=None, prepared=None):
        """Keep the request, visible source bodies and readback choices together."""
        if prepared is None:
            prepared = self.domain.prepare_turn(
                self.task, question, receipts=self.public_receipts, sources=self.historical_evidence,
                candidate=candidate, context=self.observations, investigation=self._investigation)
        if focused := prepared.get('focused_evidence'):
            # The domain can make one information decision independent of the
            # caller's desired result and prior advice. The normal reply/cost
            # path remains in use, and only these displayed projections are
            # citable or deliverable for this consultation.
            sources = deepcopy(focused['sources'])
            self._visible_sources = deepcopy(sources)
            return focused['request'], sources, {}
        history = self._history()
        snapshot = {key: value for key, value in self.observations.items()
                    if not self.observation_count or key not in ("last_main_action", "last_main_observation")}
        lines = ["CURRENT REQUEST:", prepared['request']]
        if snapshot:
            lines.extend(("CALLER CONTEXT (claims and model outputs are not execution receipts):",
                          _json(snapshot)))
        dialogue = [item for item in history["recent"] if item["kind"] != "main_observation"]
        information_sources = {}
        for item in dialogue:
            for source in item.get("reply", {}).get("delivered_evidence", []):
                if source.get("source") == "information_tool":
                    information_sources[source["evidence_id"]] = deepcopy(source)
            if "reply" in item:
                item["reply"]["delivered_evidence"] = [
                    {"evidence_id": source["evidence_id"], "source": source["source"]}
                    if source.get("source") == "information_tool" else source
                    for source in item["reply"]["delivered_evidence"]]
        if dialogue:
            lines.extend(("COLLABORATION DIALOGUE (requests and advice, not executed actions):", _json(dialogue)))
        if previous:
            lines.extend(("QUESTION BEING ANSWERED:", _json(previous)))
        historical = {source_id: source for source_id, source in self.historical_evidence.items()
                      if 'historical_source_ids' not in prepared or source_id in prepared['historical_source_ids']}
        sources = deepcopy(historical)
        # Prior tool evidence is citable only when its public body is visible
        # in the bounded dialogue, or after an explicit registry readback.
        if information_sources:
            lines.append("INFORMATION TOOL SOURCES (public lookup results; not environment execution receipts):")
            for source_id, source in information_sources.items():
                lines.extend((f"[{source_id}] Information source:", _json(source)))
            sources.update(information_sources)
        lines.append("PUBLIC EXECUTION RECEIPTS (current task, chronological, original action outcomes):")
        for item in history["recent"]:
            if item["kind"] != "main_observation":
                continue
            source_id = item["evidence_id"]
            sources[source_id] = {**item, "source": "main_observation"}
            if item.get("truncated"):
                lines.extend((f"[{source_id}] INCOMPLETE RECEIPT EXCERPT:", item["excerpt"]))
            else:
                presented = present_source(item)
                lines.extend((f"[{source_id}] Action: " + _json(item["action"]),
                              "Observation: " + _json(presented["observation"])))
        if historical:
            lines.append("HISTORICAL EXPERIENCE (host-supplied inferences or structured knowledge; "
                         "not current execution receipts or proof of current task completion):")
            for source_id, source in historical.items():
                lines.extend((f"[{source_id}] Historical source:", _json(present_source(source))))
        current_ids = [source_id for source_id, source in sources.items()
                       if source["source"] == "main_observation"]
        previous_requests = [index for index, item in enumerate(self.history[:-1])
                             if item["kind"] == "main_request"]
        boundary = previous_requests[-1] + 1 if previous_requests else 0
        new_ids = [item["evidence_id"] for item in self.history[boundary:-1]
                   if item["kind"] == "main_observation" and item["evidence_id"] in current_ids]
        # Give current receipts a short positional cue after historical sources,
        # without duplicating their contents or turning metadata into evidence.
        prioritized_ids = [*reversed(current_ids), *historical, *information_sources]
        lines.extend(("SOURCE SCOPE AND CURRENT RECEIPT PRIORITY (index only):", _json({
            "latest_visible_current_receipt": current_ids[-1] if current_ids else None,
            "new_current_receipts_since_previous_request": new_ids,
            "visible_source_ids": prioritized_ids[:24],
            "additional_visible_sources_listed_above": max(0, len(prioritized_ids) - 24),
            "historical_sources_prove_current_completion": False,
            "citation_ids_alone_verify_semantic_claims": False,
            "unsupported_reply_template": contract.example()["arguments"],
        })))
        lines.append(f"Omitted history events: {history['omitted_events']}. "
                     "Missing evidence is not proof an action never happened.")
        self._visible_sources = deepcopy(sources)
        request_tools = dict(self.tools)
        reader = None
        if "read_public_evidence" not in self.egab._supplied_tool_names:
            reader = self.tools["read_public_evidence"]
            request_tools.pop(reader.name)

            def refresh_readback():
                readable = [source_id for source_id, source in self.source_registry.items()
                            if not source.get('instance_complete') and source.get('outcome') != 'terminal'
                            and (source.get('source') != 'historical_experience' or source_id in historical
                                 or 'historical_source_ids' not in prepared)
                            and (source_id not in sources or sources[source_id].get('truncated'))]
                request_reader.parameters['properties']['evidence_id']['enum'] = readable
                if readable:
                    request_tools[reader.name] = request_reader
                else:
                    request_tools.pop(reader.name, None)

            def read_visible(arguments):
                result = reader.execute(arguments)
                source_id = arguments["evidence_id"]
                public = deepcopy(result.get("source") or {})
                public.update(evidence_id=source_id, source=self.source_registry[source_id]["source"])
                if result.get("truncated"):
                    public.update(truncated=True, excerpt=result["excerpt"])
                sources[source_id] = public
                self._visible_sources[source_id] = deepcopy(public)
                refresh_readback()
                return result

            request_reader = Tool(reader.name,
                "Read an omitted or text-truncated registered public source. Complete visible bodies need no reread.",
                deepcopy(reader.parameters), read_visible)
            refresh_readback()

        if not contract.legacy:
            observation_limit = AgentConfig().max_observation_chars
            for name, tool in self.tools.items():
                if name == "read_public_evidence":
                    continue

                def read_information(arguments, tool=tool):
                    result = tool.execute(arguments)
                    self.information_count += 1
                    source_id = f"T{self.information_count}"
                    source = {"evidence_id": source_id, "source": "information_tool", "tool": tool.name,
                              "arguments": deepcopy(arguments), "observation": deepcopy(result)}
                    self.source_registry[source_id] = deepcopy(source)
                    public = _bounded_source(source, observation_limit)
                    sources[source_id] = deepcopy(public)
                    self._visible_sources[source_id] = deepcopy(public)
                    if reader is not None:
                        refresh_readback()
                    return public

                request_tools[name] = Tool(tool.name, tool.description, tool.parameters, read_information)
        lines[2:2] = ["YOUR INFORMATION CAPABILITIES:", _json({
            "tools": [*request_tools, _RESPOND],
            "main_agent_actions": "The main agent alone executes environment actions.",
            "direct_information_tools": bool(request_tools),
        })]
        return "\n".join(lines), sources, request_tools

    def ask(self, question: str, *, reply_to=None, context=None, max_model_calls=None, candidate=None) -> CollaborationReply:
        """Compatibility entry point for the explicit legacy handshake."""
        return self._legacy.ask(question, reply_to=reply_to, context=context,
                                max_model_calls=max_model_calls, candidate=candidate)

    def _validate_request(self, question, context, candidate, max_model_calls):
        self._open()
        _text(question, "question")
        if context is not None and not isinstance(context, dict):
            raise ValueError("context must be a dictionary")
        _json({"context": context, "candidate": candidate})
        if max_model_calls is not None and (type(max_model_calls) is not int or max_model_calls <= 0):
            raise ValueError("max_model_calls must be a positive integer or None")

    def _new_job(self, question):
        self.active_job = {"job_id": f"job-{len(self.jobs) + 1:06d}", "question": question,
            "deadline": min(time.monotonic() + self.config.timeout, self.deadline or float("inf")),
            "model_calls": 0, "status": "running", "observation_requests": []}
        self.jobs.append(self.active_job)

    def _consult(self, question, *, candidate, context, max_model_calls, contract, reply_to=None, previous=None,
                 experience_ready=False, prepared_turn=None):
        def reply(*args, **kwargs):
            return self._reply(*args, legacy=contract.legacy, **kwargs)

        self.requests += 1
        request_id = f"request-{self.requests:06d}"
        request = {"kind": "main_request", "request_id": request_id, "message": question,
                   "reply_to": reply_to, "context": deepcopy(context), "candidate": deepcopy(candidate),
                   "job_id": self.active_job["job_id"]}
        if max_model_calls is not None:
            request["max_model_calls"] = max_model_calls
        self._emit("main_request", **{k: v for k, v in request.items() if k != "kind"})
        self.history.append(request)
        remaining = self.config.max_model_calls - self.model_calls
        if max_model_calls is not None:
            remaining = min(remaining, max_model_calls)
        if self.config.max_requests is not None and self.requests > self.config.max_requests:
            return reply(request_id, "unavailable", "EGAB session request budget is exhausted.",
                               "request_limit", self._zero_cost(), [], reply_to)
        job_remaining = self.active_job["deadline"] - time.monotonic()
        if job_remaining <= 0:
            return reply(request_id, "unavailable", "The collaboration job deadline has expired.",
                               "timeout", self._zero_cost(), [], reply_to)
        if remaining <= 0:
            return reply(request_id, "unavailable", "EGAB's session model-call budget is exhausted.",
                               "call_limit", self._zero_cost(), [], reply_to)

        if not experience_ready:
            self._refresh_experience(question, candidate)
        if prepared_turn is None:
            prepared_turn = self.domain.prepare_turn(
                self.task, question, receipts=self.public_receipts, sources=self.historical_evidence,
                candidate=candidate, context=self.observations, investigation=self._investigation)
        prompt, sources, request_tools = self._prepare_turn(question, previous, contract, candidate, prepared_turn)
        if not contract.legacy:
            prompt += ("\nREPLY DELIVERY BUDGET: " + str(self.config.max_delivery_chars)
                       + " serialized characters including the message and all cited source bodies. "
                       "Select the smallest directly relevant source set supporting the current decision; "
                       "do not cite the whole query history. Prefer one complete next command and a short "
                       "explanation over restating the task or plan.")
        self._discussed_historical.update(_json(source) for source_id, source in self.historical_evidence.items()
                                         if source_id in sources)
        if contract.legacy and self.pending_observation is not None:
            prompt += "\nREQUESTED OBSERVATION RECEIVED (receipt alone does not verify the hypothesis):\n" + _json(asdict(self.pending_observation))

        delivery_error = None

        def delivery(arguments):
            return prepare_delivery(f"reply-{self._reply_sequence + 1:06d}", arguments["message"],
                                    contract.source_ids(arguments), sources, self.source_registry,
                                    self.config.max_delivery_chars)

        def validate_reply(arguments):
            nonlocal delivery_error
            delivery_error = None
            error = self._validate_response(arguments, question=question, sources=sources)
            if error is not None or contract.legacy:
                return error
            try:
                delivery(arguments)
            except ValueError as exc:
                delivery_error = str(exc)
                return delivery_error
            delivery_error = None
            return None

        respond = contract.tool(sources, validate_reply)
        job_remaining = self.active_job["deadline"] - time.monotonic()
        if job_remaining <= 0:
            return reply(request_id, "unavailable", "The collaboration job deadline has expired.",
                               "timeout", self._zero_cost(), [], reply_to)
        request_tools[_RESPOND] = respond
        # A real consultation discusses the old target once, even if its model
        # call fails. A new delivered reply may establish a different target.
        self._investigation = None
        agent = Agent(self.egab.model, tools=list(request_tools.values()),
                      instructions=contract.instructions(),
                      handoff_tools=(_RESPOND,),
                      memory_bank=None if prepared_turn.get('focused_evidence') else self.egab.memory_bank,
                      reserve_handoff_step=True,
                      config=AgentConfig(max_steps=self.config.max_steps, max_model_calls=remaining,
                                         timeout=job_remaining, review=False,
                                         max_history_chars=self.config.max_history_chars),
                      event_sink=lambda event: self._emit("support_event", request_id=request_id, detail=event))
        # Lookups update this same mapping as sources become visible, so the
        # next decision sees the matching reader choices in its tool specs.
        agent.tools = request_tools
        # Visible context is already in the briefing. Sending it again as the
        # Agent's trailing initial snapshot overweights the most recent claims.
        result = agent.run(prompt, task_id=self.task_id, task_group_id=self.task_group_id,
                           environment_id=self.environment_id)
        self.model_calls += result.model_calls
        self.active_job["model_calls"] += result.model_calls
        self.tool_calls += result.tool_calls
        self.assistance_elapsed_s += result.elapsed_s
        self._add_usage(result.usage)
        cost = {"model_calls": result.model_calls, "tool_calls": result.tool_calls,
                "elapsed_s": result.elapsed_s, "usage": result.usage}
        if result.status == "handoff":
            payload = json.loads(result.answer)
            if not contract.legacy:
                prepared = delivery(payload)
                return reply(request_id, status="ok", cost=cost, evidence=[], reply_to=reply_to,
                             delivered_evidence=prepared["delivered_evidence"], **contract.fields(payload))
            evidence = self._legacy.evidence(result, sources, contract.source_ids(payload))
            return reply(request_id, status="ok", cost=cost, evidence=evidence, reply_to=reply_to,
                               **contract.fields(payload))
        evidence = self._legacy.evidence(result, sources) if contract.legacy else []
        if result.status == "completed":
            if not contract.legacy:
                return reply(request_id, "unavailable",
                    "A chat reply must use respond_to_main_agent with message and sources.",
                    "invalid_advice", cost, evidence, reply_to)
            # Legacy final-string replies remain supported, but cannot bypass a
            # caller's optional advice policy. A rejected final has no configured
            # tool correction step; return it as unavailable without hidden calls.
            error = self._validate_response({"kind": "information", "message": result.answer},
                                            question=question, sources=sources)
            if error is not None:
                return reply(request_id, "unavailable", error, "invalid_advice", cost, evidence, reply_to)
            return reply(request_id, "information", result.answer, "ok", cost, evidence, reply_to)
        if delivery_error is not None and result.status in {"step_limit", "call_limit"}:
            return reply(request_id, "unavailable",
                         "The selected evidence exceeds this reply's delivery budget. Ask a narrower question.",
                         "delivery_limit", cost, [], reply_to)
        return reply(request_id, "unavailable", f"EGAB stopped: {result.status}. {result.error or ''}".strip(),
                           result.status, cost, evidence, reply_to)

    def _validate_response(self, arguments, *, question, sources):
        """Check domain capabilities, then an optional synchronous host policy.

        Contract: validator(arguments, *, task, question, sources, context,
        prior_replies) returns None to accept or a nonempty str to reject.
        Inputs are detached copies. The hook grants no tools and adds no model
        calls; callers own policy correctness and synchronous execution time.
        """
        error = self.domain.validate_reply(arguments, sources=sources)
        validator = self.egab.response_validator
        if error is None and validator is None:
            return None
        try:
            visible_context = {key: value for key, value in self.observations.items()
                               if not self.observation_count or key not in
                               ("last_main_action", "last_main_observation")}
            if error is None:
                error = validator(deepcopy(arguments), task=self.task, question=question,
                                  sources=deepcopy(sources), context=deepcopy(visible_context),
                                  prior_replies=[deepcopy(item["reply"]) for item in self.history
                                                 if item["kind"] == "egab_reply"])
            if error is not None and (not isinstance(error, str) or not error.strip()):
                raise TypeError("response_validator must return None or a nonempty rejection string")
        except Exception as exc:
            # A host policy implementation error is unavailable advice, never an
            # approval. Avoid exposing arbitrary exception text to the model.
            error = f"Response validator failed ({type(exc).__name__}); request evidence or abstain."
        bounded_error = error[:1000] if error is not None else None
        self._emit("response_validation", accepted=error is None, error=bounded_error)
        return bounded_error

    def _zero_cost(self):
        return {"model_calls": 0, "tool_calls": 0, "elapsed_s": 0.0,
                "usage": {"tokens": {key: None for key in self.usage["tokens"]},
                          "calls_with_token_counts": {key: 0 for key in self.usage["tokens"]},
                          "total_calls": 0, "complete": True}}

    def _add_usage(self, usage):
        for key, value in usage["tokens"].items():
            if value is not None:
                self.usage["tokens"][key] = (self.usage["tokens"][key] or 0) + value
            self.usage["calls_with_token_counts"][key] += usage["calls_with_token_counts"][key]
        self.usage["total_calls"] = self.model_calls
        self.usage["complete"] = all(count == self.model_calls
                                     for count in self.usage["calls_with_token_counts"].values())

    def _reply(self, request_id, kind, message, status, cost, evidence, reply_to, progress=None,
               request=None, scope=None, unknowns=None, sources=None, legacy=False, delivered_evidence=None):
        if len(message) > 4000:
            message = message[:4000] + "\n[Message truncated]"
        self._reply_sequence += 1
        reply = CollaborationReply(f"reply-{self._reply_sequence:06d}", kind, message, status,
                                   deepcopy(cost), deepcopy(evidence), reply_to, deepcopy(progress))
        reply._legacy = legacy
        reply.delivered_evidence = deepcopy(delivered_evidence or [])
        reply.job_id = self.active_job["job_id"] if self.active_job else None
        reply.scope, reply.unknowns = scope, deepcopy(unknowns or [])
        cited = list(dict.fromkeys(sources if sources is not None else (progress or {}).get("evidence_ids", [])))
        reply.sources = cited
        if legacy:
            self._legacy.record_reply(reply, request)
        elif self.active_job is not None:
            self.active_job["status"] = ("expired" if status == "timeout" else
                                         "unavailable" if kind == "unavailable" else "concluded")
        from .collaboration_evidence import cited_sources
        substantive = kind in {"finding", "information", "suggestion", "question", "need_observation"}
        if kind == "abstain" or status == "waiting_observation":
            reply.evidence = []
        if legacy and substantive and status != "waiting_observation":
            historical = {key: value for key, value in self.source_registry.items()
                          if value.get("source") == "historical_experience"}
            reply.delivered_evidence = list(cited_sources(
                {"sources": cited, "progress": progress, "evidence": evidence}, historical).values())
        reply.delivery = {"visible_ids": list(self._visible_sources),
                          "delivered_ids": [item["evidence_id"] for item in reply.delivered_evidence],
                          "cited_ids": cited, "adoption": "not_observed"}
        if len(_json(reply.to_dict())) > self.config.max_delivery_chars:
            # Never keep a claim after removing the public sources it depends on.
            reply.kind, reply.status = "unavailable", "delivery_limit"
            reply.message = "The selected evidence exceeds this reply's delivery budget. Ask a narrower question."
            reply.scope, reply.progress, reply.request = None, None, None
            reply.unknowns, reply.evidence, reply.delivered_evidence, reply.sources = [], [], [], []
            reply.delivery = {"visible_ids": [], "delivered_ids": [], "cited_ids": [],
                              "adoption": "not_observed", "reason": "delivery_limit"}
            self.pending_observation = self.pending_question = None
            if self.active_job is not None:
                self.active_job["status"] = "unavailable"
        self._delivery_sources = {item["evidence_id"]: deepcopy(item) for item in reply.delivered_evidence}
        if not legacy and reply.status == "ok":
            proposed = self.domain.proposed_observation(reply.message)
            self._investigation = ({"origin_reply_id": reply.reply_id,
                "created_after_observation_count": self.observation_count,
                "proposed_action": proposed, "stage": self.stage} if proposed is not None else None)
        self.history.append({"kind": "egab_reply", "reply": reply.audit_dict()})
        self._emit("egab_reply", request_id=request_id, reply=reply.audit_dict())
        self._last_reply = deepcopy(reply)
        return reply

    def as_tool(self) -> Tool:
        return Tool("ask_egab", (
            "Ask EGAB for evidence, troubleshooting, or a suggested next step. "
            "Its information requests are optional. Use your own tools, then chat again to discuss new observations. "
            "You retain control of environment actions and final submission."), {
                "type": "object", "properties": {
                    "question": {"type": "string", "minLength": 1},
                    "context": {"type": "object", "additionalProperties": True},
                    "candidate": {"additionalProperties": True}},
                "required": ["question"], "additionalProperties": False},
            lambda arguments: self.chat(**arguments).to_dict())

    def chat(self, question: str, *, candidate=None, context=None, max_model_calls=None):
        """Discuss public events without a caller-managed request/receipt handshake.

        Each turn is a consultation under the task's shared budget and deadline.
        A prior information request is background, never a lock or proof that a
        new receipt answered it. No environment action or automatic continuation
        is performed here.
        """
        self._validate_request(question, context, candidate, max_model_calls)
        return self._discuss(question, candidate=candidate, context=context, max_model_calls=max_model_calls)

    def _discuss(self, question, *, candidate, context, max_model_calls, experience_ready=False,
                 prepared_turn=None):
        self._briefed_states.add((self.observation_count, _json(candidate)))
        if self.deadline is None:
            self.deadline = self.started + self.config.timeout
        if self.requests >= (self.config.max_requests or float("inf")):
            status = "request_limit"
        elif self.model_calls >= self.config.max_model_calls:
            status = "call_limit"
        elif self.deadline is not None and time.monotonic() >= self.deadline:
            status = "timeout"
        else:
            status = None
        if status is not None:
            if self._last_reply is not None and self._last_reply.status == status:
                reply = deepcopy(self._last_reply)
                reply._legacy = False
                return reply
            self._legacy.release("unavailable")
            return self._reply(f"request-{self.requests:06d}", "unavailable",
                               "EGAB's task budget or deadline is exhausted.", status,
                               self._zero_cost(), [], None)
        previous = self._legacy.release("discussed")
        public_context = deepcopy(context or {})
        public_context["conversation"] = {
            "new_public_receipt_ids": [f"O{i}" for i in range(
                self._chat_observation_cursor + 1, self.observation_count + 1)],
            "previous_information_request": previous,
            "receipts_satisfy_request": "Not established; assess their contents and cite supporting sources.",
        }
        self._chat_observation_cursor = self.observation_count
        self._context(public_context)
        self._new_job(question)
        return self._consult(question, candidate=candidate, context=public_context,
                             max_model_calls=max_model_calls, contract=ReplyContract(),
                             experience_ready=experience_ready, prepared_turn=prepared_turn)

    def brief(self, *, candidate=None, context=None, max_model_calls=None):
        """Optionally advise before the main agent acts, using its shared budget.

        The caller may poll this after observations. No new actionable evidence,
        an already discussed state, or exhausted resources returns None. Only
        this explicit call can run the helper; observe remains passive.
        """
        question = ("Help advance the original task before the main agent chooses its next action. "
                    "Use current progress and any new relevant experience. Identify the failed assumption "
                    "or missing evidence and suggest one useful next step within the remaining budget. "
                    "Do not repeat information or queries already available, and do not invent an answer.")
        self._validate_request(question, context, candidate, max_model_calls)
        self._context(context)
        state = (self.observation_count, _json(candidate))
        if state in self._briefed_states:
            return None
        if any(isinstance(self.observations.get(key), (int, float))
               and self.observations[key] <= 0
               for key in ("queries_remaining", "actor_calls_remaining")):
            return None
        if (self.requests >= (self.config.max_requests or float("inf"))
                or self.model_calls >= self.config.max_model_calls
                or self.deadline is not None and time.monotonic() >= self.deadline):
            return None
        self._refresh_experience(question, candidate)
        new_history = {source_id for source_id, source in self.historical_evidence.items()
                       if _json(source) not in self._discussed_historical}
        prepared = self.domain.prepare_turn(
            self.task, question, receipts=self.public_receipts, sources=self.historical_evidence,
            candidate=candidate, context=self.observations, new_historical_ids=new_history,
            investigation=self._investigation,
            new_receipt_ids=[f'O{i}' for i in range(self._chat_observation_cursor + 1, self.observation_count + 1)],
            automatic=True)
        if prepared['gap'] is None:
            return None
        self._briefed_states.add(state)
        self._emit("brief_requested", reason=prepared['gap']['reason'], gap=prepared['gap'],
                   observation_count=self.observation_count, candidate=candidate)
        # chat is the single inference path: deadlines, request/call counters,
        # evidence delivery and failure accounting stay identical across both.
        reply = self._discuss(question, candidate=candidate, context=context,
                              max_model_calls=max_model_calls, experience_ready=True,
                              prepared_turn=prepared)
        return reply if reply.status == "ok" else None

    def report(self):
        return {"task_id": self.task_id, "task_group_id": self.task_group_id,
                "environment_id": self.environment_id, "model_calls": self.model_calls,
                "tool_calls": self.tool_calls, "usage": deepcopy(self.usage),
                "remaining_model_calls": max(0, self.config.max_model_calls - self.model_calls),
                "assistance_elapsed_s": round(self.assistance_elapsed_s, 6),
                "session_elapsed_s": round(time.monotonic() - self.started, 6),
                "requests": self.requests, "closed": self.closed,
                "pending_question": deepcopy(self.pending_question),
                "sink_errors": deepcopy(self.sink_errors),
                "experience_snapshot": deepcopy(self.experience_snapshot),
                "retrieval_diagnostics": deepcopy(self.retrieval_diagnostics),
                "experience_extraction": deepcopy(self.experience_extraction),
                "evidence_domain": self.domain.domain,
                "automatic_extraction_supported": self.domain.automatic_extraction_supported,
                "pending_observation": asdict(self.pending_observation) if self.pending_observation else None,
                "jobs": deepcopy(self.jobs), "stage": self.stage,
                "delivery_source_ids": list(self._delivery_sources)}

    @property
    def pending_request(self):
        return asdict(self.pending_observation) if self.pending_observation else None

    def actor_context(self, messages, prefix_count, max_chars, slot_index, receipts=None):
        from .collaboration_evidence import evidence_context
        return evidence_context(messages, prefix_count, max_chars, self._delivery_sources,
                                self.public_receipts if receipts is None else receipts, slot_index)

    def __enter__(self):
        self._open()
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()
        return False

    def close(self):
        if not self.closed:
            self._investigation = None
            self.experience_extraction = self.domain.observe_receipts(
                self.public_receipts, question_index=self.question_index, stage=self.stage)
            for job in self.jobs:
                if job["status"] in {"running", "waiting_observation", "observation_received", "waiting_answer"}:
                    job["status"] = "expired" if time.monotonic() >= job["deadline"] else "unresolved"
            self.closed = True
            self._emit("closed", report=self.report())
        return self.report()
