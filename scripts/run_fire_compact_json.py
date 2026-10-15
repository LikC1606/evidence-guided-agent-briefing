"""Restore the original planner instruction with the smaller prior card."""
import json
from pathlib import Path

import run_fire_micro_prior as previous

exp = previous.exp
ROOT = exp.pilot.PROJECT / 'artifacts/fire-compact-json-20261015'
ARM = 'compact_json'
FAILED = previous.ROOT
QUERY_TEMPLATE = exp.QUERY_TEMPLATE.replace(
    'Return only a JSON object:',
    'Escape double quotes inside the query string. Return only a JSON object:')


def prepare(source):
    path = ROOT / 'manifest.json'
    if path.exists():
        manifest = exp.read(path)
        for name, digest in manifest['input_hashes'].items():
            assert exp.pilot.sha(exp.pilot.PROJECT / name) == digest, name
        assert manifest['card'] == previous.CARD and manifest['query_template'] == QUERY_TEMPLATE
        return manifest
    base = previous.PREVIOUS
    manifest = dict(exp.read(base / 'manifest.json'))
    inputs = dict(manifest['input_hashes'])
    for p in (Path(__file__), Path(previous.__file__), base / 'manifest.json',
              base / 'summary.json', base / 'audit.json', FAILED / 'manifest.json',
              FAILED / 'summary.json', FAILED / 'audit.json'):
        inputs[str(p.relative_to(exp.pilot.PROJECT))] = exp.pilot.sha(p)
    manifest.update({
        'version': 'fire-compact-json-v1', 'arms': [ARM], 'card': previous.CARD,
        'priors': {ARM: json.dumps(previous.CARD, separators=(',', ':'))},
        'query_template': QUERY_TEMPLATE, 'input_hashes': inputs,
        'previous_compact': exp.read(base / 'summary.json')['compact'],
        'screen': {'valid_minimum': 180, 'minimum_correct': 142,
                   'maximum_tokens_vs_previous_compact': .96,
                   'meaning': 'Posthoc engineering screen only; not statistical non-inferiority or efficacy.'},
        'change': 'Use the 406-character card, restore the original full planner template, and explicitly require escaping embedded quotes. No response parser repair or reroll.',
        'cache': 'Reuse identical queries within each task from the earlier compact or original run; charge one logical search. All model stages run once.',
        'limitations': [
            'Third sequential compression candidate on the exposed development set; historical controls only.',
            'Changes card wording and adds an escaping instruction relative to the retained compact version.',
            'Single stochastic run and fresh search responses; does not isolate a causal formatting effect.',
            'No independent validation, relabeling, task selection, parse repair or successful-output reroll.',
            'Original source contamination and evidence-applicability issues remain.']})
    exp.pilot.write(path, manifest)
    return manifest


def main():
    # Configure the existing frozen single-arm harness; its request recorder,
    # parser, search adapter, cost accounting and audit remain unchanged.
    previous.ROOT, previous.ARM = ROOT, ARM
    previous.QUERY_TEMPLATE = QUERY_TEMPLATE
    previous.prepare = prepare
    previous.main()


if __name__ == '__main__':
    main()
