#!/usr/bin/env python3
"""Restore the author's clean conda setup and complete official benchmark on 022."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / 'artifacts/sab-paper-reproduction-20261013'
LINK = ('https://buckeyemailosu-my.sharepoint.com/:u:/g/personal/chen_8336_osu_edu/'
        'EQuA6uJ3CtRHvRfZ2GiN1tYBRVJE4DSUD10MW61fr7HuSQ?e=sCBegG&download=1')
INSTALLER = 'https://repo.anaconda.com/miniconda/Miniconda3-py311_23.11.0-2-Linux-x86_64.sh'
LITELLM_REVISION = '89678ace00ba82ee855d2f7d23e3aeb500f79e12'
LITELLM_SOURCE = 'https://codeload.github.com/BerriAI/litellm/tar.gz/' + LITELLM_REVISION
TORCH_CPU_WHEEL = ('https://download-r2.pytorch.org/whl/cpu/'
                   'torch-2.14.1%2Bcpu-cp310-cp310-manylinux_2_28_x86_64.whl'
                   '#sha256=4ce2a6ae7d302bba56ef7c5c92d9f752728896cfe2626a7f3e5293f879e36650')


def write(name, value):
    path = ROOT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')


def download(url, target):
    session = requests.Session()
    session.trust_env = False
    proxy = os.environ['EGAB_PAPER_PROXY']
    session.proxies.update({'http': proxy, 'https': proxy})
    with session.get(url, stream=True, timeout=(60, 120)) as response:
        response.raise_for_status()
        size = int(response.headers.get('Content-Length', '0'))
        partial = target.with_suffix(target.suffix + '.part')
        digest = hashlib.sha256()
        if target.suffix == '.zip' and size > 256 * 1024**2:
            final_url = response.url
            cookies = session.cookies.copy()
            response.close()
            parts = target.with_suffix('.parts')
            parts.mkdir(exist_ok=True)
            step = 64 * 1024**2
            ranges = [(i, start, min(start + step, size) - 1) for i, start in enumerate(range(0, size, step))]

            def fetch_range(item):
                index, start, end = item
                path = parts / f'{index:03d}'
                if path.exists() and path.stat().st_size == end - start + 1:
                    return end - start + 1
                client = requests.Session()
                client.trust_env = False
                client.proxies.update(session.proxies)
                client.cookies.update(cookies)
                try:
                    for attempt in range(6):
                        try:
                            with client.get(final_url, headers={'Range': f'bytes={start}-{end}'},
                                            stream=True, timeout=(60, 120)) as piece:
                                piece.raise_for_status()
                                if piece.status_code != 206:
                                    raise RuntimeError(f'Archive range HTTP {piece.status_code}')
                                temp = path.with_suffix('.part')
                                with temp.open('wb') as stream:
                                    for chunk in piece.iter_content(1024 * 1024):
                                        stream.write(chunk)
                                if temp.stat().st_size != end - start + 1:
                                    raise requests.exceptions.ChunkedEncodingError('incomplete archive range')
                                temp.replace(path)
                            return end - start + 1
                        except requests.exceptions.RequestException as error:
                            if attempt == 5:
                                raise
                            delay = min(2 ** (attempt + 1), 30)
                            print(json.dumps({'download': target.name, 'range': index,
                                              'retry': attempt + 1, 'error': type(error).__name__,
                                              'delay_seconds': delay}), flush=True)
                            time.sleep(delay)
                finally:
                    client.close()

            count = 0
            with ThreadPoolExecutor(max_workers=3) as pool:
                for future in as_completed([pool.submit(fetch_range, item) for item in ranges]):
                    count += future.result()
                    write('preparation-progress.json', {'phase': 'download', 'file': target.name,
                                                       'bytes': count, 'expected_bytes': size})
                    print(json.dumps({'download': target.name, 'MB': round(count / 1e6)}), flush=True)
            with partial.open('wb') as output:
                for index, _, _ in ranges:
                    with (parts / f'{index:03d}').open('rb') as stream:
                        while chunk := stream.read(1024 * 1024):
                            output.write(chunk)
                            digest.update(chunk)
            assert partial.stat().st_size == size
            partial.replace(target)
            return {'source': url, 'bytes': size, 'sha256': digest.hexdigest()}
        count = 0
        milestone = 0
        with partial.open('wb') as output:
            for chunk in response.iter_content(1024 * 1024):
                output.write(chunk)
                digest.update(chunk)
                count += len(chunk)
                if count // (128 * 1024**2) > milestone:
                    milestone = count // (128 * 1024**2)
                    write('preparation-progress.json', {'phase': 'download', 'file': target.name,
                                                       'bytes': count, 'expected_bytes': size})
                    print(json.dumps({'download': target.name, 'MB': round(count / 1e6)}), flush=True)
        assert not size or count == size, 'incomplete download'
        partial.replace(target)
    return {'source': url, 'bytes': count, 'sha256': digest.hexdigest()}


def command(label, args):
    write('preparation-progress.json', {'phase': label})
    logs = ROOT / 'preparation-logs'
    logs.mkdir(exist_ok=True)
    with (logs / (label + '.log')).open('wb') as stream:
        result = subprocess.run(args, stdout=stream, stderr=subprocess.STDOUT)
    write('preparation-logs/' + label + '.json', {'args': args, 'exit_code': result.returncode})
    if result.returncode:
        raise RuntimeError(label + ' failed; see preparation-logs/' + label + '.log')
    print(json.dumps({'completed_phase': label}), flush=True)


def main():
    assert os.environ.get('SLURM_JOB_ID') and socket.gethostname().split('.')[0] == 'nv-h100-022'
    write('preparation-host.json', {'host': socket.gethostname(), 'job_id': os.environ['SLURM_JOB_ID'],
                                   'gpu_count': 0})
    downloads = ROOT / 'downloads'
    downloads.mkdir(exist_ok=True)
    sources = {}
    for name, url in [('benchmark.zip', LINK), ('miniconda.sh', INSTALLER),
                      ('litellm-1.52.8.tar.gz', LITELLM_SOURCE)]:
        target = downloads / name
        manifest = downloads / (name + '.json')
        if target.exists() and manifest.exists():
            sources[name] = json.loads(manifest.read_text())
        else:
            sources[name] = download(url, target)
            manifest.write_text(json.dumps(sources[name], indent=2) + '\n')
    benchmark = ROOT / 'official-release'
    benchmark.mkdir(exist_ok=True)
    if not (ROOT / 'benchmark-ready.json').exists():
        unzip = shutil.which('unzip')
        assert unzip, 'unzip required for the official encrypted ZIP'
        command('extract-official-release', [unzip, '-q', '-P', 'scienceagentbench',
                                           str(downloads / 'benchmark.zip'), '-d', str(benchmark)])
        rows = json.loads((ROOT / 'annotations.json').read_text())
        missing = []
        for row in rows:
            folder = row['dataset_folder_tree'].split('\n')[0][4:].strip('/')
            for rel in ['datasets/' + folder, 'gold_programs/' + row['gold_program_name'],
                        'eval_programs/' + row['eval_script_name']]:
                if not (benchmark / 'benchmark' / rel).exists():
                    missing.append(rel)
        assert not missing, 'official release incomplete: ' + repr(missing[:8])
        write('benchmark-ready.json', {'tasks': 102, 'selection': 'all tasks; no reference-success filter',
                                      'archive': sources['benchmark.zip'], 'missing': missing})
    prefix = ROOT / 'runtime/miniconda'
    if not (prefix / 'bin/conda').exists():
        command('install-miniconda', ['bash', str(downloads / 'miniconda.sh'), '-b', '-p', str(prefix)])
    # Long installation prefixes use an /usr/bin/env python launcher for conda.
    os.environ['PATH'] = str(prefix / 'bin') + os.pathsep + os.environ.get('PATH', os.defpath)
    conda = str(prefix / 'bin/conda')
    for name in ['sci-agent', 'sci-agent-eval']:
        if not (prefix / 'envs' / name / 'bin/python').exists():
            command('create-' + name, [conda, 'create', '-y', '--prefix', str(prefix / 'envs' / name),
                                      'python=3.10', 'pip', 'setuptools', 'wheel'])
    command('controller-requirements', [conda, 'run', '--no-capture-output', '--prefix', str(prefix / 'envs/sci-agent'), 'pip', 'install',
                                      '-r', str(ROOT / 'upstream/requirements.txt'),
                                      'litellm @ ' + (downloads / 'litellm-1.52.8.tar.gz').as_uri(),
                                      'torch @ ' + TORCH_CPU_WHEEL, 'pipreqs', 'httpx==0.27.2'])
    command('controller-imports', [conda, 'run', '--prefix', str(prefix / 'envs/sci-agent'),
            'python', '-c', 'import sys; from importlib.metadata import version; '
            'sys.path.insert(0, ' + repr(str(ROOT / 'upstream')) + '); '
            'assert version("litellm") == "1.52.8"; import agent, run_infer, torch; '
            'assert torch.version.cuda is None; '
            'print("Official controller imports OK; litellm=" + version("litellm"))'])
    write('dependency-source.json', {'package': 'litellm', 'version': '1.52.8',
            'upstream_tag': 'v1.52.8', 'upstream_revision': LITELLM_REVISION,
            'archive': sources['litellm-1.52.8.tar.gz'],
            'reason': 'Original pinned version returns HTTP 404 on PyPI; install its exact upstream tag source',
            'torch': {'version': '2.14.1+cpu', 'wheel': TORCH_CPU_WHEEL,
                      'reason': 'Same PyTorch release selected by pip, CPU build for the authorized CPU runtime'},
            'original_requirements_modified': False})
    command('eval-pip-tools', [conda, 'run', '--prefix', str(prefix / 'envs/sci-agent-eval'), 'pip', 'install', 'pip-tools'])
    # Each independent run keeps its own eval environment across all 102 tasks,
    # matching run_infer.py; generated requirements drive native pip-sync.
    for arm in ['without_knowledge', 'with_knowledge']:
        for repeat in range(3):
            run = ROOT / 'runs' / arm / str(repeat)
            env = run / 'envs/sci-agent-eval'
            if not (env / 'bin/python').exists():
                command('clone-' + arm + '-' + str(repeat), [conda, 'create', '-y', '--prefix', str(env),
                        '--clone', str(prefix / 'envs/sci-agent-eval')])
    probe_env = ROOT / 'preflight/envs/sci-agent-eval'
    if not (probe_env / 'bin/python').exists():
        command('clone-preflight', [conda, 'create', '-y', '--prefix', str(probe_env),
                                   '--clone', str(prefix / 'envs/sci-agent-eval')])
    command('controller-freeze', [conda, 'run', '--prefix', str(prefix / 'envs/sci-agent'), 'pip', 'freeze'])
    command('empty-eval-freeze', [conda, 'run', '--prefix', str(prefix / 'envs/sci-agent-eval'), 'pip', 'freeze'])
    write('environment-ready.json', {'host': socket.gethostname(), 'controller_python': '3.10',
                                    'eval_python': '3.10', 'eval_initial_packages': 'pip/setuptools/wheel and pip-tools only',
                                    'native_install_disabled': False, 'independent_environments': 6,
                                    'sources': sources})


if __name__ == '__main__':
    main()
