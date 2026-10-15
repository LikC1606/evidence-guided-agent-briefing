#!/usr/bin/env python3
"""Persist native dependency caches; serialize only potentially cold installers."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

from packaging.requirements import Requirement
from packaging.tags import parse_tag
from packaging.utils import InvalidWheelFilename, canonicalize_name, parse_wheel_filename

ROOT = Path(__file__).resolve().parents[1] / 'artifacts/sab-paper-reproduction-20261013'
CACHE = ROOT / 'pip-cache'
TOOLS = CACHE / 'pip-tools'
WHEELS = CACHE / 'wheels'


def warm_sync(args):
    """Allow offline sync only for simple exact pins with compatible cached wheels."""
    tags_file = CACHE / 'cp310-container-tags.json'
    if 'pip-sync' not in args or not tags_file.exists():
        return False
    position = args.index('pip-sync')
    if len(args) != position + 2:
        return False
    mounts = [arg for arg in args if ':/work:rw' in arg]
    if len(mounts) != 1:
        return False
    path = Path(mounts[0].split(':/work:rw')[0]) / args[position + 1]
    tags = set(json.loads(tags_file.read_text()))
    available = set()
    for wheel in WHEELS.glob('*.whl'):
        try:
            name, version, _, wheel_tags = parse_wheel_filename(wheel.name)
        except InvalidWheelFilename:
            continue
        if any(str(tag) in tags for tag in wheel_tags):
            available.add((name, version))
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith('#') or line == '--find-links /pip-cache/wheels':
            continue
        try:
            requirement = Requirement(line)
        except ValueError:
            return False
        pins = list(requirement.specifier)
        if (requirement.url or requirement.marker or requirement.extras or
                len(pins) != 1 or pins[0].operator != '==' or '*' in pins[0].version):
            return False
        if not any(name == canonicalize_name(requirement.name)
                   and version in requirement.specifier for name, version in available):
            return False
    return True


def harvest_wheels():
    """Reuse complete native pip downloads; never publish partial downloads."""
    WHEELS.mkdir(parents=True, exist_ok=True)
    published = []
    for cache in (CACHE, TOOLS):
        for body in (cache / 'http-v2').glob('*/*/*/*/*/*.body'):
            try:
                with zipfile.ZipFile(body) as wheel:
                    metadata = [name for name in wheel.namelist() if name.endswith('.dist-info/WHEEL')]
                    if len(metadata) != 1:
                        continue
                    distribution = metadata[0].removesuffix('.dist-info/WHEEL')
                    lines = wheel.read(metadata[0]).decode().splitlines()
                    # Preserve all supported tags, including py2.py3 universal
                    # wheels whose first tag alone would hide them from Python 3.
                    supported = {tag for line in lines if line.startswith('Tag: ')
                                 for tag in parse_tag(line[5:])}
                    tag = '-'.join('.'.join(sorted({getattr(item, field) for item in supported}))
                                   for field in ('interpreter', 'abi', 'platform'))
                    if not supported or parse_tag(tag) != supported:
                        continue
                    build = next((line[7:] for line in lines if line.startswith('Build: ')), None)
                    name = distribution + ('-' + build if build else '') + '-' + tag + '.whl'
                    destination = WHEELS / name
                    if destination.exists():
                        continue
                    # Cache bodies and wheelhouse share a filesystem.  Hardlinks
                    # avoid copying big files and survive replacement of cache bodies.
                    os.link(body, destination)
                    published.append({'name': name, 'bytes': body.stat().st_size, 'source': str(body.relative_to(CACHE))})
            except (zipfile.BadZipFile, FileNotFoundError, FileExistsError, StopIteration):
                continue
    if published:
        with (CACHE / 'wheel-sources.jsonl').open('a') as log:
            for record in published:
                log.write(json.dumps(record) + '\n')
    return published


def main():
    runtime = Path(os.environ['EGAB_PAPER_CONTAINER_ROOT'])
    command = ['/usr/bin/podman', '--root', str(runtime / 'storage'),
               '--runroot', str(runtime / 'run'), '--storage-opt', 'overlay.ignore_chown_errors=true']
    args = sys.argv[1:]
    if args and args[0] == 'run':
        extra = ['-e', 'PIP_TOOLS_CACHE_DIR=/pip-cache/pip-tools',
                 '-e', 'PIP_FIND_LINKS=/pip-cache/wheels']
        # Requests prefers lowercase proxy variables; override stale image defaults.
        for variable in ('HTTP_PROXY', 'HTTPS_PROXY'):
            for arg in args:
                if arg.startswith(variable + '='):
                    extra += ['-e', variable.lower() + '=' + arg.split('=', 1)[1]]
                    break
        if 'pipreqs' in args:
            extra += ['-v', str(Path(__file__).with_name('sab_paper_cached_pipreqs.py'))
                      + ':/sab-cached-pipreqs.py:ro',
                      '-e', 'EGAB_PIPREQS_CACHE_NAMESPACE=' + str(runtime)]
            position = args.index('pipreqs')
            args[position:position + 1] = [str(ROOT / 'runtime/miniconda/envs/sci-agent/bin/python'),
                                         '/sab-cached-pipreqs.py']
        if warm_sync(args):
            # Exact compiled versions, same native pip-sync, no index access or
            # shared pip-tools JSON writes. Cold processes retain the global lock.
            extra += ['-e', 'PIP_NO_INDEX=1']
            args[1:1] = extra
            os.execv(command[0], command + args)
        args[1:1] = extra
    command += args
    if args and args[0] == 'run' and any(arg in ('pip-compile', 'pip-sync') for arg in args):
        TOOLS.mkdir(parents=True, exist_ok=True)
        with (CACHE / '.dependency-install.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            harvest_wheels()
            result = subprocess.call(command)
            harvest_wheels()
            return result
    os.execv(command[0], command)


if __name__ == '__main__':
    raise SystemExit(main())
