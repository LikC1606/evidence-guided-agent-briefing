#!/usr/bin/env python3
"""Audit whether existing EGAB receipts identify delayed helper usefulness.

Read-only input audit. No inference about latency gains or counterfactual utility.
"""
import collections
import hashlib
import json
from pathlib import Path
import time

REPO = Path('/home/lzh/workspace/projects/agents/research/egab')
LANE = Path(__file__).resolve().parent
RUNS = [
    REPO / 'artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3/run',
    REPO / 'artifacts/notice-position-replication-20261110/alfworld-notice-replication-14b-20261110-v1/run',
]


def main():
    started = time.monotonic()
    totals = collections.Counter()
    rows = []
    for run in RUNS:
        for path in sorted(run.glob('*--notice_*.json')):
            raw = path.read_bytes()
            data = json.loads(raw)
            counts = collections.Counter()
            pending = set()
            anomalies = []
            for event in data['egab_events']:
                kind = event['event']
                if kind == 'main_request':
                    counts['main_requests'] += 1
                    counts['new_request_while_another_pending'] += bool(pending)
                    pending.add(event['request_id'])
                elif kind == 'main_observation':
                    counts['actor_observations'] += 1
                    counts['actor_observations_while_helper_pending'] += bool(pending)
                elif kind == 'egab_reply':
                    counts['helper_replies'] += 1
                    request_id = event.get('request_id')
                    if request_id not in pending:
                        counts['reply_without_new_model_request'] += 1
                        status = event['reply'].get('status')
                        counts['no_new_request_reply_status_' + str(status)] += 1
                    pending.discard(request_id)
            counts['unresolved_at_end'] += len(pending)
            counts['helper_model_calls'] += data['egab_report']['model_calls']
            totals.update(counts)
            rows.append({'file': str(path.relative_to(REPO)),
                         'sha256': hashlib.sha256(raw).hexdigest(),
                         'arm': data['row']['arm'], 'counts': dict(counts),
                         'anomalies': anomalies})
    result = {
        'purpose': 'Data eligibility for asynchronous helper study; not task efficacy.',
        'records': len(rows), 'counts': dict(totals),
        'anomaly_count': sum(len(row['anomalies']) for row in rows),
        'source_code': {
            'file': 'scripts/collaboration_agent.py',
            'sha256': hashlib.sha256((REPO / 'scripts/collaboration_agent.py').read_bytes()).hexdigest(),
            'read_ranges': ['534-643', '777-825'],
            'finding': 'chat calls _discuss then _consult then Agent.run synchronously before replying.',
        },
        'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'elapsed_s': time.monotonic() - started,
        'new_model_calls': 0, 'gpu_calls': 0,
        'debugging': 'Initial probe wrongly read request_id from nested reply; initial-probe-schema-error.json is invalid and preserved only for audit. Correct location is the outer event. Budget-limit replies may occur without a new model request.',
        'limits': [
            'Only recorded main_observation events identify environment progress.',
            'No timestamp-derived scheduling simulation or actual concurrency was run.',
            'Same 36 tasks repeated across arms and two models are not independent tasks.',
            'Zero observed overlap does not estimate the causal usefulness of late advice.',
        ],
        'per_record': rows,
    }
    (LANE / 'raw-result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({key: value for key, value in result.items() if key != 'per_record'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
