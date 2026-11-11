"""Read-only alignment of exposed ALFWorld proposals, host actions and prompts.

No model, simulator, database, hidden state, or score endpoint is invoked.
Exact-text differences include legitimate macros and aliases; they are not all
semantic errors. Placement-to-heat events are kept separately for manual review.
"""

from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import time

LANE = Path(__file__).resolve().parent
CAMPAIGN = Path('/home/lzh/workspace/projects/agents/research/egab/artifacts/'
                'notice-position-control-20261110/alfworld-notice-control-20261110-v3')
PDDL = Path('/home/lzh/workspace/outputs/research/egab-core-research-20261016/'
            'benchmark-selection-20261022/.runtime2/lib/python3.12/site-packages/'
            'alfworld/data/alfred.pddl')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clean(value):
    return ' '.join(re.sub(r'^[Aa]ction:\s*', '', value.strip()).lower().split())


def main():
    started = time.perf_counter()
    files = sorted((CAMPAIGN / 'run').glob('*--notice_absent.json'))
    assert len(files) == 36
    totals = Counter()
    transitions = Counter()
    episodes, inputs, pairs, place_heat = [], [], [], []
    validation = []
    for path in files:
        data = json.loads(path.read_text())
        records = data['actor_prompt_records']
        calls = [c for c in data['model_calls'] if c['role'] == 'actor']
        trace = data['trace']
        assert len(records) == len(calls), path
        goal = next(line for line in data['initial_observation'].splitlines()
                    if line.startswith('Your task is to:'))
        per = Counter()
        episode_pairs = []
        for index, (record, call) in enumerate(zip(records, calls)):
            before = record['public_steps_before']
            after = records[index + 1]['public_steps_before'] if index + 1 < len(records) else len(trace)
            assert 0 <= before <= after <= len(trace), (path, index)
            proposal = call['raw_response'].split('\n')[0].strip()
            per['actor_calls'] += 1
            per['full_goal_in_native_prompt'] += goal in record['native_prompt']
            per['full_goal_in_actual_model_prompt'] += goal in call['prompt']
            for step in range(before, after):
                event = trace[step]
                item = {'receipt': path.name, 'task': data['row']['task'],
                        'actor_call_0based': index, 'environment_step_0based': step,
                        'proposal': proposal, 'executed': event['action'],
                        'observation': event['observation'],
                        'one_proposal_environment_steps': after - before,
                        'exact_normalized_equal': clean(proposal) == clean(event['action'])}
                episode_pairs.append(item)
                if not item['exact_normalized_equal']:
                    per['text_changed_environment_steps'] += 1
                    transitions[f"{clean(proposal).split()[0]} -> {clean(event['action']).split()[0]}"] += 1
                if (re.match(r'^(put|place|move)\s', clean(proposal))
                        and clean(event['action']).startswith('heat ')):
                    place_heat.append(item)
                    per['placement_proposal_executed_as_heat'] += 1
        assert len(episode_pairs) == len(trace), path
        upstream = data.get('upstream_trajectory')
        if upstream:
            upstream_actions = [s for s in upstream['steps'] if s['type'] == 'act']
            assert len(upstream_actions) == len(episode_pairs), path
            for old, new in zip(upstream_actions, episode_pairs):
                assert clean(old['llm']) == clean(new['proposal']), (path, old, new)
                if old['exec'] == 'verify_on_target':
                    # Upstream labels a real examine step by macro function name.
                    assert new['executed'].startswith('examine ')
                else:
                    assert old['exec'] == new['executed'], (path, old, new)
                assert old['obs'] == new['observation'], (path, old, new)
            validation.append({'receipt': path.name, 'upstream_pairs_verified': len(upstream_actions)})
        pairs.extend(episode_pairs)
        per['environment_steps'] = len(trace)
        totals.update(per)
        episodes.append({'receipt': path.name, 'success': data['row']['success'],
                         'goal': goal, 'upstream_trajectory_available': bool(upstream), **dict(per)})
        inputs.append({'path': str(path), 'sha256': digest(path)})
    plan = json.loads((CAMPAIGN / 'plan.json').read_text())
    source_paths = {'sag-upstream/SAG_alfworld.py': CAMPAIGN / 'inputs/sag-upstream/SAG_alfworld.py',
                    'scripts/benchmark_alfworld.py': CAMPAIGN / 'source/scripts/benchmark_alfworld.py'}
    sources = []
    for name, path in source_paths.items():
        actual = digest(path)
        expected = plan['input_hashes'].get(name, plan['source_hashes'].get(name))
        assert actual == expected, (name, expected, actual)
        sources.append({'path': str(path), 'sha256': actual, 'matches_frozen_plan': True})
    first_by_receipt = {}
    for event in place_heat:
        first_by_receipt.setdefault(event['receipt'], event)
    baseline_cases = []
    progress_instruction = (
        'Re-read the complete original task and the public interaction history above. '
        'Maintain a brief ordinary progress record: the original final conditions, '
        'what the observations show is done, and what remains. Then give one next '
        'environment command that advances the original task. Use only public '
        'observations and keep all original task conditions.')
    for name, event in first_by_receipt.items():
        data = json.loads((CAMPAIGN / 'run' / name).read_text())
        idx = event['actor_call_0based']
        record = data['actor_prompt_records'][idx]
        assert record['public_steps_before'] == event['environment_step_0based']
        baseline_cases.append({
            'receipt': name, 'receipt_sha256': digest(CAMPAIGN / 'run' / name),
            'actor_call_0based': idx, 'environment_steps_before': record['public_steps_before'],
            'messages': [{'role': 'user', 'content': record['native_prompt']},
                         {'role': 'user', 'content': progress_instruction}],
            'original_logged_prompt_tokens': [c for c in data['model_calls'] if c['role'] == 'actor'][idx]['prompt_tokens'],
            'future_outcome_not_in_messages': True, 'model_calls_run': 0})
    (LANE / 'native-chat-cases.json').write_text(json.dumps({
        'status': 'frozen_inputs_only_not_run', 'baseline': 'complete original native prompt plus ordinary progress/subgoal record',
        'cases': baseline_cases, 'no_new_context_claim': 'No simulator state, oracle plan, admissible-action list or later outcome added.'},
        ensure_ascii=False, indent=2) + '\n')
    target = next(json.loads(p.read_text()) for p in files if p.name.startswith('pick_cool_then_place-control-00'))
    target_calls = [c for c in target['model_calls'] if c['role'] == 'actor']
    result = {
        'kind': 'read_only_existing_real_receipt_provenance_audit',
        'receipt_count': len(files), 'totals': dict(totals),
        'changed_text_shapes_not_semantic_error_labels': dict(transitions),
        'episodes_with_text_changed_steps': sum(e.get('text_changed_environment_steps', 0) > 0 for e in episodes),
        'placement_as_heat_receipts': sorted({e['receipt'] for e in place_heat}),
        'placement_as_heat_events': place_heat,
        'upstream_crosscheck': validation,
        'upstream_unavailable_count': len(files) - len(validation),
        'alignment_method': 'Pair actor_prompt_records with role=actor model_calls, then assign trace[public_steps_before:next_public_steps_before] to that actor response; validate exact proposal/action/observation against upstream where available.',
        'target_goal_present_in_every_actor_prompt': all('Your task is to: put a cool tomato in microwave.' in c['prompt'] for c in target_calls),
        'target_explicit_recovery_response': [c['raw_response'].strip() for c in target_calls if 'heating the tomato' in c['raw_response']],
        'frozen_protocol': {k: plan.get(k) for k in ['collaboration_interface_revision', 'notice_position_study',
                            'egab_host_validation_feedback', 'egab_reply_command_gate',
                            'egab_command_identity_guard', 'egab_evidence_pack']},
        'source_hashes': sources,
        'public_environment_semantics': {'path': str(PDDL), 'sha256': digest(PDDL),
                                         'locator': 'HeatObject lines419-435: isHot(o), not isCool(o); CoolObject lines438-454 reverses both.',
                                         'scope': 'Installed public ALFWorld PDDL source; no simulator or task private state read.'},
        'episodes': episodes, 'input_hashes': inputs,
        'cost': {'new_model_calls': 0, 'gpu_seconds': 0, 'api_calls': 0,
                 'elapsed_cpu_probe_wall_seconds': time.perf_counter() - started},
        'limits': ['Exact-text changes include legitimate macros, aliases and navigation; no aggregate semantic error rate is claimed.',
                   'The reconstruction is independently crosschecked only where upstream_trajectory survived.',
                   'Full original goal visibility is not a comparison against native-chat plus an ordinary progress ledger.',
                   'No causal attribution of later model heat repetitions, task recovery, or intervention gain is established.',
                   'These are previously exposed development traces, with one greedy run and related tasks; not independent confirmatory samples.']}
    (LANE / 'raw-result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    (LANE / 'aligned-events.json').write_text(json.dumps(pairs, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k: result[k] for k in ['receipt_count', 'totals', 'episodes_with_text_changed_steps',
                                           'placement_as_heat_receipts', 'upstream_unavailable_count', 'cost']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
