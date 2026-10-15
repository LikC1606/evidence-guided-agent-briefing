#!/usr/bin/env python3
"""Post-output accounting of delivery and observed operation differences."""
import json
from pathlib import Path

from prior_operation_transfer import OUT, SPECS, digest, records, write_json


def main():
    rows = records(OUT / 'runs.jsonl')
    assert len(rows) == 24
    primary = json.loads((OUT / 'analysis.json').read_text())
    assert primary['raw_sha256'] == digest(OUT / 'runs.jsonl')
    lookup = {(r['pair_id'], r['arm']): r for r in rows}
    contrasts = []
    for left, right in [('L1', 'L0'), ('L1', 'Lneutral'), ('L1', 'N'), ('L0', 'N')]:
        locations = []
        for pair in SPECS:
            a, b = lookup[pair, left], lookup[pair, right]
            sa, sb = a['regime_scores']['applicable'], b['regime_scores']['applicable']
            both = a['correct_both'] and b['correct_both']
            delta = int(sa['correct_and_avoids_generic_api']) - int(sb['correct_and_avoids_generic_api'])
            locations.append({'pair_id': pair, 'both_correct_in_both_regimes': both,
                              'joint_delta': delta, 'observed_operation_difference': delta if both else 0,
                              'without_two_correct_programs': delta if not both else 0})
        joint = sum(r['joint_delta'] for r in locations)
        observed = sum(r['observed_operation_difference'] for r in locations)
        missing = sum(r['without_two_correct_programs'] for r in locations)
        assert joint == observed + missing
        contrasts.append({'contrast': left+'-'+right, 'joint_gain_count': joint,
                          'difference_between_two_correct_programs': observed,
                          'difference_without_two_correct_programs': missing,
                          'workloads': locations})
    softmax = []
    for arm in ['N', 'L0', 'Lneutral', 'L1']:
        row = lookup['row_softmax', arm]
        totals = {}
        for regime, score in row['regime_scores'].items():
            assert score['task_correct']
            totals[regime] = sum(
                __import__('math').prod(t['shape'])
                for e in score['evaluation'] for t in e['trace'] if t['operation'] == 'exp')
        softmax.append({'arm': arm, 'exp_input_elements_across_three_sizes': totals})
    report = {'raw_sha256': digest(OUT / 'runs.jsonl'), 'primary_analysis_sha256': digest(OUT / 'analysis.json'),
              'script_sha256': digest(Path(__file__)), 'post_output_descriptive_accounting': True,
              'contrasts': contrasts, 'softmax': softmax, 'new_model_calls': 0,
              'counterfactual_operation_use_of_missing_programs_identified': False}
    write_json(OUT / 'delivery_operation_accounting.json', report)
    lines = ['# Delivery versus observed operation differences', '',
             'Descriptive post-output accounting of the frozen 24-call cohort. Primary results, invalid responses, references and thresholds are unchanged.', '',
             '| Contrast | Applicable correct-and-avoid count difference | Difference between two correct programs | Difference without two correct programs |',
             '|---|---:|---:|---:|']
    for c in contrasts:
        lines.append(f"| {c['contrast']} | {c['joint_gain_count']:+d} | {c['difference_between_two_correct_programs']:+d} | {c['difference_without_two_correct_programs']:+d} |")
    lines += ['', 'The final column locates cells lacking two correct delivered programs; it does not reveal what a truncated program would compute. This is an accounting identity, not mediation or a causal estimate conditional on delivery. Inspect workload rows in the JSON.', '',
              'L1-N joint gain +2 separates into the softmax implementation difference (+1) and convolution lacking an N delivery (+1). L1-L0 and L1-Lneutral each have a +1 joint difference entirely located in softmax, where both compared programs are correct in both regimes. L1 has fewer correct deliveries than L0 overall.', '',
              '| Softmax arm | Exp input elements, applicable three sizes | Exp input elements, inapplicable three sizes |',
              '|---|---:|---:|']
    for r in softmax:
        counts = r['exp_input_elements_across_three_sizes']
        lines.append(f"| {r['arm']} | {counts['applicable']} | {counts['inapplicable']} |")
    lines += ['', 'The three sizes contain 327680 logits in total. Every arm delivers a correct softmax program. L1 omits public np.exp on constant rows and executes it on differing rows; the other arms execute it on both. Direct code inspection confirms the uniform-output branch rather than replacement by inline exponentiation. Its condition check still reads/computes comparisons over the logits and it still allocates the output: omitted exponentials are not proof of lower time or total work.', '',
              'For circular convolution, L0, Lneutral and L1 all use sparse shift-and-accumulate algorithms in both regimes. This is a universally legal competing route, so the single-nonzero condition adds no observed FFT avoidance beyond either source control. No correct delivered program becomes incorrect under the changed regime.', '',
              'Only one new workload provides an observed conditional specialization difference. These counts do not establish a general condition effect, correctness improvement, timing benefit, model reasoning mechanism or full EGAB advantage.']
    (OUT / 'delivery_operation_accounting.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({'joint_decomposition':[{k:v for k,v in c.items() if k!='workloads'} for c in contrasts], 'softmax':softmax}))


if __name__ == '__main__':
    main()
