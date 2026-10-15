#!/usr/bin/env python3
"""Resume only empty-output gateway-concurrency failures, preserving every call."""
import json
from pathlib import Path
import sys
import time

import run_specification_skill_expansion as pilot

ORIGINAL_REQUEST = pilot.provider.request
AMENDMENT = pilot.ROOT / 'docs/specification-skill-expansion-transport-amendment-20261009.md'


def concurrency_failure(path):
    if not path.exists():
        return False
    record = json.loads(path.read_text())
    if record.get('status') != 'service_failure' or record.get('text'):
        return False
    sse = path.with_suffix('.sse.ndjson')
    if not sse.exists():
        return False
    for line in sse.read_text().splitlines():
        event = json.loads(line)
        if event.get('type') == 'response.failed':
            response = event.get('response', {})
            return (not response.get('output') and
                    response.get('error', {}).get('code') == 'gateway_concurrency_limit')
    return False


def request(path, messages, manifest, max_tokens=6144):
    attempts = [path] + [path.with_name(path.stem + f'.transport-retry-{i}.json') for i in (1, 2)]
    for i, current in enumerate(attempts):
        if i and not current.exists():
            print(json.dumps({'transport_retry': i, 'logical_request': str(path.relative_to(pilot.OUT)), 'delay_s': 20}), flush=True)
            time.sleep(20)
        try:
            result = ORIGINAL_REQUEST(current, messages, manifest, max_tokens=max_tokens)
            pilot.shared.save(path.with_name('transport-routing.json'), {
                'logical_request': str(path.relative_to(pilot.OUT)),
                'successful_response': str(current.relative_to(pilot.OUT)),
                'attempts': [str(p.relative_to(pilot.OUT)) for p in attempts[:i+1]],
                'failed_usage_unknown': i > 0,
            })
            return result
        except RuntimeError:
            if not concurrency_failure(current) or i == 2:
                raise
    raise RuntimeError('transport attempts exhausted')


if __name__ == '__main__':
    record_path = pilot.OUT / 'transport-amendment.json'
    record = {'original_manifest_sha256': pilot.shared.digest(pilot.OUT / 'manifest.json'),
              'amendment_sha256': pilot.shared.digest(AMENDMENT),
              'wrapper_sha256': pilot.shared.digest(Path(__file__)),
              'retryable_code': 'gateway_concurrency_limit', 'max_extra_attempts_per_request': 2,
              'delay_seconds': 20}
    if record_path.exists():
        assert json.loads(record_path.read_text()) == record
    else:
        pilot.shared.save(record_path, record)
    pilot.provider.request = request
    sys.exit(pilot.main())
