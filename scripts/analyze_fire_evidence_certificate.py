#!/usr/bin/env python3
"""Compare frozen certificate outputs with the preselected analyst review."""
from collections import Counter
import json
import os
import socket

import run_fire_evidence_certificate as run
import run_fire_pilot as pilot


def main():
    assert socket.gethostname().split('.')[0]=='nv-h100-022' and os.getenv('SLURM_JOB_ID')
    root = run.ROOT
    manifest, summary, audit = (run.read(root/f'{name}.json') for name in ('manifest','summary','audit'))
    assert summary['all_valid'] and audit['all_valid']
    assert pilot.sha(root/'manifest.json')==audit['manifest_sha256']
    assert pilot.sha(root/'summary.json')==audit['summary_sha256']
    manual = run.read(root/'manual-review.json')
    assert len(manual['rows'])==16 and sorted(r['id'] for r in manual['rows'])==manifest['manual_review_ids']
    labels = {t['id']:t['label'] for t in run.read(run.SOURCE/'manifest.json')['tasks']}
    sampled, invalid_quotes, wrong_proposals = [],[],[]
    rows = {t['id']:run.read(root/'runs'/t['id']/'result.json') for t in manifest['tasks']}
    for item in manual['rows']:
        row = rows[item['id']]
        desired = 'support' if row['prediction']=='true' else 'refute'
        sampled.append({**item,'prediction':row['prediction'],'label':labels[item['id']],
            'producer':row['certificate']['assessment'],'reviewer':row['review']['assessment'],
            'all_quotes_exact':row['citation_check']['all_exact'],'allow_stop':row['allow_stop'],
            'analyst_would_allow':item['assessment']==desired})
    for row in rows.values():
        if row['citation_check']['nonempty'] and not row['citation_check']['all_exact']:
            invalid_quotes.append({'id':row['id'],'claim':row['claim'],'citations':row['certificate']['citations'],
                'checks':row['citation_check']['checks'],
                'sources':run.read(run.SOURCE/'runs'/row['id']/'initial/sources.json')['sources']})
        if row['prediction']!=labels[row['id']]:
            wrong_proposals.append({'id':row['id'],'claim':row['claim'],'label':labels[row['id']],
                'prediction':row['prediction'],'allow_stop':row['allow_stop'],
                'producer':row['certificate']['assessment'],'reviewer':row['review']['assessment'],
                'citations':row['certificate']['citations'],'review_reason':row['review']['reason']})
    def stats(subset):
        confusion = Counter((r['assessment'],r['reviewer']) for r in subset)
        return {'n':len(subset),'analyst_assessments':dict(Counter(r['assessment'] for r in subset)),
            'producer_matches':sum(r['producer']==r['assessment'] for r in subset),
            'reviewer_matches':sum(r['reviewer']==r['assessment'] for r in subset),
            'reviewer_confusion':[{'analyst':a,'reviewer':b,'count':n} for (a,b),n in sorted(confusion.items())],
            'missed_insufficient':sum(r['assessment']=='insufficient' and r['reviewer']!='insufficient' for r in subset),
            'resolved_marked_insufficient':sum(r['assessment']!='insufficient' and r['reviewer']=='insufficient' for r in subset),
            'stop_decision_matches':sum(r['analyst_would_allow']==r['allow_stop'] for r in subset),
            'unjustified_stops':sum(not r['analyst_would_allow'] and r['allow_stop'] for r in subset),
            'unnecessary_rejections':sum(r['analyst_would_allow'] and not r['allow_stop'] for r in subset)}
    costs = run.read(run.SOURCE/'summary.json')['arms']['initial_only']
    base_tokens = costs['input_tokens']+costs['output_tokens']
    output = {'host':socket.gethostname(),'slurm_job_id':os.environ['SLURM_JOB_ID'],
        'all_16':stats(sampled),'high_confidence_only':stats([r for r in sampled if r['confidence']=='high']),
        'manual_comparison':sampled,'invalid_quotes':invalid_quotes,'wrong_proposals':wrong_proposals,
        'base_tokens':base_tokens,'certificate_and_review_tokens':summary['total_tokens'],
        'combined_tokens':base_tokens+summary['total_tokens'],
        'combined_token_ratio':(base_tokens+summary['total_tokens'])/base_tokens,
        'manual_review_sha256':pilot.sha(root/'manual-review.json'),
        'analysis_script_sha256':pilot.sha(pilot.PROJECT/'scripts/analyze_fire_evidence_certificate.py'),
        'limitations':['Single assistant analyst with prior exposure to some claims; not independent human evaluation',
            '16 preselected examples cannot establish semantic accuracy over all 80 claims',
            'Gold-label agreement is separate from whether snippets justify the answer']}
    pilot.write(root/'analysis.json',output)
    print(json.dumps({k:output[k] for k in ('all_16','high_confidence_only','base_tokens','certificate_and_review_tokens','combined_tokens','combined_token_ratio')}))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
