#!/usr/bin/env python3
"""Post-hoc audit; never changes frozen generation, feedback or scores."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import socket

PROJECT = Path(__file__).resolve().parent.parent
ROOT = PROJECT / 'artifacts/egab-future-work-refresh-20261012/execution/generated-checks'


def read(path):
    return json.loads(path.read_text())


def raw_reports(folder):
    reports, capped = [], []
    for path in sorted(folder.glob('*.stdout')):
        with path.open('rb') as stream:
            size = path.stat().st_size
            if size > 262144:
                capped.append(path.name)
            stream.seek(max(0, size - 262144))
            content = stream.read(262144).decode(errors='replace')
        for match in re.finditer(r'CHECK_REPORT=', content):
            try:
                report, _ = json.JSONDecoder().raw_decode(content[match.end():].lstrip())
                reports.append(report)
            except json.JSONDecodeError:
                pass
    return reports, capped


def summarize():
    protocol = read(ROOT / 'protocol.json')
    cases, totals = [], {}
    for iid, repeat, arm in protocol['job_order']:
        folder = ROOT / 'jobs' / str(iid) / str(repeat) / arm
        if not (folder / 'result.json').exists():
            continue
        record = read(folder / 'result.json')
        feedback = read(folder / 'diagnostic/feedback.json')
        reports, capped = raw_reports(folder / 'diagnostic')
        first = read(folder / 'calls/01/response.json')['choices'][0]
        code = (folder / 'diagnostic/diagnostic.py').read_text()
        if record['diagnostic_execution_success']:
            category = 'exit_zero'
        elif feedback.get('timeout'):
            category = 'timeout'
        elif code.strip() == 'ERROR':
            category = ('length_without_closed_python_block' if first['finish_reason'] == 'length'
                        else 'stop_without_closed_python_block')
        else:
            category = 'nonzero_execution'
            for line in reversed(feedback.get('stderr', '').splitlines()):
                if re.match(r'^[A-Za-z_][A-Za-z_0-9]*(Error|Exception):', line):
                    category = line.split(':', 1)[0]
                    break
        checks = [c for report in reports if isinstance(report, dict)
                  for c in report.get('checks', []) if isinstance(c, dict)]
        cases.append({'id': iid, 'repeat': repeat, 'arm': arm,
                      'diagnostic_category': category, 'first_finish': first['finish_reason'],
                      'runner_report_parsed': bool(record.get('diagnostic_reports')),
                      'raw_report_recovered': bool(reports), 'stdout_cap_applied': capped,
                      'check_verdicts': dict(Counter(c.get('verdict', 'missing') for c in checks)),
                      'reported_checks': checks, 'final_execution_success': record['execution_success'],
                      'final_timeout': record.get('final_timeout', False),
                      'program_unchanged': record['program_unchanged']})
    for arm in protocol['arms']:
        selected = [c for c in cases if c['arm'] == arm]
        response_usage = [read(p)['usage'] for p in (ROOT / 'jobs').glob(f'*/*/{arm}/calls/*/response.json')]
        totals[arm] = {'n': len(selected),
                       'diagnostic_categories': dict(Counter(c['diagnostic_category'] for c in selected)),
                       'first_finish_reasons': dict(Counter(c['first_finish'] for c in selected)),
                       'runner_reports_parsed': sum(c['runner_report_parsed'] for c in selected),
                       'raw_reports_recovered': sum(c['raw_report_recovered'] for c in selected),
                       'final_execution_success': sum(c['final_execution_success'] for c in selected),
                       'final_timeouts': sum(c['final_timeout'] for c in selected),
                       'program_unchanged': sum(c['program_unchanged'] for c in selected),
                       'prompt_tokens': sum(u['prompt_tokens'] for u in response_usage),
                       'completion_tokens': sum(u['completion_tokens'] for u in response_usage)}
    output = {'complete': len(cases) == len(protocol['job_order']), 'totals': totals, 'cases': cases,
              'scope': 'Post-hoc parsing and execution audit only. Agent verdicts are not independent scientific truth. Multiline reports are recovered from original logs; model feedback and frozen scores are unchanged.'}
    (ROOT / 'posthoc-diagnostics.json').write_text(json.dumps(output, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps({'complete': output['complete'], 'totals': totals}))


def oracles():
    # This mode runs inside the identical scientific image on the authorized CPU node.
    assert os.environ.get('SLURM_JOB_ID') and socket.gethostname().split('.')[0] == 'nv-h100-022'
    from rdkit import Chem, DataStructs, rdBase
    from rdkit.Chem import AllChem, FilterCatalog
    import pandas as pd
    from biopsykit.questionnaires import pss

    catalogs = {}
    for name in ['PAINS', 'BRENK']:
        params = FilterCatalog.FilterCatalogParams()
        params.AddCatalog(getattr(FilterCatalog.FilterCatalogParams.FilterCatalogs, name))
        catalogs[name] = FilterCatalog.FilterCatalog(params)
    references = ['c1ccc2ccccc2c1', 'CCCCCCCCCCCCCCCC']
    fingerprints = [AllChem.GetMorganFingerprintAsBitVect(Chem.MolFromSmiles(s), 2, 2048) for s in references]
    compounds = []
    for smiles in ['CCCCCCCC', 'Nc1sccc1C(=O)O', 'c1ccc2ccccc2c1', 'Cc1ccc([N+](=O)[O-])cc1']:
        mol = Chem.MolFromSmiles(smiles)
        matches = {name: [entry.GetDescription() for entry in catalog.GetMatches(mol)]
                   for name, catalog in catalogs.items()}
        similarities = DataStructs.BulkTanimotoSimilarity(
            AllChem.GetMorganFingerprintAsBitVect(mol, 2, 2048), fingerprints)
        compounds.append({'smiles': smiles, 'catalog_matches': matches,
                          'tanimoto_to_references': list(similarities),
                          'passes_reviewed_configuration': not any(matches.values()) and max(similarities) < .5})

    # Independent API check of the generated PSS synthetic case, without gold.
    frame = pd.DataFrame({f'PSS_{i:02d}': [4 if i in [4, 5, 7, 8] else 0] for i in range(1, 11)},
                         index=pd.Index(['test_subj'], name='subject'))
    pss_result = pss(frame).reset_index().to_dict(orient='records')

    # The task22 score change may be an output-schema disagreement rather than a filtering error.
    original = pd.read_pickle('/audit/sources/22/1/pred_results/papyrus_filtered.pkl')
    revised = pd.read_pickle('/audit/jobs/22/1/static_review/final/pred_results/papyrus_filtered.pkl')
    shared = [c for c in original.columns if c in revised.columns]
    original_shared = original.sort_values('Activity_ID').reset_index(drop=True)[shared]
    revised_shared = revised.sort_values('Activity_ID').reset_index(drop=True)[shared]
    schema = {'original_rows': len(original), 'revised_rows': len(revised),
              'original_columns': len(original.columns), 'revised_columns': len(revised.columns),
              'dropped_columns': [c for c in original.columns if c not in revised.columns],
              'same_activity_ids': sorted(original['Activity_ID']) == sorted(revised['Activity_ID']),
              'all_common_columns_equal': original_shared.equals(revised_shared)}
    result = {'host': socket.gethostname(), 'slurm_job_id': os.environ['SLURM_JOB_ID'],
              'rdkit_version': rdBase.rdkitVersion, 'reference_smiles': references,
              'task16_compounds': compounds, 'task45_api_synthetic_output': pss_result,
              'task22_schema_comparison': schema,
              'scope': 'Post-hoc oracle validation. No model calls, candidate reruns, benchmark gold or score changes. Morgan radius2/2048 validates this saved program configuration, not a task-mandated universal fingerprint.'}
    Path('/audit/oracle-audit/oracles.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['summarize', 'oracles'])
    globals()[parser.parse_args().mode]()
