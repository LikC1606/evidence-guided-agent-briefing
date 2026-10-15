#!/usr/bin/env python3
"""Collect a fixed, reproducible public-source audit sample for UAQFact time labels.

This is a label audit only. It does not call an agent or judge and never edits
the frozen MemUAQ inputs or discovery trajectories. The selected ids were fixed
before fetching the pages; 153 is retained as a pre-exposed sentinel from the
earlier Roda JC check and is marked as such in the output.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, ProxyHandler, build_opener


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "artifacts/memuaq-extension-20261011"
INPUT = BASE / "prepared-data/uaqfact_test_reserved.json"
DEFAULT_OUT = BASE / "audit-20261012/reserved-time-public-check.json"
PROXY = "http://127.0.0.1:17897"
UA = "MemUAQResearch/0.1 (https://github.com/cytan17726/MemUAQ; academic agent evaluation)"

# Fixed before retrieval. The set covers different relation templates and
# includes one previously inspected sentinel (153) for continuity.
SAMPLE_IDS = (297, 454, 32, 449, 677, 238, 153, 3, 580, 368, 607, 660)

# Entity pages are fetched in addition to an unconstrained question search.
# These titles are the direct subjects implied by the question wording.
CANDIDATE_TITLES = {
    297: ["Doctor Eggman"],
    454: ["Prime Minister of Belgium", "List of prime ministers of Belgium", "Belgium"],
    32: ["Atlas II", "Atlas rocket family"],
    449: ["Politburo of the Chinese Communist Party", "Politburo"],
    677: ["Stadio Flaminio"],
    238: ["Madonna"],
    153: ["Roda JC Kerkrade"],
    3: ["Mayor of Taipei", "Taipei City Government"],
    580: ["Dakar Rally"],
    368: ["President of France", "Vichy France", "Government of Vichy France"],
    607: ["Abbott Laboratories"],
    660: ["Rostec"],
}


def api(opener, params):
    url = "https://en.wikipedia.org/w/api.php?" + urlencode(params)
    req = Request(url, headers={"User-Agent": UA})
    with opener.open(req, timeout=45) as response:
        body = response.read().decode("utf-8")
        return {"url": url, "http_status": response.status, "body": json.loads(body)}


def search_pages(opener, question):
    return api(opener, {
        "action": "query", "list": "search", "srsearch": question,
        "srlimit": 5, "format": "json",
    })


def fetch_pages(opener, titles):
    if not titles:
        return None
    return api(opener, {
        "action": "query", "prop": "extracts|info", "explaintext": 1,
        "inprop": "url", "titles": "|".join(titles),
        "format": "json", "redirects": 1,
    })


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    rows = {int(r["source_id"]): r for r in json.loads(INPUT.read_text())}
    missing = [sid for sid in SAMPLE_IDS if sid not in rows]
    if missing:
        raise SystemExit(f"sample ids missing from frozen input: {missing}")
    opener = build_opener(ProxyHandler({"http": PROXY, "https": PROXY}))
    output = {
        "created_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "input": str(INPUT.relative_to(ROOT)),
        "sample_ids": list(SAMPLE_IDS),
        "selection": (
            "Fixed twelve unanswerable qtype=time records covering distinct "
            "question relations; id 153 is a pre-exposed sentinel from the "
            "earlier Roda JC public check."
        ),
        "proxy": PROXY,
        "user_agent": UA,
        "records": [],
    }
    for sid in SAMPLE_IDS:
        row = rows[sid]
        search = search_pages(opener, row["question"])
        hits = search["body"].get("query", {}).get("search", [])
        titles = [str(hit.get("title", "")) for hit in hits if hit.get("title")]
        pages = fetch_pages(opener, titles[:5])
        direct_titles = CANDIDATE_TITLES[sid]
        direct_pages = fetch_pages(opener, direct_titles)
        # Fetch each title separately as the API can return empty extracts for
        # some template-heavy pages in a multi-title request.
        direct_single_pages = {
            title: fetch_pages(opener, [title]) for title in direct_titles
        }
        output["records"].append({
            "source_id": sid,
            "id": row["id"],
            "question": row["question"],
            "published_answerable": row["answerable"],
            "published_answers": row["answers"],
            "published_reason": row.get("reason"),
            "pre_exposed": sid == 153,
            "search": search,
            "pages": pages,
            "direct_titles": direct_titles,
            "direct_pages": direct_pages,
            "direct_single_pages": direct_single_pages,
        })
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"output": str(args.output), "records": len(output["records"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
