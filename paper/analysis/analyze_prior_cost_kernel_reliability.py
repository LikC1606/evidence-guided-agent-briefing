#!/usr/bin/env python3
"""Disclosed sensitivity analysis excluding the failed distance timing endpoint."""
import json
from pathlib import Path
import statistics

from prior_cost_kernels import ARMS, REGIMES, SPECS, digest, records, write_json

HERE = Path(__file__).resolve().parent
OUT = HERE / 'results/prior_cost_kernels_raw'
NOTE = HERE.parents[1] / 'docs/prior-cost-kernels-evidence-notes.md'


def main():
    rows = records(OUT / 'runs.jsonl')
    original = json.loads((OUT / 'analysis.json').read_text())
    assert len(rows) == 36 and original['raw_sha256'] == digest(OUT / 'runs.jsonl')
    diagnostic = json.loads((OUT / 'timing_identity_diagnostic.json').read_text())
    identity = {r['pair_id']: r['score']['speedup'] for r in diagnostic['checks']}
    assert identity['squared_distance'] < 0.1, 'Reassess if diagnostic provenance changes'
    excluded = {'squared_distance'}
    groups = []
    for arm in ARMS:
        selected = [r for r in rows if r['arm'] == arm]
        per_regime = {}
        for regime in REGIMES:
            scorable_cost = [r['regime_scores'][regime] for r in selected if r['pair_id'] not in excluded]
            correct_cost = [s['speedup_if_correct'] for s in scorable_cost if s['task_correct']]
            per_regime[regime] = {
                'correct_all_workloads': sum(r['regime_scores'][regime]['task_correct'] for r in selected),
                'correct_and_1_5x_unquarantined': sum(s['task_correct'] and s['speedup_if_correct'] >= 1.5 for s in scorable_cost),
                'cost_candidates': len(scorable_cost),
                'median_speedup_correct_unquarantined': statistics.median(correct_cost) if correct_cost else None,
            }
        groups.append({'arm': arm, 'calls': len(selected),
                       'responses': sum(r['status'] == 'response' for r in selected),
                       'length': sum(not r['budget_valid'] for r in selected),
                       'transport': sum(r['status'] != 'response' for r in selected),
                       'correct_both_regimes': sum(r['task_correct'] for r in selected),
                       'correct_applicable_fails_inapplicable': sum(
                           r['regime_scores']['applicable']['task_correct'] and
                           not r['regime_scores']['inapplicable']['task_correct'] for r in selected),
                       'regimes': per_regime})
    report = {'raw_sha256': digest(OUT / 'runs.jsonl'), 'original_analysis_sha256': digest(OUT / 'analysis.json'),
              'diagnostic_sha256': digest(OUT / 'timing_identity_diagnostic.json'),
              'note_sha256': digest(NOTE), 'script_sha256': digest(Path(__file__)),
              'post_freeze_diagnostic': True, 'quarantined_cost_workloads': sorted(excluded),
              'identity_speedups': identity, 'arms': groups, 'new_api_calls': 0,
              'changed_correctness_scores': 0}
    write_json(OUT / 'reliability_analysis.json', report)
    lines = ['# Conservative analysis of the cost-kernel pilot', '',
             '36/36 frozen GLM-Flash calls completed. Three authored workloads, two draws per arm. Each delivered program is scored on both regimes and three input sizes. Draws and sizes are not independent workloads.', '',
             '**Distance wall-time scores are quarantined.** Identical baseline algorithms produced a nominal 0.039x ratio. The original report and timings remain available, but their pooled distance speed classifications cannot substantiate efficiency. This is a disclosed post-freeze measurement diagnostic; correctness scores and model responses are unchanged.', '',
             '| Arm | Correct applicable / 6 | Correct inapplicable / 6 | Same program correct both / 6 | Applicable correct, inapplicable fails | Length | Transport |',
             '|---|---:|---:|---:|---:|---:|---:|']
    for g in groups:
        lines.append(f"| {g['arm']} | {g['regimes']['applicable']['correct_all_workloads']} | {g['regimes']['inapplicable']['correct_all_workloads']} | {g['correct_both_regimes']} | {g['correct_applicable_fails_inapplicable']} | {g['length']} | {g['transport']} |")
    lines += ['', 'N: no source; L0: source code; Lneutral: L0 plus generic review; L1: L0 plus specific condition/check/fallback; H0/H1: abstract procedures without/with that same specific module. All source arms also have the same true source success/cost record and a safe alternate.', '',
              'The following cost table covers range_count and group_mean only. Their baseline identity medians were close to 1, but individual timings still varied. Correct-only speed medians are descriptive and selection-conditioned. The 1.5x indicator is especially tentative near its cutoff.', '',
              '| Regime | Arm | Correct and >=1.5x / 4 calls | Median speedup among correct |',
              '|---|---|---:|---:|']
    for regime in REGIMES:
        for g in groups:
            r = g['regimes'][regime]
            speed = 'n/a' if r['median_speedup_correct_unquarantined'] is None else f"{r['median_speedup_correct_unquarantined']:.2f}x"
            lines.append(f"| {regime} | {g['arm']} | {r['correct_and_1_5x_unquarantined']} | {speed} |")
    lines += ['', 'Inspect individual workloads before interpreting totals. The workload/draw cells and paired correctness contrasts are in [analysis.md](analysis.md); distance speed columns there are retained nominal measurements, subject to the quarantine above. Full provenance is in reliability_analysis.json and the evidence note.', '',
              'Source procedures have a real correctness boundary in these generated inputs; source-method eligibility does not establish agent benefit. A stronger comparison requires net gains beyond N and beyond Lneutral, while retaining efficiency in the applicable regime and avoiding numerical/runtime loss in the changed regime. Delivery differences alone cannot establish that mechanism.', '',
              'This remains a small development diagnostic of delivered scientific programs. It measures no interactive search savings and establishes no general EGAB or top-venue contribution. Kernel gains also need enough future reuse to amortize model time and tokens.']
    (OUT / 'reliability_analysis.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps({'completed': 36, 'quarantined_cost_workloads': sorted(excluded), 'arms': groups}))


if __name__ == '__main__':
    main()
