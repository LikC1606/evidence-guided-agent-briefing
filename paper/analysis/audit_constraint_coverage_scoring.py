#!/usr/bin/env python3
"""Post-hoc numerical and labelled-column audit; official scores stay fixed."""
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_real_prior_transfer as rt

OUT = HERE / 'results/constraint_coverage_transfer_raw'
WORKER = r'''
import copy, json, resource, sys
import numpy as np
import pandas as pd
from scipy import sparse
resource.setrlimit(resource.RLIMIT_CPU,(30,30))
resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,4*1024**3))
p=json.load(open(sys.argv[1]))
ns={}
exec(compile(p['code_context'],'<scorer>','exec'),ns)
items=[]
for candidate in p['candidates']:
    probes=[]
    for i in range(1,p['n_tests']+1):
        data,expected=ns['generate_test_case'](i)
        env={'test_input':copy.deepcopy(data)}
        record={'test_case':i}
        try:
            code=ns['exec_context'].replace('[insert]',candidate['code'])
            exec(compile(code,'<fixed-candidate>','exec'),env)
            actual=env['result']
            if p['problem_id']==800:
                x,y=actual.toarray(),expected.toarray()
                error=np.abs(x-y)
                record.update({'shape':list(x.shape),'is_csr_matrix':isinstance(actual,sparse.csr_matrix),
                    'exact_nonmatching_values':int(np.count_nonzero(x!=y)),
                    'max_abs_error':float(error.max()),
                    'allclose_rtol_1e12_atol_1e12':bool(np.allclose(x,y,rtol=1e-12,atol=1e-12)),
                    'nonempty_column_norm_max_error':float(np.max(np.abs(np.linalg.norm(x,axis=0)[np.any(y!=0,axis=0)]-1)))})
            else:
                same_labels=set(actual.columns)==set(expected.columns) and actual.index.equals(expected.index)
                aligned_pass=False
                error=''
                if same_labels:
                    try:
                        pd.testing.assert_frame_equal(actual.reindex(columns=expected.columns),expected,check_dtype=False)
                        aligned_pass=True
                    except Exception as exc:
                        error=type(exc).__name__+': '+str(exc)[:600]
                record.update({'actual_columns':list(actual.columns),'expected_columns':list(expected.columns),
                    'same_column_labels_and_index':bool(same_labels),'label_aligned_values_pass':aligned_pass,'aligned_error':error})
        except Exception as exc:
            record['execution_error']=type(exc).__name__+': '+str(exc)[:600]
        probes.append(record)
    items.append({'cell_id':candidate['cell_id'],'official_final_pass':candidate['official_final_pass'],'probes':probes})
json.dump({'items':items},open(sys.argv[2],'w'))
'''


def main():
    target = OUT / 'scoring_audit.json'
    assert not target.exists(), 'Audit outputs must not be overwritten'
    rows = rt.records(OUT / 'runs.jsonl')
    problems = {int(p['metadata']['problem_id']): p for p in rt.records(rt.DATASET)}
    tasks = []
    for pid in (35, 800):
        candidates = [{'cell_id': r['cell_id'], 'code': r['code'], 'official_final_pass': r['final_pass']}
                      for r in rows if r['problem_id'] == pid and r['delivery_valid']]
        problem = problems[pid]
        result = rt.isolated(WORKER, {'problem_id': pid, 'code_context': problem['code_context'],
            'n_tests': int(problem['metadata']['test_case_cnt']), 'candidates': candidates}, 45)
        assert 'worker_error' not in result, result
        tasks.append({'problem_id': pid, **result})
    report = {'status': 'post_hoc_scoring_sensitivity_not_primary',
              'official_results_changed': False, 'model_calls': 0,
              'raw_sha256': rt.digest(OUT / 'runs.jsonl'),
              'script_sha256': rt.digest(Path(__file__)), 'tasks': tasks}
    rt.write_json(target, report)
    for task in tasks:
        print(json.dumps({'id': task['problem_id'], 'items': task['items']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
