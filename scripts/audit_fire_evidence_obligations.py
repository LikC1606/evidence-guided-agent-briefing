#!/usr/bin/env python3
"""Read-only audit including unrerolled model schema failures and quote ablation."""
from collections import Counter
import json
import os
import socket

import run_fire_evidence_obligations as run
import run_fire_evidence_certificate as previous
import run_fire_evidence_gate as gate
import run_fire_pilot as pilot


def assessment(statuses):
    return 'refute' if 'contradicted' in statuses else ('support' if all(s=='entailed' for s in statuses) else 'insufficient')


def main():
    assert socket.gethostname().split('.')[0]=='nv-h100-022' and os.getenv('SLURM_JOB_ID')
    root=run.ROOT
    manifest,summary=(run.read(root/f'{n}.json') for n in ('manifest','summary'))
    for path,digest in manifest['code_hashes'].items(): assert pilot.sha(pilot.PROJECT/path)==digest
    assert pilot.sha(run.SOURCE/'manifest.json')==manifest['source_manifest_sha256']
    for name in ('manifest','audit','summary'): assert pilot.sha(previous.ROOT/f'{name}.json')==manifest[f'previous_{name}_sha256']
    assert pilot.sha(previous.ROOT/'manual-review.json')==manifest['manual_sha256']
    manual={r['id']:r for r in run.read(previous.ROOT/'manual-review.json')['rows']}
    failures,quote_changes,samples,discordant=[],[],[],[]
    signatures,totals=Counter(),Counter()
    kind_counts,status_counts=Counter(),Counter()
    errors=[]
    for task in manifest['tasks']:
        folder=root/'runs'/task['id']
        row=run.read(folder/'result.json')
        assert all(row[k]==task[k] for k in task) and row['model_calls']==2
        initial_path=run.SOURCE/'runs'/task['id']/'initial/sources.json'
        prediction_path=run.SOURCE/'runs'/task['id']/'initial_only/result.json'
        assert pilot.sha(initial_path)==manifest['initial_hashes'][task['id']]
        assert pilot.sha(prediction_path)==manifest['prediction_hashes'][task['id']]
        initial,frozen=run.read(initial_path),run.read(prediction_path)
        snippets={f"S1.{s['rank']}":s['snippet'] for s in initial['sources']}
        tokens=0
        for stage in ('contract','mapping'):
            text=run.make_prompt(stage,task,initial,row['contract'])
            assert run.read(folder/stage/'material.json')=={'prompt':text}
            req,res=(run.read(folder/stage/'calls/001'/f'{n}.json') for n in ('request','response'))
            assert req=={'model':manifest['model'],'messages':[{'role':'system','content':pilot.SYSTEM},{'role':'user','content':text}],
                'temperature':manifest['temperature'],'max_tokens':manifest['max_tokens']}
            assert gate.parse(res['choices'][0]['message']['content'])==row[stage]
            tokens+=res['usage']['prompt_tokens']+res['usage']['completion_tokens']
            signatures[(res.get('model'),res.get('system_fingerprint'))]+=1
        assert row['tokens']==tokens and run.contract_valid(row['contract'],task['claim'])
        totals['tokens']+=tokens
        if not run.mapping_valid(row['mapping'],row['contract']['obligations']):
            assert row['status']=='model_output_failure' and 'aggregation' not in row
            failures.append({'id':task['id'],'status':row['status'],'missing_reason_ids':[
                r.get('id') for r in row['mapping']['mappings'] if not isinstance(r.get('reason'),str)]})
            continue
        assert row['status']=='completed'
        effective=[]
        downgraded=[]
        for m in row['mapping']['mappings']:
            exact=bool(m['citations']) and all(c['source_id'] in snippets and c['quote'].strip() and c['quote'] in snippets[c['source_id']] for c in m['citations'])
            status=m['status'] if exact else 'unknown'
            effective.append(status)
            if status!=m['status']:
                downgraded.append({'id':m['id'],'reported':m['status'],'citations':m['citations']})
        checked=assessment(effective)
        raw=assessment([m['status'] for m in row['mapping']['mappings']])
        assert checked==row['aggregation']['assessment'] and run.aggregate(row['mapping']['mappings'],initial)==row['aggregation']
        kind_counts.update(o['kind'] for o in row['contract']['obligations'])
        status_counts[checked]+=1
        totals['obligations']+=len(effective)
        totals['citation_downgrades']+=len(downgraded)
        desired='support' if frozen['prediction']=='true' else 'refute'
        allowed=checked==desired
        totals[('accepted_' if allowed else 'rejected_')+('correct' if frozen['correct'] else 'wrong')]+=1
        old=run.read(previous.ROOT/'runs'/task['id']/'result.json')
        if raw!=checked:
            quote_changes.append({**task,'raw_assessment':raw,'checked_assessment':checked,'downgraded':downgraded})
        if old['allow_stop']!=allowed:
            discordant.append({**task,'prediction':frozen['prediction'],'label':frozen['label'],
                'previous_allow':old['allow_stop'],'new_allow':allowed,'previous_review':old['review']['assessment'],
                'new_assessment':checked,'raw_assessment':raw,'contract':row['contract'],'mapping':row['mapping']})
        if task['id'] in manual:
            m=manual[task['id']]
            samples.append({**task,'analyst':m['assessment'],'confidence':m['confidence'],
                'raw_assessment':raw,'checked_assessment':checked,'previous_review':old['review']['assessment'],
                'allow_stop':allowed,'analyst_would_allow':m['assessment']==desired,
                'contract':row['contract'],'mapping':row['mapping']})
        if not frozen['correct']:
            errors.append({'id':task['id'],'prediction':frozen['prediction'],'assessment':checked,
                'allow_stop':allowed,'label':frozen['label']})
    assert totals['tokens']==summary['total_tokens'] and len(failures)==summary['failures']==2
    assert len(samples)==16 and sorted(r['id'] for r in samples)==manifest['manual_review_ids']
    assert dict(status_counts)==summary['assessments'] and dict(kind_counts)==summary['obligation_kinds']
    assert all(totals[k]==summary['counts'][k] for k in summary['counts'])
    def sample_stats(subset):
        return {'n':len(subset),
            'previous_matches':sum(r['previous_review']==r['analyst'] for r in subset),
            'raw_mapping_matches':sum(r['raw_assessment']==r['analyst'] for r in subset),
            'checked_mapping_matches':sum(r['checked_assessment']==r['analyst'] for r in subset),
            'unjustified_stops':sum(r['allow_stop'] and not r['analyst_would_allow'] for r in subset),
            'unnecessary_rejections':sum(not r['allow_stop'] and r['analyst_would_allow'] for r in subset)}
    assert sample_stats(samples)['checked_mapping_matches']==summary['all_16']['semantic_matches']
    assert len(list((root/'runs').glob('*/*/calls/*/response.json')))==160
    report={'host':socket.gethostname(),'slurm_job_id':os.environ['SLURM_JOB_ID'],
        'record_integrity_audit_passed':True,'all_outputs_schema_valid':False,
        'valid_cases':78,'schema_failures':failures,'outputs_rerolled':False,
        'new_model_calls':sum(signatures.values()),'new_searches':0,
        'quote_aggregation_changes':quote_changes,'changed_stopping_cases':discordant,
        'all_16':sample_stats(samples),'high_confidence_only':sample_stats([r for r in samples if r['confidence']=='high']),
        'manual_comparison':samples,'wrong_predictions_valid_cases':errors,
        'provider_signatures':[{'model':k[0],'fingerprint':k[1],'count':n} for k,n in signatures.items()],
        'manifest_sha256':pilot.sha(root/'manifest.json'),'summary_sha256':pilot.sha(root/'summary.json'),
        'audit_script_sha256':pilot.sha(pilot.PROJECT/'scripts/audit_fire_evidence_obligations.py'),
        'interpretation':'Raw aggregation is a posthoc no-new-call diagnostic, not a new run or independent comparison.'}
    pilot.write(root/'audit.json',report)
    print(json.dumps({k:report[k] for k in ('record_integrity_audit_passed','all_outputs_schema_valid','valid_cases','schema_failures','new_model_calls','all_16','high_confidence_only')}))
    print(json.dumps({'quote_aggregation_changed_cases':len(quote_changes),'changed_stopping_cases':len(discordant)}))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
