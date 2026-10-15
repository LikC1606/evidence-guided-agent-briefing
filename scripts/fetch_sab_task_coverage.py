#!/usr/bin/env python3
"""Fetch a new coverage cohort without overwriting previous manifests."""
import argparse
import hashlib
import re
import zipfile
import zlib

import requests

import fetch_sab_verified_subset as fetch
import run_sab_verified_pilot as sab

OUT = sab.ROOT / 'execution/task-coverage'
CANDIDATES = [3, 5, 16, 22, 40, 48, 56, 58, 60, 81, 82, 90, 94, 96]


def main(ids, datasets=False):
    rows = [r for r in sab.read(sab.ROOT / 'primary/sab-verified-all.json')
            if r['instance_id'] in ids]
    assert len(rows) == len(set(ids))
    session = requests.Session()
    session.trust_env = False
    session.proxies = {'http': 'http://127.0.0.1:17897', 'https': 'http://127.0.0.1:17897'}
    response = session.get(fetch.LINK, stream=True, timeout=(15, 60))
    response.raise_for_status()
    size, url = int(response.headers['Content-Length']), response.url
    response.close()
    remote = fetch.RemoteZip(session, url, size)
    target = sab.BENCHMARK.parent
    records = []
    names = {'benchmark/gold_programs/' + r['gold_program_name'] for r in rows}
    names.update('benchmark/eval_programs/' + r['eval_script_name'] for r in rows)
    prefixes = ['benchmark/datasets/' + sab.folder(r) + '/' for r in rows] if datasets else []
    with zipfile.ZipFile(remote) as archive:
        # Discover evaluation-only targets before extracting the second pass.
        for row in rows:
            content = archive.read('benchmark/eval_programs/' + row['eval_script_name'],
                                   pwd=b'scienceagentbench').decode()
            names.update(re.findall(r'benchmark/eval_programs/gold_results/[^\s\'\"]+', content))
        for item in archive.infolist():
            if item.is_dir() or not (item.filename in names or any(item.filename.startswith(p) for p in prefixes)):
                continue
            relative = fetch.Path(item.filename)
            assert not relative.is_absolute() and '..' not in relative.parts
            destination = target / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                content = destination.read_bytes()
                assert len(content) == item.file_size and zlib.crc32(content) == item.CRC
            else:
                content = archive.read(item, pwd=b'scienceagentbench')
                destination.write_bytes(content)
            records.append({'name': item.filename, 'bytes': len(content),
                            'sha256': hashlib.sha256(content).hexdigest(), 'crc32': f'{item.CRC:08x}'})
    missing = sorted(n for n in names if not (target / n).exists())
    manifest = {'task_ids': ids, 'source': fetch.LINK, 'archive_bytes': size,
                'transfer_bytes': remote.bytes_read, 'range_requests': remote.requests,
                'files': records, 'missing_required': missing,
                'use': 'Local benchmark use only; no redistribution.'}
    suffix = 'datasets' if datasets else 'metadata'
    cohort = '-'.join(map(str, ids))
    sab.write(OUT / f'download-{suffix}-{cohort}.json', manifest)
    print({'ids': ids, 'files': len(records), 'transfer_MB': round(remote.bytes_read / 1e6, 2), 'missing': missing}, flush=True)
    assert not missing


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--ids', type=int, nargs='+', default=CANDIDATES)
    parser.add_argument('--datasets', action='store_true')
    args = parser.parse_args()
    main(args.ids, args.datasets)
