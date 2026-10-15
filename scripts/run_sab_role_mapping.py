#!/usr/bin/env python3
"""Twelve-task fresh comparison of API facts, task repetition, and role mapping."""
import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time
import uuid

import tiktoken
import run_sab_task_coverage as coverage

sab, native = coverage.sab, coverage.native
BASE = coverage.OUT
OUT = sab.ROOT / 'execution/role-mapping'
AUDITOR = Path(__file__).with_name('audit_sab_role_mapping.py')
IDS = sorted(coverage.REQUESTED)
ARMS = ['api_only', 'api_task_echo', 'api_role_map']
REPEATS = 2
WORKERS = 6
CPU_PAIRS = [[84 + 2 * i, 85 + 2 * i] for i in range(WORKERS)]
SCIENTIFIC_IDS = [18, 22, 29, 35, 37, 40, 45, 90]

# Human interpretations of the original task, visible schemas, and common API
# corpus. These tasks were previously explored: this is not a held-out test.
CARDS = {
    5: """Training target: Signal-inhibition is the measured activity used to form binary training labels; it is not an input predictor. The task asks you to choose a threshold, but does not supply a unique numerical threshold. Training features and test features must have the same meaning and order. The index field identifies chemicals rather than measuring activity. Map the labeled training examples to RandomForestClassifier.fit(X, y), and map test examples to predictions from that fitted classifier. predict_proba returns probabilities in classes_ order, so identify which class represents inhibition before selecting a column. Keep test identifiers associated with their own predictions.""",
    16: """Candidate role: hits.csv contains the compounds whose SMILES may be retained. Reference role: train.csv contains activity-labeled compounds; ACTIVITY distinguishes the activity classes. The task specifies similarity to active compounds, so the reference set is the active class within train.csv. Each candidate must satisfy both absence of PAINS/Brenk matches and maximum similarity below 0.5. Map candidate SMILES to RDKit molecules for catalog checking. Map candidate and active-reference molecules to comparable fingerprints for Tanimoto comparisons. The maximum is taken over the active-reference pool for each candidate. The task does not specify fingerprint radius or length. The saved SMILES belong to retained candidates.""",
    18: """The chemical structure is the predictor source and vDILIConcern is the supervised target. The task explicitly maps most/less concern to DILI and no concern/sider_inactive to NoDILI. MCNC, MCLCNC, and all describe three different training populations, not three output classes. Use the named positive and negative populations for each configuration. Each SMILES must map to a feature representation used consistently for both training and test molecules. GridSearchCV corresponds to the requested five-fold search within the chosen training population. The fitted model for each population predicts labels for the same test molecules. Keep standardised_smiles associated with its own prediction in each configuration.""",
    22: """Activity measurements live in papyrus_unfiltered.pkl; target classification and organism information live in the protein table. Protein-class restrictions concern the biological targets of those activity records. Map medium-or-above quality to keep_quality, the two allowed class names to keep_protein_class with the protein table, Ki/KD restrictions to keep_type, and human/rat restrictions to keep_organism. The two accepted protein classes are alternatives within one restriction; all four restrictions must hold together for a retained activity record. The original classification field is a hierarchy, so membership is not simply equality to a complete hierarchy string. The result remains an activity table with its original column names.""",
    29: """The input contains biosignal channels from one participant. Event localization identifies portions of that recording for event-related analysis; it is not the final ECG/RSP/EDA feature calculation. Map the physiological channels to bio_process, the event channel to events_find, event locations and processed signals to epochs_create, and the resulting event epochs to bio_analyze. An event's condition identifies its output row. ECG_Rate_Mean, RSP_Rate_Mean, and EDA_Peak_Amplitude are event-related features of the corresponding processed modalities. Sampling rate describes samples per second and must be consistent across these functions. The requested data file is the 100 Hz recording.""",
    35: """The RSP channel is the respiratory waveform; respiratory rate is a derived series. The task first asks for cleaning and respiratory-cycle landmarks, then rate calculation and variability analysis. Map the raw respiratory waveform to rsp_clean and the cleaned waveform to rsp_peaks. rsp_rate and rsp_rrv have separately documented input arguments; use their expected respiratory signal and landmark representations. Respiratory landmark positions are sample indices, whereas respiratory rate is a rate series. RRV describes variation across respiratory cycles; treating raw waveform amplitudes as a sequence of rates changes the scientific quantity. Use the recording's 100 Hz sampling rate consistently.""",
    37: """MIST3 names the requested sheet of hr_sample_mist.xlsx; it identifies a dataset rather than a heart-rate column. load_pandas_dict_excel returns a dictionary of sheet-name to DataFrame, so select the requested table from that return value. The requested baseline and onset quantities concern the CFT protocol. Map the selected heart-rate data to the documented CFT parameter computations. baseline_hr describes the baseline interval and onset_hr describes the heart rate at the detected CFT onset. The API's onset_hr_brady_percent describes a relative change against baseline; the requested onset_hr_percent must refer to that onset percentage quantity. Do not replace a protocol-defined parameter by the mean of an arbitrary workbook column.""",
    40: """The supplied descriptor table provides molecular predictors, while the compound metadata provides training identity and DILI concern information. Associate metadata and descriptor rows by their compound identities before fitting; row identity is not a molecular descriptor. MCNC, MCLCNC, and all are training-population configurations. Preserve the meaning and ordering of descriptor features between training and test sets. Hyperparameter search and model fitting use training examples and targets. GroupKFold uses group identifiers when groups are supplied; its groups argument is separate from the supervised label. For each configuration, the resulting label belongs to the corresponding test molecule. The task specifies DILI/NoDILI prediction labels without fixing a particular hyperparameter grid.""",
    45: """Questionnaire responses are grouped by subject. PSS_01 through PSS_10 are the PSS item responses; the other questionnaire columns describe different scales. Map these ten responses for each subject to biopsykit.questionnaires.pss. That API returns scale scores, including the two requested subscales and total, rather than raw item responses. The subject identity comes from the DataFrame index, as stated in the shared schema clarification. Keep each subject's identity aligned with its own helplessness, self-efficacy, and total PSS scores. The output ordering and absence of a header are already requirements of the original task. No item-scoring formula is being added here.""",
    58: """Human observations are in Ragni2016.csv: id identifies a person, task identifies a presented reasoning problem, and response is that person's answer. Model CSVs use Syllogism for the problem key and Prediction for model predictions; Prediction may contain semicolon-separated alternatives. The supplied rule modules represent NVC rules. Match observations and model predictions by the reasoning problem, using CCobra's task/response encoding to compare compatible representations. Best fit is defined at the person level: count persons associated with each model-rule combination rather than counting individual response rows as persons. The task does not specify a tie policy or the exact model-rule combination mechanism, so do not assume that an arbitrary choice is uniquely required.""",
    60: """Ragni2016.csv contains human answers; its task and response fields refer to the presented problem and observed answer. Model prediction tables use symbolic Syllogism and Prediction fields, while the supplied Python modules define the NVC rules. Map the problem keys and responses into compatible CCobra representations before comparing them. MFA means most frequent answer for a reasoning problem; it is a comparison benchmark derived from observed answers, not a model's name or a single global answer across all problems. Model predictions, observed/MFA answers, and NVC-rule modifications have different roles in the requested improvement calculation. The task does not completely specify output columns, tie handling, or the rule-combination mechanism.""",
    90: """X1 corresponds to the high factors and X2 to the low factors. The task defines reconstruction as W times the transpose of H. Therefore, for an input with n rows and m columns and a chosen latent dimension k, the saved W has shape n by k and the saved H has shape m by k. NMF.fit_transform returns the transformed sample representation, which fills the W role. Associate the matching feature-side factor with the H role and check its orientation against the task's reconstruction equation before saving it. Reconstruction quality concerns each input matrix and its own two factors. The task does not specify k or require a shared factor between X1 and X2.""",
}


def execute(row, job, command, evaluation=False, *, timeout=900):
    """Assign disjoint cores before execution; terminate the container on timeout."""
    name = f'egab-role-{os.getpid()}-{uuid.uuid4().hex[:10]}'
    cpus = CPU_PAIRS[int(os.environ.get('EGAB_ROLE_SHARD', '0'))]
    args = [str(sab.DOCKER), 'run', '--name', name, '--rm', '--pull', 'never', '--cgroups', 'disabled',
            '--network', 'none', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
            '-v', str(job) + ':/work:rw', '-v', str(sab.BENCHMARK / 'datasets' / sab.folder(row)) +
            ':/work/benchmark/datasets/' + sab.folder(row) + ':ro', '-w', '/work']
    if evaluation:
        args += ['-v', str(sab.BENCHMARK / 'eval_programs') + ':/work/benchmark/eval_programs:ro']
    limit = ('import os,resource,sys; '
             f'os.sched_setaffinity(0,{cpus!r}); '
             'resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,4*1024**3)); '
             'os.execvp(sys.argv[1],sys.argv[1:])')
    args += [coverage.IMAGE, 'python', '-c', limit] + command
    start = time.monotonic()
    record = {'container': name, 'cpus': cpus, 'evaluation': evaluation, 'timeout_seconds': timeout}
    try:
        process = subprocess.run(args, capture_output=True, timeout=timeout)
        record['exit_code'] = process.returncode
        return process
    except subprocess.TimeoutExpired:
        record['timed_out'] = True
        cleanup = subprocess.run([str(sab.DOCKER), 'rm', '-f', name], capture_output=True, timeout=20)
        record['cleanup_exit'] = cleanup.returncode
        check = subprocess.run([str(sab.DOCKER), 'container', 'exists', name], capture_output=True, timeout=10)
        record['container_absent'] = check.returncode == 1
        raise
    finally:
        record['seconds'] = time.monotonic() - start
        sab.write(job / 'runtime' / (name + '.json'), record)


def evaluate(row, stage):
    result = coverage.evaluate(row, stage)
    if row['instance_id'] in [5, 40, 90]:
        result['legacy_joint_audit'] = result['numeric_audit']
        shutil.copyfile(AUDITOR, stage / 'role_audit.py')
        process = sab.execute(row, stage, ['python', 'role_audit.py', str(row['instance_id'])], evaluation=True)
        (stage / 'role-audit.stdout.txt').write_bytes(process.stdout)
        (stage / 'role-audit.stderr.txt').write_bytes(process.stderr)
        values = [line.removeprefix('ROLE_AUDIT=') for line in process.stdout.decode(errors='replace').splitlines()
                  if line.startswith('ROLE_AUDIT=')]
        result['numeric_audit'] = json.loads(values[-1]) if process.returncode == 0 and values else {
            'passed': False, 'error': process.stderr.decode(errors='replace')[-500:]}
    return result


def configure():
    sab.BENCHMARK, sab.IMAGE = coverage.VISIBLE_BENCHMARK, coverage.IMAGE
    native.OUT, native.IMAGE, native.IDS, native.REPEATS = OUT, coverage.IMAGE, IDS, REPEATS
    _, overrides, _ = coverage.configure()
    native.OUT = OUT
    packets = {a: {int(i): value for i, value in rows.items()} for a, rows in sab.read(OUT / 'packets.json').items()}
    extra = {'primary_estimand': 'Fresh task-level difference in official native-final success; role mapping versus length-controlled task echo is the primary comparison.',
             'secondary_estimand': 'Numerical success on the eight prespecified scientific-audit tasks, independent of official formatting success.',
             'scientific_audit_task_ids': SCIENTIFIC_IDS,
             'underspecified_task_ids': [5, 16, 58, 60],
             'evaluation': 'Original official scorer plus frozen full-output audits; tasks 5/40/90 additionally use preregistered normalization. Evaluation begins only after the native trajectory ends.',
             'selection': 'All twelve tasks from the completed coverage cohort, without filtering on previous success.',
             'evidence_construction': 'Human-written roles derived from original task, original domain knowledge, agent-visible schemas, and the identical public API corpus. No reference program, scorer, answer table, or new scientific parameter is placed in a packet.',
             'schema_controls': {'45': 'Existing subject-index clarification identical in all three arms.'},
             'data_adaptation': {'nvc': 'Same answer-table withholding as the previous cohort.'},
             'runtime_controls': {'workers': WORKERS, 'cpu_pairs': CPU_PAIRS, 'memory_bytes': 4 * 1024**3,
                                  'container_timeout_seconds': 900, 'timeout_container_removal': True},
             'protocol_note': 'Full-output snapshots and isolation are runtime adaptations; upstream native agent control flow is unchanged.',
             'material_sha256': sab.checksum(OUT / 'materials.json'), 'runner_sha256': sab.checksum(Path(__file__)),
             'new_auditor_sha256': sab.checksum(AUDITOR), 'legacy_auditor_sha256': sab.checksum(coverage.AUDITOR),
             'visible_data_manifest_sha256': sab.checksum(BASE / 'visible-data-manifest.json'),
             'limits': ['All tasks have previously been explored; this is a mechanism/intervention test, not held-out generalization.',
                        'Two draws per task-arm; twelve tasks cover eight repositories and ten datasets, which are correlated.',
                        'Echo and role notes are matched using cl100k_base, a local proxy tokenizer; exact service prompt tokens will also be reported.',
                        'Cards combine role identification and explicit instruction. Any effect cannot isolate those two components.',
                        'Tasks 5/16/58/60 have underspecified scientific choices and are excluded from the pooled scientific-audit claim.',
                        'Task 40 follows original positional test alignment; task 90 numerical success does not establish scientifically informative latent factors.']}
    return packets, overrides, extra


def prepare():
    OUT.mkdir(parents=True, exist_ok=True)
    assert not (OUT / 'protocol.json').exists(), 'already frozen: use infer/analyze'
    shutil.copyfile(BASE / 'qualification.json', OUT / 'qualification.json')
    old = sab.read(BASE / 'packets.json')['public_api']
    rows = {r['instance_id']: r for r in sab.read(sab.ROOT / 'primary/sab-verified-all.json')}
    enc = tiktoken.get_encoding('cl100k_base')
    packets = {a: {} for a in ARMS}
    materials = {}
    for iid in IDS:
        role = CARDS[iid]
        original = rows[iid]['task_inst'] + '\n' + (rows[iid]['domain_knowledge'] or '')
        target = len(enc.encode(role))
        source = enc.encode(original)
        echo = enc.decode((source * math.ceil(target / len(source)))[:target])
        assert abs(len(enc.encode(echo)) - target) <= 2
        header = '\n\nTask interpretation note:\n'
        packets['api_only'][iid] = old[str(iid)]
        packets['api_task_echo'][iid] = old[str(iid)] + header + echo
        packets['api_role_map'][iid] = old[str(iid)] + header + role
        schema_paths = [p['path'] for p in sab.read(BASE / 'visible-data-manifest.json')
                        if p['path'].startswith('datasets/' + sab.folder(rows[iid]) + '/')]
        materials[iid] = {'role_note': role, 'echo_note': echo, 'proxy_role_tokens': target,
                          'proxy_echo_tokens': len(enc.encode(echo)), 'task_inst': rows[iid]['task_inst'],
                          'domain_knowledge': rows[iid]['domain_knowledge'], 'visible_input_paths': schema_paths,
                          'public_api_packet_sha256': __import__('hashlib').sha256(old[str(iid)].encode()).hexdigest(),
                          'provenance': 'Task text plus visible schema and common installed-version API documentation; manually constructed after previous results.'}
    sab.write(OUT / 'packets.json', packets)
    sab.write(OUT / 'materials.json', materials)
    packets, overrides, extra = configure()
    native.infer(condition_evidence=packets, qualification_path=OUT / 'qualification.json', protocol_extra=extra,
                 freeze_only=True, evaluate_attempt=evaluate, task_overrides=overrides, summarize_when_done=False)
    # Cheap runtime checks specifically cover the previous CPU and timeout faults.
    row = rows[22]
    smoke = OUT / 'runtime-check'
    sab.setup(smoke)
    p = execute(row, smoke, ['python', '-c', 'import os,json; print(json.dumps(sorted(os.sched_getaffinity(0))))'])
    assert p.returncode == 0 and json.loads(p.stdout) == CPU_PAIRS[0], p.stderr.decode(errors='replace')[-500:]
    try:
        execute(row, smoke, ['python', '-c', 'import time; time.sleep(30)'], timeout=2)
    except subprocess.TimeoutExpired:
        pass
    else:
        raise AssertionError('timeout check did not time out')
    checks = [sab.read(p) for p in smoke.glob('runtime/*.json')]
    assert any(p.get('timed_out') and p.get('container_absent') for p in checks), checks
    sab.write(OUT / 'preflight.json', {'passed': True, 'cpu_affinity': CPU_PAIRS[0],
              'timeout_container_removed': True, 'tasks': len(IDS), 'jobs': len(IDS) * REPEATS * len(ARMS),
              'evidence_proxy_token_differences': {i: m['proxy_echo_tokens'] - m['proxy_role_tokens'] for i, m in materials.items()}})
    print(json.dumps({'preflight_passed': True, 'tasks': len(IDS), 'trajectories': 72}), flush=True)


def infer(shard):
    os.environ['EGAB_ROLE_SHARD'] = str(shard)
    packets, overrides, extra = configure()
    jobs = [(i, rep, arm) for i in IDS for rep in range(REPEATS) for arm in ARMS]
    random.Random(20261014).shuffle(jobs)
    assignment = {tuple(job): index % WORKERS for index, job in enumerate(jobs)}

    def snapshot(row, job, command, evaluation=False):
        process = execute(row, job, command, evaluation=evaluation)
        if not evaluation and 'jobs' in job.parts:
            index = len(list((job / 'calls').glob('*/response.json')))
            stage = job / 'attempts' / f'{index:02d}'
            sab.setup(stage)
            shutil.copytree(job / 'pred_results', stage / 'pred_results', dirs_exist_ok=True)
        return process

    sab.execute = snapshot
    native.infer(condition_evidence=packets, qualification_path=OUT / 'qualification.json', protocol_extra=extra,
                 evaluate_attempt=evaluate, task_overrides=overrides,
                 job_filter=lambda i, rep, arm: assignment[(i, rep, arm)] == shard, summarize_when_done=False)


def analyze():
    protocol = sab.read(OUT / 'protocol.json')
    expected = {tuple(j) for j in protocol['job_order']}
    paths = sorted(OUT.glob('jobs/*/*/*/result.json'))
    records = [sab.read(p) for p in paths]
    observed = {(r['instance_id'], r['repeat'], r['arm']) for r in records}
    assert observed <= expected and len(observed) == len(records)
    tasks = []
    for iid in IDS:
        task = {'id': iid, 'scientific_pool': iid in SCIENTIFIC_IDS}
        for arm in ARMS:
            rs = [r for r in records if r['instance_id'] == iid and r['arm'] == arm]
            task[arm] = {'n': len(rs), 'official': sum(r['official_success'] for r in rs),
                         'numeric': sum(r['numeric_audit']['passed'] for r in rs),
                         'joint': sum(r['official_success'] and r['numeric_audit']['passed'] for r in rs),
                         'calls': sum(r['calls'] for r in rs), 'tokens': sum(r['tokens'] for r in rs)}
        tasks.append(task)
    totals = {a: {k: sum(t[a][k] for t in tasks) for k in ['n', 'official', 'numeric', 'joint', 'calls', 'tokens']} for a in ARMS}
    scientific = {a: {k: sum(t[a][k] for t in tasks if t['scientific_pool']) for k in ['n', 'numeric']} for a in ARMS}
    finishes, returned_models, errors, prompt_checks = Counter(), Counter(), [], []
    packets = sab.read(OUT / 'packets.json')
    for path, record in zip(paths, records):
        if record.get('agent_error'):
            errors.append({k: record.get(k) for k in ['instance_id', 'repeat', 'arm', 'agent_error']})
        for call in sorted(path.parent.glob('calls/*/response.json')):
            raw = sab.read(call)
            finishes[raw['choices'][0].get('finish_reason', 'unknown')] += 1
            returned_models[raw.get('model', 'unknown')] += 1
            if call.parent.name == '01':
                request = sab.read(call.parent / 'request.json')
                content = '\n'.join(m['content'] for m in request['messages'])
                assert packets[record['arm']][str(record['instance_id'])] in content, 'wrong evidence'
                assert not any(x in content for x in coverage.REMOVED), 'withheld answer-table path in prompt'
                prompt_checks.append({'id': record['instance_id'], 'repeat': record['repeat'], 'arm': record['arm'],
                                      'service_prompt_tokens': raw['usage']['prompt_tokens']})
    result = {'complete': expected == observed, 'expected': len(expected), 'completed': len(records),
              'missing': sorted(expected - observed), 'totals': totals, 'scientific_pool': scientific,
              'tasks': tasks, 'finish_reasons': dict(finishes), 'returned_models': dict(returned_models),
              'agent_errors': errors, 'initial_prompt_checks': prompt_checks, 'records': records}
    sab.write(OUT / 'analysis.json', result)
    lines = ['| Task | API official/numeric | Task echo official/numeric | Role map official/numeric |', '|---|---|---|---|']
    for t in tasks:
        cells = [f"{t[a]['official']}/{t[a]['n']} ; {t[a]['numeric']}/{t[a]['n']}" for a in ARMS]
        lines.append('| ' + str(t['id']) + ' | ' + ' | '.join(cells) + ' |')
    (OUT / 'results-table.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps({k: result[k] for k in ['complete', 'expected', 'completed', 'totals', 'scientific_pool', 'finish_reasons', 'agent_errors']}), flush=True)


def supervise():
    sab.write(OUT / 'supervisor.json', {'pid': os.getpid(), 'started_unix': time.time(), 'workers': WORKERS})
    children, logs = [], []
    for shard in range(WORKERS):
        log = (OUT / f'shard-{shard}.log').open('ab')
        logs.append(log)
        child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), 'infer', '--shard', str(shard)],
                                 stdout=log, stderr=subprocess.STDOUT)
        children.append(child)
    codes = [child.wait() for child in children]
    for log in logs:
        log.close()
    sab.write(OUT / 'workers-complete.json', {'exit_codes': codes, 'completed_unix': time.time()})
    analyze()
    if any(codes):
        raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['prepare', 'infer', 'launch', 'supervise', 'analyze'])
    parser.add_argument('--shard', type=int, default=0)
    args = parser.parse_args()
    if args.mode == 'prepare':
        prepare()
    elif args.mode == 'infer':
        infer(args.shard)
    elif args.mode == 'analyze':
        analyze()
    elif args.mode == 'supervise':
        supervise()
    else:
        assert sab.read(OUT / 'preflight.json')['passed']
        assert not (OUT / 'supervisor.json').exists(), 'already launched; inspect existing workers'
        with (OUT / 'supervisor.log').open('ab') as log:
            child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), 'supervise'],
                                     stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        print(json.dumps({'supervisor_pid': child.pid, 'trajectories': 72, 'output': str(OUT)}), flush=True)
