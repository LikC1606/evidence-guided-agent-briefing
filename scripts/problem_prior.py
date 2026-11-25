"""A problem-local ledger of sources, prospective checks, and public observations."""

from __future__ import annotations

from copy import deepcopy
from decimal import Decimal, localcontext
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tempfile


def _text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be nonempty text")
    return value


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _arguments(value):
    if not isinstance(value, dict):
        raise ValueError("arguments must be a JSON object")
    try:
        encoded = _json(value)
        decoded = json.loads(encoded)
    except (TypeError, ValueError) as exc:
        raise ValueError("arguments must contain only finite JSON values") from exc
    if decoded != value:
        raise ValueError("arguments must contain only JSON objects, arrays and scalars")
    return encoded


def _number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _tokens(pointer):
    if not isinstance(pointer, str) or (pointer and not pointer.startswith("/")) or re.search(r"~(?![01])", pointer):
        raise ValueError("pointer must be a JSON pointer (use an empty string for the root)")
    return [part.replace("~1", "/").replace("~0", "~") for part in pointer.split("/")[1:]]


def _incomplete(value):
    if isinstance(value, dict):
        if any(value.get(k) is True for k in ("truncated", "_truncated", "is_truncated", "incomplete", "has_more")):
            return True
        if (value.get("next_page_token") or value.get("nextPageToken") or value.get("_remaining_keys")
                or ("preview" in value and "source" in value and "next" in value)):
            return True
    if isinstance(value, list) and value and isinstance(value[-1], str):
        return bool(re.match(r"^<\d+ (?:more )?(?:entries|items);", value[-1], re.IGNORECASE))
    if isinstance(value, str):
        return bool(re.search(r"(?:\u2026|\.\.\.)\s*$|\[(?:output )?truncated\]|^<\d+ (?:more )?(?:entries|items);",
                              value, flags=re.IGNORECASE))
    return False


def _native_failure(value):
    if not isinstance(value, dict):
        return False
    code = value.get("status_code", value.get("status"))
    return bool(value.get("error") or value.get("errors") or value.get("ok") is False
                or value.get("success") is False or (type(code) is int and code >= 400))


def _lookup(value, pointer):
    for part in _tokens(pointer):
        if _incomplete(value):
            return None, "incomplete or truncated observation"
        if isinstance(value, dict) and part in value:
            value = value[part]
        elif isinstance(value, list) and re.fullmatch(r"0|[1-9][0-9]*", part) and len(part) <= len(str(len(value))):
            index = int(part)
            if index >= len(value):
                return None, "missing result field"
            value = value[index]
        else:
            return None, "missing result field"
    return (None, "incomplete or truncated observation") if _incomplete(value) else (value, None)


def _comparison(value, expected, tolerance):
    if _number(expected) and _number(value):
        # Use the decimal values seen by the actor. Keep additions exact even for
        # a very small tolerance around a large integer.
        actual, center, margin = (Decimal(str(x)) for x in (value, expected, tolerance))
        with localcontext() as ctx:
            numbers = (actual, center, margin)
            ctx.prec = max(x.adjusted() for x in numbers) - min(x.as_tuple().exponent for x in numbers) + 3
            low, high = center - margin, center + margin
            position = "below" if actual < low else "above" if actual > high else "inside"
            def display(x):
                if not x:
                    return "0"
                x = x.normalize()
                return format(x, "f") if -6 <= x.adjusted() <= 20 else str(x)
            return position == "inside", {
                "lower": display(low), "upper": display(high), "position": position,
                "observed_minus_expected": display(actual - center),
                "outside_by": display(max(low - actual, actual - high, Decimal(0))),
            }
    if type(expected) is type(value) and type(value) in (str, bool):
        return value == expected, None
    return None, None


def _short(value, limit):
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[:limit - 3] + "..."


def _excerpt(result, limit):
    """Keep the visible JSON prefix, including field names, values or verbatim error text."""
    return _short(json.dumps(result, ensure_ascii=False, separators=(",", ":")), limit)


def _source_record(source):
    if not isinstance(source, dict):
        raise ValueError("source must be an object with ref, title, locator, excerpt")
    record = {key: _text(source.get(key), key) for key in ("ref", "title", "locator", "excerpt")}
    if re.fullmatch(r"[HO][0-9]+", record["ref"]):
        raise ValueError("source ref collides with the hypothesis/observation ID namespace")
    return record


def _status(hypothesis):
    if hypothesis["supporting"] and hypothesis["contradicting"]:
        return "mixed"
    if hypothesis["contradicting"]:
        return "contradicted"
    return "supported" if hypothesis["supporting"] else "untested"


def _finding(h, receipt):
    update = next(u for u in receipt["updates"] if u["hypothesis"] == h["id"])
    seen = update["observed"]
    comparison = receipt.get("numeric_comparisons", {}).get(h["id"])
    if comparison is None and _number(h["expected"]):
        # Older ledgers kept a JSON preview. Recover the comparison only for an intact number.
        try:
            value = json.loads(seen)
        except ValueError:
            value = None
        _, comparison = _comparison(value, h["expected"], h["tolerance"])
    prefix = f"{h['id']}/{receipt['id']} at {_short(_json(h['arguments']), 100)}: {_short(h['pointer'] or '(root)', 65)}"
    if comparison is None:
        return f"{prefix} measured {seen}; expected {_short(_json(h['expected']), 85)} ({update['outcome']})."
    c = comparison
    interval = f"[{_short(c['lower'], 85)}, {_short(c['upper'], 85)}]"
    verdict = ("inside" if c["position"] == "inside"
               else f"outside by {_short(c['outside_by'], 85)} ({c['position']})")
    return (f"{prefix} measured {seen}; predicted interval {interval}: {verdict}; "
            f"observed minus predicted = {_short(c['observed_minus_expected'], 85)}.")


def _brief_finding(h, receipt, update):
    field = _short(h["pointer"] or "(root)", 32)
    prefix = f"{h['id']}/{receipt['id']}: {field}"
    if update["outcome"] == "gap":
        return f"{prefix} inconclusive ({update['reason']})."
    observed = _short(update["observed"], 36)
    comparison = receipt.get("numeric_comparisons", {}).get(h["id"])
    if comparison and len(comparison["lower"]) <= 30 and len(comparison["upper"]) <= 30:
        bounds = f"[{comparison['lower']}, {comparison['upper']}]"
        relation = "outside" if update["outcome"] == "contradict" else "within"
        diff = comparison.get("observed_minus_expected", "")
        delta = ""
        if diff and len(diff) <= 24:
            signed = diff if diff.startswith("-") or diff == "0" else "+" + diff
            delta = f" (delta={signed})"
        detail = f"{observed}, {relation} {bounds}{delta}"
    else:
        relation = "differs from" if update["outcome"] == "contradict" else "matches"
        margin = f" +/- {_short(h['tolerance'], 16)}" if h["tolerance"] else ""
        detail = f"{observed} {relation} prediction {_short(_json(h['expected']), 36)}{margin}"
    mixed = "; earlier evidence also went the other way" if update["status"] == "mixed" else ""
    return _short(f"{prefix} {detail}{mixed}.", 180)


class ProblemPrior:
    """Use one writer per explicit problem path, or omit the path for a fresh in-memory run."""

    def __init__(self, problem_id, objective, *, path=None, sources=()):
        _text(problem_id, "problem_id")
        _text(objective, "objective")
        self._path = Path(path) if path is not None else None
        existing = self._path is not None and self._path.exists()
        if existing:
            state = json.loads(self._path.read_text(encoding="utf-8"))
            if (state.get("version"), state.get("problem_id"), state.get("objective")) != (1, problem_id, objective):
                raise ValueError("prior version, problem ID or objective does not match the saved problem")
        else:
            state = {"version": 1, "problem_id": problem_id, "objective": objective,
                     "sources": [], "hypotheses": [], "observations": []}
        known = {s["ref"]: s for s in state["sources"]}
        changed = False
        for source in sources:
            record = _source_record(source)
            ref = record["ref"]
            if ref in known:
                if known[ref] != record:
                    raise ValueError(f"source ref {ref} already denotes different material")
            else:
                known[ref] = record
                state["sources"].append(record)
                changed = True
        if not existing or changed:
            self._commit(state)
        else:
            self._state = state

    def _commit(self, state):
        if self._path is not None:
            folder = self._path.parent
            folder.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile("w", dir=folder, encoding="utf-8", delete=False) as stream:
                stage = Path(stream.name)
                try:
                    json.dump(state, stream, ensure_ascii=False, allow_nan=False, indent=2)
                    stream.write("\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                except BaseException:
                    stage.unlink(missing_ok=True)
                    raise
            try:
                os.replace(stage, self._path)
            finally:
                stage.unlink(missing_ok=True)
        self._state = state

    @property
    def problem_id(self):
        return self._state["problem_id"]

    @property
    def objective(self):
        return self._state["objective"]

    @property
    def sources(self):
        return deepcopy(self._state["sources"])

    def snapshot(self):
        return deepcopy(self._state)

    def propose(self, *, claim, check, tool, arguments, pointer, expected, tolerance=0, refs=None, supersedes=None):
        """Register a new predicted observation. Earlier receipts are references only."""
        for value, field in ((claim, "claim"), (check, "check"), (tool, "tool")):
            _text(value, field)
        args = json.loads(_arguments(arguments))
        _tokens(pointer)
        if not (_number(expected) or type(expected) in (str, bool)):
            raise ValueError("expected must be a string, boolean or finite number")
        if not _number(tolerance) or tolerance < 0 or (tolerance and not _number(expected)):
            raise ValueError("tolerance must be finite, nonnegative and zero for nonnumeric predictions")
        state = self.snapshot()
        hypotheses = state["hypotheses"]
        known = {r["ref"] for r in state["sources"]} | {r["id"] for r in hypotheses + state["observations"]}
        if refs is None:
            refs = []
        if not isinstance(refs, (tuple, list)) or any(not isinstance(ref, str) or ref not in known for ref in refs):
            raise ValueError("refs must identify sources, hypotheses or observations in this problem")
        def same_forecast(h):
            return (" ".join(claim.lower().split()) == " ".join(h["claim"].lower().split())
                    and tool == h["tool"] and pointer == h["pointer"]
                    and _comparison(expected, h["expected"], 0)[0] and tolerance == h["tolerance"])

        hid = f"H{len(hypotheses) + 1}"
        replicates = None
        if supersedes is not None:
            parent = next((h for h in hypotheses if h["id"] == supersedes), None)
            if parent is None or parent["superseded_by"] is not None:
                raise ValueError("supersedes must identify an active hypothesis in this problem")
            if same_forecast(parent):
                # A new condition can independently test the same prediction without erasing it.
                replicates, supersedes = parent["id"], None
            else:
                parent["superseded_by"] = hid
        if supersedes is None:
            existing = next((h for h in hypotheses if not h["superseded_by"] and same_forecast(h)
                             and _json(h["arguments"]) == _json(args)), None)
            if existing:
                return deepcopy(existing)
        digest = hashlib.sha256(_json(args).encode()).hexdigest()
        previous = next((o["id"] for o in reversed(state["observations"]) if o["ok"]
                         and o["tool"] == tool and o["arguments_sha256"] == digest), None)
        h = dict(id=hid, claim=claim, check=check, tool=tool, arguments=args, pointer=pointer,
                 expected=expected, tolerance=tolerance, refs=list(dict.fromkeys(refs)), supersedes=supersedes,
                 superseded_by=None, previous_condition_observation=previous,
                 status="untested", supporting=[], contradicting=[], gaps=[])
        if replicates:
            h["replicates"] = replicates
        hypotheses.append(h)
        self._commit(state)
        return deepcopy(h)

    def observe(self, tool, arguments, result, *, ok=True):
        """Record one fresh host tool receipt; result is the unwrapped public payload."""
        _text(tool, "tool")
        args = _arguments(arguments)
        if type(ok) is not bool:
            raise ValueError("ok must be a boolean indicating whether the tool returned successfully")
        state = self.snapshot()
        observations = state["observations"]
        oid = f"O{len(observations) + 1}"
        success = ok and not _native_failure(result)
        summary = result
        if not success and isinstance(result, dict):
            # A long response body must not push the delivered failure message out of its excerpt.
            errors = {k: result[k] for k in ("error", "errors", "message", "detail", "status_code", "status")
                      if k in result}
            summary = errors or result
        obs = {"id": oid, "tool": tool, "arguments_sha256": hashlib.sha256(args.encode()).hexdigest(),
               "arguments_preview": _short(args, 200), "ok": success,
               "incomplete": _incomplete(result), "summary": _excerpt(summary, 400), "updates": []}
        if success and isinstance(result, dict):
            unit = result.get("unit")
            if isinstance(unit, str) and unit.strip():
                obs["unit"] = _short(unit.strip(), 32)
            notice = result.get("warning") or result.get("spec_note")
            if isinstance(notice, str) and notice.strip():
                obs["notice"] = _short(notice.strip(), 160)
        for h in state["hypotheses"]:
            if h["superseded_by"] or h["tool"] != tool or _json(h["arguments"]) != args:
                continue
            value, issue = _lookup(result, h["pointer"]) if obs["ok"] else (None, "tool reported failure")
            matches, comparison = _comparison(value, h["expected"], h["tolerance"]) if not issue else (None, None)
            if matches is None:
                update = {"hypothesis": h["id"], "outcome": "gap",
                          "reason": issue or "value is not comparable to the registered type"}
                h["gaps"].append(oid)
            else:
                outcome, bucket = ("support", "supporting") if matches else ("contradict", "contradicting")
                # One H binds one probe and field. Repeating the same measurement is not corroboration.
                value_key = str(Fraction(str(value))) if _number(value) else _json(value)
                fingerprint = hashlib.sha256(value_key.encode()).hexdigest()
                prior = next((o["id"] for o in observations for u in o["updates"]
                              if u["hypothesis"] == h["id"] and u.get("value_sha256") == fingerprint), None)
                update = {"hypothesis": h["id"], "outcome": outcome, "observed": _short(_json(value), 180),
                          "value_sha256": fingerprint}
                if comparison is not None:
                    # Audit detail stays off the normal model-visible tool response.
                    obs.setdefault("numeric_comparisons", {})[h["id"]] = comparison
                if prior:
                    update["repeats"] = prior
                else:
                    h[bucket].append(oid)
            h["status"] = _status(h)
            obs["updates"].append({**update, "status": h["status"]})
        observations.append(obs)
        self._commit(state)
        return deepcopy(obs)

    def advisory(self, receipt):
        """One unsolicited fact about this receipt, or silence. This does not change the ledger."""
        history = self._state["observations"]
        hypotheses = self._state["hypotheses"]
        # In one result, a discrepancy matters more than an unreadable field.
        priority = {"contradict": 0, "support": 1, "gap": 2}
        for u in sorted(receipt["updates"], key=lambda u: (priority[u["outcome"]], -int(u["hypothesis"][1:]))):
            h = hypotheses[int(u["hypothesis"][1:]) - 1]
            if u.get("repeats"):
                continue
            if u["outcome"] == "support" and u["status"] != "mixed":
                if not h["supersedes"] or h.get("previous_condition_observation", "unknown") is not None:
                    continue
            if u["outcome"] != "gap":
                bucket = "supporting" if u["outcome"] == "support" else "contradicting"
                if h[bucket][0] != receipt["id"]:
                    continue
            # A renamed hypothesis with the same forecast and measurement adds no new fact.
            def same_fact(older):
                for other in older["updates"]:
                    if (other["outcome"], other.get("value_sha256"), other.get("reason")) != (
                        u["outcome"], u.get("value_sha256"), u.get("reason")
                    ):
                        continue
                    other_h = hypotheses[int(other["hypothesis"][1:]) - 1]
                    if (other_h["pointer"] == h["pointer"] and other_h["tolerance"] == h["tolerance"]
                            and _comparison(other_h["expected"], h["expected"], 0)[0]):
                        return True
                return False
            if any(same_fact(o) for o in history[:int(receipt["id"][1:]) - 1]
                   if o["tool"] == receipt["tool"] and o["arguments_sha256"] == receipt["arguments_sha256"]):
                continue
            return _brief_finding(h, receipt, u)
        prior_obs = history[:int(receipt["id"][1:]) - 1]
        if receipt.get("unit"):
            prior_units = [o.get("unit") for o in prior_obs if o.get("ok") and o.get("unit")]
            if prior_units and receipt["unit"] != prior_units[-1]:
                return _short(
                    f"{receipt['id']} unit switched to '{receipt['unit']}' (earlier {prior_units[-1]}); convert values consistently.",
                    180,
                )
        if receipt.get("incomplete") and not any(o.get("incomplete") for o in prior_obs):
            return _short(f"{receipt['id']}: incomplete or truncated observation; avoid fitting clipped values.", 180)
        if receipt.get("notice") and not any(o.get("notice") == receipt["notice"] for o in prior_obs):
            return _short(f"{receipt['id']} notice: {receipt['notice']}", 180)
        return ""

    def resume_advisory(self):
        """Give a resumed session one reference to its most recently registered active check."""
        for h in reversed(self._state["hypotheses"]):
            if h["superseded_by"]:
                continue
            ids = h["supporting"] + h["contradicting"] + h["gaps"]
            if ids:
                last = max(int(oid[1:]) for oid in ids)
                receipt = self._state["observations"][last - 1]
                update = next(u for u in receipt["updates"] if u["hypothesis"] == h["id"])
                return _brief_finding(h, receipt, update)
            return f"{h['id']} has no matching observation: {_short(h['claim'], 120)}"
        if self._state["observations"]:
            last = self._state["observations"][-1]
            return f"{last['id']}: {_short(last['tool'], 35)} returned {_short(last['summary'], 100)}."
        return ""

    def evidence_review(self, hypothesis_id, *, as_json: bool = False):
        """Read a hypothesis and its predecessor, a full source excerpt, or 'all' for an overview."""
        if not isinstance(hypothesis_id, str) or not hypothesis_id.strip():
            raise ValueError("Unknown hypothesis or source in this problem: empty identifier")
        target = hypothesis_id.strip()
        if target.lower() in ("all", "summary"):
            if as_json:
                state = self._state
                return {
                    "problem_id": state["problem_id"],
                    "sources": [
                        {"ref": s["ref"], "title": s["title"], "locator": s["locator"]}
                        for s in state["sources"]
                    ],
                    "hypotheses": [
                        {
                            "id": h["id"],
                            "status": h["status"],
                            "claim": h["claim"],
                            "tool": h["tool"],
                            "arguments": deepcopy(h["arguments"]),
                            "pointer": h["pointer"],
                            "expected": h["expected"],
                            "tolerance": h["tolerance"],
                            "supersedes": h["supersedes"],
                            "superseded_by": h["superseded_by"],
                            "supporting": list(h["supporting"]),
                            "contradicting": list(h["contradicting"]),
                            "gaps": list(h["gaps"]),
                        }
                        for h in state["hypotheses"]
                    ],
                    "observations": [
                        {
                            "id": o["id"],
                            "tool": o["tool"],
                            "arguments": o.get("arguments_preview"),
                            "ok": o["ok"],
                            "incomplete": o["incomplete"],
                            "summary": o["summary"],
                        }
                        for o in state["observations"]
                    ],
                }
            text = self.guidance()
            refs = [s["ref"] for s in self._state["sources"]]
            if refs:
                text += "\nAvailable source refs: " + ", ".join(refs) + "."
            return text
        source = next((s for s in self._state["sources"] if s["ref"] == target), None)
        if source is not None:
            if as_json:
                return deepcopy(source)
            return f"{source['ref']} — {source['title']} ({source['locator']})\n{source['excerpt']}"
        check = next((h for h in self._state["hypotheses"] if h["id"] == target), None)
        if check is None:
            raise ValueError(f"Unknown hypothesis or source in this problem: {hypothesis_id}")
        checks = [check]
        if check["supersedes"]:
            checks.insert(0, self._state["hypotheses"][int(check["supersedes"][1:]) - 1])
        if as_json:
            items = []
            for h in checks:
                evidence = sorted(h["supporting"] + h["contradicting"], key=lambda oid: int(oid[1:]))
                findings = []
                for oid in evidence:
                    receipt = self._state["observations"][int(oid[1:]) - 1]
                    update = next(u for u in receipt["updates"] if u["hypothesis"] == h["id"])
                    findings.append({
                        "observation": oid,
                        "outcome": update["outcome"],
                        "observed": update.get("observed"),
                        "comparison": receipt.get("numeric_comparisons", {}).get(h["id"]),
                    })
                items.append({
                    "id": h["id"],
                    "status": h["status"],
                    "claim": h["claim"],
                    "check": h["check"],
                    "tool": h["tool"],
                    "arguments": deepcopy(h["arguments"]),
                    "pointer": h["pointer"],
                    "expected": h["expected"],
                    "tolerance": h["tolerance"],
                    "refs": list(h["refs"]),
                    "previous_condition_observation": h.get("previous_condition_observation"),
                    "findings": findings,
                    "gaps": list(h["gaps"]),
                })
            return {
                "problem_id": self._state["problem_id"],
                "checks": items,
                "referenced_sources": [
                    deepcopy(s) for s in self._state["sources"]
                    if any(s["ref"] in h["refs"] for h in checks)
                ],
            }
        lines = []
        for h in checks:
            lines.append(f"{h['id']} [{h['status']}] {h['claim']}")
            margin = f" with absolute tolerance {h['tolerance']}" if _number(h["expected"]) else ""
            lines.append(f"Planned check: {h['check']}; {h['tool']} {_json(h['arguments'])}, "
                         f"field {h['pointer'] or '(root)'}, expected {_json(h['expected'])}{margin}.")
            if h["refs"]:
                lines.append("References: " + ", ".join(h["refs"]))
                for source in self._state["sources"]:
                    if source["ref"] in h["refs"]:
                        lines.append(f"{source['ref']} ({source['locator']}): {source['excerpt']}")
            if "previous_condition_observation" not in h:
                lines.append("Prior exposure at registration: unknown (older record).")
            elif previous := h["previous_condition_observation"]:
                lines.append(f"The same tool and arguments had already returned {previous} before registration.")
            else:
                lines.append("No successful return for these arguments and tool before registration.")
            evidence = sorted(h["supporting"] + h["contradicting"], key=lambda oid: int(oid[1:]))
            for oid in evidence:
                lines.append(_finding(h, self._state["observations"][int(oid[1:]) - 1]))
            if h["gaps"]:
                lines.append("Inconclusive: " + ", ".join(h["gaps"]) + ".")
        return "\n".join(lines)

    def guidance(self):
        """Explicit overview for callers inspecting the notebook; not a per-turn message."""
        state = self._state
        lines = [f"Problem {_short(state['problem_id'], 60)}: {_short(state['objective'], 220)}"]
        priority = {"mixed": 0, "contradicted": 1, "untested": 2, "supported": 3}
        active = sorted((h for h in reversed(state["hypotheses"]) if not h["superseded_by"]),
                        key=lambda h: priority[h["status"]])
        shown = active[:3]
        referenced = {r for h in shown for r in h["refs"]}
        sources = sorted(state["sources"], key=lambda s: s["ref"] not in referenced)
        for s in sources[:3]:
            lines.append(f"Source {_short(s['ref'], 40)}: {_short(s['title'], 55)} ({_short(s['locator'], 85)}): "
                         f"{_short(s['excerpt'], 130)}")
        if not sources:
            lines.append("No background source recorded.")
        seen_calls = set()
        exploratory = failure = None
        for o in reversed(state["observations"]):
            call = (o["tool"], o["arguments_sha256"])
            if (exploratory is None and o["ok"] and not o["updates"]
                    and o["summary"] not in ('""', "null", "{}", "[]")):
                exploratory = o
            if failure is None and not o["ok"] and call not in seen_calls:
                failure = o
            seen_calls.add(call)
            if exploratory and failure:
                break
        for label, receipt in (("Exploratory observation", exploratory), ("Attempt still failing", failure)):
            if receipt:
                args_hint = receipt.get("arguments_preview", "arguments hash " + receipt["arguments_sha256"][:12])
                lines.append(f"{label} {receipt['id']}: {_short(receipt['tool'], 55)} {_short(args_hint, 100)} "
                             f"returned {_short(receipt['summary'], 220)}"
                             + (" (incomplete response)." if receipt.get("incomplete") else "."))
        if not active:
            lines.append("No active prediction.")
        for h in shown:
            refs = _short(", ".join(h["refs"][:4]), 85)
            line = f"{h['id']} [{h['status']}]: {_short(h['claim'], 160)}"
            if refs:
                line += " (refs: " + refs + ")"
            if h["supersedes"]:
                parent = state["hypotheses"][int(h["supersedes"][1:]) - 1]
                parent_refs = parent["contradicting"][-1:] or parent["supporting"][-1:]
                line += f" (revises {parent['id']} [{parent['status']}]"
                line += (": " + parent_refs[0] if parent_refs else "") + ")"
            elif h.get("replicates"):
                line += f" (replication of {h['replicates']} under a new condition)"
            lines.append(line)
            ids = " ".join(label + ": " + ", ".join(h[key][-3:]) for label, key in
                           (("support", "supporting"), ("against", "contradicting"), ("gap", "gaps")) if h[key])
            if ids:
                lines.append(ids)
            for bucket in ("supporting", "contradicting"):
                if h[bucket]:
                    oid = h[bucket][-1]
                    receipt = state["observations"][int(oid[1:]) - 1]
                    seen = next(u["observed"] for u in receipt["updates"] if u["hypothesis"] == h["id"])
                    lines.append(f"{oid} measured {seen}.")
            lines.append(f"Check: {_short(h['check'], 130)}; {_short(h['tool'], 55)} "
                         f"{_short(_json(h['arguments']), 120)}, field {_short(h['pointer'] or '(root)', 65)}, "
                         f"expected {_short(_json(h['expected']), 85)}, tolerance {_short(h['tolerance'], 35)}.")
            if h["gaps"]:
                oid = h["gaps"][-1]
                receipt = state["observations"][int(oid[1:]) - 1]
                reason = next(u["reason"] for u in receipt["updates"] if u["hypothesis"] == h["id"])
                lines.append(f"{oid}: {reason}; that receipt is inconclusive.")
        if len(active) > len(shown):
            lines.append(f"{len(active) - len(shown)} other active checks in the ledger.")
        if active:
            lines.append("A match supports the registered prediction for that check; it does not prove the full claim.")
        return "\n".join(lines)

    def audit_summary(self):
        """Return structured epistemic metrics for offline auditing and benchmark reporting."""
        hypotheses = self._state["hypotheses"]
        observations = self._state["observations"]
        prospective = sum(1 for h in hypotheses if h.get("previous_condition_observation") is None)
        post_hoc = sum(1 for h in hypotheses if h.get("previous_condition_observation") is not None)
        revisions = [h for h in hypotheses if h["supersedes"] is not None]
        prospective_revisions = sum(1 for h in revisions if h.get("previous_condition_observation") is None)
        supported_revisions = sum(
            1 for h in revisions
            if h.get("previous_condition_observation") is None and h["status"] == "supported"
        )
        replications = sum(1 for h in hypotheses if h.get("replicates"))
        status_counts = {"supported": 0, "contradicted": 0, "mixed": 0, "untested": 0}
        for h in hypotheses:
            status_counts[h["status"]] = status_counts.get(h["status"], 0) + 1
        unique_calls = len({(o["tool"], o["arguments_sha256"]) for o in observations})
        incomplete_obs = sum(1 for o in observations if o.get("incomplete"))
        failed_obs = sum(1 for o in observations if not o.get("ok"))
        known_source_refs = {s["ref"] for s in self._state["sources"]}
        sources_cited = sorted({r for h in hypotheses for r in h["refs"] if r in known_source_refs})
        return {
            "problem_id": self._state["problem_id"],
            "sources_total": len(self._state["sources"]),
            "sources_cited": len(sources_cited),
            "hypotheses_total": len(hypotheses),
            "prospective_hypotheses": prospective,
            "post_hoc_hypotheses": post_hoc,
            "revisions_total": len(revisions),
            "prospective_revisions": prospective_revisions,
            "supported_prospective_revisions": supported_revisions,
            "replications": replications,
            "status_counts": status_counts,
            "observations_total": len(observations),
            "unique_tool_conditions": unique_calls,
            "repeated_tool_conditions": len(observations) - unique_calls,
            "incomplete_observations": incomplete_obs,
            "failed_observations": failed_obs,
        }

    def epistemic_final_check(self, *, min_distinct_conditions: int = 3) -> list[str]:
        """Run deterministic epistemic consistency checks over recorded receipts before finalizing."""
        notes: list[str] = []
        observations = self._state["observations"]
        hypotheses = self._state["hypotheses"]

        # 1. Active hypothesis unresolved or never verified after revision
        active = [h for h in hypotheses if not h["superseded_by"]]
        for h in reversed(active):
            if h["status"] in ("contradicted", "mixed"):
                notes.append(
                    f"Active hypothesis {h['id']} is [{h['status']}]; revise it with 'supersedes' and test a fresh condition."
                )
                break
            if h["status"] == "untested":
                notes.append(
                    f"Active hypothesis {h['id']} is untested; execute or verify against a clean observation before finalizing."
                )
                break

        # 2. Unit transitions across observations
        seen_units: list[str] = []
        for o in observations:
            u = o.get("unit")
            if u and u not in seen_units:
                seen_units.append(u)
        if len(seen_units) > 1:
            notes.append(
                f"Measurement units varied across observations ({' vs '.join(seen_units)}); verify uniform unit conversion in calculations."
            )

        # 3. Incomplete / truncated measurements
        incomp = [o["id"] for o in observations if o.get("incomplete")]
        clean_ok = [o for o in observations if o["ok"] and not o.get("incomplete")]
        if incomp and len(clean_ok) < min_distinct_conditions:
            notes.append(
                f"Observation(s) {', '.join(incomp)} were truncated/saturated with only {len(clean_ok)} clean measurement(s); ensure clipped points are excluded."
            )

        # 4. Instrument warnings / operating-limit notices
        notices = []
        for o in observations:
            if o.get("notice") and o["notice"] not in notices:
                notices.append(o["notice"])
        if notices:
            notes.append(
                "Instrument notice recorded (" + "; ".join(_short(n, 90) for n in notices[:2]) + "); verify your extrapolation applies the stated limit/cutoff."
            )

        # 5. Distinct clean conditions coverage
        distinct_clean = len({(o["tool"], o["arguments_sha256"]) for o in clean_ok})
        if distinct_clean < min_distinct_conditions:
            notes.append(
                f"Only {distinct_clean} distinct clean operating condition(s) observed; confirm whether additional bench points are needed before extrapolating."
            )

        return notes
