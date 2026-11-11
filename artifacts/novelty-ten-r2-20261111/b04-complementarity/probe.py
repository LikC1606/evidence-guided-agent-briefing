"""Read-only audit of 12 public saved runs; no models or task execution."""
import csv
import hashlib
import json
import statistics
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def main():
    started = time.perf_counter()
    rows = []
    for path in sorted((ROOT / 'public-results').glob('*.json')):
        raw = path.read_bytes()
        d = json.loads(raw)
        scores = [a['devScore'] for a in d['allArtifacts']]
        maximize = d['taskId'] == 'bench-circle-packing-n20'
        change = [(v - scores[0]) * (1 if maximize else -1) for v in scores[1:]]
        rows.append({
            'file': path.name, 'sha256': hashlib.sha256(raw).hexdigest(),
            'task': d['taskId'], 'protocol': d['protocolId'], 'seed': d['seed'],
            'hidden_score': d['hiddenScore'], 'dev_scores': scores,
            'subsequent_better_than_initial': sum(v > 1e-10 for v in change),
            'subsequent_worse_than_initial': sum(v < -1e-10 for v in change),
            'subsequent_equal_initial': sum(abs(v) <= 1e-10 for v in change),
            'tokens': d['budgetTrace']['tokenUsage']['total'],
            'wall_clock_ms': d['budgetTrace']['wallClockMs'],
            'artifact_count': len(scores), 'top_keys': sorted(d),
        })
    groups = {}
    for protocol in sorted({r['protocol'] for r in rows}):
        group = [r for r in rows if r['protocol'] == protocol]
        groups[protocol] = {
            'runs': len(group), 'total_tokens': sum(r['tokens'] for r in group),
            'median_tokens': statistics.median(r['tokens'] for r in group),
            'subsequent_better_than_initial': sum(r['subsequent_better_than_initial'] for r in group),
            'subsequent_worse_than_initial': sum(r['subsequent_worse_than_initial'] for r in group),
            'subsequent_equal_initial': sum(r['subsequent_equal_initial'] for r in group),
        }
    result = {
        'purpose': 'Qualify public same-model repair data and actual-compute availability; not causal efficacy.',
        'repository': 'https://github.com/SummerAnn/interaction-tax',
        'commit': '2d989fb83f02ccf272b9eab4fc90c3e1a57af6a2',
        'selection': 'Fixed two tasks (circle-packing and difference-bases), seeds 1/2, magicore/self-refine/best-of-n; convenience audit, not representative sampling.',
        'model': 'Claude Sonnet 4 per public CONFIGURATIONS.md; model identities are not recorded per call in these result files.',
        'groups': groups, 'rows': rows,
        'limits': [
            'allArtifacts serialized order inspected against runMAgICoRe source; no saved critic messages or per-call prompts/tokens.',
            'Best-of-N artifact comparisons are independent proposals, not repair transitions.',
            'Same seed does not establish paired actor prefixes or common random numbers across protocols.',
            'Only dev scores available for intermediate artifacts; hiddenScore is for retained best artifact.',
            'Token usage is an API-reported proxy, not measured FLOPs or hidden reasoning effort.',
            'No model/GPU/API inference, training, or execution of untrusted task code.'
        ],
        'cpu_elapsed_seconds': time.perf_counter() - started,
        'new_model_calls': 0, 'gpu_seconds': 0, 'paid_api_cost': 0,
    }
    (ROOT / 'raw-result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'groups': groups, 'runs': len(rows), 'cpu_elapsed_seconds': result['cpu_elapsed_seconds']}, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
