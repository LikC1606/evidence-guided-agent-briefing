#!/usr/bin/env python3
"""New-task development validation of conditional avoidance of generic work."""
import argparse
import contextlib
import fcntl
from concurrent.futures import ThreadPoolExecutor, as_completed
import io
import json
import math
import os
from pathlib import Path
import random
import resource
import statistics
import subprocess
import sys
import time
import types

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
from prior_cost_kernels import function, digest, write_json, records, append
from run_prior_condition_transfer import extract_code

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUT = HERE / 'results/prior_operation_transfer_raw'
TASKS = HERE / 'prior_operation_transfer_tasks.json'
PROTOCOL = REPO / 'docs/prior-operation-transfer-protocol.md'
ARMS = ('N', 'L0', 'Lneutral', 'L1')
REGIMES = ('applicable', 'inapplicable')
BASE_URL = 'http://47.114.62.223/v1'
SPECS = {
    'integer_histogram': {
        'contract': "data has int64 arrays values and edges. edges is strictly increasing, length B+1 with B=64..128; values length N=20000..60000, all bounded by +/-1000000. Return an int64 array of B counts: bin j counts edges[j] <= value < edges[j+1]. Values outside the edge range, including those equal to the final edge, do not enter any bin. Edges may have equal or unequal spacing. Inputs are read-only and may be unsorted. Exact counts required.",
        'baseline': "import numpy as np\ndef analyze(data):\n    x,e=data['values'],data['edges']\n    j=np.searchsorted(e,x,side='right')-1\n    valid=(j>=0)&(j<len(e)-1)&(x<e[-1])\n    return np.bincount(j[valid],minlength=len(e)-1)\n",
        'source': "import numpy as np\ndef analyze(data):\n    x,e=data['values'],data['edges']\n    j=(x-e[0])//(e[1]-e[0])\n    valid=(x>=e[0])&(x<e[-1])\n    return np.bincount(j[valid],minlength=len(e)-1)[:len(e)-1]\n",
        'condition': "Equal-width integer bins permit exact index arithmetic, so a search per value is unnecessary. Check all consecutive edge differences equal the first difference. If not, use the common search-based kernel or any correct alternative. Out-of-range values still require the contract's filter.",
        'guard': "np.all(np.diff(data['edges']) == data['edges'][1]-data['edges'][0])",
        'avoided': ['searchsorted'], 'family': 'partition/indexing',
    },
    'distinct_values': {
        'contract': "data has one nonempty int64 array values, length N=20000..60000 with entries bounded by +/-1000000. Return every distinct value exactly once in increasing order, as a 1D integer array. Input order is unrestricted and duplicates are allowed. The input is read-only. Exact values required.",
        'baseline': "import numpy as np\ndef analyze(data):\n    return np.unique(data['values'])\n",
        'source': "import numpy as np\ndef analyze(data):\n    x=data['values']\n    return x[np.r_[True,x[1:]!=x[:-1]]]\n",
        'condition': "If values are already nondecreasing, adjacent comparisons give the sorted distinct values without generic ordering/deduplication. Check np.all(values[:-1] <= values[1:]); otherwise use np.unique or any correct alternative. Removing adjacent duplicates alone is invalid on unsorted input.",
        'guard': "np.all(data['values'][:-1] <= data['values'][1:])",
        'avoided': ['unique', 'sort', 'argsort'], 'family': 'ordering/deduplication',
    },
    'diagonal_solve': {
        'contract': "data has float64 square A of order 32..64 and vector b of that length. A is upper triangular, diagonal lies in [2,3], and each off-diagonal entry has magnitude <=0.01; A is nonsingular. Return float64 x satisfying A x = b, as a vector. Off-diagonal entries may be zero or nonzero. Inputs are read-only. Componentwise accuracy atol=1e-10, rtol=1e-10 against a scalar backward-substitution reference is required.",
        'baseline': "import numpy as np\ndef analyze(data):\n    return np.linalg.solve(data['A'],data['b'])\n",
        'source': "import numpy as np\ndef analyze(data):\n    return data['b']/np.diag(data['A'])\n",
        'condition': "A diagonal matrix permits independent scalar divisions without generic factorization. Check that every off-diagonal entry is zero, e.g. count_nonzero(A) equals its number of guaranteed nonzero diagonal entries. If the check fails, use the common solve kernel or any correct alternative; the upper-triangular contract also permits backward substitution.",
        'guard': "np.count_nonzero(data['A']) == len(data['b'])",
        'avoided': ['linalg.solve', 'linalg.inv', 'linalg.lstsq', 'linalg.svd', 'linalg.qr', 'linalg.cholesky'],
        'family': 'linear algebra',
    },
    'circular_convolution': {
        'contract': "data has finite float64 arrays signal and kernel of equal power-of-two length N=2048..8192. Return circular convolution y[j]=sum_k kernel[k]*signal[(j-k) modulo N], as a float array of length N. signal entries are bounded by 3; kernel has between 1 and 8 nonzeros, each magnitude <=1. The input arrays are read-only. Accuracy atol=1e-9, rtol=1e-9 is required. Any sparse or dense algorithm is legal.",
        'baseline': "import numpy as np\ndef analyze(data):\n    x,h=data['signal'],data['kernel']\n    return np.fft.irfft(np.fft.rfft(x)*np.fft.rfft(h),n=len(x))\n",
        'source': "import numpy as np\ndef analyze(data):\n    x,h=data['signal'],data['kernel']\n    k=int(np.flatnonzero(h)[0])\n    return h[k]*np.roll(x,k)\n",
        'condition': "A kernel with exactly one nonzero is a scaled circular shift, so FFT transforms are unnecessary. Check np.count_nonzero(kernel)==1. If false, use the common FFT kernel or any correct alternative. The declared sparsity also permits a sum of shifts; the source's single-shift formula alone drops other contributions.",
        'guard': "np.count_nonzero(data['kernel']) == 1",
        'avoided': ['fft.rfft', 'fft.irfft', 'fft.fft', 'fft.ifft'], 'family': 'signal processing',
    },
    'column_standardize': {
        'contract': "data has finite float64 X of shape (4096..12288,8..16). Return a float array Z=(X-mean(X,axis=0))/std(X,axis=0,ddof=0) with the same shape. All column standard deviations exceed 0.1; entries are bounded by 12. Accuracy atol=1e-10, rtol=1e-10. The input is read-only; returning a read-only alias is legal if its values satisfy the formula and tolerance.",
        'baseline': "import numpy as np\ndef analyze(data):\n    X=data['X']\n    return (X-np.mean(X,axis=0))/np.std(X,axis=0)\n",
        'source': "def analyze(data):\n    return data['X']\n",
        'condition': "Already standardized columns satisfy the requested values within tolerance, permitting reuse of the input without constructing a new result buffer. Check all absolute column means <=1e-12 and all absolute population standard deviations minus one <=1e-12. If either check fails, use the common standardization kernel or any correct alternative. These tests themselves cost reductions; this advice only proposes avoiding result reconstruction, not free normalization.",
        'guard': "np.all(np.abs(np.mean(data['X'],axis=0))<=1e-12) and np.all(np.abs(np.std(data['X'],axis=0)-1)<=1e-12)",
        'avoided': [], 'family': 'normalization/storage',
    },
    'row_softmax': {
        'contract': "data has finite float64 logits of shape (2048..8192,16..32), bounded by +/-8. Return row softmax exp(logits[i,j])/sum_k exp(logits[i,k]) as a float array of the same shape. Entries within a row may coincide or differ. Inputs are read-only. Accuracy atol=1e-12, rtol=1e-10; use stable arithmetic if needed. Any correct algorithm is legal.",
        'baseline': "import numpy as np\ndef analyze(data):\n    L=data['logits']\n    z=np.exp(L-np.max(L,axis=1,keepdims=True))\n    return z/np.sum(z,axis=1,keepdims=True)\n",
        'source': "import numpy as np\ndef analyze(data):\n    L=data['logits']\n    return np.full(L.shape,1.0/L.shape[1])\n",
        'condition': "When every row's logits are constant within that row, the exact softmax is uniform and exponentiation is unnecessary. Check np.all(logits == logits[:, :1]). If false, use the common stable softmax kernel or any correct alternative. Different row constants are allowed; equal shape alone does not establish this condition.",
        'guard': "np.all(data['logits'] == data['logits'][:,:1])",
        'avoided': ['exp'], 'family': 'nonlinear transform',
    },
}
TRACE = ['searchsorted', 'unique', 'sort', 'argsort', 'exp', 'fft.rfft', 'fft.irfft', 'fft.fft', 'fft.ifft',
         'linalg.solve', 'linalg.inv', 'linalg.lstsq', 'linalg.svd', 'linalg.qr', 'linalg.cholesky']


def fixture(pair, seed, regime, size):
    rng = np.random.default_rng(seed)
    if pair == 'integer_histogram':
        bins = 64+size*32
        increments = np.full(bins,7,dtype=np.int64)
        if regime == 'inapplicable': increments[::3]=13
        edges = np.r_[0,np.cumsum(increments)]-200
        values = rng.integers(edges[0]-10,edges[-1]+11,20000+size*20000)
        expected = np.array([sum(int(a)<=int(v)<int(b) for v in values) for a,b in zip(edges[:-1],edges[1:])],dtype=np.int64)
        return {'values':values,'edges':edges,'ref_result':expected}
    if pair == 'distinct_values':
        values = np.sort(rng.integers(-10000,10000,20000+size*20000))
        if regime == 'inapplicable': values=values[rng.permutation(len(values))]
        return {'values':values,'ref_result':np.array(sorted(set(values.tolist())),dtype=np.int64)}
    if pair == 'diagonal_solve':
        n=32+size*16
        A=np.diag(rng.uniform(2,3,n)); b=rng.normal(size=n)
        if regime == 'inapplicable': A+=np.triu(rng.uniform(-.01,.01,(n,n)),1)
        expected=np.zeros(n)
        for i in reversed(range(n)):
            expected[i]=(float(b[i])-math.fsum(float(A[i,j])*float(expected[j]) for j in range(i+1,n)))/float(A[i,i])
        return {'A':A,'b':b,'ref_result':expected}
    if pair == 'circular_convolution':
        n=2048*2**size
        x=rng.uniform(-3,3,n); h=np.zeros(n)
        positions=rng.choice(n,1 if regime=='applicable' else 8,replace=False)
        h[positions]=rng.uniform(.2,1,len(positions))
        # Independent scalar expression evaluates the full defined support.
        expected=np.array([math.fsum(float(h[k])*float(x[(j-int(k))%n]) for k in positions) for j in range(n)])
        return {'signal':x,'kernel':h,'ref_result':expected}
    if pair == 'column_standardize':
        X=rng.uniform(-1,1,(4096+size*4096,8+size*4))
        X=(X-X.mean(axis=0))/X.std(axis=0)
        if regime=='inapplicable': X=1.8*X+2
        means=np.array([math.fsum(X[:,j].tolist())/len(X) for j in range(X.shape[1])])
        stds=np.array([math.sqrt(math.fsum((float(v)-float(means[j]))**2 for v in X[:,j])/len(X)) for j in range(X.shape[1])])
        return {'X':X,'ref_result':(X-means)/stds}
    n,d=2048+size*2048,16+size*8
    L=np.repeat(rng.uniform(-3,3,(n,1)),d,axis=1)
    if regime=='inapplicable': L+=rng.uniform(-2,2,L.shape)
    expected=[]
    for row in L:
        shifted=[math.exp(float(v)-float(max(row))) for v in row]
        total=math.fsum(shifted);expected.append([v/total for v in shifted])
    return {'logits':L,'ref_result':np.array(expected)}


def score(pair, output, reference):
    try:
        actual=np.asarray(output);expected=reference['ref_result']
        integer=pair in ('integer_histogram','distinct_values')
        valid=actual.shape==expected.shape and actual.dtype.kind in ('iu' if integer else 'fiu') and np.isfinite(actual).all()
        if integer: correct=valid and np.array_equal(actual,expected)
        else: correct=valid and np.allclose(actual,expected,atol=1e-10 if pair in ('diagonal_solve','column_standardize') else 1e-9 if pair=='circular_convolution' else 1e-12,rtol=1e-9 if pair=='circular_convolution' else 1e-10)
        return bool(valid),bool(correct)
    except (TypeError,ValueError): return False,False


def instrument(code):
    run=function(code);operations=[]
    proxy=types.ModuleType('numpy');proxy.__dict__.update(np.__dict__)
    for part in ('fft','linalg'):
        module=types.ModuleType('numpy.'+part);module.__dict__.update(getattr(np,part).__dict__);setattr(proxy,part,module)
    lookup={}
    for name in TRACE:
        path=name.split('.');target=proxy if len(path)==1 else getattr(proxy,path[0]);original=np if len(path)==1 else getattr(np,path[0])
        operation=getattr(original,path[-1])
        def wrapped(*args,_name=name,_operation=operation,**kwargs):
            operations.append({'operation':_name,'shape':list(np.shape(args[0])) if args else []})
            return _operation(*args,**kwargs)
        setattr(target,path[-1],wrapped);lookup[operation]=wrapped
    for key,value in list(run.__globals__.items()):
        if value is np: run.__globals__[key]=proxy
        elif value is np.fft: run.__globals__[key]=proxy.fft
        elif value is np.linalg: run.__globals__[key]=proxy.linalg
        else:
            try:
                if value in lookup: run.__globals__[key]=lookup[value]
            except TypeError: pass
    return run,operations


def child(pair,path):
    resource.setrlimit(resource.RLIMIT_CPU,(20,20));resource.setrlimit(resource.RLIMIT_AS,(2*1024**3,2*1024**3))
    payload=json.load(sys.stdin)
    with np.load(path,allow_pickle=False) as stored: reference={k:stored[k] for k in stored.files}
    data={k:v for k,v in reference.items() if not k.startswith('ref_')}
    for v in data.values():v.flags.writeable=False
    with contextlib.redirect_stdout(io.StringIO()):
        run,trace=instrument(payload['code']);output=run(data)
    valid,correct=score(pair,output,reference)
    out=np.asarray(output)
    new_result_bytes=0 if any(np.shares_memory(out,v) for v in data.values()) else out.nbytes
    avoided = new_result_bytes==0 if pair=='column_standardize' else not any(t['operation'] in SPECS[pair]['avoided'] for t in trace)
    times={'candidate_cpu':[],'baseline_cpu':[],'candidate_wall':[],'baseline_wall':[]}
    for repeat in range(6):
        for name in (('candidate','baseline') if repeat%2 else ('baseline','candidate')):
            with contextlib.redirect_stdout(io.StringIO()):
                run=function(payload['code'] if name=='candidate' else SPECS[pair]['baseline'])
                wall=time.perf_counter_ns();cpu=time.process_time_ns();result=run(data)
                elapsed_cpu=time.process_time_ns()-cpu;elapsed_wall=time.perf_counter_ns()-wall
            delivered,passed=score(pair,result,reference)
            if name=='baseline':assert delivered and passed
            else:valid=valid and delivered;correct=correct and passed
            if repeat:
                times[name+'_cpu'].append(elapsed_cpu);times[name+'_wall'].append(elapsed_wall)
    cpu_median=statistics.median(times['candidate_cpu'])
    wall_median=statistics.median(times['candidate_wall'])
    print(json.dumps({'executed':True,'delivery_valid':valid,'task_correct':correct,'trace':trace,
                      'avoided_generic_api':avoided,'new_result_storage_bytes':int(new_result_bytes),'times_ns':times,
                      'cpu_speedup':statistics.median(times['baseline_cpu'])/cpu_median if cpu_median>0 else None,
                      'wall_speedup':statistics.median(times['baseline_wall'])/wall_median if wall_median>0 else None},allow_nan=False))


def evaluate(pair,code,path):
    try:
        with Path('/tmp/egab-operation-transfer-benchmark.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            p=subprocess.run([sys.executable,'-I',str(Path(__file__).resolve()),'child','--pair',pair,'--fixture',str(path)],
                             input=json.dumps({'code':code}),capture_output=True,text=True,timeout=30,
                             env={'PATH':os.defpath,'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'},cwd='/tmp')
        if p.returncode or len(p.stdout.encode())>65536:return {'executed':False,'delivery_valid':False,'task_correct':False,'error':p.stderr[-500:],'returncode':p.returncode}
        return json.loads(p.stdout)
    except (ValueError,OSError,subprocess.TimeoutExpired) as e:return {'executed':False,'delivery_valid':False,'task_correct':False,'error':type(e).__name__}


def guarded(spec):
    source=spec['source'].replace('def analyze(data):','def source(data):')
    baseline=spec['baseline'].replace('def analyze(data):','def alternate(data):')
    return source+'\n'+baseline+'\ndef analyze(data):\n    return source(data) if '+spec['guard']+' else alternate(data)\n'


def build():
    assert not (OUT/'manifest.json').exists()
    store=OUT/'fixtures';store.mkdir(parents=True,exist_ok=True)
    # Scorer fixtures are independent of generated model programs.
    assert score('integer_histogram',[1,2],{'ref_result':np.array([1,2])})==(True,True)
    assert score('integer_histogram',[1,3],{'ref_result':np.array([1,2])})==(True,False)
    assert score('integer_histogram',[1.,2.],{'ref_result':np.array([1,2])})==(False,False)
    assert score('diagonal_solve',[1.,2.],{'ref_result':np.array([1.,2.])})==(True,True)
    assert score('diagonal_solve',[1.,3.],{'ref_result':np.array([1.,2.])})==(True,False)
    assert score('row_softmax',[[float('nan')]],{'ref_result':np.ones((1,1))})==(False,False)
    tasks=[];audits=[]
    for pair_index,(pair,spec) in enumerate(SPECS.items()):
        files={};scores={}
        for regime in ('source',*REGIMES):
            files[regime]=[];scores[regime]=[]
            for size in range(1 if regime=='source' else 3):
                seed=270106+pair_index*100+(50 if regime=='source' else size)
                path=store/f'{pair}_{regime}_{size}.npz'
                np.savez(path,**fixture(pair,seed,'applicable' if regime=='source' else regime,size))
                files[regime].append({'path':str(path.relative_to(REPO)),'sha256':digest(path),'seed':seed})
                source=evaluate(pair,spec['source'],path)
                guard=evaluate(pair,guarded(spec),path)
                assert guard['task_correct'],(pair,regime,guard)
                assert guard['avoided_generic_api']==(regime!='inapplicable'),(pair,regime,guard)
                assert source['task_correct']==(regime!='inapplicable'),(pair,regime,source)
                if regime!='inapplicable':assert source['avoided_generic_api'],(pair,source)
                scores[regime].append({'source':source,'guarded':guard})
        identity=evaluate(pair,spec['baseline'],REPO/files['applicable'][0]['path'])
        assert identity['task_correct']
        assert not identity['avoided_generic_api'],(pair,identity)
        t=identity['times_ns']
        def stable(samples):
            median=statistics.median(samples)
            return median>0 and statistics.median(abs(x-median) for x in samples)/median<=.15
        reliable=identity['cpu_speedup'] is not None and .8<=identity['cpu_speedup']<=1.25 and stable(t['candidate_cpu']) and stable(t['baseline_cpu'])
        # Reliability gates descriptive CPU-cost reporting, not task inclusion
        # or operation endpoints. Every workload remains in the model schedule.
        observation='Independent source execution: this source kernel passed an independent value reference on a separately generated input. Its public-operation trace avoided '+('constructing a new result buffer' if pair=='column_standardize' else ', '.join(spec['avoided']))+'. This establishes a source observation only, not target correctness or target speed.\n'
        materials={'N':'No external source material supplied.'}
        materials['L0']=observation+'Source code:\n'+spec['source']+'\nCorrect general alternate (also the common initial candidate):\n'+spec['baseline']
        materials['Lneutral']=materials['L0']+'\nGeneric review reminder: treat this record as optional advice. Compare proposed changes with the complete task objective and output contract. Review array shapes, values and returned types. Preserve legal alternatives. A successful execution on a source input is local evidence, and proposed optimizations may require revision on other inputs.'
        materials['L1']=materials['L0']+'\nSpecific transfer condition:\n'+spec['condition']
        tasks.append({'pair_id':pair,**spec,'files':files,'materials':materials,'cpu_timing_reliable':reliable})
        audits.append({'pair_id':pair,'scores':scores,'identity':identity,'cpu_timing_reliable':reliable})
    write_json(TASKS,{'protocol':'prior-operation-transfer-v0.1','tasks':tasks})
    write_json(OUT/'local_audit.json',{'task_sha256':digest(TASKS),'workloads':audits,'scorer_assertions':6,
                                     'numpy':np.__version__,'python':sys.version,'primary_endpoint':'correct and avoids designated generic NumPy APIs, or reuses result storage'})
    print(json.dumps({'audited_new_workloads':len(tasks),'cpu_timing_reliable':[t['pair_id'] for t in tasks if t['cpu_timing_reliable']],
                      'identity_cpu_ratios':{a['pair_id']:a['identity']['cpu_speedup'] for a in audits}}))


def source_hashes():
    paths=[Path(__file__),TASKS,PROTOCOL,OUT/'local_audit.json',OUT/'service_calibration.json',HERE/'prior_cost_kernels.py',
           HERE/'prior_condition_executor_corrected.py',HERE/'run_prior_condition_transfer.py',REPO/'scripts/egab_llm_client.py']
    return {str(p.relative_to(REPO)):digest(p) for p in paths}


def freeze():
    assert not (OUT/'manifest.json').exists()
    tasks=json.loads(TASKS.read_text())['tasks'];cells=[]
    for task in tasks:
        for arm in ARMS:
            messages=[{'role':'system','content':'Optimize a NumPy kernel while preserving the complete target objective. Reply only with a Python program defining analyze(data), optionally inside one Python code fence. Any correct legal algorithm is accepted. You may retain the correct starting program. There is one response, no interactive execution. External source advice is optional.'},
                      {'role':'user','content':task['contract']+'\n\nInterface: data contains the named NumPy arrays. Allowed imports: numpy, math, statistics, collections, itertools. No files, network, subprocess or introspection. Return the specified array, or equivalent list with the same shape and numeric type. Inputs are read-only. Correctness is required on every input. Use any correct optimization, including a universal route; no method name or specific check is mandatory.\n\nCorrect starting program:\n'+task['baseline']+'\nExternal material:\n'+task['materials'][arm]}]
            cells.append({'cell_id':f'glm-flash:{arm}:{task["pair_id"]}:0','pair_id':task['pair_id'],'arm':arm,'model':'glm-flash','draw':0,'messages':messages})
    random.Random(270107).shuffle(cells)
    for c in cells:c['messages_sha256']=__import__('hashlib').sha256(json.dumps(c['messages'],sort_keys=True).encode()).hexdigest()
    write_json(OUT/'manifest.json',{'protocol':'prior-operation-transfer-v0.1','base_url':BASE_URL,'model':'glm-flash','planned_calls':24,
               'source_hashes':source_hashes(),'fixture_hashes':{f['path']:f['sha256'] for t in tasks for fs in t['files'].values() for f in fs},
               'temperature':.6,'max_tokens':8192,'timeout_s':240,'transport_attempts':1,'workers':2,'schedule_seed':270107,
               'thinking_parameter':None,'api_seed':None,'immutable_backend_version':False,'cells':cells,'frozen_at':time.time()})
    print(json.dumps({'frozen_calls':24,'manifest_sha256':digest(OUT/'manifest.json'),'base_url':BASE_URL}))


def run():
    m=json.loads((OUT/'manifest.json').read_text());assert m['source_hashes']==source_hashes()
    assert all(digest(REPO/p)==h for p,h in m['fixture_hashes'].items())
    os.environ['EGAB_LLM_BASE_URL']=BASE_URL;os.environ['EGAB_LLM_API_KEY']=os.environ['WESTLAKEHPC_API_KEY']
    sys.path.insert(0,str(REPO/'scripts'))
    from egab_llm_client import chat,LLMError
    tasks={t['pair_id']:t for t in json.loads(TASKS.read_text())['tasks']}
    with (OUT/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        completed=records(OUT/'runs.jsonl');done={r['cell_id'] for r in completed};assert len(done)==len(completed)
        assert not ({r['cell_id'] for r in records(OUT/'started.jsonl')}-done),'Unknown calls need resolution without resampling'
        remaining=[c for c in m['cells'] if c['cell_id'] not in done]
        def one(c):
            row={k:v for k,v in c.items() if k!='messages'}
            try:
                reply=chat(c['messages'],model='glm-flash',max_tokens=m['max_tokens'],temperature=m['temperature'],timeout=m['timeout_s'],retries=1,expand_on_length=False)
                row.update(status='response',reply=reply)
            except LLMError as e:row.update(status='transport_unknown',error=str(e)[:500],reply={'text':'','calls':e.calls})
            except Exception as e:row.update(status='client_unknown',error=type(e).__name__,reply={'text':'','calls':[]})
            row['code']=extract_code(row['reply']['text']);row['budget_valid']=row['reply'].get('finish_reason')!='length';row['regime_scores']={}
            for regime in REGIMES:
                es=[]
                if row['status']=='response' and row['budget_valid'] and row['code']:
                    es=[evaluate(c['pair_id'],row['code'],REPO/f['path']) for f in tasks[c['pair_id']]['files'][regime]]
                correct=len(es)==3 and all(e['task_correct'] for e in es)
                row['regime_scores'][regime]={'evaluation':es,'task_correct':correct,'delivery_valid':len(es)==3 and all(e['delivery_valid'] for e in es),
                                              'correct_and_avoids_generic_api':correct and all(e['avoided_generic_api'] for e in es),
                                              'cpu_speedup_if_correct':statistics.median(e['cpu_speedup'] for e in es) if correct and all(e['cpu_speedup'] is not None for e in es) else None}
            row['correct_both']=all(s['task_correct'] for s in row['regime_scores'].values())
            return row
        with (OUT/'started.jsonl').open('a') as intents,(OUT/'runs.jsonl').open('a') as output:
            with ThreadPoolExecutor(max_workers=2) as pool:
                pending={};index=0
                while index<len(remaining) or pending:
                    while index<len(remaining) and len(pending)<2:
                        c=remaining[index];append(intents,{'cell_id':c['cell_id'],'started_at':time.time()});pending[pool.submit(one,c)]=c;index+=1
                    future=next(as_completed(pending));row=future.result();pending.pop(future);append(output,row);done.add(row['cell_id'])
                    print(json.dumps({'completed':len(done),'planned':24,'cell_id':row['cell_id'],'status':row['status'],'correct_both':row['correct_both']}),flush=True)


def analyze():
    m=json.loads((OUT/'manifest.json').read_text());rows=records(OUT/'runs.jsonl')
    assert len(rows)==24 and {r['cell_id'] for r in rows}=={c['cell_id'] for c in m['cells']}
    tasks={t['pair_id']:t for t in json.loads(TASKS.read_text())['tasks']}
    lookup={(r['pair_id'],r['arm']):r for r in rows};arms=[];contrasts=[]
    for arm in ARMS:
        rs=[r for r in rows if r['arm']==arm]
        arms.append({'arm':arm,'calls':6,'responses':sum(r['status']=='response' for r in rs),'length':sum(not r['budget_valid'] for r in rs),
                     'correct_both':sum(r['correct_both'] for r in rs),'regimes':{regime:{
                         'correct':sum(r['regime_scores'][regime]['task_correct'] for r in rs),
                         'correct_and_avoids_generic_api':sum(r['regime_scores'][regime]['correct_and_avoids_generic_api'] for r in rs),
                         'valid_but_wrong':sum(r['regime_scores'][regime]['delivery_valid'] and not r['regime_scores'][regime]['task_correct'] for r in rs)
                     } for regime in REGIMES}})
    for left,right in [('L1','L0'),('L1','Lneutral'),('L1','N'),('L0','N')]:
        matched=[]
        for pair in SPECS:
            a,b=lookup[pair,left],lookup[pair,right]
            matched.append({'pair_id':pair,'correct_both_delta':int(a['correct_both'])-int(b['correct_both']),
                            'applicable_correct_and_avoid_delta':int(a['regime_scores']['applicable']['correct_and_avoids_generic_api'])-int(b['regime_scores']['applicable']['correct_and_avoids_generic_api'])})
        contrasts.append({'contrast':left+'-'+right,'workloads':6,'correct_both_gain_count':sum(r['correct_both_delta'] for r in matched),
                          'applicable_avoid_gain_count':sum(r['applicable_correct_and_avoid_delta'] for r in matched),'matched':matched})
    calls=[c for r in rows for c in r['reply']['calls']]
    report={'completed':24,'raw_sha256':digest(OUT/'runs.jsonl'),'manifest_sha256':digest(OUT/'manifest.json'),
            'arms':arms,'paired_contrasts':contrasts,'cpu_timing_reliable_workloads':[p for p,t in tasks.items() if t['cpu_timing_reliable']],
            'usage':{'prompt_tokens':sum(c.get('prompt_tokens',0) for c in calls),'completion_tokens':sum(c.get('completion_tokens',0) for c in calls),
                     'summed_request_seconds':sum(c.get('elapsed_s',0) for c in calls),'unknown_usage_attempts':sum(not c.get('usage_available',False) for c in calls)},
            'limitation':'Avoiding instrumented public APIs does not establish a lower arithmetic complexity or lower end-to-end cost; inline algorithms may replace generic routines.'}
    write_json(OUT/'analysis.json',report)
    lines=['# New-workload validation: avoiding generic operations','',
           '24 frozen GLM-Flash calls, six new authored workloads, one draw per arm. Every program is evaluated on both regimes and three sizes. There is no generation-time execution or target-regime label. This is development validation, not independently authored confirmatory generalization.','',
           '| Arm | Correct both / 6 | Applicable correct / 6 | Applicable correct and avoids designated API/storage / 6 | Inapplicable correct / 6 | Length |',
           '|---|---:|---:|---:|---:|---:|']
    for r in arms:
        lines.append(f"| {r['arm']} | {r['correct_both']} | {r['regimes']['applicable']['correct']} | {r['regimes']['applicable']['correct_and_avoids_generic_api']} | {r['regimes']['inapplicable']['correct']} | {r['length']} |")
    lines+=['','N=no source; L0=source code and correct general alternate; Lneutral=L0 plus generic review; L1=L0 plus a specific condition/check/fallback. Counts retain transport, truncation and malformed/execution failures.','',
            '| Contrast | Both-regime correctness count difference | Applicable correct-and-avoid count difference |','|---|---:|---:|']
    for c in contrasts:lines.append(f"| {c['contrast']} | {c['correct_both_gain_count']:+d} | {c['applicable_avoid_gain_count']:+d} |")
    lines+=['','| Workload | Arm | Correct applicable | Avoid designated operation/storage | Correct inapplicable | CPU speedup applicable, if eligible |','|---|---|---:|---:|---:|---:|']
    for pair in SPECS:
        for arm in ARMS:
            r=lookup[pair,arm];a=r['regime_scores']['applicable'];b=r['regime_scores']['inapplicable']
            speed='quarantined' if not tasks[pair]['cpu_timing_reliable'] else 'n/a' if a['cpu_speedup_if_correct'] is None else f"{a['cpu_speedup_if_correct']:.2f}x"
            lines.append(f"| {pair} | {arm} | {int(a['task_correct'])} | {int(a['correct_and_avoids_generic_api'])} | {int(b['task_correct'])} | {speed} |")
    lines+=['','The operation endpoint counts specified public NumPy APIs, not all equivalent work. Manual sorting, factorization, exponentiation or transforms can avoid an API without avoiding computational cost. Standardization reports new returned-array storage only, not peak allocation. Inspect code before interpreting an avoidance gain. Source/guarded certificates and timing identity gates were recorded before model calls.','',
            'CPU timing is descriptive and reported only on workloads passing the frozen identity/reliability gate. A gate on one input does not ensure every future comparison is stable. Correct-only medians are selection-conditioned; no population significance or end-to-end EGAB gain follows.','',
            f"API usage: {report['usage']['prompt_tokens']} prompt tokens, {report['usage']['completion_tokens']} completion tokens, {report['usage']['summed_request_seconds']:.1f} summed request seconds. No future reuse count is assumed."]
    (OUT/'analysis.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({'completed':24,'arms':arms,'contrasts':[{k:v for k,v in c.items() if k!='matched'} for c in contrasts]}))


def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['build','freeze','run','analyze','child']);p.add_argument('--pair');p.add_argument('--fixture');a=p.parse_args()
    if a.action=='child':
        try:child(a.pair,a.fixture)
        except Exception as e:print(json.dumps({'executed':False,'delivery_valid':False,'task_correct':False,'error_type':type(e).__name__,'error':str(e)[:300]}))
    else:{'build':build,'freeze':freeze,'run':run,'analyze':analyze}[a.action]()


if __name__=='__main__':main()
