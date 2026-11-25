"""Select citable passages from the local manuals supplied for one problem."""

from __future__ import annotations

import hashlib
import heapq
import re
import unicodedata
from collections.abc import Iterable, Iterator
from os import PathLike
from pathlib import Path


_PASSAGE_CHARS = 900
_HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+")
_WORD = re.compile(r"[^\W_]+")
_HEADING = re.compile(r"^ {0,3}#{1,6}\s+(.+?)\s*#*\s*$")
_STOP = set("""
a an and are as at be by can could do does for from given how i in into is it its
me my of on or should show so that the their this to use using we what when which
with would you your calculate compute determine find explain please problem
如何 怎样 怎么 为什么 什么 是否 哪些 这个 那个 一个 进行 可以 应该 以及 我们 的 了 和 与 请
""".split())


def _terms(text: str) -> set[str]:
    text = unicodedata.normalize("NFKC", text).casefold()
    tokens = set(_WORD.findall(_HAN.sub(" ", text)))
    for run in _HAN.findall(text):
        if len(run) == 1:
            tokens.add(run)
        else:
            tokens.update(run[i:i + 2] for i in range(len(run) - 1))
    return tokens - _STOP


def _passages(path: Path) -> Iterator[tuple[str, int, int, str]]:
    title, start, block = path.stem, 0, ""
    with path.open(encoding="utf-8-sig", newline="") as source:
        for number, line in enumerate(source, 1):
            heading = _HEADING.match(line.rstrip("\r\n")) if path.suffix.lower() != ".txt" else None
            if block and (not line.strip() or heading or len(block) + len(line) > _PASSAGE_CHARS):
                yield title, start, number - 1, block.rstrip("\r\n")
                block = ""
            if heading:
                title = heading[1]
            elif line.strip():
                if not block:
                    start = number
                block += line
                # Very long scientific prose lines still need searchable, quotable tails.
                while len(block.rstrip("\r\n")) > _PASSAGE_CHARS:
                    end = block.rfind(" ", _PASSAGE_CHARS // 2, _PASSAGE_CHARS)
                    end = end + 1 if end >= 0 else _PASSAGE_CHARS
                    yield title, start, number, block[:end]
                    block = block[end:]
                    start = number
        if block:
            yield title, start, number, block.rstrip("\r\n")


def select_problem_sources(
    question: str, paths: Iterable[str | PathLike[str]], *, limit: int = 4
) -> list[dict[str, str]]:
    """Search only explicit UTF-8 Markdown/text files; missing or unreadable inputs raise.

    Match literal words and Chinese bigrams in the passage or its section title.
    Locators use one-based, inclusive physical lines.
    """
    if not isinstance(limit, int) or limit < 0:
        raise ValueError("limit must be a nonnegative integer")
    query = _terms(question)
    if not query or not limit:
        return []
    if isinstance(paths, (str, PathLike)):
        paths = (paths,)
    files = sorted({Path(p).expanduser().resolve() for p in paths})

    def matches():
        for path in files:
            if path.suffix.lower() not in {".md", ".markdown", ".txt"}:
                raise ValueError(f"expected a Markdown or plain-text source: {path}")
            for title, start, end, excerpt in _passages(path):
                terms = _terms(excerpt)
                # A single Han symbol (e.g. 熵) also matches within a longer phrase.
                terms.update(t for t in query if len(t) == 1 and _HAN.fullmatch(t) and t in excerpt)
                common = query & terms
                in_title = query & _terms(title)
                if common or in_title:
                    score = (len(common | in_title), len(common), len(common) / max(1, len(terms)))
                    yield score, path, title, start, end, excerpt

    # Input paths and passage order are deterministic, so equal scores stay stable.
    selected = heapq.nlargest(limit, matches(), key=lambda row: row[0])
    result = []
    for _, path, title, start, end, excerpt in selected:
        locator = f"{path}#L{start}" + (f"-L{end}" if end != start else "")
        ref = hashlib.sha256(f"{locator}\0{excerpt}".encode()).hexdigest()[:20]
        result.append({"ref": f"SRC-{ref}", "title": title, "locator": locator, "excerpt": excerpt})
    return result


_CAUTION_RE = re.compile(
    r"\b(?:legacy|deprecated|obsolete|superseded|archived|historical|outdated|"
    r"batch[-_\s]?[a0-2]\b|previous\s+(?:rig|model|instrument)|do\s+not\s+use\s+for|"
    r"wrong\s+(?:regime|domain)|mismatch)\b",
    re.I,
)
_CONSTRAINT_RE = re.compile(
    r"\b(?:limit|ceiling|threshold|saturat\w*|truncat\w*|runaway|cutoff|switch\w*|"
    r"auto[-_\s]?rang\w*|unit\w*|must\s+not|valid\s+only|tare|offset|margin)\b",
    re.I,
)


def classify_source_role(source: dict[str, str]) -> str:
    """Heuristically classify a retrieved source snippet by its epistemic role without touching task ground truth."""
    title = str(source.get("title") or "")
    body = str(source.get("excerpt") or "")
    combined = f"{title} {body}"
    if _CAUTION_RE.search(title) or _CAUTION_RE.search(body[:220]):
        return "LEGACY_OR_CAUTION"
    if _CONSTRAINT_RE.search(combined):
        return "LOCAL_CONSTRAINT"
    return "MODEL_OR_METHOD"


def compile_evidence_brief(sources: Iterable[dict[str, str]], *, max_chars_per_item: int = 900) -> str:
    """Compile retrieved passages into a role-separated evidence brief (constraints first, legacy cautions quarantined)."""
    grouped: dict[str, list[dict[str, str]]] = {
        "LOCAL_CONSTRAINT": [],
        "MODEL_OR_METHOD": [],
        "LEGACY_OR_CAUTION": [],
    }
    for src in sources:
        grouped[classify_source_role(src)].append(dict(src))

    sections = []
    labels = [
        ("LOCAL_CONSTRAINT", "[Validated Constraints & Telemetry Rules]"),
        ("MODEL_OR_METHOD", "[Candidate Mechanisms & Diagnostic Equations]"),
        ("LEGACY_OR_CAUTION", "[Legacy / Scope Cautions — verify applicability before relying]"),
    ]
    for role, header in labels:
        items = grouped[role]
        if not items:
            continue
        lines = [header]
        for s in items:
            excerpt = str(s["excerpt"])
            tail = " [excerpt shortened]" if len(excerpt) > max_chars_per_item else ""
            lines.append(f"- {s['ref']} ({s['title']}): {excerpt[:max_chars_per_item]}{tail}")
        sections.append("\n".join(lines))
    return "Evidence Brief (screened by role):\n" + "\n\n".join(sections) if sections else ""
