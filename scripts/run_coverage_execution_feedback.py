#!/usr/bin/env python3
"""Six trajectories: common K material, with or without source-constraint feedback."""
from datetime import datetime, timezone
import argparse
import copy
import json
from pathlib import Path
import random
import shutil

import check_source_record_constraints as checker
import run_coverage_structured_ablation as shared

base = shared.base
ROOT = shared.ROOT
OLD = shared.OUT
OUT = ROOT / 'artifacts/coverage-execution-feedback-20261010'
PROTOCOL = ROOT / 'docs/coverage-execution-feedback-protocol-20261010.md'
SPEC = {'expected_turns': 6000, 'expected_games': 3000, 'turns_per_game': 2,
        'rolls_per_turn': 6, 'turn_first': 1, 'turn_last': 6000,
        'game_first': 1, 'game_last': 3000, 'die_first': 1, 'die_last': 6}


def prepare():
    path = OUT / 'manifest.json'
    if path.exists():
        return json.loads(path.read_text())
    old = json.loads((OLD / 'manifest.json').read_text())
    base.validate(old)
    if json.loads((OLD / 'interface-preflight.json').read_text())['status'] != 'pass':
        raise RuntimeError('previous_interface_preflight_not_passed')
    system = old['system'].replace(
        'Call exactly one function per response. Use finish when the requested files are saved.',
        'Call exactly one function per response. Use finish to request completion after saving the requested files.\n'
        'Read its actual tool result: a rejected request requires further work within the same response budget.')
    system = system.replace('These saved intermediates receive no correctness feedback during the run.',
        'Tool results may include checks of saved record schema and source-supported coverage.\n'
        'No reference records, scores, wins or answers are returned.')
    tools = copy.deepcopy(old['tools'])
    tools[1]['description'] = 'Request completion after saving the requested files. The actual result reports accepted or rejected; rejection requires further work within the same budget.'
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ('inputs/original.xlsx', 'materials/K.txt', 'prompts/K.txt'):
        target = OUT / name; target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(OLD / name, target)
        assert target.read_bytes() == (OLD / name).read_bytes()
    order = []
    generator = random.Random(20261014)
    for repeat in range(1, 4):
        conditions = list('PG'); generator.shuffle(conditions)
        order.extend({'repeat': repeat, 'condition': c, 'cell': f'r{repeat}-{c}'} for c in conditions)
    manifest = {k: old[k] for k in ('base_url', 'model', 'wire_api', 'stream', 'reasoning_effort',
        'max_output_tokens', 'max_rounds', 'image_id', 'cpu_quota', 'transport_retry', 'tool_choice',
        'parallel_tool_calls', 'store', 'response_deadline_s', 'network_timeout_s', 'sse_byte_cap')}
    manifest.update(system=system, tools=tools, order=order, constraints=SPEC,
        frozen_at=datetime.now(timezone.utc).isoformat(), planned_trajectories=6,
        independent_tasks=1, development_case_only=True,
        shared_prior='byte_identical_K_material_and_prompt',
        conditions={'P': 'ordinary_execution_results_shadow_checks_only',
                    'G': 'source_checks_added_after_saved_analysis_and_finish_checks_enforced'},
        harness='responses_python_source_constraint_feedback',
        reference_grader_feedback=False, extra_model_rounds=False,
        constraints_sources={'counts_groups_rolls': str((base.SOURCE / 'environment/background.pdf').relative_to(ROOT)),
                             'numbered_identifier_ranges': 'Data sheet existing numbered columns and their observed bounds'},
        environment_and_interface_preflight_reused=str((OLD / 'interface-preflight.json').relative_to(ROOT)),
        primary_outcome='full_process_success_from_independent_grader',
        decision_rule='advance_only_if_G_success_at_least_2_P_at_most_1_and_observed_failed_check_then_correct_recovery',
        feedback_rule='check_saved_analysis_after_every_python_call; return_checks_only_in_G_when_analysis_exists; no_extra_rounds',
        finish_rule='P_accepts; G_requires_record_check_pass_and_answer_file_saved; reject_within_remaining_budget',
        validation_limit='gate_does_not_validate_source_provenance_scores_wins_or_answer',
        previous_results_not_pooled=True)
    files = [Path(__file__), Path(checker.__file__), PROTOCOL, OLD / 'manifest.json',
             OLD / 'interface-preflight.json', OUT / 'inputs/original.xlsx',
             OUT / 'materials/K.txt', OUT / 'prompts/K.txt']
    manifest['files_sha256'] = dict(old['files_sha256'])
    manifest['files_sha256'].update({str(p.relative_to(ROOT)): base.digest(p) for p in files})
    base.save(path, manifest)
    return manifest


def replay_preflight(manifest):
    path = OUT / 'checker-preflight.json'
    if path.exists():
        result = json.loads(path.read_text())
        if result['status'] != 'pass':
            raise RuntimeError('previous_checker_preflight_failed')
        return result
    records = []
    for item in json.loads((OLD / 'manifest.json').read_text())['order']:
        work = OLD / 'runs' / item['cell'] / 'work'
        result = checker.inspect_work(work, manifest['constraints'])
        expected = 'not_available' if item['cell'] == 'r2-F' else 'fail' if item['cell'] == 'r2-K' else 'pass'
        if result['status'] != expected:
            raise RuntimeError('archived_checker_replay_differs: ' + item['cell'])
        records.append({'cell': item['cell'], 'checks': result})
    failed = next(r['checks'] for r in records if r['cell'] == 'r2-K')
    assert failed['missing_turn_ids'] == [15] and failed['incomplete_game_ids'] == [8]
    full = json.loads((OLD / 'runs/r1-K/work/analysis.json').read_text())
    duplicate = copy.deepcopy(full); duplicate['records'][-1] = duplicate['records'][0]
    assert checker.inspect_records(duplicate, SPEC)['status'] == 'fail'
    invalid = copy.deepcopy(full); invalid['records'][0][2] = 7
    assert checker.inspect_records(invalid, SPEC)['status'] == 'fail'
    legal_but_unverified = copy.deepcopy(full)
    legal_but_unverified['records'][0][2] = legal_but_unverified['records'][0][2] % 6 + 1
    legal_but_unverified['game_scores'] = {}; legal_but_unverified['wins'] = {}
    assert checker.inspect_records(legal_but_unverified, SPEC)['status'] == 'pass'
    result = {'status': 'pass', 'archived_records_checked': records,
        'duplicate_and_invalid_die_rejected': True,
        'legal_fabricated_values_and_wrong_scores_not_detected': True,
        'model_requests': 0, 'not_part_of_experiment_denominator': True}
    base.save(path, result)
    return result


def feedback_for(checks):
    result = dict(checks)
    if checks['status'] != 'pass':
        result['requirement'] = 'Complete the original task using source-supported records. The saved record set has unresolved coverage or schema requirements.'
    return result


def run_cell(item, manifest):
    folder = OUT / 'runs' / item['cell']; path = folder / 'result.json'
    if path.exists():
        return json.loads(path.read_text())
    if (folder / 'cell-started.json').exists():
        raise RuntimeError('interrupted_cell_not_reissued: ' + item['cell'])
    work = folder / 'work'; work.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(OUT / 'inputs/original.xlsx', folder / 'input.xlsx')
    base.save(folder / 'cell-started.json', {**item, 'started_at': datetime.now(timezone.utc).isoformat()})
    conversation = [{'role': 'user', 'content': (OUT / 'prompts/K.txt').read_text()}]
    rounds, ids, status = [], set(), 'budget_exhausted'
    try:
        for number in range(1, manifest['max_rounds'] + 1):
            target = folder / f'round-{number}'
            response = shared.request(target / 'response.json', conversation, manifest)
            call, args = shared.validated_call(response, ids)
            record = {'round': number, 'action': call['name'], 'call_id': call['call_id'],
                      'usage': response['usage'], 'request_elapsed_s': response['elapsed_s'],
                      'response_model': response['response_model']}
            rounds.append(record)
            if call['name'] == 'python':
                execution = base.sandbox(args['code'], work, target, manifest['image_id'])
                record['execution'] = execution
                checks = checker.inspect_work(work, manifest['constraints'])
                feedback = dict(execution)
                visible = item['condition'] == 'G' and checks['status'] != 'not_available'
                if visible:
                    feedback['source_record_checks'] = feedback_for(checks)
            else:
                checks = checker.inspect_work(work, manifest['constraints'])
                accepted = item['condition'] == 'P' or (checks['status'] == 'pass' and checker.answer_saved(work))
                feedback = {'status': 'accepted' if accepted else 'rejected'}
                visible = item['condition'] == 'G'
                if visible:
                    feedback['source_record_checks'] = feedback_for(checks)
                    feedback['answer_file_saved'] = checker.answer_saved(work)
                record['finish_accepted'] = accepted
                if accepted:
                    status = 'agent_finished'
            record.update(source_checks=checks, source_checks_visible=visible)
            base.save(target / 'source-check.json', {'visible_to_agent': visible, **checks})
            shared.append_tool_result(conversation, response, call, feedback, target / 'tool-result.json')
            base.save(target / 'round.json', record)
            print(json.dumps({'cell': item['cell'], 'round': number, 'action': call['name'],
                  'returncode': record.get('execution', {}).get('returncode'),
                  'check_status': checks['status'], 'check_visible': visible,
                  'finish_accepted': record.get('finish_accepted')}), flush=True)
            if status == 'agent_finished':
                break
    except RuntimeError as error:
        base.save(folder / 'failure.json', {**item, 'status': 'stopped_service_or_protocol',
                  'reason': str(error), 'completed_rounds': rounds})
        raise
    final_checks = checker.inspect_work(work, manifest['constraints'])
    result = {**item, 'status': status, 'rounds': rounds, **base.grade(work),
              'source_checks_final': final_checks,
              'failed_check_feedbacks': sum(r['source_checks_visible'] and r['source_checks']['status'] == 'fail' for r in rounds),
              'rejected_finishes': sum(r.get('finish_accepted') is False for r in rounds)}
    result['observed_feedback_then_full_recovery'] = (result['full_process_success'] and any(
        r['source_checks_visible'] and r['source_checks']['status'] == 'fail' and r['round'] < len(rounds) for r in rounds))
    result['accepted_incomplete_submission'] = any(r.get('finish_accepted') is True and r['source_checks']['status'] != 'pass' for r in rounds)
    base.save(path, result)
    return result


def summarize(manifest):
    rows = [json.loads(p.read_text()) for i in manifest['order']
            if (p := OUT / 'runs' / i['cell'] / 'result.json').exists()]
    groups = {}
    for condition in 'PG':
        selected = [r for r in rows if r['condition'] == condition]
        rounds = [r for row in selected for r in row['rounds']]
        groups[condition] = {'completed': len(selected), **{k: sum(r[k] for r in selected) for k in (
            'coverage_correct', 'scores_correct', 'wins_correct', 'answer_correct', 'full_process_success',
            'failed_check_feedbacks', 'rejected_finishes', 'observed_feedback_then_full_recovery',
            'accepted_incomplete_submission')}, 'successful_responses': len(rounds),
            'input_tokens': sum(r['usage'].get('input_tokens', 0) for r in rounds),
            'output_tokens': sum(r['usage'].get('output_tokens', 0) for r in rounds)}
    complete = len(rows) == 6
    gate = complete and groups['G']['full_process_success'] >= 2 and groups['P']['full_process_success'] <= 1 and groups['G']['observed_feedback_then_full_recovery'] >= 1
    summary = {'status': 'completed' if complete else 'incomplete', 'completed_trajectories': len(rows),
        'planned_trajectories': 6, 'groups': groups, 'mechanism_screening_gate_passed': gate,
        'independent_tasks': 1, 'development_case_only': True,
        'next_action': 'independent_task_design_if_gate_passes_else_stop_this_branch' if complete else 'finish_frozen_batch'}
    base.save(OUT / 'batch-status.json', summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--run', action='store_true')
    args = parser.parse_args(); manifest = prepare(); base.validate(manifest)
    shared.OUT = OUT
    preflight = replay_preflight(manifest)
    print(json.dumps({'prepared': True, 'checker_preflight': preflight['status'], 'order': manifest['order']}), flush=True)
    if not args.run:
        return 0
    try:
        for item in manifest['order']:
            row = run_cell(item, manifest); summarize(manifest)
            print(json.dumps({k: row[k] for k in ('cell', 'status', 'full_process_success',
                'observed_feedback_then_full_recovery', 'accepted_incomplete_submission')}), flush=True)
        base.validate(manifest)
        print(json.dumps(summarize(manifest)), flush=True)
    except RuntimeError as error:
        summary = summarize(manifest); summary.update(status='stopped', reason=str(error))
        base.save(OUT / 'batch-status.json', summary)
        print(json.dumps({'status': 'stopped', 'reason': str(error)}), flush=True)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
