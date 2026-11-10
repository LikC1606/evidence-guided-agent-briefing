"""Audit actual question/access mismatch; not a causal or task-success test."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

REPO = Path('/home/lzh/workspace/projects/agents/research/egab')
HERE = Path(__file__).resolve().parent
CAMPAIGNS = {
    '7B':REPO/'artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3/run',
    '14B':REPO/'artifacts/notice-position-replication-20261110/alfworld-notice-replication-14b-20261110-v1/run',
}

def main():
    rows, manifest = [], {}
    for model, root in CAMPAIGNS.items():
        for path in sorted(root.glob('*--notice_*.json')):
            raw=path.read_bytes()
            manifest[str(path.relative_to(REPO))]=hashlib.sha256(raw).hexdigest()
            d=json.loads(raw)
            assert d['row']['arm'] in {'notice_absent','notice_front','notice_tail'}
            public_steps=0
            requests=[]
            for e in d['egab_events']:
                if e['event']=='main_observation':
                    public_steps+=1
                elif e['event']=='main_request':
                    requests.append((str(e.get('message','')),public_steps,e['sequence'],e.get('request_id')))
            # Receipt exchanges are a separate host structure; align by order and
            # question text. Request-limit rejections are still exchange records.
            event_index=0
            prior_questions=set()
            for i,x in enumerate(d['egab_exchanges']):
                q=x['question']
                matched=None
                for j in range(event_index,len(requests)):
                    if requests[j][0]==q:
                        matched=requests[j];event_index=j+1;break
                # A request_limit exchange may be refused before main_request;
                # use previous public state only if there is no intervening step.
                if matched is None:
                    steps_before = len(d['trace']) if len(d['trace'])==0 else None
                else:steps_before=matched[1]
                normalized=' '.join(q.lower().split())
                direct_existence = bool(re.search(r'\b(?:is|are) there\b.+\b(?:in|on|inside|any of)\b',normalized))
                location_seeking = bool(re.search(r'\bwhere\b.+\b(?:find|locat|is|are)\b|\bwhere (?:is|are)\b',normalized))
                weak_prior_request=bool(re.search(r'\b(?:might|likely|usually|suggest|start|could)\b',normalized))
                reply=x['reply']
                rows.append({'model':model,'task':d['row']['task'],'arm':d['row']['arm'],
                             'exchange_index':i,'question':q,'public_steps_before':steps_before,
                             'strict_current_existence_question':direct_existence,
                             'location_seeking_question':location_seeking,
                             'may_seek_prior_not_current_truth':weak_prior_request,
                             'same_question_seen_before':normalized in prior_questions,
                             'reply_status':reply.get('status'),
                             'reply_message':reply.get('message'),
                             'reply_sources':reply.get('sources',[]),
                             'reply_delivered_evidence':reply.get('delivered_evidence',[])})
                prior_questions.add(normalized)
    assert len(manifest)==216
    summary=[]
    for (model,arm), group in sorted(_groups(rows).items()):
        zero=[r for r in group if r['public_steps_before']==0]
        direct=[r for r in zero if r['strict_current_existence_question']]
        summary.append({'model':model,'arm':arm,'exchanges':len(group),
                        'exchanges_before_any_environment_step':len(zero),
                        'strict_current_existence_questions_before_step':len(direct),
                        'strict_existence_unique_tasks':len({r['task'] for r in direct}),
                        'strict_existence_with_ok_reply_but_no_source':sum(r['reply_status']=='ok' and not r['reply_sources'] for r in direct),
                        'location_seeking_before_step':sum(r['location_seeking_question'] for r in zero),
                        'exact_repeated_questions_before_step':sum(r['same_question_seen_before'] for r in zero)})
    result={'scope':'Descriptive audit of historical real questions and public-evidence access; no model calls or new native actions',
            'receipts':len(manifest),'episodes_per_model':108,'tasks':36,
            'note':'The helper has no native environment tools in the frozen plan. General location questions can seek useful priors; this audit does not label them all unanswerable. Regex categories are conservative lexical diagnostics, not semantic ground truth.',
            'summary':summary,'rows':rows,'input_sha256':manifest,
            'probe_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    (HERE/'raw-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in {'rows','input_sha256'}},ensure_ascii=False,indent=2))

def _groups(rows):
    out=defaultdict(list)
    for r in rows:out[(r['model'],r['arm'])].append(r)
    return out

if __name__=='__main__':main()
