"""Focused stronger compression control. Reuse exact native sequences already run."""
import importlib.util
import json
from pathlib import Path

OUT=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('a10_probe',OUT/'probe.py')
probe=importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)
old=json.loads((OUT/'raw-result.json').read_text())
plan,selected=probe.cases()

# Only navigation/examination actions are treated as state-neutral by this baseline.
# Never erase a segment containing take/move/clean/cool/heat/use/open/close.
def safe_loop(trace):
    kept=[]
    for idx,step in enumerate(trace):
        matches=[pos for pos,j in enumerate(kept) if trace[j]['observation']==step['observation']]
        erased=False
        for pos in reversed(matches):
            segment=kept[pos+1:]+[idx]
            if all(trace[j]['action'].startswith(('go to ','examine ')) for j in segment):
                kept=kept[:pos+1]
                erased=True
                break
        if not erased:
            kept.append(idx)
    return kept

builder=None
results=[]
new_resets=0
new_actions=0
for case,prior in zip(selected,old['cases']):
    assert case['task']['id']==prior['task']
    indices=safe_loop(case['trace'])
    matching=next((v for v in prior['variants'].values() if v['indices']==indices),None)
    row={'task':prior['task'],'source_steps':len(case['trace']),'indices':indices,'kept_steps':len(indices)}
    if matching:
        row.update({k:v for k,v in matching.items() if k in ['native_success','executed_steps','initial_matches_archive','transitions']})
        row['reused_prior_sequence']=True
    else:
        if builder is None:
            spec=importlib.util.spec_from_file_location('egab_pilot',probe.PILOT/'run_pilot.py')
            pilot=importlib.util.module_from_spec(spec)
            spec.loader.exec_module(pilot)
            builder,_=pilot.environment_builder(plan)
        row.update(probe.replay(builder,case,indices))
        row['reused_prior_sequence']=False
        new_resets+=1
        new_actions+=row['executed_steps']
    results.append(row)
output={'scope':'Stronger ordinary state-aware loop compression control only; not learned or transferable skill',
        'rule':'erase equal-observation loops only when all intervening actions are navigation or examination',
        'results':results,'new_native_resets':new_resets,'new_native_actions':new_actions,'model_calls':0,
        'successes':sum(r['native_success'] for r in results),'kept_steps':sum(r['kept_steps'] for r in results),
        'probe_sha256':probe.digest(Path(__file__)), 'original_raw_result_sha256':probe.digest(OUT/'raw-result.json')}
(OUT/'raw-state-baseline-result.json').write_text(json.dumps(output,indent=2)+'\n')
print(json.dumps({k:v for k,v in output.items() if k!='results'}))
