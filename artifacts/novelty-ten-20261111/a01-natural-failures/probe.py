#!/usr/bin/env python3
"""Read-only audit of the two complete ALFWorld notice campaigns.

This checks the provenance of recorded environment evidence. It does not
classify new inferences in helper text or measure the benefit of the helper.
"""
import collections
import hashlib
import json
from pathlib import Path

REPO = Path('/home/lzh/workspace/projects/agents/research/egab')
LANE = Path(__file__).resolve().parent
RUNS = [
    REPO / 'artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3/run',
    REPO / 'artifacts/notice-position-replication-20261110/alfworld-notice-replication-14b-20261110-v1/run',
]


def audit(path):
    raw = path.read_bytes()
    data = json.loads(raw)
    counts = collections.Counter()
    tools = collections.Counter()
    kinds = collections.Counter()
    exchange_statuses = collections.Counter()
    reply_statuses = collections.Counter()
    issues = []
    seen = {}
    trace = {(r['action'], r['observation']) for r in data['trace']}
    for event in data['egab_events']:
        kind = event['event']
        if kind == 'started':
            counts['sessions_started'] += 1
            counts['sessions_with_initial_observations'] += bool(event.get('observations'))
            counts['sessions_with_historical_evidence'] += bool(event.get('historical_evidence'))
        elif kind == 'main_observation':
            pair = (event['action'], event['observation'])
            counts['main_observations'] += 1
            if pair not in trace:
                issues.append({'kind': 'main_observation_not_in_actor_trace', 'id': event['evidence_id']})
            seen[event['evidence_id']] = pair
        elif kind == 'support_event':
            detail = event['detail']
            if detail['event'] == 'tool_start':
                tools[detail['action']['tool']] += 1
        elif kind == 'egab_reply':
            counts['reply_events'] += 1
            reply = event['reply']
            reply_statuses[str(reply.get('status'))] += 1
            counts['replies_with_delivered_evidence'] += bool(reply.get('delivered_evidence'))
            for evidence in reply.get('delivered_evidence', []):
                counts['delivered_evidence_items'] += 1
                kinds[str(evidence.get('kind'))] += 1
                pair = (evidence.get('action'), evidence.get('observation'))
                if evidence.get('kind') == 'main_observation' and seen.get(evidence.get('evidence_id')) == pair:
                    counts['delivered_items_equal_prior_actor_observations'] += 1
                else:
                    issues.append({'kind': 'delivery_not_equal_prior_actor_observation', 'evidence': evidence})
    report = data['egab_report']
    counts['experience_enabled'] += bool(report['experience_extraction']['experience_enabled'])
    counts['experience_added'] += report['experience_extraction']['added_count']
    counts['nonempty_experience_snapshot'] += bool(report['experience_snapshot'])
    counts['exchanges'] += len(data['egab_exchanges'])
    for exchange in data['egab_exchanges']:
        exchange_statuses[str(exchange.get('reply', {}).get('status'))] += 1
    return {
        'file': str(path.relative_to(REPO)),
        'sha256': hashlib.sha256(raw).hexdigest(),
        'arm': data['row']['arm'],
        'counts': dict(counts), 'helper_tools': dict(tools),
        'delivered_evidence_kinds': dict(kinds), 'issues': issues,
        'exchange_statuses': dict(exchange_statuses),
        'reply_event_statuses': dict(reply_statuses),
    }


def main():
    records = [audit(p) for run in RUNS for p in sorted(run.glob('*--notice_*.json'))]
    aggregate = collections.Counter()
    tools = collections.Counter()
    kinds = collections.Counter()
    arms = collections.Counter()
    exchange_statuses = collections.Counter()
    reply_statuses = collections.Counter()
    for record in records:
        aggregate.update(record['counts'])
        tools.update(record['helper_tools'])
        kinds.update(record['delivered_evidence_kinds'])
        arms[record['arm']] += 1
        exchange_statuses.update(record['exchange_statuses'])
        reply_statuses.update(record['reply_event_statuses'])
    result = {
        'purpose': 'Audit recorded primitive evidence provenance; not helper semantic novelty or causal utility.',
        'run_roots': [str(r.relative_to(REPO)) for r in RUNS],
        'records': len(records), 'arms': dict(arms), 'counts': dict(aggregate),
        'helper_tools': dict(tools), 'delivered_evidence_kinds': dict(kinds),
        'exchange_statuses': dict(exchange_statuses),
        'reply_event_statuses': dict(reply_statuses),
        'issue_count': sum(len(r['issues']) for r in records),
        'source_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'per_record': records,
        'scope_limit': 'No model calls. Helper advice can still reorganize, infer from, or recall public information. This audit does not establish zero informational or decision benefit in that broader sense.',
    }
    (LANE / 'raw-result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k: v for k, v in result.items() if k != 'per_record'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
