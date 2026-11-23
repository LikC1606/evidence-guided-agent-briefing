"""Build an offline replay of the matched Phone and Venmo AppWorld Dev case."""

import argparse
import json
from collections import Counter
from pathlib import Path


TASK = "0d8a4ee_2"
SEARCH = "venmo.search_users"
SEND = "phone.send_text_message"
TEMPLATE = Path(__file__).resolve().parents[1] / "docs/defense/replay.html"
RECEIPT = "Native request receipts for this episode:\n"


def load_case(directory):
    case = directory / TASK
    turns = [json.loads(line) for line in (case / "trajectory.jsonl").read_text().splitlines()]
    score = json.loads((case / "score.json").read_text())
    if score["task_id"] != TASK or not turns[-1]["complete"]:
        raise ValueError(f"Expected a submitted AppWorld Dev task {TASK} in {case}")
    checkpoint = next(turn for turn in turns if turn.get("checkpoint") == "submit")
    return turns, score, checkpoint


def project(turns, score, checkpoint):
    # Only export endpoint names fixed below, numeric summaries and native grades.
    # Raw observations, model code, query arguments and scope IDs stay in the archive.
    receipt = json.loads(checkpoint["observation"].split(RECEIPT, 1)[1].splitlines()[0])
    counts = receipt["observed_requests_by_status"][f"GET {SEARCH}"]
    gaps = [gap for gap in receipt.get("full_pages_without_observed_successor", [])
            if gap["endpoint"] == SEARCH]
    gap_examples = Counter(
        (int(page) - 1, int(page), int(gap["limit"]))
        for gap in gaps for page in gap["unobserved_next_pages"]
        if gap["last_pages"].get(str(int(page) - 1)) == gap["limit"]
    )
    follow = []
    for turn in turns[checkpoint["step"]:]:
        calls = [call for call in turn["api_calls"] if call.get("status") == 200]
        searches = [call for call in calls if (call.get("app"), call.get("api")) == ("venmo", "search_users")]
        sends = sum((call.get("app"), call.get("api")) == ("phone", "send_text_message") for call in calls)
        if searches or sends or turn["complete"] or turn.get("checkpoint") == "write":
            follow.append({
                "turn": int(turn["step"]), "searches": len(searches), "sends": sends,
                "pages": sorted(Counter(int(call["page_index"]) for call in searches
                                        if "page_index" in call).items()),
                "write_review": turn.get("checkpoint") == "write",
                "complete": bool(turn["complete"]),
            })
    return {
        "ok_requests": int(counts.get("200", 0)),
        "requests": sum(int(count) for count in counts.values()),
        "gap_scopes": len(gaps),
        "example": list(gap_examples.most_common(1)[0][0]) if gap_examples else None,
        "follow": follow,
        "passed": int(score["tests_passed"]),
        "tests": int(score["tests"]),
        "success": bool(score["success"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comparison", type=Path, required=True,
                        help="Archived Dev run with selective-status and selective-pagination arms")
    parser.add_argument("--out", type=Path, required=True, help="Path to the standalone HTML file")
    args = parser.parse_args()
    counts = load_case(args.comparison / "selective-status")
    pages = load_case(args.comparison / "selective-pagination")
    checkpoint = counts[2]["step"]
    if (checkpoint != pages[2]["step"] or counts[2]["code"] != pages[2]["code"]
            or counts[0][:checkpoint - 1] != pages[0][:checkpoint - 1]):
        raise ValueError("The two policies must match through the first completion proposal")
    count_data, page_data = project(*counts), project(*pages)
    if count_data["gap_scopes"] or not page_data["example"]:
        raise ValueError("Expected a counts-only receipt and a receipt with an observed full page")
    data = {
        "task": TASK, "checkpoint": int(checkpoint), "search": SEARCH, "send": SEND,
        "arms": [count_data, page_data],
    }
    serial = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    html = TEMPLATE.read_text(encoding="utf-8").replace("__REPLAY_DATA__", serial)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    main()
