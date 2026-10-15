"""Offline paired-utility learning and optional top-1 FIRE experience selection.

Inspired by MemRL's value-aware retrieval and SKILL.nb's observable-state gates.
This is a component adaptation, not a reproduction of either paper. Replay
metadata and fact-group assignments must be verified by the collecting harness;
passing these checks alone does not certify causal attribution or transfer.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.fire_memory_conditions import evaluate, item_sha, observe_request

SCHEMA = 'egab.paired_memory_utility.v1'
CONTEXT_FIELDS = ('model_sha256', 'environment_sha256', 'budget', 'metric')
BUDGET_FIELDS = {'max_actions', 'max_input_tokens', 'max_output_tokens'}


def fingerprint(value):
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _digest(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def _context(outcome):
    context = {key: outcome.get(key) for key in CONTEXT_FIELDS}
    budget = context['budget']
    if (not _digest(context['model_sha256']) or not _digest(context['environment_sha256'])
            or not isinstance(context['metric'], str) or not context['metric'].strip()
            or not isinstance(budget, dict) or set(budget) != BUDGET_FIELDS
            or any(type(v) is not int or v <= 0 for v in budget.values())):
        raise ValueError('invalid_context')
    return context


def _paired_observation(pair):
    if pair.get('split') != 'development':
        raise ValueError('feedback_not_development')
    if pair.get('assignment') not in ('paired_frozen_replay', 'randomized_frozen_replay'):
        raise ValueError('uncontrolled_replay')
    if not isinstance(pair.get('fact_group_id'), str) or not pair['fact_group_id'].strip():
        raise ValueError('missing_fact_group')
    control, treatment = pair.get('control'), pair.get('treatment')
    if not isinstance(control, dict) or not isinstance(treatment, dict):
        raise ValueError('missing_outcome')
    if control.get('status') != 'completed' or treatment.get('status') != 'completed':
        raise ValueError('incomplete_outcome')
    memories = treatment.get('memory_items')
    if (control.get('memory_items') != [] or not isinstance(memories, list)
            or len(memories) != 1 or not isinstance(memories[0], str) or not memories[0].strip()):
        raise ValueError('requires_single_memory_contrast')
    context = _context(control)
    if context != _context(treatment):
        raise ValueError('context_mismatch')
    prefix = control.get('prefix')
    if (not isinstance(prefix, dict) or set(prefix) != {'request', 'searches'}
            or not isinstance(prefix['request'], dict) or not isinstance(prefix['searches'], list)):
        raise ValueError('missing_frozen_prefix')
    prefix_sha = fingerprint(prefix)
    if prefix_sha != fingerprint(treatment.get('prefix')):
        raise ValueError('prefix_mismatch')
    observations = observe_request(prefix['request'])
    if not observations or observations.get('knowledge_empty') is None:
        raise ValueError('unobservable_state')
    scores = [outcome.get('score') for outcome in (control, treatment)]
    if any(type(s) not in (int, float) or not math.isfinite(s) or not 0 <= s <= 1 for s in scores):
        raise ValueError('invalid_score')
    return {'pair_id': pair['pair_id'], 'fact_group_id': pair['fact_group_id'],
            'item_sha256': item_sha(memories[0]), 'context': context,
            'observations': observations, 'prefix_sha256': prefix_sha,
            'gain': scores[1] - scores[0]}


def build_utilities(pairs):
    """Retain single-memory paired gains, including failures and negative gains."""
    if not isinstance(pairs, list):
        raise ValueError('pairs must be a list')
    observations, rejected, seen = [], [], set()
    for pair in pairs:
        if (not isinstance(pair, dict) or not isinstance(pair.get('pair_id'), str)
                or not pair['pair_id'].strip()):
            raise ValueError('every pair needs a nonempty pair_id')
        if pair['pair_id'] in seen:
            raise ValueError('duplicate pair_id')
        seen.add(pair['pair_id'])
        try:
            observations.append(_paired_observation(pair))
        except (ValueError, TypeError) as exc:
            rejected.append({'pair_id': pair['pair_id'], 'reason': str(exc)})
    return {'schema': SCHEMA, 'observations': observations, 'rejected': rejected,
            'checks': 'Replay metadata checks only; not independent causal or semantic verification.'}


def _validate_bank(bank):
    if not isinstance(bank, dict) or bank.get('schema') != SCHEMA or not isinstance(bank.get('observations'), list):
        raise ValueError('invalid utility bank')
    seen = set()
    for row in bank['observations']:
        if (not isinstance(row, dict) or not isinstance(row.get('pair_id'), str)
                or not row['pair_id'].strip() or row['pair_id'] in seen
                or not isinstance(row.get('fact_group_id'), str) or not row['fact_group_id'].strip()
                or not _digest(row.get('item_sha256')) or not _digest(row.get('prefix_sha256'))
                or type(row.get('gain')) not in (int, float) or not math.isfinite(row['gain'])
                or not -1 <= row['gain'] <= 1
                or not isinstance(row.get('observations'), dict)
                or set(row['observations']) != {'agent_claim_verification', 'knowledge_empty'}
                or row['observations']['agent_claim_verification'] is not True
                or type(row['observations']['knowledge_empty']) is not bool
                or not isinstance(row.get('context'), dict)):
            raise ValueError('invalid utility observation')
        _context(row['context'])
        seen.add(row['pair_id'])


def select_experience(candidates, cards, bank, request, context, target_group_id,
                      *, recall_k=5, max_chars=800, alpha=0.05):
    """Recall by similarity, then select at most one positive-gain experience.

    Unknown/false gates skip this use without retiring the stored experience.
    Repeats are averaged within fact groups before the bounded-gain screen.
    The Hoeffding screen assumes independently sampled, audited fact groups; it
    is not a guarantee for a shifted deployment distribution.
    """
    _validate_bank(bank)
    if (not isinstance(candidates, list) or any(not isinstance(c, dict) for c in candidates)
            or not isinstance(cards, list) or any(not isinstance(c, dict) for c in cards)
            or not isinstance(request, dict) or not isinstance(context, dict)
            or not isinstance(target_group_id, str) or not target_group_id.strip()
            or type(recall_k) is not int or recall_k <= 0
            or type(max_chars) is not int or max_chars <= 0
            or type(alpha) not in (int, float) or not 0 < alpha < 1):
        raise ValueError('invalid selector input')
    context = _context(context)
    observations = observe_request(request)
    decisions, recalled, seen = [], [], set()
    for candidate in candidates:
        text, similarity = candidate.get('text'), candidate.get('similarity')
        groups = candidate.get('source_group_ids')
        reason = None
        if (not isinstance(text, str) or not text.strip()
                or type(similarity) not in (int, float) or not math.isfinite(similarity)
                or not -1 <= similarity <= 1):
            reason = 'invalid_candidate'
        elif (not isinstance(groups, list) or not groups
              or any(not isinstance(g, str) or not g.strip() for g in groups)):
            reason = 'unknown_source_groups'
        elif target_group_id in groups:
            reason = 'source_group_overlap'
        elif len(text) > max_chars:
            reason = 'over_character_budget'
        digest = item_sha(text) if isinstance(text, str) else None
        decision = {'item_sha256': digest, 'reason': reason}
        decisions.append(decision)
        if reason is None:
            recalled.append((similarity, digest, text, decision))
    recalled.sort(key=lambda row: (-row[0], row[1]))
    unique = []
    for row in recalled:
        if row[1] in seen:
            row[3]['reason'] = 'duplicate_candidate'
        else:
            seen.add(row[1])
            unique.append(row)
    for row in unique[recall_k:]:
        row[3]['reason'] = 'outside_recall'
    recalled = unique[:recall_k]
    eligible = []
    for similarity, digest, text, decision in recalled:
        matched = [card for card in cards if card.get('item_sha256') == digest]
        state = None
        if len(matched) == 1:
            try:
                state = evaluate(matched[0]['condition'], observations)
            except (KeyError, ValueError, TypeError, RecursionError):
                pass
        if state is not True:
            decision['reason'] = 'condition_false' if state is False else 'condition_unknown'
            continue
        groups = defaultdict(list)
        for row in bank['observations']:
            if (row['item_sha256'] == digest and row['context'] == context
                    and row['observations'] == observations
                    and row['fact_group_id'] != target_group_id):
                groups[row['fact_group_id']].append(row['gain'])
        if not groups:
            decision['reason'] = 'no_matched_feedback'
            continue
        gains = [statistics.fmean(values) for values in groups.values()]
        mean = statistics.fmean(gains)
        # Gains lie in [-1, 1]; account for selection among recalled candidates.
        lower = mean - math.sqrt(2 * math.log(len(recalled) / alpha) / len(gains))
        decision.update(groups=len(gains), mean_gain=mean, lower_bound=lower)
        decision['reason'] = 'nonpositive_lower_bound' if lower <= 0 else 'lower_ranked'
        if lower > 0:
            eligible.append((lower, similarity, digest, text, decision))
    if not eligible:
        return {'status': 'fallback', 'brief': '', 'selected': None, 'decisions': decisions}
    eligible.sort(key=lambda row: (-row[0], -row[1], row[2]))
    _, _, digest, text, decision = eligible[0]
    decision['reason'] = 'selected'
    return {'status': 'selected', 'brief': text, 'selected': digest, 'decisions': decisions}


def render_advisory(prompt, selection):
    if not selection['brief']:
        return prompt
    return prompt + ('\n\nRETRIEVED DEVELOPMENT EXPERIENCE (optional advisory):\n'
                     'This is historical procedural advice, not current-task evidence. '
                     'Current observations override it. All original actions remain legal.\n'
                     + selection['brief'])


def audit_screen(root):
    """Describe the frozen legacy screen without assigning its outcome to items."""
    read = lambda path: json.loads(path.read_text(encoding='utf-8'))
    if read(root / 'manifest.json').get('version') != 'egab.reasoningbank_screen.v1':
        raise ValueError('unsupported legacy screen')
    retrieval = read(root / 'retrieval.json')
    rows, bundle_sizes = [], Counter()
    for task_id, item in sorted(retrieval.items()):
        source = read(root / 'extractions' / item['source_task_id'] / 'candidates.json')
        control = read(root / 'runs/fire' / task_id / 'result.json')
        treatment = read(root / 'runs/experience' / task_id / 'result.json')
        bundle_sizes[len(source['memory_items'])] += 1
        rows.append({'task_id': task_id, 'source_task_id': item['source_task_id'],
                     'memory_items': len(source['memory_items']),
                     'completed': control['status'] == treatment['status'] == 'completed',
                     'control_correct': control.get('correct'),
                     'treatment_correct': treatment.get('correct')})
    completed = [r for r in rows if r['completed'] and type(r['control_correct']) is bool
                 and type(r['treatment_correct']) is bool]
    return {'schema': 'egab.legacy_memory_utility_audit.v1', 'task_pairs': len(rows),
            'completed_pairs': len(completed), 'bundle_size_counts': dict(bundle_sizes),
            'control_correct': sum(r['control_correct'] for r in completed),
            'treatment_correct': sum(r['treatment_correct'] for r in completed),
            'corrected': sum(not r['control_correct'] and r['treatment_correct'] for r in completed),
            'harmed': sum(r['control_correct'] and not r['treatment_correct'] for r in completed),
            'eligible_item_utility_observations': 0,
            'reason': 'Legacy live-search screen has no frozen replay contract or audited fact groups; '
                      'bundle outcomes are not individual-memory feedback.',
            'new_model_calls': 0, 'new_searches': 0, 'new_embeddings': 0, 'rows': rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('audit-screen', 'fit', 'select'))
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error('output already exists; choose a new path')
    if args.command == 'audit-screen':
        payload = audit_screen(args.input)
    else:
        data = json.loads(args.input.read_text(encoding='utf-8'))
        payload = build_utilities(data) if args.command == 'fit' else select_experience(**data)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write('\n')
    print(json.dumps({'output': str(args.output), 'status': payload.get('status', 'completed')}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
