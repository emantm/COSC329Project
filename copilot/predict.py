"""Common completion interface for the editor and benchmark."""
import time

from .models import syntax_context
from .tokens import lex, split_fragment

MODEL_IDS = [f'{kind}-{n}' for kind in ('letter', 'word') for n in range(1, 11)] + ['ast']


def rank(bundle, model_id, source, tokens, fragment='', k=3):
    if model_id not in MODEL_IDS:
        raise ValueError('Unknown model')
    candidates = [w for w in bundle['candidates'] if w.startswith(fragment)]
    if model_id == 'ast':
        return bundle['ast'].rank(source, tokens, candidates, k)
    kind, order = model_id.split('-')
    return bundle[kind].rank(tokens, candidates, int(order), k)


def complete(bundle, model_id, source):
    prefix, fragment = split_fragment(source)
    tokens = [t.value for t in lex(prefix)]
    start = time.perf_counter()
    predictions = rank(bundle, model_id, prefix, tokens, fragment)
    elapsed = (time.perf_counter() - start) * 1000
    _, errors = syntax_context(prefix)
    return {'model': model_id, 'fragment': fragment, 'predictions': predictions,
            'latency_ms': round(elapsed, 3), 'syntax_errors': errors}
