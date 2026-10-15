"""One further prompt-compression trial, using the frozen compact harness."""
import json
from pathlib import Path
import sys
import time
from urllib.request import ProxyHandler, build_opener

import run_fire_compact_prior as compact

exp = compact.exp
PREVIOUS = compact.ROOT
ROOT = exp.pilot.PROJECT / 'artifacts/fire-micro-prior-20261015'
ARM = 'micro_prior'
CARD = {
    'claim': 'Match question constraints.',
    'rival': 'Candidate facts suffice.',
    'test': 'Query an uncovered candidate-condition link; seek a direct record.',
    'applicability': 'Keep entity, relation, date, place, amount and attribution.',
    'falsification': 'Topic overlap is insufficient; missing support is not disproof.',
    'abstain_if': 'No clear condition: query the claim. Distrust premises/snippets; invent nothing.'}
QUERY_TEMPLATE = '''Plan one Google query to verify RESPONSE in QUESTION context, targeting an uncovered gap in KNOWLEDGE. No verdict.
{prior}
Return only {{"search_query":"..."}}.
QUESTION: {question}
RESPONSE: {response}
KNOWLEDGE: {knowledge}'''


def prepare(source):
    path = ROOT / 'manifest.json'
    if path.exists():
        manifest = exp.read(path)
        for name, digest in manifest['input_hashes'].items():
            assert exp.pilot.sha(exp.pilot.PROJECT / name) == digest, name
        assert manifest['card'] == CARD and manifest['query_template'] == QUERY_TEMPLATE
        return manifest
    previous = exp.read(PREVIOUS / 'manifest.json')
    inputs = dict(previous['input_hashes'])
    for p in (Path(__file__), PREVIOUS / 'manifest.json', PREVIOUS / 'summary.json', PREVIOUS / 'audit.json'):
        inputs[str(p.relative_to(exp.pilot.PROJECT))] = exp.pilot.sha(p)
    manifest = dict(previous)
    manifest.update({
        'version': 'fire-micro-prior-v1', 'arms': [ARM], 'card': CARD,
        'priors': {ARM: json.dumps(CARD, separators=(',', ':'))},
        'query_template': QUERY_TEMPLATE, 'input_hashes': inputs,
        'change': 'Shorten card wording and planner instruction. Keep full task and evidence text; final verdict template unchanged.',
        'previous_compact': exp.read(PREVIOUS / 'summary.json')['compact'],
        'screen': {'valid_minimum': 180, 'minimum_correct': 142,
                   'maximum_tokens_vs_previous_compact': .92,
                   'meaning': 'Posthoc engineering screen; not a non-inferiority test or independent efficacy result.'},
        'cache': 'Use identical-query responses within the same task from previous compact or original runs; charge one logical search. New model calls always run once.',
        'limitations': previous['limitations'] + [
            'Second sequential compression candidate on the same exposed development set.',
            'Both card wording and planner template are shortened; no attribution to one component.']})
    exp.pilot.write(path, manifest)
    return manifest


def analyze(manifest):
    # Reuse original comparisons and the frozen metrics implementation. Replace
    # the earlier long-card screen with this run's declared compact-card screen.
    compatible = dict(manifest)
    compatible['screen'] = dict(manifest['screen'], maximum_tokens_vs_long_card=.75)
    compact.analyze(compatible)
    result = exp.read(ROOT / 'summary.json')
    labels = {t['id']: t['label'] for t in exp.read(exp.context.BASE / 'manifest.json')['tasks']}
    rows = [exp.read(ROOT / 'runs' / t['id'] / ARM / 'result.json') for t in manifest['tasks']]
    old_source = compact.SOURCE
    try:
        compact.SOURCE = PREVIOUS
        pair = compact.paired('compact_prior', rows, labels)
    finally:
        compact.SOURCE = old_source
    pair['token_ratio'] = result['compact']['tokens'] / manifest['previous_compact']['tokens']
    result['historical_comparisons']['compact_prior'] = pair
    excluded = set(result['sensitivity']['excluded_ids'])
    excluded.update(exp.read(PREVIOUS / 'summary.json')['sensitivity']['excluded_ids'])
    retained = [r for r in rows if r['id'] not in excluded]
    assert len(retained) == result['sensitivity']['tasks']
    result['sensitivity']['historical']['compact_prior'] = exp.metrics([
        exp.read(PREVIOUS / 'runs' / r['id'] / 'compact_prior/result.json') for r in retained], labels)
    result['compression_screen_passed'] = (
        result['compact']['valid'] >= manifest['screen']['valid_minimum']
        and result['compact']['correct'] >= manifest['screen']['minimum_correct']
        and pair['token_ratio'] <= manifest['screen']['maximum_tokens_vs_previous_compact'])
    result['candidate_name'] = ARM
    result['compact_key_note'] = 'The compact metrics key is retained from the shared frozen analysis harness.'
    exp.pilot.write(ROOT / 'summary.json', result)
    print(json.dumps({'candidate': ARM, 'metrics': result['compact'],
                      'compression_screen_passed': result['compression_screen_passed']}), flush=True)


def main():
    source = exp.prepare()
    manifest = prepare(source)
    compact.ROOT, compact.ARM = ROOT, ARM
    exp.ROOT, exp.ARMS, exp.SEARCH_ARMS = ROOT, (ARM,), (ARM,)
    exp.prepare = lambda: prepare(source)
    exp.analyze = analyze
    exp.QUERY_TEMPLATE = QUERY_TEMPLATE
    exp.build_opener = lambda *args: build_opener(ProxyHandler({}))
    if '--audit' in sys.argv:
        compact.audit(manifest)
        return
    original = exp.search
    def search(folder, query, url, config):
        if not (folder / 'sources.json').exists():
            for prior in (PREVIOUS, compact.SOURCE):
                matched = False
                for p in (prior / 'runs' / folder.parents[1].name).glob('*/search/sources.json'):
                    if exp.read(p)['query'] != query:
                        continue
                    sources = [p.with_name(name) for name in ('request.json', 'response.json', 'sources.json')]
                    for item in sources:
                        exp.pilot.write(folder / item.name, exp.read(item))
                    exp.pilot.write(folder / 'reuse.json', {'source_sha256': {
                        str(item.relative_to(exp.pilot.PROJECT)): exp.pilot.sha(item) for item in sources}})
                    matched = True
                    break
                if matched:
                    break
        import requests
        for attempt in range(3):
            try:
                return original(folder, query, url, config)
            except requests.RequestException as exc:
                status = exc.response.status_code if exc.response is not None else None
                exp.pilot.write(folder / 'transport_attempts' / f'{time.time_ns()}.json',
                                {'type': type(exc).__name__, 'status': status, 'attempt': attempt + 1})
                if status not in (None, 408, 429, 500, 502, 503, 504) or attempt == 2:
                    raise
                time.sleep(2 ** attempt)
    exp.search = search
    exp.main()
    if '--prepare' not in sys.argv and '--relay' not in sys.argv:
        compact.audit(manifest)


if __name__ == '__main__':
    main()
