#!/usr/bin/env python3
"""Reconstruct the exact archived runners from the review templates."""

import argparse
import ast
from hashlib import sha256
from importlib.metadata import version
from importlib.util import find_spec
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MESSAGE_HASHES = {
    ("spotify", "like_song"): (
        "e05c9e683c2eda51ce81d83f7754c6a34d7f4f9231d84c732be9e70a54bffe96",
        "5c4096b9bfd39467c29002f97fe40cf4a12e342e4410aff9981d1e04b02b49e6",
    ),
    ("spotify", "download_song"): (
        "146a21ed5c670019dc6aa1984a720b0360d5263aef66eed85e69e10ea5701614",
        "a471dac4aaf5d0a082bbc6d748f97b2865aa7b878141220f3ecd41229e01c858",
    ),
    ("venmo", "like_transaction"): (
        "739adaf2a926504a892120c4acd2bf5b775015083ff75242aaa243d4161de457",
        "967d910a0d094bc5fd5fef680f1a1b2f5d6d963c25c62bc51988a50f24dc3977",
    ),
}


def marker(endpoint, outcome):
    return f"__APPWORLD_RESPONSE_{'_'.join(endpoint)}_{outcome}__"


def source_messages(package):
    replacements = {}
    for endpoint, hashes in MESSAGE_HASHES.items():
        app, name = endpoint
        tree = ast.parse((package / "apps" / app / "apis.py").read_bytes())
        handler = next(node for node in tree.body
                       if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name)
        by_hash = {sha256(node.value.encode()).hexdigest(): node.value for node in ast.walk(handler)
                   if isinstance(node, ast.Constant) and isinstance(node.value, str)}
        for outcome, digest in zip(("accepted", "duplicate"), hashes, strict=True):
            replacements[marker(endpoint, outcome)] = by_hash[digest]
    return replacements


def materialize(root, out, messages):
    report = json.loads((root / "aggregate/runtime.json").read_text())
    files = {}
    for name, digest in report["materialized_sha256"].items():
        template = (root / (name + ".in")).read_bytes()
        for placeholder, value in messages.items():
            literal = json.dumps(placeholder).encode()
            if template.count(literal) != 1:
                raise ValueError(f"Expected one placeholder for {placeholder} in {name}")
            template = template.replace(literal, json.dumps(value).encode())
        if sha256(template).hexdigest() != digest:
            raise ValueError(f"The reconstructed runner differs from the archived runner: {name}")
        files[name] = template
        helper = (Path(name).parent / "appworld_chat.py").as_posix()
        files[helper] = (root / helper).read_bytes()
    out.mkdir(parents=True, exist_ok=False)
    for name, content in files.items():
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    return len(report["materialized_sha256"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="New directory for archived runners")
    args = parser.parse_args()
    if version("appworld") != "0.1.3.post1":
        parser.error("Use the pinned AppWorld 0.1.3.post1 installation")
    package = Path(next(iter(find_spec("appworld").submodule_search_locations)))
    count = materialize(ROOT, args.out, source_messages(package))
    print(f"Reconstructed {count} runners with the archived SHA-256 digests.")


if __name__ == "__main__":
    main()
