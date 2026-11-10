"""Bounded natural-log audit and optional CPU replay; no model calls.
Fixed selection: lexicographically first successful absent receipt in each family.
This tests source reducibility, never transfer or an advice treatment effect.
"""
import argparse
import hashlib
import importlib.util
import json
import re
from pathlib import Path

OUT = Path(__file__).resolve().parent
REPO = Path('/home/lzh/workspace/projects/agents/research/egab')
CAMPAIGN = REPO / 'artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3'
PILOT = Path('/home/lzh/workspace/outputs/research/egab-core-research-20261016/benchmark-selection-20261022')

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def cases():
    plan = json.loads((CAMPAIGN/'plan.json').read_text())
    selected = []
    for family in sorted({t['family'] for t in plan['tasks']}):
        for task in sorted((t for t in plan['tasks'] if t['family'] == family), key=lambda t:t['id']):
            path = CAMPAIGN/'run'/(task['id']+'--notice_absent.json')
            receipt = json.loads(path.read_text())
            if receipt['row']['success']:
                selected.append({'task':task, 'receipt_path':str(path), 'receipt_sha256':digest(path),
                                 'initial_observation':receipt['initial_observation'], 'trace':receipt['trace']})
                break
    return plan, selected

def loop_erase(trace):
    # Heuristic simple baseline: repeated exact observation, remove intervening path.
    # Full hidden-state equivalence is NOT assumed; native replay verifies source outcome.
    kept=[]
    for idx,step in enumerate(trace):
        matches=[pos for pos,j in enumerate(kept) if trace[j]['observation']==step['observation']]
        if matches:
            kept=kept[:matches[-1]+1]
        else:
            kept.append(idx)
    return kept

def variants(trace):
    all_idx=list(range(len(trace)))
    ineffective=[i for i,s in enumerate(trace) if s['observation'].strip() in ['Nothing happens.', 'You have nothing to do.']]
    # Hindsight path control intentionally retains source-known object identities.
    # Removing earlier navigation is a physical replay shortcut, not valid online search.
    take_idx=next((i for i,s in enumerate(trace) if s['action'].startswith('take ')),None)
    if take_idx is not None:
        first_nav=max((i for i in range(take_idx) if trace[i]['action'].startswith('go to ')),default=0)
    else:
        first_nav=0
    return {'original':all_idx, 'drop_explicit_noop':[i for i in all_idx if i not in ineffective],
            'exact_observation_loop_erasure':loop_erase(trace),
            'hindsight_initial_search_drop':all_idx[first_nav:]}

def replay(builder,case,indices):
    builder.game_files=[str(PILOT/'data'/case['task']['gamefile'])]
    env=builder.init_env(batch_size=1)
    try:
        obs,info=env.reset()
        initial='\n'.join(obs[0].split('\n\n')[1:])
        transitions=[]
        won=False
        for i in indices:
            step=case['trace'][i]
            obs,rewards,dones,info=env.step([step['action']])
            w=bool(info.get('won',[False])[0])
            won=won or w
            transitions.append({'source_index':i,'action':step['action'],'observation':obs[0],
                                'matches_source':obs[0]==step['observation'],
                                'reward':float(rewards[0]),'done':bool(dones[0]),'won':w})
            if dones[0]:
                break
        return {'native_success':won, 'executed_steps':len(transitions),
                'initial_matches_archive':initial==case['initial_observation'], 'transitions':transitions}
    finally:
        env.close()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--native',action='store_true')
    args=parser.parse_args()
    plan,selected=cases()
    frozen={'selection':'lexicographically first successful absent receipt in each fixed family',
            'campaign':str(CAMPAIGN),'cases':selected}
    (OUT/'frozen-cases.json').write_text(json.dumps(frozen,indent=2)+'\n')
    builder=None
    if args.native:
        spec=importlib.util.spec_from_file_location('egab_pilot',PILOT/'run_pilot.py')
        pilot=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pilot)
        builder,_=pilot.environment_builder(plan)
    results=[]
    for c in selected:
        vs=variants(c['trace'])
        row={'task':c['task']['id'],'family':c['task']['family'],'source_steps':len(c['trace']),
             'source_success':True,'variants':{}}
        cache={}
        for name,indices in vs.items():
            v={'indices':indices, 'kept_steps':len(indices), 'removed_steps':len(c['trace'])-len(indices)}
            if builder is not None:
                key=tuple(indices)
                if key not in cache:
                    cache[key]=replay(builder,c,indices)
                    v['replay_executed']=True
                else:
                    v['replay_executed']=False
                    v['reused_identical_action_sequence']=True
                v.update(cache[key])
            row['variants'][name]=v
        results.append(row)
    output={'scope':'Six natural successful receipt trajectories; CPU replay reducibility only; no model, advice, or transfer test',
            'native':args.native,'model_calls':0,'probe_sha256':digest(Path(__file__)),
            'frozen_cases_sha256':digest(OUT/'frozen-cases.json'),'cases':results,
            'cases_count':len(results),'source_steps':sum(r['source_steps'] for r in results)}
    if args.native:
        output['native_resets']=sum(v['replay_executed'] for r in results for v in r['variants'].values())
        output['native_actions']=sum(v['executed_steps'] for r in results for v in r['variants'].values() if v['replay_executed'])
    name='raw-result.json' if args.native else 'log-result.json'
    (OUT/name).write_text(json.dumps(output,indent=2)+'\n')
    print(json.dumps({k:v for k,v in output.items() if k!='cases'}))
    for r in results:
        print(r['task'],json.dumps({k:{a:b for a,b in v.items() if a in ['kept_steps','removed_steps','native_success','executed_steps']} for k,v in r['variants'].items()}))

if __name__=='__main__':
    main()
