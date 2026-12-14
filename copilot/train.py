"""Fit all orders once, sharing lower-order counts. Never read test projects."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import pickle
import time

from .dataset import LOCK, ROOT, audit, load_lock, read_sources, sha256
from .models import NGram, SyntaxModel
from .tokens import lex

ARTIFACT = ROOT / 'artifacts/models.pkl.gz'
SCHEMA_VERSION = 2


def train(candidate_limit=256):
    if candidate_limit < 1:
        raise ValueError('Candidate limit must be positive')
    lock = load_lock()
    # Verify all inputs and the split, but fit only on the train iterator below.
    stats = audit(lock)
    letter, word, syntax = NGram('letter'), NGram('word'), SyntaxModel()
    identifiers = Counter()
    start = time.perf_counter()
    for repo, path, source in read_sources('train', lock):
        tokens = lex(source)
        values = tuple(t.value for t in tokens)
        word.add(values)
        letter.add(' '.join(values) + ' ')
        identifiers.update(t.value for t in tokens if t.identifier)
        syntax.add(source, tokens)
        syntax.add_tokens(source, tokens)
        print(f'Trained {repo}/{path}', flush=True)
    candidates = sorted(identifiers, key=lambda w: (-identifiers[w], w))[:candidate_limit]
    bundle = {'schema_version': SCHEMA_VERSION, 'letter': letter, 'word': word, 'ast': syntax,
              'candidates': candidates, 'lock_sha256': sha256(LOCK.read_bytes()),
              'training_projects': [p['repository'] for p in lock['projects'] if p['split'] == 'train'],
              'statistics': stats, 'candidate_limit': candidate_limit,
              'training_seconds': time.perf_counter() - start}
    ARTIFACT.parent.mkdir(exist_ok=True)
    with gzip.open(ARTIFACT, 'wb') as handle:
        pickle.dump(bundle, handle, protocol=pickle.HIGHEST_PROTOCOL)
    summary = {k: v for k, v in bundle.items() if k not in ('letter', 'word', 'ast', 'candidates')}
    summary['ast_training_examples'] = syntax.training_examples
    summary['ast_token_examples'] = syntax.token_examples
    (ROOT / 'artifacts/training.json').write_text(json.dumps(summary, indent=2) + '\n')
    return bundle


def load_models(path=ARTIFACT):
    # Only load the locally generated artifact, never a user-uploaded pickle.
    with gzip.open(path, 'rb') as handle:
        bundle = pickle.load(handle)
    if bundle.get('schema_version') != SCHEMA_VERSION:
        raise ValueError('Model files are from an older version; run python -m copilot.train again')
    if bundle['lock_sha256'] != sha256(LOCK.read_bytes()):
        raise ValueError('Dataset lock changed; download and train again')
    return bundle


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--candidate-limit', type=int, default=256)
    args = cli.parse_args()
    train(args.candidate_limit)
