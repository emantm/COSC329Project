"""Download and verify exactly the Python files recorded in the dataset lock."""
import concurrent.futures
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import time
import tokenize
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / 'data/sources.lock.json'
CORPUS = ROOT / 'data/corpus'


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def fetch(url):
    for attempt in range(3):
        try:
            request = urllib.request.Request(url, headers={'User-Agent': 'COSC329-mini-copilot'})
            with urllib.request.urlopen(request, timeout=45) as response:
                return response.read()
        except OSError:
            if attempt == 2:
                raise
            time.sleep(0.5 * (attempt + 1))


def load_lock(path=LOCK):
    lock = json.loads(path.read_text())
    projects = lock['projects']
    if len(projects) != 10 or len({p['repository'] for p in projects}) != 10:
        raise ValueError('Expected ten distinct projects')
    if sum(p['split'] == 'train' for p in projects) != 7 or sum(
            p['split'] == 'test' for p in projects) != 3:
        raise ValueError('Expected a 7/3 project split')
    for project in projects:
        if not project['files']:
            raise ValueError('Empty project')
        for file in project['files']:
            path = PurePosixPath(file['path'])
            if path.is_absolute() or '..' in path.parts or not file['path'].endswith('.py'):
                raise ValueError('Unsafe source path')
    return lock


def file_path(project, file, corpus=CORPUS):
    return corpus / project['repository'].replace('/', '__') / file['path']


def verified_bytes(path, expected):
    raw = path.read_bytes()
    if sha256(raw) != expected:
        raise ValueError(f'Checksum mismatch: {path}')
    return raw


def read_sources(split, lock=None, corpus=CORPUS):
    lock = lock or load_lock()
    seen = set()
    for project in lock['projects']:
        if project['split'] != split:
            continue
        for file in project['files']:
            raw = verified_bytes(file_path(project, file, corpus), file['sha256'])
            # Exact file deduplication within a split; cross-split duplicates fail audit().
            if file['sha256'] in seen:
                continue
            seen.add(file['sha256'])
            encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
            yield project['repository'], file['path'], raw.decode(encoding)


def audit(lock=None, corpus=CORPUS):
    lock = lock or load_lock()
    hashes = {'train': set(), 'test': set()}
    fingerprints = {'train': set(), 'test': set()}
    stats = {'train': {'projects': 0, 'files': 0, 'bytes': 0},
             'test': {'projects': 0, 'files': 0, 'bytes': 0}}
    for project in lock['projects']:
        split = project['split']
        stats[split]['projects'] += 1
        for notice in project['licenses']:
            verified_bytes(ROOT / notice['local_path'], notice['sha256'])
        for file in project['files']:
            raw = verified_bytes(file_path(project, file, corpus), file['sha256'])
            blob = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
            if blob != file['git_blob_sha']:
                raise ValueError('Git blob mismatch: ' + file['path'])
            encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
            tokens = tokenize.generate_tokens(io.StringIO(raw.decode(encoding)).readline)
            code = [(t.type, t.string) for t in tokens if t.type not in
                    (tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT,
                     tokenize.DEDENT, tokenize.ENDMARKER, tokenize.ENCODING)]
            fingerprints[split].add(sha256(repr(code).encode()))
            hashes[split].add(file['sha256'])
            stats[split]['files'] += 1
            stats[split]['bytes'] += len(raw)
    if hashes['train'] & hashes['test'] or fingerprints['train'] & fingerprints['test']:
        raise ValueError('Duplicate source code across train/test projects')
    return stats


def prepare(lock=None, corpus=CORPUS):
    lock = lock or load_lock()

    def download(pair):
        project, file = pair
        path = file_path(project, file, corpus)
        if path.exists():
            verified_bytes(path, file['sha256'])
            return
        raw = fetch(file['url'])
        if sha256(raw) != file['sha256']:
            raise ValueError('Upstream checksum mismatch: ' + file['url'])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)

    pairs = [(p, f) for p in lock['projects'] for f in p['files']]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(download, pairs))
    return audit(lock, corpus)


if __name__ == '__main__':
    print(json.dumps(prepare(), indent=2))
