"""Maintainer tool: research current source revisions and write a new dataset lock.

Normal reproduction uses `python -m copilot.dataset`, not this refresh tool.
Only upstream text is downloaded; none of it is imported or executed.
"""
import concurrent.futures
import hashlib
import io
import json
from pathlib import Path
import random
import sys
import tokenize
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from copilot.dataset import fetch, sha256

SOURCES = [
    ('jldbc/pybaseball', 'pybaseball', 'Baseball statistics', 'MIT'),
    ('swar/nba_api', 'src/nba_api', 'NBA basketball API client', 'MIT'),
    ('probberechts/soccerdata', 'soccerdata', 'Soccer data scrapers', 'Apache-2.0'),
    ('ML-KULeuven/socceraction', 'socceraction', 'Soccer action valuation', 'MIT'),
    ('PySport/kloppy', 'kloppy', 'Soccer tracking and event processing', 'BSD-3-Clause'),
    ('theOehrly/Fast-F1', 'fastf1', 'Formula 1 timing and telemetry', 'MIT'),
    ('roclark/sportsipy', 'sportsipy', 'Multi-sport statistics API', 'MIT'),
    ('nflverse/nflreadpy', 'src/nflreadpy', 'American football data loaders', 'MIT'),
    ('coreyjs/nhl-api-py', 'nhlpy', 'NHL ice hockey API client', 'Apache-2.0'),
    ('andrewRowlinson/mplsoccer', 'mplsoccer', 'Soccer pitch plotting', 'MIT'),
]


def research(spec):
    repo, package, topic, license_id = spec
    api = 'https://api.github.com/repos/' + repo
    metadata = json.loads(fetch(api))
    assert not metadata['fork'], repo
    branch = json.loads(fetch(api + '/branches/' + metadata['default_branch']))
    revision = branch['commit']['sha']
    tree = json.loads(fetch(api + '/git/trees/' + revision + '?recursive=1'))
    assert not tree['truncated'], repo
    entries = [e for e in tree['tree'] if e['type'] == 'blob']
    # Some libraries keep the import package below src/.
    prefixes = (package + '/', 'src/' + package + '/')
    candidates = [e for e in entries if e['path'].startswith(prefixes)
                  and e['path'].endswith('.py')
                  and 300 <= e.get('size', 0) <= 24000
                  and Path(e['path']).name != '__init__.py'
                  and not any(p in e['path'].split('/') for p in
                              ('tests', 'test', 'docs', 'examples', '_vendor', 'vendor'))]
    candidates.sort(key=lambda e: sha256(e['path'].encode()))
    selected = []
    for entry in candidates:
        url = f'https://raw.githubusercontent.com/{repo}/{revision}/{entry["path"]}'
        raw = fetch(url)
        try:
            encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
            text = raw.decode(encoding)
            list(tokenize.generate_tokens(io.StringIO(text).readline))
        except (SyntaxError, UnicodeError, tokenize.TokenError, IndentationError):
            continue
        if len(text.splitlines()) < 10:
            continue
        selected.append({'path': entry['path'], 'sha256': sha256(raw),
                         'git_blob_sha': entry['sha'], 'bytes': len(raw),
                         'url': url,
                         'source_url': f'https://github.com/{repo}/blob/{revision}/{entry["path"]}'})
        if len(selected) == 8:
            break
    if not selected:
        raise ValueError(f'No suitable Python files: {repo}, {package}')
    notices = []
    for entry in entries:
        if '/' not in entry['path'] and entry['path'].lower().startswith(
                ('license', 'licence', 'copying', 'notice')):
            url = f'https://raw.githubusercontent.com/{repo}/{revision}/{entry["path"]}'
            raw = fetch(url)
            dest = ROOT / 'data/licenses' / repo.replace('/', '__') / entry['path']
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw)
            notices.append({'path': entry['path'], 'url': url, 'sha256': sha256(raw),
                            'local_path': str(dest.relative_to(ROOT))})
    if not notices:
        raise ValueError('No root license text: ' + repo)
    return {'repository': repo, 'url': metadata['html_url'], 'topic': topic,
            'description': metadata['description'], 'revision': revision,
            'license': license_id, 'github_license_detection':
            (metadata.get('license') or {}).get('spdx_id'),
            'licenses': notices, 'files': selected}


def main():
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        projects = list(pool.map(research, SOURCES))
    projects.sort(key=lambda p: p['repository'].lower())
    order = [p['repository'] for p in projects]
    random.Random(329).shuffle(order)
    for project in projects:
        project['split'] = 'train' if project['repository'] in order[:7] else 'test'
    lock = {'schema_version': 1, 'verified_date': '2026-12-01', 'split_seed': 329,
            'selection': 'SHA256(path) order; up to 8 complete package Python files per project; '
                         '300..24000 bytes; no __init__, tests, docs, examples or vendored directories',
            'projects': projects}
    path = ROOT / 'data/sources.lock.json'
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(lock, indent=2) + '\n')
    for p in projects:
        print(p['repository'], p['split'], p['license'], p['revision'], len(p['files']))


if __name__ == '__main__':
    main()
