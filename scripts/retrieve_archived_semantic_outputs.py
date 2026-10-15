#!/usr/bin/env python3
"""Retrieve a frozen public cohort; inspect recorded observations without executing agent code."""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import urllib.request

REPO = Path(__file__).resolve().parents[1]
ROOT = REPO / "artifacts/real-output-regrade-20261010"
BYTE_CAP = 3_000_000


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def retrieve():
    manifest = json.loads((ROOT / "cohort-frozen.json").read_text())
    requests = []
    for condition in manifest["conditions"]:
        for trial in condition["trials"]:
            for name in ["result.json", "agent/claude-code.txt"]:
                requests.append((condition["condition_archive"], trial, name))
    target = ROOT / "retrieval.json"
    if target.exists():
        raise RuntimeError("Retrieval manifest exists; preserve the completed records")

    def fetch(item):
        condition, trial, name = item
        url = ("https://raw.githubusercontent.com/" + manifest["source_repo"] + "/"
               + manifest["source_commit"] + "/" + trial["path"] + "/" + name)
        dest = ROOT / "trials" / condition / trial["path"].split("/")[-1] / name
        record = {"condition": condition, "task": trial["task"], "trial": trial["path"],
                  "file": name, "url": url, "local": str(dest.relative_to(REPO))}
        try:
            with urllib.request.urlopen(url, timeout=35) as response:
                raw = response.read(BYTE_CAP + 1)
            if len(raw) > BYTE_CAP:
                raise ValueError("Per-file byte cap exceeded")
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists() and dest.read_bytes() != raw:
                raise RuntimeError("Refusing to replace existing bytes")
            dest.write_bytes(raw)
            record.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
        except Exception as exc:
            record["error"] = str(exc)
        return record

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        records = list(pool.map(fetch, requests))
    save(target, {"per_file_byte_cap": BYTE_CAP, "records": records, "model_calls": 0})
    print(json.dumps({"requests": len(records), "successful": sum("error" not in r for r in records),
                      "bytes": sum(r.get("bytes", 0) for r in records),
                      "errors": [{k: r[k] for k in ["trial", "file", "error"]} for r in records if "error" in r]}))


def retrieve_sessions():
    manifest = json.loads((ROOT / "cohort-frozen.json").read_text())
    discovery = json.loads((ROOT / "session-discovery.json").read_text())
    target = ROOT / "session-retrieval.json"
    if target.exists():
        raise RuntimeError("Session retrieval exists; preserve the records")

    def fetch(entry):
        relative = "xiangyi-completed/without-claude-code/" + entry["path"]
        url = ("https://raw.githubusercontent.com/" + manifest["source_repo"] + "/"
               + manifest["source_commit"] + "/" + relative)
        dest = ROOT / "trials/without-claude-code" / entry["path"].split("/")[0] / "agent/archive-session.jsonl"
        record = {"source_path": relative, "url": url, "local": str(dest.relative_to(REPO)),
                  "git_blob_sha1": entry["sha"]}
        try:
            with urllib.request.urlopen(url, timeout=35) as response:
                raw = response.read(BYTE_CAP + 1)
            if len(raw) > BYTE_CAP:
                raise ValueError("Per-file byte cap exceeded")
            git_hash = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
            if git_hash != entry["sha"]:
                raise ValueError("Retrieved content does not match pinned Git blob")
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists() and dest.read_bytes() != raw:
                raise RuntimeError("Refusing to replace existing bytes")
            dest.write_bytes(raw)
            record.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(), git_blob_verified=True)
        except Exception as exc:
            record["error"] = str(exc)
        return record

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        records = list(pool.map(fetch, discovery["candidate_transcripts"]))
    save(target, {"records": records, "preserves": "Original 404s in retrieval.json; alternate original session paths", "model_calls": 0})
    print(json.dumps({"requests": len(records), "successful": sum("error" not in r for r in records),
                      "bytes": sum(r.get("bytes", 0) for r in records),
                      "errors": [r for r in records if "error" in r]}))


def inspect(include_sessions=False):
    manifest = json.loads((ROOT / "cohort-frozen.json").read_text())
    rows = []
    for condition in manifest["conditions"]:
        for trial in condition["trials"]:
            base = ROOT / "trials" / condition["condition_archive"] / trial["path"].split("/")[-1]
            row = {"condition": condition["condition_archive"], "task": trial["task"],
                   "trial": trial["path"], "observed_files": [], "tool_calls": [], "outputs": []}
            result = base / "result.json"
            if result.exists():
                d = json.loads(result.read_text())
                row.update(model=d.get("config", {}).get("agent", {}).get("model_name"),
                           native_reward=(d.get("verifier_result") or {}).get("rewards", {}).get("reward"),
                           task_checksum=d.get("task_checksum"),
                           task_config=d.get("config", {}).get("task"),
                           started_at=d.get("started_at"), exception=d.get("exception_info"))
            transcript = base / "agent/claude-code.txt"
            if include_sessions and not transcript.exists():
                transcript = base / "agent/archive-session.jsonl"
            if transcript.exists():
                row["transcript_local"] = str(transcript.relative_to(REPO))
                parse_errors = []
                for line_number, line in enumerate(transcript.read_text().splitlines(), 1):
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        parse_errors.append(line_number)
                        continue
                    observed = event.get("tool_use_result")
                    if isinstance(observed, dict):
                        file = observed.get("file")
                        if isinstance(file, dict) and file.get("filePath"):
                            row["observed_files"].append({"line": line_number, **file})
                        if isinstance(observed.get("stdout"), str):
                            row["outputs"].append({"line": line_number, "stdout": observed["stdout"]})
                    content = (event.get("message") or {}).get("content", [])
                    if not isinstance(content, list):
                        continue
                    for block in content:
                        if not isinstance(block, dict):
                            continue
                        if block.get("type") == "tool_use":
                            row["tool_calls"].append({"line": line_number, "id": block.get("id"),
                                                      "name": block.get("name"), "input": block.get("input")})
                        # Preserve tool responses for formats without tool_use_result.
                        if block.get("type") == "tool_result" and isinstance(block.get("content"), str):
                            row["outputs"].append({"line": line_number, "tool_use_id": block.get("tool_use_id"),
                                                   "content": block["content"]})
                row["parse_error_lines"] = parse_errors
            else:
                row["missing_transcript"] = True
            rows.append(row)
    target = ROOT / ("observations-with-sessions.json" if include_sessions else "observations.json")
    if target.exists():
        raise RuntimeError("Observation extraction exists; preserve it")
    save(target, rows)
    groups = {}
    for row in rows:
        key = row["condition"] + "/" + row["task"]
        g = groups.setdefault(key, {"trials": 0, "native_passes": 0, "missing_transcripts": 0,
                                    "observed_report_reads": 0})
        g["trials"] += 1
        g["native_passes"] += row.get("native_reward") == 1
        g["missing_transcripts"] += row.get("missing_transcript", False)
        g["observed_report_reads"] += any(f["filePath"].endswith("oscillation_report.json") for f in row["observed_files"])
    print(json.dumps(groups))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["retrieve", "retrieve-sessions", "inspect", "inspect-sessions"])
    args = parser.parse_args()
    if args.stage == "retrieve":
        retrieve()
    elif args.stage == "retrieve-sessions":
        retrieve_sessions()
    else:
        inspect(include_sessions=args.stage == "inspect-sessions")
