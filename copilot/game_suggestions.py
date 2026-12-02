"""Rank trained candidates, then statically filter the visible exercise code.

The ordinary prefix predictions and held-out benchmark remain separate. This
editor-only filter sees the suffix already on screen, never test cases or their
expected answers. A syntactically valid choice can still be logically wrong.
"""
import re
import time

from .exercise_validation import validate
from .missions import get_mission, suggestion_prefix
from .models import syntax_context
from .predict import MODEL_IDS
from .tokens import lex


def complete_game(bundle, model_id, mission_id, code, k=3):
    if model_id not in MODEL_IDS:
        raise ValueError('Unknown model')
    mission = get_mission(mission_id)
    prefix = suggestion_prefix(mission_id, code)
    tokens = [token.value for token in lex(prefix)]
    candidates = bundle['candidates']
    start = time.perf_counter()
    if model_id == 'ast':
        ranked = bundle['ast'].ranked_candidates(prefix, tokens, candidates)
    else:
        kind, order = model_id.split('-')
        ranked = bundle[kind].rank(tokens, candidates, int(order), len(candidates))
    predictions = []
    for word in ranked:
        if not word.isidentifier():
            continue
        candidate_code = re.sub(r'\b___\b', lambda _: word, code, count=1)
        try:
            validate({'code': candidate_code, 'function_name': mission['function_name'],
                      'arguments': mission['arguments']})
        except ValueError:
            continue
        predictions.append(word)
        if len(predictions) == k:
            break
    elapsed = (time.perf_counter() - start) * 1000
    _, errors = syntax_context(prefix)
    return {'model': model_id, 'fragment': '', 'predictions': predictions,
            'latency_ms': round(elapsed, 3), 'syntax_errors': errors}
