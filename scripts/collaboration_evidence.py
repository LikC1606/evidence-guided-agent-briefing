"""Public evidence projection and bounded delivery for EGAB collaboration.

Historical indexes retain their source bodies and verification labels. Current
receipts remain in their original public feedback while visible, with a bounded
readback when context trimming removes them. This module never executes actions.
"""

from __future__ import annotations

from copy import deepcopy
import json
import re

from scripts.experience_memory import _knowledge_claim


def actor_context(messages, prefix_count, max_chars):
    """Keep the goal/advice and whole recent exchanges; expose any omissions."""
    if len(json.dumps(messages, ensure_ascii=False)) <= max_chars:
        return deepcopy(messages), 0
    prefix = messages[:prefix_count]
    tail = messages[prefix_count:]
    # Keep each proposed action together with its feedback and any subsequent
    # collaboration advice. A live helper can add more than one user message.
    exchanges = []
    for message in tail:
        if not exchanges or message["role"] == "assistant":
            exchanges.append([])
        exchanges[-1].append(message)
    selected = []
    for exchange in reversed(exchanges):
        candidate = prefix + [{"role": "user", "content": "Older exchanges omitted for the context budget."}] + exchange + selected
        if selected and len(json.dumps(candidate, ensure_ascii=False)) > max_chars:
            break
        selected = exchange + selected
    omitted = len(tail) - len(selected)
    note = [{"role": "user", "content": f"{omitted} older messages omitted for the context budget; use recent execution receipts."}]
    context = deepcopy(prefix + note + selected)
    marker = "\n[Message truncated for context budget; the complete receipt remains in the host log.]\n"
    # A single wide native result can exceed the whole budget. Keep its action
    # and both ends of the observation, with an explicit incompleteness marker.
    while len(json.dumps(context, ensure_ascii=False)) > max_chars:
        candidates = [item for item in context[len(prefix) + 1:]
                      if len(item["content"]) > len(marker) * 2]
        if not candidates:
            raise ValueError("The actor goal/advice and minimum recent exchange exceed the context budget")
        largest = max(candidates, key=lambda item: len(item["content"]))
        original = largest["content"]
        excess = len(json.dumps(context, ensure_ascii=False)) - max_chars
        retained = max(len(marker), len(original) - excess - len(marker))
        head = retained * 3 // 4
        largest["content"] = original[:head] + marker + original[-(retained - head):]
    return context, omitted



def historical_properties(evidence):
    """Typed properties whose canonical prose is defined by the memory bank."""
    return [item for item in [evidence.get("schema", {}), *evidence.get("knowledge", [])]
            if isinstance(item, dict) and item.get("kind")]



def historical_projection(evidence):
    """Remove only text/typed copies exactly recoverable from the same body."""
    source = deepcopy(evidence)
    for property_ in historical_properties(evidence):
        # Constraint/format prose also states qualifications such as inspecting
        # before reuse or not inferring an epoch. Keep those once, in Q.
        if property_.get("kind") not in {"table_schema", "table_list"}:
            continue
        try:
            canonical = _knowledge_claim(property_)
        except (KeyError, TypeError, ValueError):
            continue
        if source.get("public_text") == canonical:
            source.pop("public_text")
            break
    if source.get("schema") and source.get("knowledge"):
        source["knowledge"] = [item for item in source["knowledge"] if item != source["schema"]]
    return source



def historical_sources(snapshot):
    """Index M facts once and keep their complete public bodies under Q IDs.

    A catalog receipt may have several visible table projections. M entries
    link to those Q bodies rather than embedding a second copy of each schema.
    The original host snapshot remains in the episode audit.
    """
    sources = {}
    for fact in snapshot.get("facts", []) + snapshot.get("stale_facts", []):
        memory = {key: deepcopy(value) for key, value in fact.items() if key != "evidence"}
        memory["evidence_ids"] = list(dict.fromkeys([
            *fact.get("evidence_ids", []),
            *(item["evidence_id"] for item in fact.get("evidence", [])),
        ]))
        knowledge = fact.get("knowledge", {})
        # Host canonical prose repeats the typed property in the Q projection.
        # Keep arbitrary/unstructured claims, whose meaning cannot be recovered
        # from a schema/knowledge field, instead of assuming all prose is safe
        # to discard.
        typed = False
        for item in fact.get("evidence", []):
            for property_ in historical_properties(item):
                try:
                    canonical = _knowledge_claim(property_)
                except (KeyError, TypeError, ValueError):
                    continue
                if (fact.get("claim") == canonical and knowledge.get("kind")
                        and all(property_.get(key) == value for key, value in knowledge.items())):
                    typed = True
        if typed:
            memory.pop("claim", None)
            subject_fields = {
                "table_schema": ("kind", "table"), "table_list": ("kind",),
                "value_format": ("kind", "table", "column"),
                "missing_column": ("kind", "tables", "identifier"),
                "missing_table": ("kind", "identifier"), "multiple_statements": ("kind",),
                "categorical_profile": ("kind", "table", "column"),
                "declared_relation": ("kind", "table", "relation_type"),
            }.get(knowledge["kind"])
            if subject_fields is None:
                # New typed properties retain their full meaning until an
                # explicitly supported compact projection exists.
                subject_fields = tuple(knowledge)
            memory["knowledge"] = {key: deepcopy(value) for key, value in knowledge.items()
                                   if key in subject_fields}
        sources[fact["id"]] = memory
        for evidence in fact.get("evidence", []):
            source = {**historical_projection(evidence), "stage": fact["stage"],
                      "status": fact["status"], "question_index": fact["question_index"],
                      "semantically_verified": False}
            if fact.get("property_verification"):
                source["property_verification"] = deepcopy(fact["property_verification"])
            source_id = evidence["evidence_id"]
            if source_id not in sources:
                sources[source_id] = source
            elif sources[source_id] != source:
                previous = sources[source_id]
                # A catalog receipt can yield one projection per table. Keep
                # every visible projection under its original Q ID, so later
                # iteration cannot silently change what that citation means.
                projections = previous.get("projections", [previous])
                if source not in projections:
                    projections = [*projections, source]
                sources[source_id] = {
                    "evidence_id": source_id, "stage": fact["stage"], "status": fact["status"],
                    "question_index": fact["question_index"], "semantically_verified": False,
                    "outcome": source["outcome"], "projections": deepcopy(projections)}
    return sources



EVIDENCE_SLOT = ("EGAB cited evidence (M indexes link to Q bodies; historical knowledge is not current execution). "
                 "Stale sources require revalidation. Error outcomes support the recorded limitation, not success. "
                 "Semantic verification labels remain unchanged:\n")



ADVICE_PREFIX = "Optional EGAB advice (not an executed action):\n"


def public_reply(reply):
    """The one serialized result shared by chat, tools and stdio callers."""
    return {key: deepcopy(reply[key]) for key in (
        "reply_id", "status", "sources", "delivered_evidence", "message")}


def present_source(source):
    """Compress only reversible padding in a complete native QUERY table.

    Receipts and registries keep their original observation strings. The
    presentation contains rendered text, not reconstructed SQL values: the
    producer already hides the distinction between trailing value spaces and
    padding. Column widths retain every space in that original public text.
    Unknown shapes and already incomplete sources remain unchanged.
    """
    public = deepcopy(source)
    action = source.get("action")
    observation = source.get("observation")
    if (source.get("truncated") or not isinstance(action, dict)
            or action.get("action") != "QUERY" or not isinstance(observation, str)):
        return public
    envelope = re.match(r"\AQuery result[^\r\n]*:\n(?:\n)?", observation)
    if envelope is None:
        return public
    lines = observation[envelope.end():].split("\n")
    suffix = ""
    while lines and lines[-1] == "":
        lines.pop()
        suffix = "\n" + suffix
    # A footer-like single-column value stays data unless it follows the
    # native cap's fifty records. Preserve the actual trailer verbatim.
    if (len(lines) == 53 and lines[-1] == "... (showing first 50 rows)"):
        suffix = "\n" + lines.pop() + suffix
    if len(lines) < 3:
        return public
    separator = lines[1]
    parts = separator.split("-+-")
    if not all(re.fullmatch(r"-+", part) for part in parts):
        return public
    widths = [len(part) for part in parts]
    spans, start = [], 0
    for width in widths:
        spans.append((start, start + width))
        start += width + 3
    expected = spans[-1][1]
    cells = []
    for line in [lines[0], *lines[2:]]:
        if (len(line) != expected
                or any(line[end:end + 3] != " | " for _, end in spans[:-1])):
            return public
        cells.append([line[start:end].rstrip(" ") for start, end in spans])
    encoded = {
        "encoding": "sqlite_fixed_width_v1",
        "column_widths": widths, "prefix": observation[:envelope.end()],
        "header": cells[0], "rows": cells[1:], "suffix": suffix,
        "reconstruction": (
            "Rendered cells have trailing ASCII spaces compressed. Right-pad each header/cell "
            "to its column_widths; join cells with ' | '. Join header, the '-+-' separator "
            "of those dash widths, and rows with '\\n'; prepend prefix and append suffix. "
            "This reconstructs the exact public text, not original SQL value whitespace."),
    }
    restored = encoded["prefix"] + "\n".join([
        " | ".join(value.ljust(width) for value, width in zip(encoded["header"], widths)),
        "-+-".join("-" * width for width in widths),
        *(" | ".join(value.ljust(width) for value, width in zip(row, widths))
          for row in encoded["rows"]),
    ]) + suffix
    encode = lambda value: json.dumps(value, ensure_ascii=False, allow_nan=False)
    if restored == observation and len(encode(encoded)) < len(encode(observation)):
        public["observation"] = encoded
    return public


def bounded_source(source, limit):
    """Expose an identifiable excerpt without restoring an unseen body."""
    encode = lambda value: json.dumps(value, ensure_ascii=False, allow_nan=False)
    if len(encode(source)) <= limit:
        return deepcopy(source)
    excerpt = source["excerpt"] if source.get("truncated") else encode(source)
    public = {"evidence_id": source["evidence_id"], "source": source["source"],
              "truncated": True, "excerpt": ""}
    low, high = 0, min(len(excerpt), limit)
    while low < high:
        middle = (low + high + 1) // 2
        public["excerpt"] = excerpt[:middle]
        if len(encode(public)) <= limit:
            low = middle
        else:
            high = middle - 1
    public["excerpt"] = excerpt[:low]
    return public


def prepare_delivery(reply_id, message, source_ids, visible, registered, limit):
    """Resolve one complete source table and budget the actual public result.

    Visible projections take precedence over originals: rereading an excerpt
    must never make an unseen part of a tool result public. Historical M indexes
    expand to their supporting Q bodies, with identity-based deduplication.
    Complete native tables may use a reversible presentation of their padding;
    no source content is shortened to fit the delivery budget.
    """
    selected = {}
    pending = list(dict.fromkeys(source_ids))
    while pending:
        source_id = pending.pop(0)
        if source_id in selected:
            continue
        source = visible.get(source_id, registered.get(source_id))
        if source is None:
            raise ValueError(f"Delivered EGAB citation has no public body: {source_id}")
        source = deepcopy(source)
        source["evidence_id"] = source_id
        selected[source_id] = present_source(source)
        if source_id.startswith("M"):
            pending.extend(source.get("evidence_ids", []))
    result = public_reply({"reply_id": reply_id, "status": "ok", "message": message,
                           "sources": list(dict.fromkeys(source_ids)),
                           "delivered_evidence": list(selected.values())})
    size = len(json.dumps(result, ensure_ascii=False, allow_nan=False))
    if size > limit:
        raise ValueError(f"Selected evidence and message need {size} serialized characters; "
                         f"the delivery budget is {limit}. Select fewer relevant sources or a shorter "
                         "message while retaining all support needed for your claim. "
                         "If that is impossible, ask a narrower question without an unsupported claim.")
    return result



def cited_sources(reply, registered):
    """Project only delivered citations, expanding M references to Q bodies."""
    selected = {}
    pending = list(dict.fromkeys([
        *reply.get("sources", []),
        *((reply.get("progress") or {}).get("evidence_ids", [])),
        *(item["evidence_id"] for item in reply.get("evidence", []) if item.get("evidence_id")),
    ]))
    returned = {item["evidence_id"]: item for item in reply.get("evidence", []) if item.get("evidence_id")}
    while pending:
        source_id = pending.pop(0)
        if source_id in selected:
            continue
        source = registered.get(source_id, returned.get(source_id))
        if source is None:
            raise ValueError(f"Delivered EGAB citation has no public body: {source_id}")
        source = deepcopy(source)
        source["evidence_id"] = source_id
        if source_id in registered:
            source["source"] = "historical_experience"
            source.setdefault("semantically_verified", False)
        selected[source_id] = source
        if source_id.startswith("M"):
            pending.extend(source.get("evidence_ids", []))
    return selected



def receipt_marker(source_id, receipt_id):
    return f"[Current execution receipt {source_id}; host {receipt_id}]"



def is_receipt_message(message, marker):
    """Only host feedback ends in this marker; assistant echoes are not bodies."""
    return message["role"] == "user" and message["content"].endswith(marker)



def _title_field_projection(source):
    projection = source.get("projection")
    return isinstance(projection, dict) and projection.get("kind") == "product_title_sample"



def evidence_slot(sources, receipts, fallback_ids=(), context=None):
    """Keep explicit title views; complete current originals stay in feedback."""
    projected = {}
    for source_id, source in sources.items():
        if source.get("source") != "main_observation" or _title_field_projection(source):
            projected[source_id] = deepcopy(source)
            continue
        index = int(source_id[1:]) - 1
        receipt = receipts[index]
        metadata = {"evidence_id": source_id, "source": "main_observation",
                    "receipt_id": receipt["evidence_id"], "stage": receipt["stage"],
                    "outcome": receipt.get("outcome")}
        if source_id in fallback_ids:
            projected[source_id] = {**deepcopy(source), **metadata}
        else:
            marker = receipt_marker(source_id, receipt["evidence_id"])
            visible = [message["content"] for message in context or []
                       if is_receipt_message(message, marker)]
            projected[source_id] = {**metadata, "body_in": marker,
                                    "truncated": any("[Message truncated for context budget;" in text
                                                     for text in visible)}
    return EVIDENCE_SLOT + json.dumps(projected, ensure_ascii=False)



def evidence_context(messages, prefix_count, max_chars, sources, receipts, slot_index):
    """Reconcile citation bodies with the actual, possibly trimmed actor input.

    Historical and explicit title projections are pinned. Complete current
    receipts use their original public feedback while visible. If an older
    exchange is removed, move only the helper's bounded readback into the slot
    and replace its original body in this context projection, preventing
    duplication if it fits again.
    """
    fallback_ids = set()
    current_ids = {source_id for source_id, source in sources.items()
                   if source.get("source") == "main_observation"
                   and not _title_field_projection(source)}
    for _ in range(len(current_ids) + 1):
        candidate = deepcopy(messages)
        for source_id in fallback_ids:
            receipt = receipts[int(source_id[1:]) - 1]
            marker = receipt_marker(source_id, receipt["evidence_id"])
            for message in candidate:
                if is_receipt_message(message, marker):
                    message["content"] = f"Current receipt {source_id} is in the cited evidence slot; full original remains in the host log."
        candidate[slot_index]["content"] = evidence_slot(sources, receipts, fallback_ids)
        context, omitted = actor_context(candidate, prefix_count, max_chars)
        missing = {source_id for source_id in current_ids - fallback_ids
                   if not any(is_receipt_message(message, receipt_marker(
                       source_id, receipts[int(source_id[1:]) - 1]["evidence_id"])) for message in context)}
        if not missing:
            context[slot_index]["content"] = evidence_slot(sources, receipts, fallback_ids, context)
            # The final completeness flags can only shorten the previous slot.
            if len(json.dumps(context, ensure_ascii=False)) > max_chars:
                raise ValueError("The cited evidence exceeds the actor context budget")
            return context, omitted, sorted(fallback_ids)
        fallback_ids.update(missing)
    raise ValueError("Could not retain public bodies for EGAB citations")
