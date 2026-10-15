#!/usr/bin/env python3
"""Reproduce the official direct evaluator on saved native baseline programs."""
import argparse
import functools
import hashlib
import importlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from types import SimpleNamespace
import uuid

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / 'artifacts/sab-paper-reproduction-20261013'
SCORING = ROOT / 'scoring'
UPSTREAM = ROOT / 'upstream'
PREFIX = ROOT / 'runtime/miniconda'
IMAGE = 'localhost/egab-sab-coverage:20261013'


class OfficialVisualJudgeUnavailable(Exception):
    pass


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')


def preflight():
    from importlib.metadata import version
    import httpx
    import code_bert_score
    import torch
    from code_bert_score.utils import lang2model
    rows = json.loads((ROOT / 'annotations.json').read_text())
    assert json.loads((ROOT / 'generation-complete.json').read_text())['complete']
    missing, mismatches = [], []
    for arm in ['without_knowledge', 'with_knowledge']:
        for repeat in range(3):
            run = ROOT / 'runs' / arm / str(repeat)
            assert len((run / 'native-inference.jsonl').read_text().splitlines()) == 102
            for row in rows:
                saved = run / 'tasks' / str(row['instance_id']) / 'program.py'
                predicted = run / 'pred_programs' / ('pred_' + row['gold_program_name'])
                if not predicted.exists():
                    missing.append(str(predicted.relative_to(ROOT)))
                elif predicted.read_bytes() != saved.read_bytes():
                    mismatches.append(str(predicted.relative_to(ROOT)))
    assert not missing and not mismatches, 'Saved generated programs differ'
    vision_ids = [row['instance_id'] for row in rows if 'score_figure' in
                  (ROOT / 'official-release/benchmark/eval_programs' / row['eval_script_name']).read_text()]
    judge = {'official_model': 'gpt-4o-2024-05-13',
             'openai_key_present': bool(os.environ.get('OPENAI_API_KEY')),
             'service_key_present': bool(os.environ.get('WESTLAKEHPC_API_KEY'))}
    if judge['service_key_present']:
        try:
            with httpx.Client(proxy=os.environ['EGAB_PAPER_PROXY'], trust_env=False, timeout=30) as client:
                response = client.get('http://47.114.62.223/v1/models',
                          headers={'Authorization': 'Bearer ' + os.environ['WESTLAKEHPC_API_KEY']})
                judge['models_http_status'] = response.status_code
                if response.status_code == 200:
                    names = [item['id'] for item in response.json().get('data', [])]
                    judge['official_model_available_on_service'] = judge['official_model'] in names
                    judge['vision_named_models'] = [name for name in names
                        if any(term in name.lower() for term in ['gpt-4o', 'vision', '-vl'])][:12]
        except Exception as error:
            judge['models_error_type'] = type(error).__name__
    report = {'job_id':os.environ['SLURM_JOB_ID'],'host':socket.gethostname(),'gpu_count':0,
              'verified_programs':612,'missing_programs':missing,'mismatched_programs':mismatches,
              'visualization_tasks':vision_ids,'judge':judge,'codebert_model':lang2model['python'],
              'packages':{name:version(name) for name in ['code-bert-score','transformers','torch','openai']},
              'torch_cuda':torch.version.cuda,'captured_at':time.time(),
              'evaluator_sha256':hashlib.sha256((UPSTREAM/'run_eval.py').read_bytes()).hexdigest(),
              'evaluation_entry':'Unmodified original run_eval.compute_scores and config_conda_env',
              'runtime_adaptations':['Separate scoring workspaces and clean cloned eval environments',
                'Anonymous candidate containers, original dataset assets, shared native dependency cache',
                'Fresh output directory per task to prevent stale-output scoring',
                'Unavailable external visualization judge produces pending SR, never a false failure']}
    write(SCORING / 'preflight.json', report)
    print(json.dumps(report),flush=True)


def prepare_codebert():
    """Download the official model once and test the actual metric on CPU."""
    import code_bert_score
    import torch
    torch.set_num_threads(2)
    started = time.monotonic()
    scores = code_bert_score.score(cands=['print(1)'], refs=['print(1)'],
                                  lang='python', sources=['Print one.'], device='cpu')
    result = {'model':'neulab/codebert-python','device':'cpu','score':scores[2].item(),
              'seconds':time.monotonic()-started,'tested':True}
    write(SCORING / 'codebert-preflight.json', result)
    print(json.dumps(result), flush=True)


def prepare_grader_runtime():
    marker=SCORING/'grader-runtime-install.json'
    if marker.exists() and json.loads(marker.read_text())['exit_code']==0:
        return
    env=os.environ.copy()
    env.update(PIP_CACHE_DIR=str(ROOT/'pip-cache'),PIP_FIND_LINKS=str(ROOT/'pip-cache/wheels'))
    args=[sys.executable,'-m','pip','install','--target',str(SCORING/'grader-runtime'),
          'numpy<2.0','pandas<=1.5.3','scipy<1.14.0','matplotlib<3.8.0','scikit-learn','rasterio']
    start=time.monotonic()
    with (SCORING/'grader-runtime-install.log').open('wb') as log:
        result=subprocess.run(args,env=env,stdout=log,stderr=subprocess.STDOUT)
    write(marker,{'exit_code':result.returncode,'seconds':time.monotonic()-start,
                  'packages':args[6:],'generation_controller_modified':False})
    if result.returncode:raise RuntimeError('Trusted grader dependencies failed to install')


def route_process(run, state, cpu_pair, args, **kwargs):
    """Keep candidate execution away from gold, graders, and credentials."""
    assert args[0]=='pipreqs' or args[:4]==['conda','run','-n','sci-agent-eval'], args
    candidate, grader=run/'candidate',run/'grader'
    if args[0]=='pipreqs':
        if (candidate/'program_to_eval').exists():shutil.rmtree(candidate/'program_to_eval')
        shutil.copytree(grader/'program_to_eval',candidate/'program_to_eval')
    elif args[4] in ('pip-compile','pip-sync'):
        for filename in ('requirements.in','eval_requirements.txt'):
            if (grader/filename).exists():shutil.copyfile(grader/filename,candidate/filename)
    state['process_index'] += 1
    folder=run/'tasks'/str(state['row']['instance_id'])/'processes'/f"{state['process_index']:03d}"
    folder.mkdir(parents=True,exist_ok=True)
    write(folder/'command.json',{'args':args,'started_at':time.time()})
    name='sab-score-'+uuid.uuid4().hex[:12]
    command=[os.environ['EGAB_PAPER_DOCKER'],'run','--name',name,'--rm','--pull','never',
             '--cgroups','disabled','--network','host','--cap-drop','ALL',
             '--security-opt','no-new-privileges',
             '-v',str(run/'candidate')+':/work:rw',
             '-v',str(run/'envs')+':'+str(run/'envs')+':rw',
             '-v',str(PREFIX)+':'+str(PREFIX)+':ro',
             '-v',str(ROOT/'official-release/benchmark/datasets')+':/work/benchmark/datasets:ro',
             '-v',str(ROOT/'pip-cache')+':/pip-cache:rw',
             '-v',str(folder)+':/process:rw','-w','/work',
             '-e','PATH='+str(PREFIX/'bin')+':'+str(PREFIX/'envs/sci-agent/bin')+':/usr/local/bin:/usr/bin:/bin',
             '-e','CONDA_ENVS_PATH='+str(run/'envs'),'-e','PYTHONPATH=.',
             '-e','PIP_CACHE_DIR=/pip-cache',
             '-e','HTTP_PROXY='+os.environ['EGAB_PAPER_PROXY'],
             '-e','HTTPS_PROXY='+os.environ['EGAB_PAPER_PROXY']]
    inner=('import os,sys,subprocess,json; os.sched_setaffinity(0,'+repr(cpu_pair)+'); '
           "out=open('/process/stdout.txt','wb'); err=open('/process/stderr.txt','wb'); "
           'r=subprocess.run(sys.argv[1:],stdout=out,stderr=err); out.close(); err.close(); '
           "open('/process/exit.json','w').write(json.dumps({'exit_code':r.returncode})); sys.exit(r.returncode)")
    command += [IMAGE,'python','-c',inner]+args
    start=time.monotonic()
    try:
        with (folder/'transport.log').open('wb') as log:
            result=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,timeout=kwargs.get('timeout'))
    except subprocess.TimeoutExpired:
        subprocess.run([os.environ['EGAB_PAPER_DOCKER'],'rm','-f',name],
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
        write(folder/'runtime.json',{'args':args,'timeout':True,'seconds':time.monotonic()-start})
        raise
    if not (folder/'exit.json').exists():
        raise RuntimeError('Scoring container transport failed: '+str(folder/'transport.log'))
    code=json.loads((folder/'exit.json').read_text())['exit_code']
    if args[0]=='pipreqs' and (candidate/'requirements.in').exists():
        shutil.copyfile(candidate/'requirements.in',grader/'requirements.in')
    elif args[4]=='pip-compile' and (candidate/'eval_requirements.txt').exists():
        shutil.copyfile(candidate/'eval_requirements.txt',grader/'eval_requirements.txt')
    write(folder/'runtime.json',{'args':args,'exit_code':code,'seconds':time.monotonic()-start})
    return subprocess.CompletedProcess(args,code,(folder/'stdout.txt').read_bytes(),
                                       (folder/'stderr.txt').read_bytes())


def worker(arm, repeat, slot):
    # Grader dependencies are separate from the immutable generation controller.
    deadline=time.monotonic()+1200
    marker=SCORING/'grader-runtime-install.json'
    while not marker.exists():
        if time.monotonic()>deadline:raise RuntimeError('Trusted grader dependencies not ready')
        time.sleep(2)
    assert json.loads(marker.read_text())['exit_code']==0, 'Trusted grader dependency installation failed'
    sys.path.insert(0,str(SCORING/'grader-runtime'))
    import torch
    import code_bert_score
    torch.set_num_threads(2)
    cpu_pair=json.loads(os.environ['EGAB_SCORING_CPU_PAIRS'])[slot]
    os.sched_setaffinity(0,cpu_pair)
    # Cache the identical model/tokenizer while retaining code_bert_score.score's
    # source-conditioned formula, default layers, punctuation handling, and API.
    score_module=importlib.import_module('code_bert_score.score')
    score_module.get_model=functools.lru_cache(maxsize=1)(score_module.get_model)
    native_tokenizer=score_module.AutoTokenizer
    score_module.AutoTokenizer=SimpleNamespace(from_pretrained=
        functools.lru_cache(maxsize=1)(native_tokenizer.from_pretrained))
    sys.path.insert(0,str(UPSTREAM))
    import run_eval
    rows=json.loads((ROOT/'annotations.json').read_text())
    run=SCORING/'runs'/arm/str(repeat)
    candidate=run/'candidate';candidate.mkdir(parents=True,exist_ok=True)
    grader=run/'grader';grader.mkdir(exist_ok=True)
    for name in ('benchmark','pred_programs','pred_results','program_to_eval'):
        (candidate/name).mkdir(exist_ok=True)
    (candidate/'benchmark/datasets').mkdir(exist_ok=True)
    (grader/'benchmark').mkdir(exist_ok=True)
    (grader/'pred_programs').mkdir(exist_ok=True)
    # Gold assets are visible to the trusted grader, never mounted into the candidate.
    for name in ('eval_programs','gold_programs','datasets'):
        destination=grader/'benchmark'/name
        if not destination.exists():
            destination.symlink_to(ROOT/'official-release/benchmark'/name,target_is_directory=True)
    for row in rows:
        source=ROOT/'runs'/arm/str(repeat)/'tasks'/str(row['instance_id'])/'program.py'
        for workspace in (candidate,grader):
            destination=workspace/'pred_programs'/('pred_'+row['gold_program_name'])
            if destination.exists():assert destination.read_bytes()==source.read_bytes()
            else:shutil.copyfile(source,destination)
    if not (grader/'pred_results').exists():
        (grader/'pred_results').symlink_to(candidate/'pred_results',target_is_directory=True)
    os.chdir(grader)
    sys.path.insert(0,str(grader))
    state={'process_index':0,'row':None,'judge_pending':False}
    run_eval.subprocess=SimpleNamespace(run=lambda args,**kwargs:route_process(run,state,cpu_pair,args,**kwargs),
                                       TimeoutExpired=subprocess.TimeoutExpired)
    judge_ready=bool(os.environ.get('OPENAI_API_KEY'))
    if not judge_ready:
        def no_judge(*args,**kwargs):
            state['judge_pending']=True
            raise OfficialVisualJudgeUnavailable('Original gpt-4o-2024-05-13 is unavailable; SR pending, not failure')
        def encode_image(path):
            import base64
            return base64.b64encode(Path(path).read_bytes()).decode('utf-8')
        sys.modules['gpt4_visual_judge']=SimpleNamespace(encode_image=encode_image,score_figure=no_judge)
    else:
        import gpt4_visual_judge
        original_visual_judge=gpt4_visual_judge.score_figure
        def checked_visual_judge(*args,**kwargs):
            try:
                return original_visual_judge(*args,**kwargs)
            except Exception:
                state['judge_pending']=True
                raise
        gpt4_visual_judge.score_figure=checked_visual_judge
    original_compute=run_eval.compute_scores
    results_file=run/'evaluation.jsonl'
    existing=[json.loads(line) for line in results_file.read_text().splitlines()] if results_file.exists() else []
    assert [item['instance_id'] for item in existing]==[row['instance_id'] for row in rows[:len(existing)]]
    for row in rows[len(existing):]:
        state.update(row=row,process_index=0,judge_pending=False)
        folder=run/'tasks'/str(row['instance_id']);folder.mkdir(parents=True,exist_ok=True)
        if any((folder/'processes').glob('*')):
            (folder/'processes').rename(folder/('interrupted-processes-'+str(time.time_ns())))
        # Fresh output directory for every re-execution prevents stale outputs.
        shutil.rmtree(candidate/'pred_results');(candidate/'pred_results').mkdir()
        write(run/'progress.json',{'completed':len(existing),'current_id':row['instance_id'],
              'arm':arm,'repeat':repeat,'started_at':time.time()})
        start=time.monotonic()
        try:
            valid,cbs,sr,info=original_compute(row,'benchmark/eval_programs/','pred_programs/','benchmark/gold_programs/')
            if state['judge_pending']:sr=None
            record={'instance_id':row['instance_id'],'arm':arm,'repeat':repeat,
                    'valid_program':valid,'codebert_score':cbs,'success_rate':sr,'log_info':info,
                    'status':'pending_official_visual_judge' if sr is None else 'evaluated',
                    'seconds':time.monotonic()-start}
            output=candidate/row['output_fname']
            if output.is_file():
                saved=folder/row['output_fname'];saved.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(output,saved)
            write(folder/'result.json',record)
            with results_file.open('a') as log:log.write(json.dumps(record,ensure_ascii=False)+'\n')
            existing.append(record)
        except Exception as error:
            write(folder/'infrastructure-error.json',{'type':type(error).__name__,'message':str(error)[:1600]})
            raise
    write(run/'progress.json',{'completed':102,'pending_visual_judge':sum(x['success_rate'] is None for x in existing),
                              'execution_complete':True})


def summarize():
    rows=json.loads((ROOT/'annotations.json').read_text())
    report={'scoring':'Original run_eval.compute_scores and config_conda_env, code-bert-score 0.4.1',
            'captured_at':time.time(),'execution_evaluated':0,'expected':612,'arms':{},
            'official_scoring_complete':False,'paper_cost_available':False}
    for arm in ['without_knowledge','with_knowledge']:
        trials=[];by_id={row['instance_id']:[] for row in rows}
        for repeat in range(3):
            path=SCORING/'runs'/arm/str(repeat)/'evaluation.jsonl'
            values=[json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
            report['execution_evaluated']+=len(values)
            trials.append({'repeat':repeat,'evaluated':len(values),'valid':sum(x['valid_program'] for x in values),
                           'success':sum(x['success_rate']==1 for x in values),
                           'pending_visual_judge':sum(x['success_rate'] is None for x in values)})
            for value in values:by_id[value['instance_id']].append(value)
        complete_tasks=[values for values in by_id.values() if len(values)==3]
        confirmed=sum(any(x['success_rate']==1 for x in values) for values in complete_tasks)
        pending=sum(not any(x['success_rate']==1 for x in values) and any(x['success_rate'] is None for x in values)
                    for values in complete_tasks)
        numeric_ids={row['instance_id'] for row in rows if 'score_figure' not in
                    (ROOT/'official-release/benchmark/eval_programs'/row['eval_script_name']).read_text()}
        numeric_complete=[values for task,values in by_id.items() if task in numeric_ids and len(values)==3]
        report['arms'][arm]={'trials':trials,'best_of_three':{'tasks_complete':len(complete_tasks),
                    'confirmed_success':confirmed,'pending_tasks':pending,
                    'valid':sum(any(x['valid_program'] for x in values) for values in complete_tasks)},
                    'non_visual':{'total_tasks':len(numeric_ids),'tasks_complete':len(numeric_complete),
                    'success':sum(any(x['success_rate']==1 for x in values) for values in numeric_complete)}}
    report['official_scoring_complete']=report['execution_evaluated']==612 and all(
        trial['pending_visual_judge']==0 for arm in report['arms'].values() for trial in arm['trials'])
    write(SCORING/'summary.json',report)
    return report


def supervise():
    os.environ['PATH']=str(PREFIX/'bin')+os.pathsep+os.environ.get('PATH',os.defpath)
    preflight()
    prepare_grader_runtime()
    write(SCORING/'progress.json',{'phase':'codebert_preflight','job_id':os.environ['SLURM_JOB_ID'],'started_at':time.time()})
    prepare_codebert()
    # Fetches are complete before six workers load the same metric model.
    os.environ['HF_HUB_OFFLINE']='1'
    os.environ['TRANSFORMERS_OFFLINE']='1'
    os.environ['EGAB_SCORING_CPU_PAIRS']=json.dumps([sorted(os.sched_getaffinity(0))[i:i+2] for i in range(0,12,2)])
    processes=[];logs=[]
    for slot,(arm,repeat) in enumerate((a,r) for a in ['without_knowledge','with_knowledge'] for r in range(3)):
        run=SCORING/'runs'/arm/str(repeat);(run/'envs').mkdir(parents=True,exist_ok=True)
        env=run/'envs/sci-agent-eval'
        if not ((env/'bin/python').exists() and (env/'conda-meta/history').exists()):
            if env.exists():
                env.rename(env.with_name('incomplete-sci-agent-eval-'+str(time.time_ns())))
            with (run/'clone.log').open('wb') as log:
                result=subprocess.run([str(PREFIX/'bin/conda'),'create','-y','--prefix',str(env),
                        '--clone',str(PREFIX/'envs/sci-agent-eval')],stdout=log,stderr=subprocess.STDOUT)
            if result.returncode:raise RuntimeError('Clone failed: '+str(run/'clone.log'))
        log=(run/'worker.log').open('ab');logs.append(log)
        processes.append(subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'worker',
                '--arm',arm,'--repeat',str(repeat),'--slot',str(slot)],stdout=log,stderr=subprocess.STDOUT))
    write(SCORING/'progress.json',{'phase':'running','job_id':os.environ['SLURM_JOB_ID'],
          'workers':[p.pid for p in processes],'gpu_count':0,'started_at':time.time()})
    while any(p.poll() is None for p in processes):
        summarize()
        time.sleep(20)
    for log in logs:log.close()
    report=summarize();codes=[p.returncode for p in processes]
    write(SCORING/'execution-complete.json',{'exit_codes':codes,'execution_evaluated':report['execution_evaluated'],
          'execution_complete':report['execution_evaluated']==612 and not any(codes),
          'official_scoring_complete':report['official_scoring_complete']})
    if any(codes):raise SystemExit(1)


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['preflight','supervise','worker','summarize'])
    parser.add_argument('--arm',choices=['without_knowledge','with_knowledge'])
    parser.add_argument('--repeat',type=int)
    parser.add_argument('--slot',type=int)
    args=parser.parse_args()
    assert os.environ.get('SLURM_JOB_ID') and socket.gethostname().split('.')[0]=='nv-h100-022'
    if args.mode=='preflight':
        preflight()
    elif args.mode=='worker':
        worker(args.arm,args.repeat,args.slot)
    elif args.mode=='summarize':
        print(json.dumps(summarize()),flush=True)
    else:
        supervise()
