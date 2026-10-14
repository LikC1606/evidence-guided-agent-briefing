#!/usr/bin/env python3
"""Fetch LeetCode *hard* problems from the public GraphQL endpoint.

Reflexion's code experiments use LeetCode-Hard (Shinn et al. 2023, and the LeetcodeHardGym
release). The official pipeline submits code to LeetCode's judge, which needs a signed-in
session cookie. This fetcher instead pulls the problem statements and examples from the public
endpoint so the benchmark can be graded locally and offline - the arms all face the same
tests, so the swap costs comparability with the paper's absolute numbers, not with our own
contrasts. Recorded as "protocol reuse, offline judge".
"""
from __future__ import annotations

import argparse
import html
import json
import re
import time
import urllib.request
from pathlib import Path

ENDPOINT = "https://leetcode.com/graphql"
HEADERS = {
    "Content-Type": "application/json",
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36",
    "Referer": "https://leetcode.com/problemset/all/",
}

LIST_QUERY = """
query problemsetQuestionList($categorySlug: String, $limit: Int, $skip: Int,
                             $filters: QuestionListFilterInput) {
  problemsetQuestionList: questionList(categorySlug: $categorySlug, limit: $limit,
                                       skip: $skip, filters: $filters) {
    total: totalNum
    questions: data { titleSlug title difficulty }
  }
}"""

Q_QUERY = """
query questionData($titleSlug: String!) {
  question(titleSlug: $titleSlug) {
    questionFrontendId
    title
    titleSlug
    difficulty
    content
    exampleTestcases
    codeSnippets { langSlug code }
    hints
    isPaidOnly
  }
}"""


def post(query: str, variables: dict, retries: int = 4) -> dict:
    body = json.dumps({"query": query, "variables": variables}).encode()
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(ENDPOINT, data=body, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=40) as resp:
                return json.loads(resp.read().decode())
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"graphql failed: {last}")


def list_hard(limit: int) -> list[dict]:
    out, skip = [], 0
    while len(out) < limit:
        page = post(LIST_QUERY, {"categorySlug": "", "limit": 50, "skip": skip,
                                 "filters": {"difficulty": "HARD"}})
        questions = page["data"]["problemsetQuestionList"]["questions"]
        if not questions:
            break
        out.extend(questions)
        skip += 50
        time.sleep(0.6)
    return out[:limit]


def strip_html(content: str) -> str:
    text = re.sub(r"<sup>(.*?)</sup>", r"^\1", content or "")
    text = re.sub(r"<sub>(.*?)</sub>", r"_\1", text)
    text = re.sub(r"<br\s*/?>", "\n", text)
    text = re.sub(r"</p>", "\n", text)
    text = re.sub(r"<li>", "\n- ", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    return "\n".join(line.rstrip() for line in text.splitlines()).strip()


def python_snippet(snippets: list[dict]) -> str:
    for s in snippets or []:
        if s.get("langSlug") == "python3":
            return s.get("code", "")
    return ""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=180)
    args = ap.parse_args()

    listing = list_hard(args.limit)
    print(f"hard problems listed: {len(listing)}", flush=True)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    kept = 0
    with out.open("w") as fh:
        for i, item in enumerate(listing, 1):
            slug = item["titleSlug"]
            try:
                data = post(Q_QUERY, {"titleSlug": slug})["data"]["question"]
            except Exception as exc:  # noqa: BLE001
                print(f"  [{i}] {slug}: FAILED {exc}", flush=True)
                continue
            if not data or data.get("isPaidOnly"):
                continue
            snippet = python_snippet(data.get("codeSnippets"))
            if "class Solution" not in snippet:
                # Non-class problems (design/SQL/etc.) do not match the paper's setting.
                continue
            rec = {
                "id": f"leetcode/{data['questionFrontendId']}",
                "slug": slug,
                "title": data["title"],
                "difficulty": data["difficulty"],
                "statement": strip_html(data.get("content")),
                "examples_raw": data.get("exampleTestcases") or "",
                "snippet": snippet,
                "hints": data.get("hints") or [],
            }
            fh.write(json.dumps(rec) + "\n")
            fh.flush()
            kept += 1
            if i % 20 == 0:
                print(f"  [{i}/{len(listing)}] kept {kept}", flush=True)
            time.sleep(0.7)
    print(f"wrote {kept} problems to {out}", flush=True)


if __name__ == "__main__":
    main()
