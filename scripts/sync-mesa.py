#!/usr/bin/env python3
"""Resolve stable ALARM Mesa updates without sourcing upstream shell code."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ALARM = 'archlinuxarm/PKGBUILDs'
UBUNTU = 'yzddmr6/onepluspad-2pro-mainline'


def api(path):
    return json.loads(subprocess.check_output(['gh', 'api', 'repos/' + path]))


def contents(path):
    obj = api(path)
    if obj['encoding'] != 'base64':
        raise ValueError('Unexpected GitHub encoding')
    return base64.b64decode(obj['content'])


def version(recipe):
    def field(name, pattern):
        value, = re.findall(rf'^{name}=(.*)$', recipe, re.M)
        if not re.fullmatch(pattern, value):
            raise ValueError(f'Unsupported {name}')
        return value
    epoch = field('epoch', '1')
    upstream = field('pkgver', r'[0-9]+\.[0-9]+\.[0-9]+')
    release = field('pkgrel', r'[1-9][0-9]*')
    return f'{epoch}:{upstream}-{release}'


def newer(old, new):
    def key(v):
        return tuple(map(int, re.split('[:.-]', v)))
    if key(new) < key(old):
        raise ValueError('Refusing ALARM Mesa rollback')
    return key(new) > key(old)


def update(pin, commit, data):
    recipe = data.decode()
    base = version(recipe)
    if not newer(pin['base_version'], base):
        if hashlib.sha256(data).hexdigest() != pin['pkgbuild_sha256']:
            raise ValueError('ALARM changed PKGBUILD without a version bump')
        return False
    for marker in ('arch=(x86_64)', 'build() {', 'patch -Np1 < "../$src"',
                   'validpgpkeys=(', 'mesa-$_pkgver.tar.xz"{,.sig}'):
        if recipe.count(marker) != 1:
            raise ValueError(f'Review changed ALARM packaging: {marker}')
    with tempfile.TemporaryFile() as stream:
        subprocess.run(['curl', '-fsSL', '--retry', '3',
                        f'https://codeload.github.com/{ALARM}/tar.gz/{commit}'],
                       stdout=stream, check=True)
        stream.seek(0)
        archive = hashlib.file_digest(stream, 'sha256').hexdigest()
    rel = base.split('-')[1]
    pin.update(commit=commit, base_version=base, archive_sha256=archive,
               pkgbuild_sha256=hashlib.sha256(data).hexdigest(), test_pkgrel=rel+'.1')
    pin['a8xx_runtime_unroll']['test_pkgrel'] = rel+'.2'
    pin['a8xx_typed_ssbo']['test_pkgrel'] = rel+'.3'
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--expect', help='Require the same complete lock as the tested build')
    args = parser.parse_args()
    path = ROOT / 'sources.lock'
    lock = json.loads(path.read_text())
    pin = lock['arch_mesa']
    commit = api(f'{ALARM}/commits?path=extra/mesa&per_page=1')[0]['sha']
    if not re.fullmatch('[0-9a-f]{40}', commit):
        raise ValueError('Invalid Mesa revision')
    manifest = contents(f'{UBUNTU}/contents/packaging/mesa/shared/mesa/source.json')
    if hashlib.sha256(manifest).hexdigest() != pin['shared']['manifest_sha256']:
        raise ValueError('Review Ubuntu Adreno patch changes before rebasing')
    data = contents(f'{ALARM}/contents/extra/mesa/PKGBUILD?ref={commit}')
    changed = update(pin, commit, data)
    payload = (json.dumps(lock, indent=2, ensure_ascii=False) + '\n').encode() if changed else path.read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    if args.expect and digest != args.expect:
        raise ValueError('Upstream moved during the build')
    if args.apply and changed:
        path.write_bytes(payload)
    print('changed=' + str(changed).lower())
    print('lock_hash=' + digest)
    print('base=' + pin['base_version'])


if __name__ == '__main__':
    main()
