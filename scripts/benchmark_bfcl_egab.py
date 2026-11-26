"""UC Berkeley BFCL v4 Multi-Turn benchmark runner for Baseline (FC) vs Baseline + EGAB.

Faithfully mirrors the official ``ShishirPatil/gorilla`` multi-turn function-calling
execution harness (``inference_multi_turn_FC``) and exact official scorer
(``bfcl_eval.eval_checker.multi_turn_eval.multi_turn_checker.multi_turn_checker``)
over all 800 BFCL v4 Multi-Turn stateful episodes (base, miss_func, miss_param, long_context).
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import copy
from hashlib import sha256
import json
import math
from pathlib import Path, PurePosixPath
import re
import sys
import threading
import time
from typing import Any
import urllib.request

if __package__:
    from .benchmark_tool_intent import unparsed_tool_call
    from .outcome_evidence import declared_negative_outcome, outcome_note
    from .source_binding_feedback import SourceBindings
else:
    from benchmark_tool_intent import unparsed_tool_call
    from outcome_evidence import declared_negative_outcome, outcome_note
    from source_binding_feedback import SourceBindings

BFCL_ROOT = Path("/data/lzh/downloads/gorilla-bfcl/berkeley-function-call-leaderboard")
if str(BFCL_ROOT) not in sys.path:
    sys.path.insert(0, str(BFCL_ROOT))

from bfcl_eval.constants.default_prompts import (
    DEFAULT_USER_PROMPT_FOR_ADDITIONAL_FUNCTION_FC,
    MAXIMUM_STEP_LIMIT,
)
from bfcl_eval.constants.executable_backend_config import MULTI_TURN_FUNC_DOC_FILE_MAPPING
from bfcl_eval.constants.type_mappings import GORILLA_TO_OPENAPI
from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_checker import multi_turn_checker
from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_utils import (
    execute_multi_turn_func_call,
    is_empty_execute_response,
)

CATEGORIES = (
    "multi_turn_base",
    "multi_turn_miss_func",
    "multi_turn_miss_param",
    "multi_turn_long_context",
)

_EXEC_LOCK = threading.Lock()


def _cast_to_openai_type(properties: dict[str, Any]) -> dict[str, Any]:
    for key, value in properties.items():
        if "type" not in value:
            properties[key]["type"] = "string"
        else:
            var_type = value["type"]
            if var_type == "float":
                properties[key]["format"] = "float"
                properties[key]["description"] = (
                    properties[key].get("description", "") + " This is a float type value."
                )
            properties[key]["type"] = GORILLA_TO_OPENAPI.get(var_type, "string")

        if properties[key]["type"] in ("array", "object"):
            if "properties" in properties[key]:
                properties[key]["properties"] = _cast_to_openai_type(
                    properties[key]["properties"]
                )
            elif "items" in properties[key] and isinstance(properties[key]["items"], dict):
                item_type = properties[key]["items"].get("type", "string")
                mapped_item = GORILLA_TO_OPENAPI.get(item_type, "string")
                properties[key]["items"]["type"] = mapped_item
                if mapped_item == "array" and isinstance(properties[key]["items"].get("items"), dict):
                    sub_t = properties[key]["items"]["items"].get("type", "string")
                    properties[key]["items"]["items"]["type"] = GORILLA_TO_OPENAPI.get(sub_t, "string")
                elif mapped_item == "object" and "properties" in properties[key]["items"]:
                    properties[key]["items"]["properties"] = _cast_to_openai_type(
                        properties[key]["items"]["properties"]
                    )
    return properties


def compile_bfcl_tools(functions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    funcs = copy.deepcopy(functions)
    out = []
    for item in funcs:
        item["name"] = re.sub(r"\.", "_", item["name"])
        params = item.setdefault("parameters", {})
        params["type"] = "object"
        props = params.setdefault("properties", {})
        params["properties"] = _cast_to_openai_type(props)
        out.append({"type": "function", "function": item})
    return out


def load_bfcl_category(category: str, bfcl_root: Path = BFCL_ROOT) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    data_path = bfcl_root / "bfcl_eval/data" / f"BFCL_v4_{category}.json"
    ans_path = bfcl_root / "bfcl_eval/data/possible_answer" / f"BFCL_v4_{category}.json"
    doc_dir = bfcl_root / "bfcl_eval/data/multi_turn_func_doc"

    entries = [json.loads(line) for line in data_path.open(encoding="utf-8") if line.strip()]
    answers = {
        r["id"]: r["ground_truth"]
        for r in (json.loads(line) for line in ans_path.open(encoding="utf-8") if line.strip())
    }
    for entry in entries:
        entry["function"] = []
        for cls in entry["involved_classes"]:
            doc_file = doc_dir / MULTI_TURN_FUNC_DOC_FILE_MAPPING[cls]
            entry["function"].extend(
                [json.loads(line) for line in doc_file.open(encoding="utf-8") if line.strip()]
            )
        if "missed_function" in entry:
            for turn_idx, missed_names in list(entry["missed_function"].items()):
                held = []
                for fn in missed_names:
                    for i, fd in enumerate(entry["function"]):
                        if fd["name"] == fn:
                            held.append(entry["function"].pop(i))
                            break
                entry["missed_function"][turn_idx] = held
    return entries, answers


def _is_bfcl_error(res_str: str) -> bool:
    if not isinstance(res_str, str):
        return False
    low = res_str.lower()
    if res_str.startswith("Error during execution:"):
        return True
    if '"error":' in low or "'error':" in low:
        return True
    return False


def catalog_change_note(added: list[str], history: list[dict[str, Any]], *, cite_prior_results: bool) -> str:
    names = ", ".join(f"`{name}`" for name in added)
    note = (
        f"\n\n[EGAB] The available tool list now adds {names}. "
        "Check the new tools against the preceding user request and continue any part still outstanding."
    )
    if not cite_prior_results:
        return note

    calls = {}
    prior_results = {}
    receipt_number = 0
    for message in history:
        role = message["role"]
        if role == "user" and not message["content"].startswith("[EGAB"):
            prior_results.clear()
        elif role == "assistant":
            calls = {call["id"]: call["function"]["name"] for call in message.get("tool_calls") or ()}
        elif role == "tool":
            receipt_number += 1
            name = calls.get(message["tool_call_id"])
            if name not in added:
                continue
            try:
                output = json.loads(message["content"].partition("\n[EGAB")[0])
            except ValueError:
                continue
            if isinstance(output, (dict, list)) and output and not (
                isinstance(output, dict) and ("error" in output or any(value is False for value in output.values()))
            ):
                prior_results[name] = receipt_number
    if prior_results:
        receipts = ", ".join(f"`{name}` in E{number}" for name, number in sorted(prior_results.items()))
        note += (
            f" Previous tool results for this request: {receipts}. "
            "If a result still applies, use it and focus on what remains outstanding."
        )
    return note


_INSPECT_WORDS = frozenset("ls pwd cd find get list search read cat head tail grep display check status info".split())
_LARGE_EVIDENCE_CHARS = 1024
_LOCAL_FILE_READS = frozenset({"cat", "grep", "head", "tail", "wc", "sort"})
_FILESYSTEM_READS = _LOCAL_FILE_READS | {"find", "pwd", "ls", "diff"}
_FILE_MUTATION_TARGET = {
    "touch": "file_name", "mkdir": "dir_name", "echo": "file_name",
    "cp": "destination", "rm": "file_name", "rmdir": "dir_name",
}
_LABELED_RANGE = re.compile(
    r"\bbetween (-?\d+(?:\.\d+)?) \(([^()\n]{1,45})\) and (-?\d+(?:\.\d+)?) \(([^()\n]{1,45})\)",
    re.IGNORECASE,
)
_NEGATION = re.compile(r"\b(?:not|no|never)\b")


class BfclEvidenceAdviser:
    """Zero-leakage EGAB runtime state-ledger and schema adviser for stateful multi-turn APIs."""

    def __init__(
        self, tools: list[dict[str, Any]], *, grounded_recovery: bool = False, scoped_error_feedback: bool = False,
        precise_argument_feedback: bool = False,
    ) -> None:
        self.grounded_recovery = grounded_recovery
        self.scoped_error_feedback = scoped_error_feedback
        self.precise_argument_feedback = precise_argument_feedback
        self.precise_argument_hints = 0
        self.schemas: dict[str, dict[str, Any]] = {}
        self.tool_names: list[str] = []
        self.read_epoch = 0
        self.seen_calls: dict[tuple[str, str], tuple[str, bool, int, bytes | None]] = {}
        self.records: list[dict[str, Any]] = []
        self.cwd: str | None = None
        self.dir_contents: dict[str, list[str]] = {}
        self.move_notes: list[str] = []
        self.observed_kv: list[str] = []
        self.called_ok_tools: set[str] = set()
        self.large_evidence_sources: dict[tuple[str, str, str], str] = {}
        self.large_list_sources: dict[tuple[str, str], str] = {}
        self.large_fields_reused = 0
        self.large_evidence_chars_saved = 0
        self.large_list_results_reused = 0
        self.large_list_result_chars_saved = 0
        self.advisories_emitted = 0
        self.explicit_prerequisite_hints = 0
        self.prerequisite_setting_hints = 0
        self.reviews_used = 0
        self.turn_reviews_used = 0
        self.turn_error_count = 0
        self.turn_has_unresolved_error = False
        self.last_error_text = ""
        self.last_recovery_cands: list[str] = []
        self.file_locations = SourceBindings()
        self.file_location_hints = 0
        self.confirmed_moves: dict[str, tuple[str, str]] = {}
        self.observed_move_hints = 0
        self.update_tools(tools)

    def cite_observed_move(self, results: list[str], tool_messages: list[dict[str, Any]]) -> int | None:
        """Replace generic move history with the relevant receipt at the first failed read."""
        if self.observed_move_hints or not tool_messages:
            return None
        candidates = []
        records = self.records[-len(tool_messages):]
        for index, (record, raw) in enumerate(zip(records, results, strict=True)):
            name, args = record["tool"], record["args"]
            history = record.get("move_history")
            if (
                not isinstance(args, dict)
                or (not history and name not in _FILE_MUTATION_TARGET and name not in {"cd", "mv"})
            ):
                continue
            try:
                payload = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(payload, dict) or not payload:
                continue
            if "error" in payload:
                attempted = args.get("file_name")
                if not history or name not in _LOCAL_FILE_READS or not isinstance(attempted, str):
                    continue
                error = payload["error"]
                not_found = error in (
                    f"{name}: '{attempted}': No such file or directory",
                    f"{name}: {attempted}: No such file or directory",
                )
                for source, (path, receipt) in self.confirmed_moves.items():
                    folder, _, filename = path.rpartition("/")
                    stale = attempted == source and not_found
                    wrong_scope = folder and attempted == path and (
                        not_found or error == f"{name}: '{attempted}': Invalid character"
                    )
                    if (stale or wrong_scope) and (not folder or "cd" in self.schemas):
                        candidates.append((index, source, path, receipt, folder, filename))
            elif name == "cd" and "current_working_directory" in payload:
                self.confirmed_moves.clear()
                candidates.clear()
            elif name == "mv" or name in _FILE_MUTATION_TARGET:
                source, dest = args.get("source"), args.get("destination")
                touched = (source, dest) if name == "mv" else (args.get(_FILE_MUTATION_TARGET[name]),)
                self.confirmed_moves = {
                    old: binding for old, binding in self.confirmed_moves.items()
                    if old not in touched and binding[0].split("/")[0] not in touched
                }
                if name == "mv" and source != dest and all(
                    isinstance(part, str) and part not in ("", ".", "..") and "/" not in part
                    for part in (source, dest)
                ):
                    for path in (dest, f"{dest}/{source}"):
                        if payload.get("result") == f"'{source}' moved to '{path}'":
                            self.confirmed_moves[source] = path, record["eid"]
                            break

        for index, source, path, receipt, folder, filename in candidates:
            if self.confirmed_moves.get(source) != (path, receipt):
                continue
            record, message = records[index], tool_messages[index]
            name, history = record["tool"], record["move_history"]
            raw, marker, advice = message["content"].rpartition("\n[EGAB Adviser] ")
            ledger = f"[{record['eid']}] State ledger: {history}."
            advice = advice.replace(ledger, "", 1).replace(f"; {history}.", ".", 1).strip()
            if folder:
                citation = (f"{receipt} confirms the file moved into {folder!r}. "
                            f"If retrying {name}, verify the folder with cd, then use file_name={filename!r}.")
            else:
                citation = (f"{receipt} confirms the file is now named {filename!r}. "
                            f"If retrying {name}, check that name.")
            message["content"] = raw + marker + " ".join(filter(None, (advice, citation)))
            self.observed_move_hints += 1
            return index
        return None

    def file_location_note(self, results: list[str], *, covered_index: int | None = None) -> tuple[int, str] | None:
        """Find a still-current location for a failed local read in this tool batch."""
        if self.file_location_hints or not results:
            return None
        candidate = None
        for index, (record, raw_result) in enumerate(zip(self.records[-len(results):], results)):
            name, args = record["tool"], record["args"]
            if not isinstance(args, dict):
                continue
            if record["is_err"]:
                filename = args.get("file_name")
                if (
                    index == covered_index or candidate is not None or name not in _LOCAL_FILE_READS
                    or not {name, "cd"} <= self.schemas.keys()
                    or not isinstance(filename, str) or "/" in filename
                    or "No such file" not in raw_result
                ):
                    continue
                binding = self.file_locations.resolve(filename, filename)
                if binding is not None:
                    path, source = binding
                    candidate = index, name, filename, path, source
            elif name not in _FILESYSTEM_READS:
                self.file_locations.clear()
                candidate = None
            elif name == "find" and args.get("path", ".") == ".":
                try:
                    payload = json.loads(raw_result)
                except ValueError:
                    continue
                matches = payload.get("matches") if isinstance(payload, dict) else None
                if not isinstance(matches, list):
                    continue
                for text in matches:
                    if not isinstance(text, str) or not text.startswith("./"):
                        continue
                    path = PurePosixPath(text)
                    if len(path.parts) > 1 and not path.is_absolute() and ".." not in path.parts:
                        self.file_locations.remember(path.name, text, ref=record["eid"])
        if candidate is None:
            return None
        index, name, filename, path, source = candidate
        if self.file_locations.resolve(filename, filename) is None:
            return None
        self.file_location_hints += 1
        return (
            index,
            f"[EGAB Adviser] Find [{source}] returned {path!r}. {name} reads a local filename. "
            "The cd tool accepts one folder level per call. Check this location before searching again.",
        )

    def update_tools(self, tools: list[dict[str, Any]]) -> list[str]:
        previous_names = self.schemas.keys()
        self.schemas = {t["function"]["name"]: t["function"] for t in tools}
        self.tool_names = [t["function"]["name"] for t in tools]
        return sorted(self.schemas.keys() - previous_names)

    def start_turn(self) -> None:
        self.turn_reviews_used = 0
        self.turn_error_count = 0
        self.turn_has_unresolved_error = False
        self.last_error_text = ""
        self.last_recovery_cands = []

    def _is_inspect_tool(self, name: str) -> bool:
        parts = set(re.findall(r"[a-z]+", re.sub(r"([A-Z])", r" \1", name).lower()))
        return bool(parts & _INSPECT_WORDS)

    def reuse_large_tool_evidence(self, tool_name: str, res_str: str) -> str:
        """Reference exact repeats while keeping the first occurrence visible."""
        if len(res_str) < _LARGE_EVIDENCE_CHARS:
            return res_str
        try:
            payload = json.loads(res_str)
        except ValueError:
            return res_str
        if not isinstance(payload, dict):
            return res_str

        eid = self.records[-1]["eid"]
        has_large_field = False
        reused = 0
        for key, value in payload.items():
            serialized = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
            if len(serialized) < _LARGE_EVIDENCE_CHARS:
                continue
            has_large_field = True
            source = self.large_evidence_sources.setdefault((tool_name, key, serialized), eid)
            if source != eid:
                payload[key] = f"[Same value as {source} field {key!r}]"
                reused += 1
        if not has_large_field:
            return res_str

        body = json.dumps(payload, ensure_ascii=False) if reused else res_str
        note = f"\n[EGAB Evidence {eid}]"
        if reused:
            note += " The marked fields exactly match earlier values. Read those values at the cited evidence IDs."
        result = body + note
        if reused:
            self.large_fields_reused += reused
            self.large_evidence_chars_saved += len(res_str) - len(result)
        return result

    def reuse_large_list_result(self, tool_name: str, res_str: str) -> str:
        """Keep a complete first result for lists returned as JSON or Python text."""
        if len(res_str) < _LARGE_EVIDENCE_CHARS:
            return res_str
        value = res_str.strip()
        if not (value.startswith("[") and value.endswith("]")):
            return res_str

        eid = self.records[-1]["eid"]
        source = self.large_list_sources.setdefault((tool_name, res_str), eid)
        if source == eid:
            return f"{res_str}\n[EGAB Evidence {eid}]"

        result = f"[EGAB Evidence {eid}] This list exactly matches {source}. See {source} for the full list."
        self.large_list_results_reused += 1
        self.large_list_result_chars_saved += len(res_str) - len(result)
        return result

    @staticmethod
    def _stem_tokens(text: str) -> set[str]:
        out: set[str] = set()
        for tok in re.findall(r"[a-z]{3,}", text.lower()):
            if tok in {"the", "and", "for", "error", "found", "not", "tool", "before", "cannot", "must"}:
                continue
            out.add(tok)
            for suf in ("ied", "ing", "ed", "es", "s"):
                if len(tok) > len(suf) + 2 and tok.endswith(suf):
                    out.add(tok[: -len(suf)])
        return out

    def _matching_unused_tools(self, current_tool: str, hint_text: str) -> list[str]:
        tokens = self._stem_tokens(hint_text)
        scored: list[tuple[int, str]] = []
        scope = self._tool_scope(current_tool) if self.scoped_error_feedback else None
        for name in self.tool_names:
            if name in self.called_ok_tools or name == current_tool:
                continue
            if scope is not None and self._tool_scope(name) != scope:
                continue
            sch = self.schemas.get(name, {})
            name_toks = self._stem_tokens(name.replace("_", " ") + " " + re.sub(r"([A-Z])", r" \1", name))
            if self.scoped_error_feedback:
                name_toks -= {"all", "get", "list", "read", "check", "display", "search", "find", "info", "status"}
            if self.grounded_recovery and (not self._is_inspect_tool(name) or not tokens & name_toks):
                continue
            props = (sch.get("parameters") or {}).get("properties") or {}
            param_toks = self._stem_tokens(" ".join(props.keys()))
            desc_raw = sch.get("description", "")
            # Strip shared API boilerplate before "Tool description:" when present
            if "tool description:" in desc_raw.lower():
                desc_raw = re.split(r"tool description\s*:\s*", desc_raw, maxsplit=1, flags=re.IGNORECASE)[-1]
            desc_toks = self._stem_tokens(desc_raw)
            score = (
                4 * len(tokens & name_toks)
                + 2 * len(tokens & param_toks)
                + len(tokens & desc_toks)
            )
            if score > 0:
                scored.append((score, name))
        scored.sort(key=lambda x: (-x[0], x[1]))
        return [n for _, n in scored[:4]]

    def _tool_scope(self, name: str) -> str | None:
        description = self.schemas.get(name, {}).get("description", "").casefold()
        scope, marker, _ = description.partition("tool description:")
        return scope.strip() if marker and scope.startswith("this tool belongs to ") else None

    def _explicit_prerequisite(self, current_tool: str, low_error: str) -> str | None:
        scope = self._tool_scope(current_tool)
        if scope is None:
            return None
        precondition, *rest = re.split(r"\b(?:before|when)\b", low_error, maxsplit=1)
        if not rest or not re.search(r"\b(?:must|needs? to)\b", precondition):
            return None
        observed = self._stem_tokens(precondition)
        matches = []
        for name in self.tool_names:
            if name == current_tool or self._tool_scope(name) != scope or self._is_inspect_tool(name):
                continue
            words = re.findall(r"[a-z]{3,}", re.sub(r"([A-Z])", r" \1", name).lower())
            if len(words) >= 2 and words[0] in observed and observed.intersection(words[1:]):
                matches.append(name)
        return matches[0] if len(matches) == 1 else None

    def _documented_prerequisite_setting(self, tool: str, receipt: str, eid: str) -> str | None:
        parameters = self.schemas[tool].get("parameters") or {}
        required = parameters.get("required") or []
        if len(required) != 1:
            return None
        argument = required[0]
        field = (parameters.get("properties") or {}).get(argument, {})
        if field.get("type") not in {"integer", "float", "number"}:
            return None
        bounds = _LABELED_RANGE.search(field.get("description") or "")
        if not bounds:
            return None
        try:
            payload = json.loads(receipt)
        except ValueError:
            return None
        error = payload.get("error") if isinstance(payload, dict) else None
        if not isinstance(error, str):
            return None
        condition = re.split(r"\b(?:before|when)\b", error.casefold(), maxsplit=1)[0]
        if _NEGATION.search(condition):
            return None

        low, low_label, high, high_label = bounds.groups()
        if float(low) >= float(high) or low_label.casefold() == high_label.casefold():
            return None
        tokens = self._stem_tokens(condition)
        choices = [
            (number, label) for number, label in ((low, low_label), (high, high_label))
            if not _NEGATION.search(label.casefold()) and tokens & self._stem_tokens(label)
        ]
        if len(choices) != 1:
            return None
        number, label = choices[0]
        return (
            f"[{eid}] The public {tool} documentation labels "
            f"{argument}={number} as {label!r}. Check this setting against the rejection."
        )

    def observe_call(
        self, tool_name: str, raw_args: Any, res_str: str, *, cite_prerequisite_setting: bool = False,
    ) -> str | None:
        eid = f"E{len(self.records) + 1}"
        try:
            parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            canon_args = json.dumps(parsed_args, sort_keys=True, ensure_ascii=False)
        except Exception:
            parsed_args = {}
            canon_args = str(raw_args)

        is_err = _is_bfcl_error(res_str)
        is_read = self._is_inspect_tool(tool_name)
        result_digest = sha256(res_str.encode("utf-8")).digest() if is_read and not is_err else None
        sig = (tool_name, canon_args)
        prior = self.seen_calls.get(sig)
        call_epoch = self.read_epoch
        self.records.append({"eid": eid, "tool": tool_name, "args": parsed_args, "is_err": is_err})

        if not is_err:
            self.called_ok_tools.add(tool_name)
            self.turn_has_unresolved_error = False
            epoch_bumped = False
            # Update observed state ledger strictly from returned tool JSON/text
            try:
                payload = json.loads(res_str)
            except Exception:
                payload = None
            if isinstance(payload, dict):
                if isinstance(payload.get("current_working_directory"), str):
                    self.cwd = payload["current_working_directory"]
                    self.read_epoch += 1
                    epoch_bumped = True
                if isinstance(payload.get("current_directory_content"), list):
                    key = self.cwd or "."
                    self.dir_contents[key] = [str(x) for x in payload["current_directory_content"][:25]]
                for k in ("account_id", "balance", "booking_id", "watchlist", "fuelLevel", "remainingUnlockedDoors", "engineState", "brakePedalStatus", "sorted_content"):
                    if k in payload:
                        self.observed_kv.append(f"{eid}.{k}={str(payload[k])[:80]}")
                if isinstance(payload.get("result"), str) and ("moved to" in payload["result"] or "copied to" in payload["result"]):
                    self.move_notes.append(f"{eid}: {payload['result']}")
                    self.read_epoch += 1
                    epoch_bumped = True
            if not epoch_bumped and not is_read:
                self.read_epoch += 1
        else:
            self.turn_has_unresolved_error = True
            self.turn_error_count += 1
            self.last_error_text = res_str[:220]
            self.last_recovery_cands = []

        self.seen_calls[sig] = (eid, is_err, self.read_epoch, result_digest)

        notes: list[str] = []
        if prior is not None:
            peid, perr, pepoch, previous_digest = prior
            if is_err and perr and pepoch == call_epoch:
                notes.append(f"Duplicate of failed {peid}; do not repeat identical arguments — adjust inputs or switch tools.")
            elif pepoch == call_epoch and result_digest is not None and result_digest == previous_digest:
                notes.append(f"Identical read to {peid}; the returned values match.")

        if is_err:
            if tool_name not in self.schemas:
                notes.append(
                    f"[{eid}] '{tool_name}' is not in the currently declared tools; "
                    "use only declared tools or tell the user if that function is missing."
                )
            else:
                sch = self.schemas[tool_name]
                params = sch.get("parameters") or {}
                props = params.get("properties") or {}
                req = params.get("required") or []
                low_err = res_str.lower()

                rejected_arg = re.fullmatch(
                    r"Error during execution: (?:[\w.]+\.)?" + re.escape(tool_name)
                    + r"\(\) got an unexpected keyword argument '([A-Za-z_]\w*)'", res_str,
                ) if self.precise_argument_feedback else None
                if rejected_arg and rejected_arg[1] in parsed_args:
                    key = rejected_arg[1]
                    missing = [name for name in req if name not in parsed_args and name != key]
                    note = f"[{eid}] {tool_name} rejected {key!r} in this call. Omit that field if retrying."
                    if missing:
                        note += f" The schema still requires {missing!r}. Obtain values from the request or an observation."
                    notes.append(note)
                    self.precise_argument_hints += 1
                elif "unexpected keyword argument" in low_err or "missing " in low_err or "positional argument" in low_err or "typeerror" in low_err:
                    prop_desc = {k: v.get("type", "string") for k, v in props.items()}
                    notes.append(f"[{eid}] Schema check for {tool_name}: required={req}, allowed_params={prop_desc}.")

                has_slash = isinstance(parsed_args, dict) and any(
                    isinstance(v, str) and "/" in v
                    for k, v in parsed_args.items()
                    if k in ("source", "destination", "file_name", "path", "folder")
                )
                if "path not allowed in destination" in low_err or (
                    has_slash and ("no such file" in low_err or "invalid character" in low_err or "not a directory" in low_err)
                ):
                    cd_hint = " Call cd(folder=...) first to navigate into that directory." if "cd" in self.schemas else ""
                    notes.append(
                        f"[{eid}] Do not include '/' paths in file arguments; file tools operate only in the current working directory "
                        f"(tracked cwd={self.cwd or '.'!r}).{cd_hint}"
                    )

                if "no such file or directory" in low_err or "no such file" in low_err or "invalid character" in low_err:
                    state_bits = []
                    if self.cwd:
                        state_bits.append(f"tracked cwd={self.cwd!r}")
                    if self.dir_contents:
                        latest_dir = self.cwd if self.cwd in self.dir_contents else next(reversed(self.dir_contents))
                        state_bits.append(f"ls({latest_dir!r})={self.dir_contents[latest_dir][:12]}")
                    if self.move_notes:
                        move_history = f"recent moves={self.move_notes[-2:]}"
                        self.records[-1]["move_history"] = move_history
                        state_bits.append(move_history)
                    if state_bits:
                        notes.append(f"[{eid}] State ledger: " + "; ".join(state_bits) + ".")
                    elif "ls" in self.schemas and not has_slash:
                        notes.append(f"[{eid}] Inspect current directory/files with pwd()/ls() before retrying path.")

                if "not found in database" in low_err or "file exists" in low_err or "cannot " in low_err or "must be " in low_err or "needs to be " in low_err or "must press " in low_err:
                    schema_clues = []
                    for pk, pv in props.items():
                        desc = str(pv.get("description", ""))
                        if desc:
                            schema_clues.append(f"{pk}: {desc[:160]}")
                    matching_text = res_str if self.grounded_recovery else res_str + " " + " ".join(schema_clues)
                    prerequisite = None
                    if self.scoped_error_feedback or cite_prerequisite_setting:
                        prerequisite = self._explicit_prerequisite(tool_name, low_err)
                    setting = None
                    if prerequisite and cite_prerequisite_setting and not self.prerequisite_setting_hints:
                        setting = self._documented_prerequisite_setting(prerequisite, res_str, eid)
                    if not self.scoped_error_feedback and not setting:
                        prerequisite = None
                    candidates = [prerequisite] if prerequisite else self._matching_unused_tools(tool_name, matching_text)
                    self.last_recovery_cands = candidates
                    if prerequisite:
                        self.explicit_prerequisite_hints += 1
                        if setting:
                            notes.append(setting)
                            self.prerequisite_setting_hints += 1
                        else:
                            notes.append(f"[{eid}] The error describes a prerequisite matching {prerequisite}. Check its declared parameters against the requested action and observed state.")
                    elif schema_clues:
                        notes.append(f"[{eid}] Schema fields: {'; '.join(schema_clues[:3])}.")
                    if candidates and not prerequisite:
                        notes.append(f"[{eid}] Consider related unused tools: {candidates[:4]}.")

        if not notes:
            return None
        self.advisories_emitted += 1
        return "[EGAB Adviser] " + " ".join(notes)

    def review_before_end_turn(self, *, step: int) -> str | None:
        # Only probe early abandonment (1-2 errors in turn with concrete state/candidate clues);
        # avoid forcing loops when the model already failed >=3 times (e.g., miss_func withheld tool).
        if not self.turn_has_unresolved_error or self.turn_error_count > 2:
            return None
        if not self.last_recovery_cands and not self.cwd and not self.move_notes:
            return None
        if step >= MAXIMUM_STEP_LIMIT - 2 or self.turn_reviews_used >= 1:
            return None
        self.turn_reviews_used += 1
        self.reviews_used += 1
        self.advisories_emitted += 1
        state_bits = []
        if self.cwd:
            state_bits.append(f"cwd={self.cwd!r}")
        if self.move_notes:
            state_bits.append(f"recent_moves={self.move_notes[-2:]}")
        return (
            f"[EGAB Recovery Check] Your last tool call returned an error ({self.last_error_text}). "
            + (f"State ledger: {'; '.join(state_bits)}. " if state_bits else "")
            + (f"Related unused tools: {self.last_recovery_cands}. " if self.last_recovery_cands else "")
            + "If fixable with the available tools, resolve it; only end the turn if a required tool or parameter is genuinely missing."
        )


def decode_fc_to_python_calls(tool_calls: list[dict[str, Any]]) -> list[str]:
    calls: list[str] = []
    for tc in tool_calls:
        fn = (tc.get("function") or {}).get("name", "")
        raw_args = (tc.get("function") or {}).get("arguments", "{}")
        args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
        if not isinstance(args, dict):
            raise ValueError("tool arguments must decode to dict")
        calls.append(f"{fn}({','.join(f'{k}={repr(v)}' for k, v in args.items())})")
    return calls


def call_chat_model(
    base_url: str,
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    *,
    temperature: float = 0.0,
    max_tokens: int = 1024,
    seed: int = 42,
    timeout: float = 120.0,
) -> tuple[dict[str, Any], dict[str, int]]:
    url = base_url.rstrip("/") + "/chat/completions"
    body_obj: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "seed": seed,
    }
    if tools:
        body_obj["tools"] = tools
    payload = json.dumps(body_obj).encode("utf-8")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(
                url, data=payload, headers={"Content-Type": "application/json"}, method="POST"
            )
            with opener.open(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            msg = data["choices"][0]["message"]
            usage = data.get("usage") or {}
            clean_msg: dict[str, Any] = {"role": "assistant", "content": msg.get("content")}
            if msg.get("tool_calls"):
                clean_msg["tool_calls"] = msg["tool_calls"]
            return clean_msg, {
                "prompt_tokens": int(usage.get("prompt_tokens", 0) or 0),
                "completion_tokens": int(usage.get("completion_tokens", 0) or 0),
                "total_tokens": int(usage.get("total_tokens", 0) or 0),
            }
        except Exception as exc:
            last_err = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Chat completion failed after retries: {last_err}")


def run_bfcl_episode(
    entry: dict[str, Any],
    ground_truth: list[list[str]],
    *,
    category: str,
    arm: str,
    base_url: str,
    model: str,
    max_tokens: int = 1024,
    temperature: float = 0.0,
    seed: int = 42,
    grounded_recovery: bool = False,
    reuse_large_tool_evidence: bool = False,
    reuse_large_list_results: bool = False,
    scoped_error_feedback: bool = False,
    precise_argument_feedback: bool = False,
    cite_file_location: bool = False,
    cite_explicit_outcome: bool = False,
    cite_observed_move: bool = False,
    cite_prerequisite_setting: bool = False,
    cite_tool_catalog_change: bool = False,
    cite_catalog_prior_results: bool = False,
) -> dict[str, Any]:
    t0 = time.monotonic()
    test_entry = copy.deepcopy(entry)
    test_id = test_entry["id"]
    run_nonce = f"{arm}_{threading.get_ident()}_{int(t0 * 1000)}"
    holdout_fn: dict[str, list[dict[str, Any]]] = test_entry.get("missed_function", {})
    is_long = "long_context" in category or "composite" in category

    # Initialize isolated Python state instances
    with _EXEC_LOCK:
        execute_multi_turn_func_call(
            [],
            test_entry.get("initial_config", {}),
            test_entry["involved_classes"],
            f"infer_{run_nonce}",
            test_id,
            long_context=is_long,
            is_evaL_run=False,
        )

    messages: list[dict[str, Any]] = []
    tools = compile_bfcl_tools(test_entry["function"])
    adviser = BfclEvidenceAdviser(
        tools, grounded_recovery=grounded_recovery, scoped_error_feedback=scoped_error_feedback,
        precise_argument_feedback=precise_argument_feedback,
    ) if arm == "baseline-egab" else None
    decoded_turns: list[list[list[str]]] = []
    force_quit = False
    model_error: str | None = None
    tot_prompt_tokens = 0
    tot_completion_tokens = 0
    tool_calls_total = 0
    tool_errors_total = 0
    recovered_text_calls: list[dict[str, Any]] = []
    outcome_note_sent = False
    outcome_contracts = {}
    catalog_change_hints = 0

    def register_outcome_contracts(functions):
        for function in functions:
            outcome_contracts[function["name"]] = (function.get("response") or {}).get("properties") or {}

    if adviser is not None and cite_explicit_outcome:
        register_outcome_contracts(test_entry["function"])

    try:
        for turn_idx, user_msgs in enumerate(test_entry["question"]):
            turn_msgs = copy.deepcopy(user_msgs)
            if str(turn_idx) in holdout_fn:
                test_entry["function"].extend(holdout_fn[str(turn_idx)])
                if adviser is not None and cite_explicit_outcome:
                    register_outcome_contracts(holdout_fn[str(turn_idx)])
                tools = compile_bfcl_tools(test_entry["function"])
                follow_up = DEFAULT_USER_PROMPT_FOR_ADDITIONAL_FUNCTION_FC
                if adviser is not None:
                    added = adviser.update_tools(tools)
                    if (cite_tool_catalog_change or cite_catalog_prior_results) and turn_idx > 0 and added:
                        follow_up += catalog_change_note(added, messages, cite_prior_results=cite_catalog_prior_results)
                        catalog_change_hints += 1
                turn_msgs = [{"role": "user", "content": follow_up}]
            messages.extend(turn_msgs)
            if adviser is not None:
                adviser.start_turn()

            turn_decoded: list[list[str]] = []
            step = 0
            while True:
                msg, usage = call_chat_model(
                    base_url,
                    model,
                    messages,
                    tools,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    seed=seed,
                )
                tot_prompt_tokens += usage["prompt_tokens"]
                tot_completion_tokens += usage["completion_tokens"]
                if adviser is not None and grounded_recovery and not msg.get("tool_calls"):
                    content = msg.get("content") or ""
                    recovered = unparsed_tool_call(content, tools, call_id=f"call_egab_{turn_idx}_{step}")
                    if recovered is not None:
                        function = recovered["function"]
                        signature = function["name"], function["arguments"]
                        previous = adviser.seen_calls.get(signature)
                        if previous is None or previous[2] != adviser.read_epoch:
                            recovered_text_calls.append({"turn": turn_idx, "step": step, "content": content})
                            msg = {"role": "assistant", "content": None, "tool_calls": [recovered]}
                messages.append(msg)
                tcs = msg.get("tool_calls") or []
                if not tcs:
                    if adviser is not None:
                        rev = adviser.review_before_end_turn(step=step)
                        if rev is not None:
                            messages.append({"role": "user", "content": rev})
                            step += 1
                            continue
                    break
                try:
                    decoded_step = decode_fc_to_python_calls(tcs)
                except Exception:
                    break
                if is_empty_execute_response(decoded_step):
                    break
                turn_decoded.append(decoded_step)

                with _EXEC_LOCK:
                    exec_results, _ = execute_multi_turn_func_call(
                        decoded_step,
                        test_entry.get("initial_config", {}),
                        test_entry["involved_classes"],
                        f"infer_{run_nonce}",
                        test_id,
                        long_context=is_long,
                        is_evaL_run=False,
                    )
                batch_start = len(messages)
                for res_str, tc in zip(exec_results, tcs):
                    tool_calls_total += 1
                    if _is_bfcl_error(res_str):
                        tool_errors_total += 1
                    out_content = res_str
                    if adviser is not None:
                        tool_name = (tc.get("function") or {}).get("name", "")
                        adv = adviser.observe_call(
                            tool_name,
                            (tc.get("function") or {}).get("arguments", "{}"),
                            res_str,
                            cite_prerequisite_setting=cite_prerequisite_setting and len(tcs) == 1
                            and step < MAXIMUM_STEP_LIMIT,
                        )
                        if reuse_large_tool_evidence:
                            out_content = adviser.reuse_large_tool_evidence(tool_name, res_str)
                        if reuse_large_list_results and out_content == res_str:
                            out_content = adviser.reuse_large_list_result(tool_name, res_str)
                        if adv:
                            out_content = f"{out_content}\n{adv}"
                        if (cite_explicit_outcome and not outcome_note_sent and len(tcs) == 1
                                and step < MAXIMUM_STEP_LIMIT and not _is_bfcl_error(res_str)
                                and (fields := outcome_contracts.get(tool_name))):
                            try:
                                values = json.loads(res_str)
                            except ValueError:
                                values = None
                            field = declared_negative_outcome(values, fields)
                            if field is not None:
                                note = outcome_note(tool_name, f"Receipt E{tool_calls_total}", field)
                                out_content += "\n" + note
                                outcome_note_sent = True
                    messages.append({"role": "tool", "content": out_content, "tool_call_id": tc["id"]})

                if (
                    adviser is not None and (cite_observed_move or cite_file_location)
                    and len(messages) > batch_start and step < MAXIMUM_STEP_LIMIT
                ):
                    batch_messages = messages[batch_start:]
                    batch_results = exec_results[:len(batch_messages)]
                    move_index = None
                    if cite_observed_move:
                        move_index = adviser.cite_observed_move(batch_results, batch_messages)
                    if cite_file_location:
                        location = adviser.file_location_note(batch_results, covered_index=move_index)
                        if location is not None:
                            offset, note = location
                            batch_messages[offset]["content"] += "\n" + note

                step += 1
                if step > MAXIMUM_STEP_LIMIT:
                    force_quit = True
                    break

            decoded_turns.append(turn_decoded)
            if force_quit:
                break
    except Exception as exc:
        model_error = str(exc)

    if model_error is not None or force_quit or len(decoded_turns) != len(ground_truth):
        valid = False
        eval_error = {
            "error_type": "multi_turn:force_terminated" if force_quit else "multi_turn:model_error",
            "error_message": model_error or "Force terminated after MAXIMUM_STEP_LIMIT",
        }
    else:
        with _EXEC_LOCK:
            check = multi_turn_checker(
                decoded_turns,
                ground_truth,
                entry,
                category,
                f"eval_{run_nonce}",
            )
        valid = bool(check.get("valid"))
        eval_error = None if valid else {
            "error_type": check.get("error_type"),
            "error_message": check.get("error_message"),
        }

    return {
        "id": test_id,
        "category": category,
        "arm": arm,
        "valid": valid,
        "force_quit": force_quit,
        "model_error": model_error,
        "eval_error": eval_error,
        "turns_completed": len(decoded_turns),
        "turns_expected": len(ground_truth),
        "tool_calls": tool_calls_total,
        "tool_errors": tool_errors_total,
        "prompt_tokens": tot_prompt_tokens,
        "completion_tokens": tot_completion_tokens,
        "total_tokens": tot_prompt_tokens + tot_completion_tokens,
        "elapsed_s": round(time.monotonic() - t0, 3),
        "adviser_stats": {
            "advisories_emitted": adviser.advisories_emitted if adviser else 0,
            "reviews_used": adviser.reviews_used if adviser else 0,
            "large_fields_reused": adviser.large_fields_reused if adviser else 0,
            "large_evidence_chars_saved": adviser.large_evidence_chars_saved if adviser else 0,
            "large_list_results_reused": adviser.large_list_results_reused if adviser else 0,
            "large_list_result_chars_saved": adviser.large_list_result_chars_saved if adviser else 0,
            "explicit_prerequisite_hints": adviser.explicit_prerequisite_hints if adviser else 0,
            "prerequisite_setting_hints": adviser.prerequisite_setting_hints if adviser else 0,
            "catalog_change_hints": catalog_change_hints,
            "precise_argument_hints": adviser.precise_argument_hints if adviser else 0,
            "file_location_hints": adviser.file_location_hints if adviser else 0,
            "observed_move_hints": adviser.observed_move_hints if adviser else 0,
            "outcome_hints": int(outcome_note_sent),
        },
        "decoded_turns": decoded_turns,
        "messages": messages,
        "recovered_text_calls": recovered_text_calls,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="BFCL v4 Multi-Turn Baseline vs Baseline+EGAB runner.")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--base-url", default="http://127.0.0.1:18879/v1")
    ap.add_argument("--model", default="qwen2.5-7b-instruct")
    ap.add_argument("--categories", nargs="+", default=list(CATEGORIES), choices=list(CATEGORIES))
    ap.add_argument("--arms", nargs="+", default=["baseline"], choices=["baseline", "baseline-egab"])
    ap.add_argument("--limit-per-cat", type=int, default=0, help="Optional first N tasks per category.")
    ap.add_argument("--stride", type=int, default=1, help="Optional stride when sampling per category (e.g. 20 -> 10 diverse tasks/cat).")
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--max-tokens", type=int, default=1024)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--grounded-recovery", action="store_true")
    ap.add_argument("--precise-argument-feedback", action="store_true")
    ap.add_argument("--cite-file-location", action="store_true",
                    help="Cite a unique observed location after a local file read fails.")
    ap.add_argument("--cite-explicit-outcome", action="store_true",
                    help="Cite a false outcome explicitly defined by the public response schema.")
    ap.add_argument("--cite-observed-move", action="store_true",
                    help="Cite the matching move receipt and local filename after a rejected file read.")
    ap.add_argument("--cite-prerequisite-setting", action="store_true",
                    help="Cite a documented setting that matches a tool's stated prerequisite.")
    ap.add_argument("--cite-tool-catalog-change", action="store_true",
                    help="Name newly available tools when the user revisits the preceding request.")
    ap.add_argument("--cite-catalog-prior-results", action="store_true",
                    help="Name newly available tools and cite their prior results for the preceding request.")
    ap.add_argument("--reuse-large-tool-evidence", action="store_true",
                    help="Reference earlier identical large JSON fields in EGAB tool results.")
    ap.add_argument("--reuse-large-list-results", action="store_true",
                    help="Reference earlier identical large lists returned by the same tool.")
    ap.add_argument("--scoped-error-feedback", action="store_true",
                    help="Use the failed tool's API family and explicitly stated prerequisites in EGAB feedback.")
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    tasks: list[tuple[str, dict[str, Any], list[list[str]]]] = []
    for cat in args.categories:
        entries, answers = load_bfcl_category(cat)
        if args.stride > 1:
            entries = entries[:: args.stride]
        if args.limit_per_cat > 0:
            entries = entries[: args.limit_per_cat]
        for entry in entries:
            tasks.append((cat, entry, answers[entry["id"]]))

    summary: dict[str, Any] = {
        "meta": {
            "benchmark": "BFCL v4 Multi-Turn",
            "n_tasks": len(tasks),
            "categories": args.categories,
            "model": args.model,
            "arms": args.arms,
            "max_tokens": args.max_tokens,
            "temperature": args.temperature,
            "seed": args.seed,
            "grounded_recovery": args.grounded_recovery,
            "reuse_large_tool_evidence": args.reuse_large_tool_evidence,
            "reuse_large_list_results": args.reuse_large_list_results,
            "scoped_error_feedback": args.scoped_error_feedback,
            "precise_argument_feedback": args.precise_argument_feedback,
            "cite_file_location": args.cite_file_location,
            "cite_explicit_outcome": args.cite_explicit_outcome,
            "cite_observed_move": args.cite_observed_move,
            "cite_prerequisite_setting": args.cite_prerequisite_setting,
            "cite_tool_catalog_change": args.cite_tool_catalog_change,
            "cite_catalog_prior_results": args.cite_catalog_prior_results,
        },
        "arms": {},
    }

    for arm in args.arms:
        out_jsonl = args.out_dir / f"{arm}.jsonl"
        existing: dict[str, dict[str, Any]] = {}
        if out_jsonl.exists():
            for line in out_jsonl.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    existing[row["id"]] = row
        todo = [t for t in tasks if t[1]["id"] not in existing]
        rows = list(existing.values())
        print(f"[{arm}] running {len(todo)} BFCL tasks (cached: {len(existing)})...", flush=True)
        if todo:
            with ThreadPoolExecutor(max_workers=args.workers) as ex, out_jsonl.open("a", encoding="utf-8") as fh:
                futs = {
                    ex.submit(
                        run_bfcl_episode,
                        entry,
                        gt,
                        category=cat,
                        arm=arm,
                        base_url=args.base_url,
                        model=args.model,
                        max_tokens=args.max_tokens,
                        temperature=args.temperature,
                        seed=args.seed,
                        grounded_recovery=args.grounded_recovery,
                        reuse_large_tool_evidence=args.reuse_large_tool_evidence,
                        reuse_large_list_results=args.reuse_large_list_results,
                        scoped_error_feedback=args.scoped_error_feedback,
                        precise_argument_feedback=args.precise_argument_feedback,
                        cite_file_location=args.cite_file_location,
                        cite_explicit_outcome=args.cite_explicit_outcome,
                        cite_observed_move=args.cite_observed_move,
                        cite_prerequisite_setting=args.cite_prerequisite_setting,
                        cite_tool_catalog_change=args.cite_tool_catalog_change,
                        cite_catalog_prior_results=args.cite_catalog_prior_results,
                    ): entry["id"]
                    for cat, entry, gt in todo
                }
                done_cnt = 0
                for fut in as_completed(futs):
                    res = fut.result()
                    rows.append(res)
                    fh.write(json.dumps(res, ensure_ascii=False) + "\n")
                    fh.flush()
                    done_cnt += 1
                    if done_cnt % 20 == 0 or done_cnt == len(todo):
                        ok_n = sum(1 for r in rows if r["valid"])
                        print(f"  [{arm}] {len(rows)}/{len(tasks)} valid={ok_n}/{len(rows)} ({100*ok_n/len(rows):.2f}%)", flush=True)
        by_cat = {}
        for cat in args.categories:
            c_rows = [r for r in rows if r["category"] == cat]
            ok_c = sum(1 for r in c_rows if r["valid"])
            by_cat[cat] = {"n": len(c_rows), "valid": ok_c, "rate": round(ok_c / len(c_rows), 4) if c_rows else 0.0}
        ok_tot = sum(1 for r in rows if r["valid"])
        n = len(rows)
        summary["arms"][arm] = {
            "n": n,
            "valid": ok_tot,
            "rate": round(ok_tot / n, 4) if n else 0.0,
            "model_errors": sum(1 for r in rows if r["model_error"]),
            "force_quits": sum(1 for r in rows if r["force_quit"]),
            "mean_tool_calls": round(sum(r["tool_calls"] for r in rows) / n, 3) if n else 0.0,
            "mean_tool_errors": round(sum(r["tool_errors"] for r in rows) / n, 3) if n else 0.0,
            "mean_tokens": round(sum(r["total_tokens"] for r in rows) / n, 1) if n else 0.0,
            "large_fields_reused": sum(r["adviser_stats"].get("large_fields_reused", 0) for r in rows),
            "large_evidence_chars_saved": sum(r["adviser_stats"].get("large_evidence_chars_saved", 0) for r in rows),
            "large_list_results_reused": sum(r["adviser_stats"].get("large_list_results_reused", 0) for r in rows),
            "large_list_result_chars_saved": sum(r["adviser_stats"].get("large_list_result_chars_saved", 0) for r in rows),
            "explicit_prerequisite_hints": sum(r["adviser_stats"].get("explicit_prerequisite_hints", 0) for r in rows),
            "prerequisite_setting_hints": sum(r["adviser_stats"].get("prerequisite_setting_hints", 0) for r in rows),
            "catalog_change_hints": sum(r["adviser_stats"].get("catalog_change_hints", 0) for r in rows),
            "observed_move_hints": sum(r["adviser_stats"].get("observed_move_hints", 0) for r in rows),
            "by_category": by_cat,
        }
    (args.out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
