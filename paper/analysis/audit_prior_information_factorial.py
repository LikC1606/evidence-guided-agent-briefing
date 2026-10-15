"""Audit saved prompts, numeric observations and scores; no model or code execution."""
import json, hashlib, math
from pathlib import Path
root=Path(__file__).resolve().parents[2]
raw=root/'paper/analysis/results/prior_information_factorial_raw'
analysis=json.loads((root/'paper/analysis/results/prior_information_factorial_analysis.json').read_text())
manifest=json.loads((raw/'manifest.json').read_text())
def close(a,b):
    return type(a) in (int,float) and math.isfinite(a) and math.isclose(a,b,rel_tol=1e-8,abs_tol=1e-8)
def message_hash(messages):
    return hashlib.sha256(json.dumps(messages,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
cells={c['cell_id']:c for c in manifest['main_cells']}
stored_candidates={x['cell_id']:x for x in analysis['candidates']}
records=[json.loads(line) for line in (raw/'runs.jsonl').read_text().splitlines() if line.strip()]
starts=[json.loads(line) for line in (raw/'started.jsonl').read_text().splitlines() if line.strip()]
assert len(cells)==len(records)==len(starts)==96
assert len({r['cell_id'] for r in records})==len({r['cell_id'] for r in starts})==96
assert set(cells)=={r['cell_id'] for r in records}=={r['cell_id'] for r in starts}
provenance=json.loads((raw/'service_provenance.json').read_text())
assert hashlib.sha256((raw/'manifest.json').read_bytes()).hexdigest()==provenance['manifest_sha256']
rows=[]
for r in records:
    cell=cells[r['cell_id']]
    assert message_hash(cell['messages'])==cell['message_sha256']==r['message_sha256']
    out=stored_candidates[r['cell_id']]
    task=manifest['tasks'][cell['task_id']]
    inverse=manifest['tasks'][f"{task['family']}:{1-task['codebook']}"]['checks']['hidden']
    assert r['status']=='response'
    assert hashlib.sha256(r['code'].encode()).hexdigest()==r['outcome']['code_sha256']
    for endpoint in ['public','hidden']:
        observations=r['outcome'][endpoint]; checks=task['checks'][endpoint]
        assert len(observations)==len(checks)
        assert all(x['correct']==close(x.get('observed'),y['expected']) for x,y in zip(observations,checks))
        assert r['outcome'][endpoint+'_pass']==all(x['correct'] for x in observations)
    outputs=r['outcome']['hidden']
    valid=len(outputs)==8 and all(not x.get('error') and close(x.get('observed'),x.get('observed')) for x in outputs)
    correct=sum(x['correct'] for x in outputs)
    inverse_cases=sum(close(x.get('observed'),y['expected']) for x,y in zip(outputs,inverse))
    compatible=valid and all(close(x['observed'],a['expected']) or close(x['observed'],b['expected']) for x,a,b in zip(outputs,task['checks']['hidden'],inverse))
    category='invalid_code' if not valid else 'correct_mapping' if correct==8 else 'inverse_mapping' if inverse_cases==8 else 'single_estimand' if compatible and all(close(outputs[i]['observed'],outputs[i+1]['observed']) for i in range(0,8,2)) else 'mixed_conventions' if compatible else 'other_numeric'
    assert category==out['category'] and bool(out['target_convention_compatible'])==compatible
    rows.append({**out,'task_id':cell['task_id'],'codebook':cell['codebook'],'family':cell['task_id'].split(':')[0]})
# Pair the exact same task/model/codebook across four materials.
by={(r['model'],r['task_id'],r['material']):r for r in rows}
paired=[]
for model in manifest['models']:
  for task_id in manifest['tasks']:
    x={m:by[(model,task_id,m)] for m in ['none','mapping_only','formulas_only','both']}
    paired.append({'model':model,'task_id':task_id,'family':task_id.split(':')[0],
                   'codebook':int(task_id.split(':')[1]),
                   'correct':{m:x[m]['category']=='correct_mapping' for m in x},
                   'compatible':{m:bool(x[m]['target_convention_compatible']) for m in x},
                   'completion_tokens':{m:x[m]['completion_tokens'] for m in x},
                   'finish':{m:x[m]['length_terminated'] for m in x}})
# Summaries by exact paired task; strict correctness and convention-compatible output.
def summarize(field):
 out=[]
 for model in manifest['models']:
  subset=[p for p in paired if p['model']==model]
  counts={m:sum(p[field][m] for p in subset) for m in ['none','mapping_only','formulas_only','both']}
  # matched pair transitions against the same task/codebook.
  transitions={}
  for a,b in [('none','mapping_only'),('none','formulas_only'),('mapping_only','both'),('formulas_only','both')]:
   transitions[a+'->'+b]={
    'rescue':sum((not p[field][a]) and p[field][b] for p in subset),
    'harm':sum(p[field][a] and (not p[field][b]) for p in subset),
    'same_correct':sum(p[field][a] and p[field][b] for p in subset),
    'same_wrong':sum((not p[field][a]) and (not p[field][b]) for p in subset)}
  out.append({'model':model,'n':len(subset),'counts':counts,'transitions':transitions})
 return out
# Inspect identically worded prompts that are scored against incompatible golds.
identifiability=[]
for family in sorted({t['family'] for t in manifest['tasks'].values()}):
 left,right=[manifest['tasks'][f'{family}:{k}'] for k in [0,1]]
 assert left['material_blocks']['formulas']==right['material_blocks']['formulas']
 assert left['material_blocks']['mapping']!=right['material_blocks']['mapping']
 assert all(a['data']==b['data'] for a,b in zip(left['checks']['hidden'],right['checks']['hidden']))
 witness=next(({'hidden_index':i,'data':a['data'],'codebook_0_gold':a['expected'],'codebook_1_gold':b['expected']}
               for i,(a,b) in enumerate(zip(left['checks']['hidden'],right['checks']['hidden']))
               if abs(a['expected']-b['expected'])>2e-8+1e-8*(abs(a['expected'])+abs(b['expected']))),None)
 assert witness is not None
 for material in ['none','formulas_only']:
  assert left['prompts'][material]==right['prompts'][material]
  identifiability.append({'family':family,'material':material,'prompt_sha256':message_hash(left['prompts'][material]),
                         'prompts_identical':True,'hidden_inputs_identical':True,'disjoint_acceptance_witness':witness})
 for material in ['mapping_only','both']:
  assert left['prompts'][material]!=right['prompts'][material]
# Verify all tasks explicitly omit the mapping.
task_audit=[]
for family in sorted(manifest['tasks']):
 t=manifest['tasks'][family]
 p=t['prompts']['none'][1]['content']
 task_audit.append({'task_id':family,'mentions_opaque':('opaque' in p.lower()),'mentions_not_reproduced':('not reproduced' in p.lower()),'has_mapping_in_none':('Protocol mapping:' in p),'mapping_chars':len(t['material_blocks']['mapping']),'formula_chars':len(t['material_blocks']['formulas'])})
# Costs by arm, from candidates (reported service token fields).
cost=[]
for model in manifest['models']:
 for material in ['none','mapping_only','formulas_only','both']:
  z=[r for r in rows if r['model']==model and r['material']==material]
  cost.append({'model':model,'material':material,'n':len(z),'prompt_tokens':sum(r['prompt_tokens'] for r in z),'completion_tokens':sum(r['completion_tokens'] for r in z),'length_terminated':sum(r['length_terminated'] for r in z)})
out={
 'source': {'manifest_sha256':hashlib.sha256((raw/'manifest.json').read_bytes()).hexdigest(),'planned':manifest['planned_initial'],'models':manifest['models'],'families':sorted({x['family'] for x in paired}),'tasks_per_model':len(manifest['tasks'])},
 'task_definition_audit':task_audit,
 'record_integrity':{'manifest_matches_archived_service_provenance':True,'unique_cells_runs_started':96,'message_hashes_checked':96,'code_hashes_checked':96,'stored_numeric_scores_and_categories_checked':96,'executed_candidate_programs':0,'new_model_calls':0},
 'identifiability_pairs':identifiability,
 'identifiability_bound':'For each audited identical-prompt pair and an output policy independent of the hidden codebook, disjoint acceptance sets imply expected balanced codebook success <=1/2. This is a logical bound, not a bound on one finite stochastic sample; two different draws can both be lucky.',
 'strict_correctness':summarize('correct'),
 'convention_compatible':summarize('compatible'),
 'costs':cost,
 'descriptive_interactions':analysis['contrasts'],
 'delivery_and_scoring':[{key:arm[key] for key in ['model','material','planned','correct_mapping','invalid_code','target_convention_compatible','length_terminated','empty_response','families_both_correct']} for arm in analysis['arms']],
 'source_sha256':{str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(__file__),raw/'manifest.json',raw/'runs.jsonl',raw/'started.jsonl',raw/'service_provenance.json',root/'paper/analysis/results/prior_information_factorial_analysis.json']},
 'interpretation':{
  'supported':'The supplied mapping repairs an intentionally omitted protocol-to-convention mapping; formulas supply executable definitions. Both yields 12/12 per model in this constructed coding task. The additive success-count interaction is zero for both models, so this does not demonstrate synergy.',
  'paired_rows':'Cross-arm transitions align the same task/codebook, but are different independent generations, not changes to a single candidate or identified causal rescue/harm rates.',
  'not_supported':['A general gain from prior material on complete tasks','A causal separation of mapping versus formula because blocks differ in length and output budget','A general agent decision or scientific reasoning effect','A universal benefit of structured rendering'],
  'design_issue':'The none and formulas_only arms cannot identify the target convention from the task contract; mapping_only and both contain task-completing information. This is an information-deficit experiment, not a pure reminder or format experiment.',
  'decision':'Retain as an information-deficit diagnostic; do not promote it to evidence of prior efficacy on complete tasks or resume the stopped constructed-cohort branch.'
 }
}
outp=root/'paper/analysis/results/prior_information_factorial_audit-20261010.json'; outp.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'output':str(outp),'tasks_audited':len(task_audit),'paired_cells':len(paired),'strict':out['strict_correctness'],'compatible':out['convention_compatible']},ensure_ascii=False))
