"""Index recorded peer exchanges; this does not independently audit tool delivery."""

import argparse
import hashlib
import json
import re
from pathlib import Path


def participant(value, roster):
    value = str(value)
    match = re.search(r"\bp(0[1-9]|10)\b", value, re.I)
    if match:
        return "p" + match[1]
    for row in roster:
        if row["agent"] in value:
            return row["id"]
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    roster = json.loads((args.root / "shared/roster.json").read_text())
    participants, edges, entries = [], {}, []
    for row in roster:
        lane = args.root / row["directory"]
        path = lane / "messages.jsonl"
        rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []
        outgoing, incoming = set(), set()
        for line_number, message in enumerate(rows, 1):
            sender = participant(message.get("from", ""), roster)
            recipient = participant(message.get("to", ""), roster)
            entry = {"file": str(path.relative_to(args.root)), "line": line_number,
                     "from": sender, "to": recipient, "type": message.get("type"),
                     "body_sha256": hashlib.sha256(str(message.get("body", "")).encode()).hexdigest()}
            entries.append(entry)
            if sender == row["id"] and recipient and recipient != sender:
                outgoing.add(recipient)
                edge = edges.setdefault((sender, recipient), [])
                edge.append({"file": entry["file"], "line": line_number, "type": entry["type"]})
            if recipient == row["id"] and sender and sender != recipient:
                incoming.add(sender)
        participants.append({"id": row["id"], "agent": row["agent"],
                             "recorded_entries": len(rows), "outgoing_peers": sorted(outgoing),
                             "incoming_peers": sorted(incoming),
                             "artifacts": {name: (lane / name).is_file() for name in
                                           ("proposal.md", "revision.md", "sources.md", "candidate.json")}})
    result = {"scope": "Index of agent-maintained send/receive summaries, not an independent tool-delivery transcript or research-quality score.",
              "roster_participant_count": len(roster),
              "participants_with_proposals": sum(p["artifacts"]["proposal.md"] for p in participants),
              "participants": participants,
              "directed_edges": [{"from": sender, "to": recipient, "recorded_send_entries": refs}
                                 for (sender, recipient), refs in sorted(edges.items())],
              "entries": entries}
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"roster_participants": len(roster),
                      "participants_with_proposals": result["participants_with_proposals"],
                      "entries": len(entries), "directed_peer_edges": len(edges),
                      "participants_with_two_outgoing_peers": sum(len(p["outgoing_peers"]) >= 2 for p in participants)}))


if __name__ == "__main__":
    main()
