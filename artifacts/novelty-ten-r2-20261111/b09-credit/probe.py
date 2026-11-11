"""Read three development trajectories; describe adoption, never estimate causal utility."""
import hashlib
import json
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

LANE = Path(__file__).resolve().parent
RUN = Path('/home/lzh/workspace/outputs/research/egab-core-research-20261016/clbench-database-20261022/pilot-v11-ordered-fixes-20261025/run')
QUESTIONS = (10, 18, 27)


def normalize(sql):
    # Preserve identifier/literal case. Only spacing and a final semicolon differ.
    return ' '.join(sql.strip().rstrip(';').split())


def describe_file(path):
    raw = path.read_bytes()
    return {'path': str(path), 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}


def main():
    started = time.perf_counter()
    result_path = RUN / 'egab_experience--run-0--result.json'
    outcomes = json.loads(result_path.read_text())['outcomes']
    output = {
        'purpose': 'adoption and causal-identifiability screen, not efficacy or causal estimation',
        'selection': 'three purposefully inspected development questions; non-random, one run',
        'inputs': [describe_file(result_path)],
        'questions': [],
    }
    for question in QUESTIONS:
        path = RUN / f'egab_experience--run-0--q-{question:02d}.json'
        output['inputs'].append(describe_file(path))
        data = json.loads(path.read_text())
        events = data['collaboration_events']
        observed = [event for event in events if event['event'] == 'main_observation']
        receipts = {receipt['evidence_id']: receipt for receipt in data['receipts']}
        suggestions = []
        groups = defaultdict(list)
        for consultation in data['consultations']:
            reply = consultation['reply']
            reply_id = reply['reply_id']
            message = reply.get('message', '')
            reply_event = next(event for event in events if event['event'] == 'egab_reply' and event.get('reply', {}).get('reply_id') == reply_id)
            later = [event for event in observed if event['sequence'] > reply_event['sequence']]
            extracted = re.findall(r'\b(?:SELECT|PRAGMA)\b[\s\S]*?;', message)
            for sql in extracted:
                normalized = normalize(sql)
                groups[normalized].append(reply_id)
                matches = [event for event in later if event.get('action', {}).get('action') == 'QUERY' and normalize(event['action']['content']) == normalized]
                suggestions.append({
                    'reply_id': reply_id,
                    'reply_event_sequence': reply_event['sequence'],
                    'suggested_sql': sql,
                    'next_executed_action': later[0].get('action') if later else None,
                    'next_action_exact_match': bool(later and normalize(later[0].get('action', {}).get('content', '')) == normalized),
                    'later_exact_matches': [
                        {'event_sequence': event['sequence'],
                         'receipt_id': event.get('context', {}).get('receipt_id'),
                         'outcome': receipts.get(event.get('context', {}).get('receipt_id'), {}).get('outcome')}
                        for event in matches
                    ],
                })
        terminal = next(outcome for outcome in outcomes if outcome['instance_index'] == question)
        assert str(terminal['instance_id']) == str(data['question_id'])
        output['questions'].append({
            'question_index': question,
            'question_id': data['question_id'],
            'consultation_count': len(data['consultations']),
            'executed_action_count': len(data['actions']),
            'receipt_outcomes': dict(Counter(receipt['outcome'] for receipt in data['receipts'])),
            'native_outcome': terminal,
            'terminal_feedback_observed_by_actor': [receipt['observation'] for receipt in data['receipts'] if receipt['instance_complete']],
            'recorded_historical_run_cost': data['cost'],
            'explicit_sql_suggestions': suggestions,
            'repeated_suggestions': [{'sql': sql, 'reply_ids': ids} for sql, ids in groups.items() if len(ids) > 1],
            'counterfactual_replays_executed_by_this_probe': 0,
        })
    output['cost'] = {
        'probe_wall_seconds': time.perf_counter() - started,
        'new_model_calls': 0,
        'new_gpu_seconds': 0,
        'new_paid_api_cost_usd': 0,
        'sql_executions': 0,
    }
    output['limitations'] = [
        'String matches describe exposure and subsequent execution, not causation.',
        'Repeated identical advice cannot be allocated to the first versus later message from this one continuation.',
        'Native final outcome is evaluator-side; terminal feedback was withheld from the actor.',
        'No randomized message substitution, repeated continuation, propensity, or counterfactual reward is supplied by this probe.',
        'The three questions are not independent repeated draws of a shared prefix and cannot estimate a credit variance.',
    ]
    (LANE / 'raw-result.json').write_text(json.dumps(output, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'questions': [{
        'q': row['question_index'], 'success': row['native_outcome']['success'],
        'reward': row['native_outcome']['reward'],
        'explicit_sql_count': len(row['explicit_sql_suggestions']),
        'next_action_exact_matches': sum(item['next_action_exact_match'] for item in row['explicit_sql_suggestions']),
        'repeated_suggestion_groups': len(row['repeated_suggestions']),
    } for row in output['questions']], 'cost': output['cost']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
