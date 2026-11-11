"""Read-only audit of an already inspected development corpus, not efficacy testing."""
import collections
import hashlib
import json
import pathlib
import time

ROOT = pathlib.Path('/home/lzh/workspace/projects/agents/research/egab')
OUT = pathlib.Path(__file__).resolve().parent
CORPUS = ROOT / 'artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3/run'
PROBABILITY_KEYS = ('propensity', 'logprob', 'log_prob', 'behavior_probability', 'behaviour_probability', 'action_probability', 'selection_probability')

def probability_paths(obj, prefix=''):
    found = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            path = prefix + '/' + key
            if any(term in key.lower() for term in PROBABILITY_KEYS):
                found.append(path)
            if isinstance(value, (dict, list)):
                found.extend(probability_paths(value, path))
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            if isinstance(value, (dict, list)):
                found.extend(probability_paths(value, prefix + '/' + str(i)))
    return found

def main():
    started = time.perf_counter()
    records, by_arm = [], collections.defaultdict(collections.Counter)
    trace_keys, call_keys, event_names = collections.Counter(), collections.Counter(), collections.Counter()
    for path in sorted(CORPUS.glob('*--notice_*.json')):
        raw = path.read_bytes()
        obj = json.loads(raw)
        if not isinstance(obj.get('trace'), list) or not isinstance(obj.get('model_calls'), list):
            continue
        arm = obj.get('notice_position', path.stem.split('--')[-1])
        counts = by_arm[str(arm)]
        counts['episodes'] += 1
        counts['executed_steps'] += len(obj['trace'])
        counts['model_calls'] += len(obj['model_calls'])
        paths = probability_paths(obj)
        counts['episodes_with_probability_keys'] += bool(paths)
        for step in obj['trace']:
            trace_keys.update(step.keys())
        for call in obj['model_calls']:
            call_keys.update(call.keys())
        for event in obj.get('egab_events', []):
            event_names[str(event.get('event'))] += 1
        records.append({'path': str(path.relative_to(ROOT)), 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw), 'arm': arm, 'executed_steps': len(obj['trace']), 'model_calls': len(obj['model_calls']), 'probability_key_paths': paths})
    code_paths = [ROOT/'scripts/operation_memory.py', ROOT/'scripts/collaboration_agent.py']
    result = {
        'question': 'Do inspected development receipts contain numeric behavior/selection propensities needed for direct IPS or Skill-Pro-like action likelihood ratios?',
        'scope': 'All notice-control-v3 receipts, previously inspected development tasks; no held-out/native replay/model calls.',
        'episodes': len(records),
        'by_arm': {k: dict(v) for k,v in sorted(by_arm.items())},
        'trace_key_counts': dict(trace_keys),
        'model_call_key_counts': dict(call_keys),
        'event_name_counts': dict(event_names),
        'input_manifest': records,
        'code_sha256': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in code_paths},
        'interpretation': 'No numeric policy-probability field means direct logged-propensity correction is unavailable in this corpus. Prompts and raw responses exist, so future model rescoring could estimate likelihoods, but is disallowed here and would not create outcome support for untried actions. Schema absence does not prove actual action probabilities are zero or that memory caused support collapse.',
        'elapsed_seconds': time.perf_counter()-started,
        'model_calls_new': 0,
        'environment_actions_new': 0,
        'independence_limit': 'Same 36 tasks across three prompt arms, not independent task samples; static-notice protocol is not a sequential memory-learning campaign.'
    }
    (OUT/'raw-result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps({k:result[k] for k in ('episodes','by_arm','elapsed_seconds','model_calls_new','environment_actions_new')},ensure_ascii=False,indent=2))

if __name__ == '__main__':
    main()
