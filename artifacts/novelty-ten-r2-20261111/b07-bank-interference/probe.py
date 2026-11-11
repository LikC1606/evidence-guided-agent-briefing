"""CPU-only exposure probe on one authorized development run; never read task labels."""
import copy, hashlib, json, pathlib, sys, time
sys.dont_write_bytecode = True
START = time.perf_counter()
ROOT = pathlib.Path('/home/lzh/workspace/outputs/research/egab-core-research-20261016/clbench-database-20261022/pilot-v11-ordered-fixes-20261025')
OUT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'source'))
from scripts.experience_memory import ExperienceBank, RetrievalIntent
BRIEF = ("Help advance the original task before the main agent chooses its next action. "
         "Use current progress and any new relevant experience. Identify the failed assumption "
         "or missing evidence and suggest one useful next step within the remaining budget. "
         "Do not repeat information or queries already available, and do not invent an answer.")

def sha(b): return hashlib.sha256(b).hexdigest()
def canonical(x): return json.dumps(x, sort_keys=True, ensure_ascii=False).encode()
rows, provenance = [], []
for path in sorted((ROOT/'run').glob('egab_experience--run-0--q-[0-9][0-9].json')):
    raw = path.read_bytes()
    envelope = json.loads(raw)
    # Public prompt, public memory and retrieval diagnostics only. No actions,
    # terminal observations, grading, result.json, score, or correctness labels.
    row = {k: envelope[k] for k in ('question_index','question_id','stage','prompt','experience_snapshot','retrieval_diagnostics','bank_after')}
    row['initial_experience_snapshot'] = next(e['snapshot'] for e in envelope['collaboration_events'] if e['event']=='experience_retrieved')
    provenance.append({'path':str(path),'sha256':sha(raw),'projection_sha256':sha(canonical(row))})
    rows.append(row)
rows.sort(key=lambda r:r['question_index'])
assert [r['question_index'] for r in rows] == list(range(40))

def retrieve(state, prompt, stage):
    bank = ExperienceBank(max_facts=state['max_facts'], max_chars=state['max_chars'])
    bank._stage = state['stage']
    bank._facts = copy.deepcopy(state['facts'])
    bank._by_id = {f['id']:f for f in bank._facts}
    bank._events = copy.deepcopy(state['events'])
    bank._next_id = 1 + max((f['sequence'] for f in bank._facts), default=0)
    return bank.snapshot(RetrievalIntent(prompt, BRIEF), stage)

def selected(s): return {f['id'] for f in s['facts']}
validation = []
for t in range(1,40):
    replay = retrieve(rows[t-1]['bank_after'], rows[t]['prompt'], rows[t]['stage'])
    validation.append({'question_index':t,'exact_snapshot_match':replay==rows[t]['initial_experience_snapshot']})

comparisons, changing_updates = [], set()
for t in range(1,40):
    before, after = rows[t-1]['bank_after'], rows[t]['bank_after']
    if before['stage'] != after['stage']: continue  # no stage-change confound
    if canonical(before['facts']) == canonical(after['facts']): continue
    pre = {f['id']:f for f in before['facts']}; post = {f['id']:f for f in after['facts']}
    added = sorted(set(post)-set(pre))
    for old in rows[:t]:
        if old['stage'] != after['stage']: continue
        b=retrieve(before, old['prompt'], old['stage']); a=retrieve(after, old['prompt'], old['stage'])
        lost = sorted(selected(b)-selected(a)); gained=sorted(selected(a)-selected(b))
        if not lost and not gained: continue
        # Unchanged still-current facts removed from retrieval are competition;
        # true update/replacement/capacity losses are separately counted.
        competition=[i for i in lost if i in post and post[i]==pre[i] and post[i]['status']=='current']
        retired=[i for i in lost if i in post and post[i].get('retired_reason')=='capacity']
        changed=[i for i in lost if i not in competition and i not in retired]
        comparisons.append({'update_index':t,'old_query_index':old['question_index'],'new_fact_ids':added,
                            'before_selected':sorted(selected(b)),'after_selected':sorted(selected(a)),
                            'lost_unchanged_current_ids':competition,'lost_capacity_ids':retired,
                            'lost_changed_or_replaced_ids':changed,'gained_ids':gained,
                            'new_facts_property_backed':all(post[i].get('property_verification',{}).get('verified') is True for i in added),
                            'before_snapshot_sha256':sha(canonical(b)),'after_snapshot_sha256':sha(canonical(a))})
        changing_updates.add(t)
eligible_updates=[t for t in range(1,40) if rows[t-1]['stage']==rows[t]['stage'] and canonical(rows[t-1]['bank_after']['facts'])!=canonical(rows[t]['bank_after']['facts'])]
eligible_pairs=sum(sum(r['stage']==rows[t]['stage'] for r in rows[:t]) for t in eligible_updates)
result={'scope':'retrieval exposure only; old tasks not selected by success, no task replay or labels',
        'data_root':str(ROOT),'input_files':provenance,'input_manifest_sha256':sha(canonical(provenance)),
        'source_hashes':{n:sha((ROOT/'source/scripts'/n).read_bytes()) for n in ['experience_memory.py','database_evidence.py']},
        'source_count':len(rows),'same_stage_update_count':len(eligible_updates),'eligible_old_query_update_pairs':eligible_pairs,
        'initial_snapshot_validation':validation,'initial_snapshot_exact_matches':sum(x['exact_snapshot_match'] for x in validation),
        'changed_exposure_pairs':len(comparisons),'updates_changing_exposure':len(changing_updates),
        'pairs_losing_unchanged_current_fact':sum(bool(x['lost_unchanged_current_ids']) for x in comparisons),
        'pairs_losing_capacity_fact':sum(bool(x['lost_capacity_ids']) for x in comparisons),
        'all_new_facts_property_backed_in_changed_pairs':all(x['new_facts_property_backed'] for x in comparisons),
        'comparisons':comparisons,'elapsed_seconds':time.perf_counter()-START,
        'limitations':['One 40-question run, dependent query/update pairs.','Public property verification is not semantic or source-task correctness.','Snapshot change is not lost task utility.','Stale-stage transition excluded; replacements and retirements separately labeled.','Replay uses native initial pre-action brief intent with empty receipts/candidate, not later within-task requests.']}
(OUT/'raw-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k not in ['input_files','initial_snapshot_validation','comparisons']},ensure_ascii=False,indent=2))
