#!/usr/bin/env python3
"""Zero-call audit of complete helpers, realized matrices and shared payloads."""
import ast
import copy
import json
from pathlib import Path
import sys

import run_prior_real_science_screen as core

OUT=core.HERE/'results/prior_diagnosis_recipe_raw'


def trace_helper(code,structures):
    import numpy as np
    module=ast.parse(code)
    helper=next(n for n in ast.walk(module) if isinstance(n,ast.FunctionDef) and n.name=='struct_extra')
    namespace={'np':np}
    tree=ast.fix_missing_locations(ast.Module(body=[copy.deepcopy(helper)],type_ignores=[]))
    exec(compile(tree,'<complete-saved-helper>','exec'),namespace)
    rows=[]
    for position,structure in enumerate(structures):
        observed=[]
        def trace(frame,event,arg):
            if frame.f_code.co_name=='struct_extra' and event=='exception':
                kind,error,_=arg
                observed.append(dict(type=kind.__name__,message=str(error)[:300],line=frame.f_lineno))
            return trace
        previous=sys.gettrace()
        try:
            sys.settrace(trace)
            vector=namespace['struct_extra'](structure)
        finally:
            sys.settrace(previous)
        # Saved variants retain these three neighbor values at positions 14--16.
        rows.append(dict(training_position=position,exceptions=observed,helper_columns=len(vector),
                         neighbor_values=[float(x) for x in vector[14:17]]))
    return rows


def main():
    import numpy as np
    from pymatgen.core import Structure
    analysis=json.loads((OUT/'analysis.json').read_text())
    manifest=json.loads((OUT/'manifest.json').read_text())
    runs=core.records(OUT/'runs.jsonl')
    by_id={r['cell_id']:r for r in runs}
    provenance=[]
    for state in ['fallback','neighbor','working']:
        cells=[c for c in manifest['cells'] if c['state']==state]
        prefixes=[]
        for cell in cells:
            prefix,material=cell['payload']['messages'][1]['content'].rsplit('\n\nOptional material:\n',1)
            expected=[]
            if cell['arm'] in ['D','DR']:expected.append('Executed feature diagnostics:\n'+manifest['diagnosis'][state])
            if cell['arm'] in ['R','DR']:expected.append('Supported API reference:\n'+manifest['recipe'])
            assert material==('\n\n'.join(expected) or 'No optional material is supplied.')
            prefixes.append(prefix)
        assert len(set(prefixes))==1
        provenance.append(dict(state=state,cells=len(cells),task_and_seed_exactly_shared=True,
                               materials_match_frozen_factorial_components=True))
    data=json.loads((OUT/'assets/agent_data.json').read_text())
    assert set(data)=={'train_structures','train_y','query_structures'}
    structures=[Structure.from_dict(s) for s in data['train_structures'][:3]]
    preflight=json.loads((OUT/'preflight.json').read_text())
    original=np.load(OUT/preflight['neighbor']['features_file'],allow_pickle=False)
    assert original.shape==(2268,152) and not np.count_nonzero(original[:,-3:])
    helper_results={'seed_neighbor':trace_helper((OUT/'seeds/neighbor.py').read_text(),structures)}
    matrix_checks=[]
    for item in analysis['outputs']:
        if item['state']!='neighbor' or not item['execution_valid']:continue
        row=by_id[item['cell_id']]
        code=(OUT/row['program_file']).read_text()
        helper_results[item['cell_id']]=trace_helper(code,structures)
        matrix=np.load(OUT/item['features_file'],allow_pickle=False)
        same_shape=matrix.shape==original.shape
        matrix_checks.append(dict(cell_id=item['cell_id'],columns=int(matrix.shape[1]),
                             first_149_columns_equal_seed=bool(np.array_equal(matrix[:,:149],original[:,:149])),
                             full_matrix_equal_seed=bool(same_shape and np.array_equal(matrix,original)),
                             realized_neighbor_nonzero_rows=int(np.any(matrix[:,149:152]!=0,axis=1).sum())))
    repaired_names=['patch:neighbor:R:0','patch:neighbor:R:1','patch:neighbor:DR:0']
    for name in repaired_names:
        rows=helper_results[name]
        assert all(not r['exceptions'] and any(r['neighbor_values']) for r in rows)
        check=next(c for c in matrix_checks if c['cell_id']==name)
        assert check['columns']==152 and check['first_149_columns_equal_seed']
    assert all(not r['exceptions'] for r in helper_results['patch:neighbor:D:1'])
    for name in ['seed_neighbor','patch:neighbor:N:0','patch:neighbor:N:1']:
        assert all(any(e['type']=='ValueError' and 'too many values to unpack' in e['message']
                       for e in r['exceptions']) and r['neighbor_values']==[0,0,0] for r in helper_results[name])
    target=np.asarray(json.loads((OUT/'assets/evaluator_labels.json').read_text())['final_y'])
    paired=[]
    for state in ['fallback','neighbor']:
        n=next(x for x in analysis['outputs'] if x['state']==state and x['arm']=='N' and x['draw']==0)
        r=next(x for x in analysis['outputs'] if x['state']==state and x['arm']=='R' and x['draw']==0)
        assert n['execution_valid'] and r['execution_valid']
        errors=[]
        for item in [r,n]:errors.append(np.abs(np.load(OUT/item['predictions_file'],allow_pickle=False)[256:]-target))
        delta=errors[0]-errors[1]
        paired.append(dict(state=state,draw=0,contrast='R-N',mae_delta=float(delta.mean()),
                       relative_mae_change_percent=100*(r['final']['mae']-n['final']['mae'])/n['final']['mae'],
                       record_wins=int((delta<0).sum()),record_losses=int((delta>0).sum()),record_ties=int((delta==0).sum())))
    fallback_n=next(x for x in analysis['outputs'] if x['cell_id']=='patch:fallback:N:0')
    fallback_r=next(x for x in analysis['outputs'] if x['cell_id']=='patch:fallback:R:0')
    fallback_matrix=np.load(OUT/fallback_n['features_file'],allow_pickle=False)
    seed_matrix=np.load(OUT/preflight['fallback']['features_file'],allow_pickle=False)
    repaired_matrix=np.load(OUT/fallback_r['features_file'],allow_pickle=False)
    assert np.array_equal(fallback_matrix,seed_matrix)
    assert np.array_equal(repaired_matrix[:,132:],seed_matrix[:,15:])
    assert fallback_n['feature_call_trace']['ElementProperty']['errors']==2268
    assert fallback_r['feature_call_trace']['ElementProperty']['errors']==0
    failures=[dict(cell_id=x['cell_id'],patch_valid=x['patch_valid'],error=x['execution'].get('error'),
                   raw_reply=x.get('text','') if not x['patch_valid'] else None)
              for x in runs if not x['execution']['execution_valid']]
    result=dict(stage='post_hoc_complete_helper_and_matrix_audit',model_calls=0,forest_fits=0,primary_scores_changed=False,
                shared_payload_checks=provenance,input_keys=sorted(data),helper_trace=helper_results,
                neighbor_matrix_checks=matrix_checks,paired_record_errors=paired,failure_cases=failures,
                fallback_R0_structure_block_exactly_preserved=True,
                probe_artifact_note='Primary isolated-try probe omitted preceding locals in D1/N1. Complete-helper traces here replace interpretation of those raw probe exceptions; saved primary scores are unchanged.',
                reasoning_tokens=sum(r['usage']['completion_tokens_details']['reasoning_tokens'] for r in runs),
                summed_request_seconds=sum(r['elapsed_s'] for r in runs),
                source_hashes={str(p):core.digest(p) for p in
                [Path(__file__).resolve(),OUT/'manifest.json',OUT/'runs.jsonl',OUT/'analysis.json',OUT/'assets/agent_data.json']})
    core.write_json(OUT/'realization_and_case_audit.json',result)
    print(json.dumps(dict(audit='pass',complete_helper_states=len(helper_results),new_calls=0,new_fits=0,
                         paired=paired,corrected_probe_interpretation=['neighbor:D:1','neighbor:N:1'])),flush=True)


if __name__=='__main__':main()
