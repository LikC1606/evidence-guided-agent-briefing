#!/usr/bin/env python3
"""Read the public SharePoint ZIP with cookies and extract selected SAB tasks.

Keep downloaded data/evaluators local, as required by the benchmark authors.
No service credentials or session cookies are persisted.
"""
import argparse
from collections import OrderedDict
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile
import zlib

import requests

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / "artifacts/egab-future-work-refresh-20261012"
LINK = "https://buckeyemailosu-my.sharepoint.com/:u:/g/personal/chen_8336_osu_edu/IQB870QrmuqwS5Ck33cHpJfkAVt3LsMeariREIwP3AT7byA?e=3ckueC&download=1"


class RemoteZip(io.RawIOBase):
    def __init__(self, session, url, size):
        self.session, self.url, self.size = session, url, size
        self.position = 0
        self.cache = OrderedDict()
        self.bytes_read = 0
        self.requests = 0

    def seekable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        self.position = offset if whence == 0 else self.position + offset if whence == 1 else self.size + offset
        if self.position < 0:
            raise ValueError("negative seek")
        return self.position

    def read(self, count=-1):
        if count < 0:
            count = self.size - self.position
        count = min(count, self.size - self.position)
        if count <= 0:
            return b""
        for start, data in self.cache.items():
            if start <= self.position and self.position + count <= start + len(data):
                result = data[self.position - start:self.position - start + count]
                self.position += count
                return result
        start = self.position
        end = min(self.size - 1, start + max(count, 262144) - 1)
        response = self.session.get(self.url, headers={"Range": f"bytes={start}-{end}"}, timeout=(15, 90))
        if response.status_code != 206:
            response.close()
            raise RuntimeError("Expected HTTP 206 for ZIP byte range")
        data = response.content
        if len(data) != end - start + 1:
            raise RuntimeError("Incomplete ZIP byte range")
        self.bytes_read += len(data)
        self.requests += 1
        self.cache[start] = data
        while len(self.cache) > 4:
            self.cache.popitem(last=False)
        self.position += count
        return data[:count]


def main(ids):
    rows = json.loads((ROOT / "primary/sab-verified-all.json").read_text())
    tasks = [r for r in rows if r["instance_id"] in ids]
    assert len(tasks) == len(set(ids))
    folders = [r["dataset_folder_tree"].split("\n")[0][4:].strip('/') for r in tasks]
    session = requests.Session()
    session.trust_env = False
    session.proxies = {"http": "http://127.0.0.1:17897", "https": "http://127.0.0.1:17897"}
    response = session.get(LINK, stream=True, timeout=(15, 60))
    response.raise_for_status()
    size, url = int(response.headers["Content-Length"]), response.url
    response.close()
    remote = RemoteZip(session, url, size)
    target = ROOT / "verified-subset"
    target.mkdir(exist_ok=True)
    records = []
    with zipfile.ZipFile(remote) as archive:
        index = [{"name": i.filename, "size": i.file_size, "compressed": i.compress_size,
                  "crc32": f"{i.CRC:08x}"} for i in archive.infolist()]
        (ROOT / "primary/verified-archive-index.json").write_text(json.dumps(index, indent=2))
        prefixes = ["benchmark/datasets/" + f + "/" for f in folders]
        names = {"benchmark/gold_programs/" + r["gold_program_name"] for r in tasks}
        names.update("benchmark/eval_programs/" + r["eval_script_name"] for r in tasks)
        for row in tasks:
            evaluator = target / "benchmark/eval_programs" / row["eval_script_name"]
            if evaluator.exists():
                names.update(re.findall(r"benchmark/eval_programs/gold_results/[^\s'\"]+", evaluator.read_text()))
        # Auxiliary evaluator modules are evaluation-only, never agent inputs.
        for item in archive.infolist():
            if item.is_dir() or Path(item.filename).name.startswith('.') or '/__MACOSX/' in item.filename:
                continue
            if not (item.filename in names or any(item.filename.startswith(p) for p in prefixes)
                    or (item.filename.endswith('.py') and '/' not in item.filename.removeprefix('benchmark/'))):
                continue
            relative = Path(item.filename)
            if relative.is_absolute() or '..' in relative.parts:
                raise ValueError("unsafe ZIP member")
            destination = target / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists() and destination.stat().st_size == item.file_size:
                content = destination.read_bytes()
                if zlib.crc32(content) != item.CRC:
                    raise RuntimeError("Existing file failed ZIP CRC: " + item.filename)
            else:
                content = archive.read(item, pwd=b"scienceagentbench")
                destination.write_bytes(content)
            records.append({"name": item.filename, "bytes": len(content),
                            "sha256": hashlib.sha256(content).hexdigest(), "crc32": f"{item.CRC:08x}"})
            print(json.dumps({"extracted": item.filename, "bytes": len(content)}), flush=True)
    missing = sorted(name for name in names if not (target / name).exists())
    manifest = {"source": LINK, "archive_bytes": size, "transfer_bytes": remote.bytes_read,
                "range_requests": remote.requests, "split": "verified", "task_ids": ids,
                "files": records, "missing_required": missing,
                "use": "Local benchmark reproduction only; do not redistribute unpacked data."}
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"tasks": ids, "files": len(records), "transferred_mb": round(remote.bytes_read / 1e6, 1), "missing": missing}))
    if missing:
        raise RuntimeError("Required benchmark programs missing")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", type=int, nargs='+', default=[11, 12, 1, 2, 21, 87, 29, 34, 92])
    main(parser.parse_args().ids)
