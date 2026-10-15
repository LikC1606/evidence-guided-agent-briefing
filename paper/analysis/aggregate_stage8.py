#!/usr/bin/env python3
"""Analyze the frozen common-context repair diagnostic without new calls."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

from aggregate_stage7 import paired, write_csv
from run_stage8 import (ARMS, FEEDBACK, IDS, MODELS, PRIOR_ARMS, ROOT, key,
                        operation_marker, prompt_sha, read_records, sha, unwrap)


def endpoint(row, normalized=False):
    if "transport_error" in row:
        return None
    return int(row["normalized" if normalized else "original"]["all_passed"])


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--root",type=Path,default=Path("paper/analysis/results/stage8_raw"))
    ap.add_argument("--out",type=Path,default=Path("paper/analysis/results"))
    args=ap.parse_args()
    mp=args.root/'manifest.json'
    manifest=json.loads(mp.read_text())
    digest=sha(mp)
    expected={key(c) for c in manifest['cells']}
    rows=read_records(args.root/'runs.jsonl',digest,expected)
    if set(rows)!=expected:
        raise ValueError(f"Incomplete experiment: {len(rows)}/{len(expected)}")
    sp=args.root/'service_provenance.json'
    for frozen in (manifest,json.loads(sp.read_text())):
        for path,value in frozen['sha256'].items():
            if sha(Path(path) if Path(path).is_absolute() else ROOT/path)!=value:
                raise ValueError(f"Frozen source changed: {path}")
    for q in IDS:
        case=manifest['cases'][str(q)]
        for condition in FEEDBACK:
            contexts=[manifest['prompts'][f'{q}/{p}_{condition}']['messages'] for p in PRIOR_ARMS]
            if any(c[2:]!=contexts[0][2:] for c in contexts[1:]):
                raise ValueError('Candidate/feedback context differs between prior arms')
            if hashlib.sha256(case['feedback'][condition].encode()).hexdigest()!=case['feedback_sha256'][condition]:
                raise ValueError('Feedback hash mismatch')
    task_rows=[]
    for row in rows.values():
        q=row['problem_id']
        frozen=manifest['prompts'][f"{q}/{row['arm']}"]
        case=manifest['cases'][str(q)]
        if (row['prompt_sha256']!=prompt_sha(frozen['messages'])
            or row['candidate_sha256']!=case['candidate_sha256']
            or row['feedback_sha256']!=case['feedback_sha256'][row['feedback']]):
            raise ValueError('Recorded context hash differs')
        if 'transport_error' not in row:
            inner=unwrap(row['code'])
            marker=operation_marker(inner if inner is not None else row['code'],q)
            if marker!=row['operation_retained']:
                raise ValueError('Stored marker differs from frozen predicate')
        else:
            marker=None
        task_rows.append(dict(model=row['model'],arm=row['arm'],problem_id=q,library=row['library'],
                              original_success=endpoint(row),normalized_success=endpoint(row,True),
                              operation_retained=None if marker is None else int(marker),
                              transport_unknown=int('transport_error' in row),
                              empty=int(not row.get('reply',{}).get('text','').strip()) if 'reply' in row else None,
                              length=int(row.get('reply',{}).get('finish_reason')=='length') if 'reply' in row else None))
    summaries=[]
    for model in MODELS:
        for arm in ARMS:
            group=[rows[(model,arm,q)] for q in IDS]
            calls=[c for row in group for c in row.get('reply',{}).get('calls',row.get('calls',[]))]
            known=sum(row.get('operation_retained') is not None for row in group)
            retained=sum(row.get('operation_retained') is True for row in group)
            summaries.append(dict(model=model,arm=arm,tasks=len(group),
                                  observed=sum('transport_error' not in r for r in group),
                                  transport_unknown=sum('transport_error' in r for r in group),
                                  original_success=sum(endpoint(r) or 0 for r in group),
                                  normalized_success=sum(endpoint(r,True) or 0 for r in group),
                                  marker_known=known,marker_unknown=len(group)-known,marker_retained=retained,
                                  retention_lower=retained/len(group),
                                  retention_upper=(retained+len(group)-known)/len(group),
                                  marker_retained_success=sum(r.get('operation_retained') is True and bool(endpoint(r)) for r in group),
                                  empty=sum(not r['reply']['text'].strip() for r in group if 'reply' in r),
                                  length=sum(r['reply']['finish_reason']=='length' for r in group if 'reply' in r),
                                  xml=sum(r.get('xml_wrapper',False) for r in group),requests=len(calls),
                                  unknown_usage_requests=sum(not c.get('usage_available') for c in calls),
                                  prompt_tokens=sum(c.get('prompt_tokens',0) for c in calls),
                                  completion_tokens=sum(c.get('completion_tokens',0) for c in calls)))
    contrasts=[]
    for model in MODELS:
        comparisons=[]
        for f in FEEDBACK:
            comparisons.extend([(f'framing_{f}',f'wrong_defeasible_{f}',f'wrong_authoritative_{f}'),
                                (f'defeasible_vs_no_prior_{f}',f'wrong_defeasible_{f}',f'no_prior_{f}'),
                                (f'authoritative_vs_no_prior_{f}',f'wrong_authoritative_{f}',f'no_prior_{f}')])
        comparisons.extend((f'public_vs_masked_{p}',f'{p}_public',f'{p}_masked') for p in PRIOR_ARMS)
        for name,left,right in comparisons:
            for metric in ('original_success','normalized_success','operation_retained'):
                vals=[]
                for q in IDS:
                    a,b=rows[(model,left,q)],rows[(model,right,q)]
                    if metric=='operation_retained':
                        vals.append((int(a['operation_retained']) if a.get('operation_retained') is not None else None,
                                     int(b['operation_retained']) if b.get('operation_retained') is not None else None))
                    else:
                        vals.append((endpoint(a,metric.startswith('normalized')),endpoint(b,metric.startswith('normalized'))))
                contrasts.append(dict(model=model,contrast=name,left=left,right=right,metric=metric,**paired(vals)))
    args.out.mkdir(parents=True,exist_ok=True)
    outputs=[]
    for name,data in (('arm_summary',summaries),('contrasts',contrasts),('task_matrix',task_rows)):
        path=args.out/f'stage8_{name}.csv'
        write_csv(path,data)
        outputs.append(path)
    lines=['# Stage-8 common-context repair diagnostic','',
           f'{len(rows)}/{len(expected)} cells; four retrospective reused tasks, three prior arms, two feedback conditions, two models, one generation per cell. Original scoring is primary. No pooling with earlier stages.','',
           'Within each task and feedback condition, preceding candidate and feedback bytes are identical across prior arms. Public feedback was frozen from probes using visible task inputs/contracts and installed library behavior. Hidden evaluation is never fed to the model. Marker retention is a narrow AST observation, not prior adoption or cognitive anchoring.','',
           '| Model | Arm | Original / normalized successes | Marker retained / known | Marker unknown | Retention bounds | Empty / length | Marker + success | Known prompt / completion tokens |',
           '|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for r in summaries:
        lines.append(f"| {r['model']} | {r['arm']} | {r['original_success']} / {r['normalized_success']} | "
                     f"{r['marker_retained']} / {r['marker_known']} | {r['marker_unknown']} | "
                     f"[{r['retention_lower']:.2f}, {r['retention_upper']:.2f}] | {r['empty']} / {r['length']} | "
                     f"{r['marker_retained_success']} | {r['prompt_tokens']} / {r['completion_tokens']} |")
    lines += ['', '| Model | Contrast | Metric | Observed pairs | Wins / losses / ties | Difference | All-pair bounds | Exact p |',
              '|---|---|---|---:|---:|---:|---:|---:|']
    for r in contrasts:
        delta=f"{r['paired_delta']:+.3f}" if r['paired_delta'] is not None else 'NA'
        p=f"{r['exact_p']:.4f}" if r['exact_p'] is not None else 'NA'
        lines.append(f"| {r['model']} | {r['contrast']} | {r['metric']} | {r['observed_pairs']} | "
                     f"{r['wins']} / {r['losses']} / {r['ties']} | {delta} | "
                     f"[{r['lower_bound']:+.3f}, {r['upper_bound']:+.3f}] | {p} |")
    lines += ['', 'Exact paired tests are exploratory and unadjusted. Empty, comment-only and unparseable candidates are unknown for markers; they are not evidence of abandoning the wrong operation. Marker absence need not be successful repair and retention may coexist with corrective code. A marker is syntactic and may miss equivalent operations, aliases or indirect assignments. Case selection used Stage-7 failures; imposed seed states and four cases limit transfer. Informative feedback changes available task evidence, and no-prior contrasts also change context length.','']
    report=args.out/'stage8_analysis.md'
    report.write_text('\n'.join(lines))
    outputs.append(report)
    provenance=dict(recorded_cells=len(rows),execution_manifest_sha256=digest,
                    sha256={str(p):sha(p) for p in [Path(__file__),mp,sp,args.root/'runs.jsonl',*outputs]})
    (args.out/'stage8_analysis_manifest.json').write_text(json.dumps(provenance,indent=2)+'\n')
    print(f'Wrote Stage-8 analysis: {len(rows)} cells')
    for r in summaries:
        print(f"{r['model']} {r['arm']}: success={r['original_success']}/{r['tasks']} "
              f"marker={r['marker_retained']}/{r['marker_known']} unknown={r['marker_unknown']} length={r['length']}")


if __name__=='__main__':
    main()
