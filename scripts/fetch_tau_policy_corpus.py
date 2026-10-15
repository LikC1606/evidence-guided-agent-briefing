#!/usr/bin/env python3
"""Fetch only the policy corpus; verify every blob against the saved Git tree."""
import hashlib
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "artifacts/idea-dataset-search-20261009"
OUTPUT = SOURCE / "retrieval-gap-screen"
PREFIX = "data/tau2/domains/banking_knowledge/documents/"


def git_sha(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def fetch(entry):
    name = Path(entry["path"]).name
    destination = OUTPUT / "corpus" / name
    url = "https://cdn.jsdelivr.net/gh/sierra-research/tau2-bench@main/" + quote(entry["path"], safe="/")
    record = {"source_path": entry["path"], "git_blob_sha": entry["sha"], "url": url}
    try:
        data = None
        for candidate in (destination, SOURCE / name):
            if candidate.exists() and git_sha(candidate.read_bytes()) == entry["sha"]:
                data = candidate.read_bytes()
                record["acquisition"] = "verified_local_reuse"
                break
        if data is None:
            with urllib.request.urlopen(url, timeout=25) as response:
                data = response.read(100001)
            assert len(data) <= 100000, "Document exceeds byte cap"
            record["acquisition"] = "downloaded"
        assert git_sha(data) == entry["sha"], "Snapshot hash mismatch"
        document = json.loads(data)
        assert isinstance(document, dict), "Document is not an object"
        destination.write_bytes(data)
        record.update(status="verified", bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    except Exception as error:
        record.update(status="failed", error_type=type(error).__name__)
    return record


def main():
    tree = json.loads((SOURCE / "tau-current-tree.json").read_text())
    entries = [e for e in tree["tree"] if e["type"] == "blob" and e["path"].startswith(PREFIX) and e["path"].endswith(".json")]
    assert not tree["truncated"] and len(entries) == 698
    (OUTPUT / "corpus").mkdir(parents=True, exist_ok=True)
    records = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(fetch, e) for e in entries]
        for future in as_completed(futures):
            records.append(future.result())
            if len(records) % 50 == 0 or len(records) == len(entries):
                print(json.dumps({"finished": len(records), "expected": len(entries), "failed": sum(r["status"] == "failed" for r in records)}), flush=True)
    report = {"tree_sha": tree["sha"], "expected": len(entries), "verified": sum(r["status"] == "verified" for r in records),
              "failed": sum(r["status"] == "failed" for r in records), "records": sorted(records, key=lambda r: r["source_path"])}
    (OUTPUT / "corpus-provenance.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "records"}), flush=True)
    return 0 if report["failed"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
