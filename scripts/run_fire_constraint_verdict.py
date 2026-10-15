"""One accuracy intervention with exactly replayed planning and evidence."""
import json
from pathlib import Path
import sys

import run_fire_lean_verdict as replay

exp, compact = replay.exp, replay.compact
SOURCE = replay.SOURCE
ROOT = exp.pilot.PROJECT / 'artifacts/fire-constraint-verdict-20261015'
ARM = 'constraint_verdict'
FINAL_TEMPLATE = '''Verify the RESPONSE as an answer to the original QUESTION, using KNOWLEDGE and factual reasoning. Give a binary factual verdict after a concise, explicit audit.

Check both the response's factual assertions and the defining conditions of the question. A candidate's familiar name or true biography does not establish that it satisfies the requested role, relation, origin, location or time. If identifying a candidate implicitly endorses a false defining condition, that matters unless the response explicitly corrects the premise. Do not treat the question's premises as established facts.

For a multi-part response, check its decisive inference as well as individual facts: lists, intersections, causal explanations and conclusions must agree. One material factual error makes the response False; harmless wording differences do not.

Assess whether the knowledge actually concerns the same entity, relation, period and scope. Snippets can be incomplete or wrong. Unrelated evidence or a missing mention is not a contradiction. Do not reject an otherwise accurate answer merely because retrieval missed it. Distinguish affirmative counterevidence from lack of support, and respect explicit historical dates and qualifications.

Return only one flat JSON object with three string fields. In decisive_check, state the main factual assertion or answer condition and whether it holds. In evidence_assessment, explain in at most two sentences the relevant support or counterevidence, including an inference if needed. Set final_answer to exactly True or False as a string. Escape quotation marks within strings. No nested objects or arrays.

KNOWLEDGE:
[KNOWLEDGE]

STATEMENT:
[STATEMENT]'''


def prepare():
    exp.prepare()
    path = ROOT / 'manifest.json'
    if path.exists():
        manifest = exp.read(path)
        for name, digest in manifest['input_hashes'].items():
            assert exp.pilot.sha(exp.pilot.PROJECT / name) == digest, name
        assert manifest['final_template'] == FINAL_TEMPLATE
        return manifest
    manifest = dict(exp.read(SOURCE / 'manifest.json'))
    inputs = dict(manifest['input_hashes'])
    for p in (Path(__file__), Path(replay.__file__), SOURCE / 'manifest.json',
              SOURCE / 'summary.json', SOURCE / 'audit.json'):
        inputs[str(p.relative_to(exp.pilot.PROJECT))] = exp.pilot.sha(p)
    manifest.update({
        'version': 'fire-constraint-verdict-v1', 'arms': [ARM],
        'priors': {ARM: manifest['priors']['compact_json']},
        'final_template': FINAL_TEMPLATE, 'input_hashes': inputs,
        'source_arm': 'compact_json',
        'source_metrics': exp.read(SOURCE / 'summary.json')['compact'],
        'expected_new_model_calls': 183, 'new_searches': 0,
        'logical_pipeline_model_calls': 366, 'logical_pipeline_searches': 183,
        'screen': {'valid_minimum': 183, 'minimum_correct': 150,
                   'meaning': 'Exploratory accuracy screen: at least five more correct than the historical 145/183 source. No significance or independent validation claim.'},
        'change': 'One general final-verdict policy: explicit question-condition and whole-response consistency audit, with a short observable rationale. No task-specific rules or answer hints.',
        'replay': 'Exact replay of every source planner request/response and parsed search response. Charge replayed planning tokens; generate one fresh verdict per task.',
        'diagnosis': [
            {'id': 'felm_wk-0011', 'observation': 'Existing evidence lists a shared championship year omitted from the response conclusion; source verdict accepts it.'},
            {'id': 'felm_wk-0174', 'observation': 'Existing evidence gives a name origin inconsistent with a defining question clue; source verdict accepts the proposed city.'},
            {'id': 'felm_wk-0129', 'observation': 'Search confirms a candidate family fact but does not check the former-mayor condition.'},
            {'id': 'felm_wk-0157', 'observation': 'Retrieval concerns a human parent building AI, whereas the response describes the AI itself.'}],
        'limitations': [
            'Exposed development set and historical one-sample control; not a held-out result.',
            'Final policy and observable reasoning format change together, so this is not a component ablation.',
            'Exactly the same possibly incomplete or contaminated evidence as the source.',
            'All 183 tasks and original labels retained, including ambiguous and historical claims.',
            'No new search, task filtering, relabeling, parse repair or successful-output rerolls.']})
    exp.pilot.write(path, manifest)
    return manifest


def finish(manifest):
    compact.ROOT, compact.ARM = ROOT, ARM
    compact.analyze(manifest)
    result = exp.read(ROOT / 'summary.json')
    result.pop('compression_screen_passed', None)
    labels = {t['id']: t['label'] for t in exp.read(exp.context.BASE / 'manifest.json')['tasks']}
    rows = [exp.read(ROOT / 'runs' / t['id'] / ARM / 'result.json') for t in manifest['tasks']]
    old_source = compact.SOURCE
    try:
        compact.SOURCE = SOURCE
        pairs = compact.paired(manifest['source_arm'], rows, labels)
    finally:
        compact.SOURCE = old_source
    pairs['token_ratio'] = result['compact']['tokens'] / manifest['source_metrics']['tokens']
    result['historical_comparisons'][manifest['source_arm']] = pairs
    excluded = set(result['sensitivity']['excluded_ids'])
    excluded.update(exp.read(SOURCE / 'summary.json')['sensitivity']['excluded_ids'])
    retained = [r for r in rows if r['id'] not in excluded]
    result['sensitivity'] = {
        'excluded_ids': sorted(excluded), 'tasks': len(retained),
        'candidate': exp.metrics(retained, labels),
        'source': exp.metrics([exp.read(SOURCE / 'runs' / r['id'] / manifest['source_arm'] / 'result.json') for r in retained], labels),
        'boundary': 'Common posthoc exclusions of known Hugging Face dataset hits; other leakage may remain.'}
    scores = result['compact']
    passed = (scores['valid'] >= manifest['screen']['valid_minimum']
              and scores['correct'] >= manifest['screen']['minimum_correct'])
    result.update({'candidate_name': ARM, 'accuracy_screen_passed': passed,
        'cost_basis': 'Logical pipeline includes replayed planner; actual new spend is verdict only.',
        'new_model_calls': result['stages']['verdict']['calls'], 'new_searches': 0,
        'new_tokens': result['stages']['verdict']['input'] + result['stages']['verdict']['output'],
        'replayed_planner_calls': result['stages']['planner']['calls'],
        'replayed_search_responses': len(rows)})
    exp.pilot.write(ROOT / 'summary.json', result)
    compact.audit(manifest)
    hashes, rationale_complete = {}, 0
    for task in manifest['tasks']:
        folder = ROOT / 'runs' / task['id'] / ARM
        for name, digest in exp.read(folder / 'replay.json')['source_sha256'].items():
            source = exp.pilot.PROJECT / name
            assert exp.pilot.sha(source) == digest
            relative = source.relative_to(SOURCE / 'runs' / task['id'] / manifest['source_arm'])
            assert exp.read(source) == exp.read(folder / relative)
            hashes[name] = digest
        payload = exp.author_parser()(exp.read(folder / 'verdict/calls/001/response.json')['choices'][0]['message']['content'])
        rationale_complete += (isinstance(payload, dict) and all(
            isinstance(payload.get(k), str) and bool(payload[k].strip())
            for k in ('decisive_check', 'evidence_assessment')))
    audit = exp.read(ROOT / 'audit.json')
    audit.update({'source_replay_verified': True, 'replayed_source_sha256': hashes,
                  'new_model_calls': result['new_model_calls'], 'new_searches': 0,
                  'logical_pipeline_calls': scores['model_calls'],
                  'complete_rationales': rationale_complete,
                  'validity_policy': 'Same author parser and True/False validity rule as source; rationale completeness is reported separately.'})
    exp.pilot.write(ROOT / 'audit.json', audit)
    print(json.dumps({'metrics': scores, 'accuracy_screen_passed': passed,
                      'paired': {k: v for k, v in pairs.items() if k != 'discordant'},
                      'complete_rationales': rationale_complete}), flush=True)


if __name__ == '__main__':
    replay.ROOT, replay.ARM, replay.FINAL_TEMPLATE = ROOT, ARM, FINAL_TEMPLATE
    replay.prepare, replay.finish = prepare, finish
    if '--audit' in sys.argv:
        finish(prepare())
    else:
        replay.main()
