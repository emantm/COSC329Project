"""Editor autocompletion: finish the word being typed, or suggest the next code.

Every model works on the code before the cursor only. A suggestion is either the
rest of the identifier/keyword being typed, or the next token (a name, keyword,
operator, bracket or literal) followed by a short greedy continuation, formatted
with Python spacing so it can be inserted directly into the editor.
"""
from collections import Counter
import heapq
import keyword
import math
import re
import time

from .models import slot_context, tree_errors, parser
from .predict import MODEL_IDS
from .tokens import character_context, lex

LITERALS = {'<STR>': '""', '<NUM>': '0'}
NO_SPACE_BEFORE = {')', ']', '}', ',', ':', '.', ';'}
NO_SPACE_AFTER = {'(', '[', '{', '.', '~'}
BLOCK_STARTERS = {'def', 'class', 'if', 'elif', 'else', 'for', 'while', 'with', 'try',
                  'except', 'finally', 'async'}
# Without newline tokens, these words after other code on a line usually begin a new
# statement, so a multi-token continuation stops before them.
STATEMENT_WORDS = {'def', 'class', 'return', 'import', 'from', 'if', 'elif', 'else', 'for',
                   'while', 'try', 'with', 'except', 'finally', 'raise', 'pass', 'break',
                   'continue', 'assert', 'del', 'global', 'nonlocal', 'yield', 'async', '@'}
OPENERS, CLOSERS = '([{', ')]}'
INFIX_WORDS = {'and', 'or', 'in', 'is', 'not', 'if', 'else', 'for', 'as', 'from', 'import'}
RECOVERY = {'parsed': 'tolerated: the code has errors elsewhere, but the cursor slot parsed',
            'recovered': 'recovered: the slot is in an ERROR node; the construct was inferred from its tokens',
            'unparsed': 'failed: the slot is in an ERROR node with no recognisable construct'}
WORD_START = re.compile(r'[^\W\d]', re.UNICODE)
NAME = re.compile(r'[^\W\d]\w*', re.UNICODE)
FRAGMENT = re.compile(r'[^\W\d]\w*$', re.UNICODE)
CONFIDENCE = 0.4  # a continuation token's share of the probability of the top candidates
CACHE_WEIGHT = 0.3  # share of a word's score taken from names already in this file
NAME_CACHE = 0.5  # share of the model's 'some name' probability moved to names in the file
POOL = 20  # candidates considered before mixing in the file's names
BEAM_WIDTH, MAX_WORD = 8, 32


def is_name(token):
    return bool(token) and bool(WORD_START.match(token))


def code_only(source):
    """Blank out comments and string literals; report whether the end is inside one."""
    out, i, state = [], 0, None
    while i < len(source):
        char = source[i]
        if state is None:
            if char == '#':
                end = source.find('\n', i)
                end = len(source) if end < 0 else end
                out.append(' ' * (end - i))
                if end == len(source):
                    return ''.join(out), 'comment'
                i = end
                continue
            if char in '\'"':
                triple = source[i:i + 3] == char * 3
                state = char * 3 if triple else char
                out.append(' ' * len(state))
                i += len(state)
                continue
            out.append(char)
            i += 1
        else:
            if char == '\\':
                out.append('  '[:len(source[i:i + 2])])
                i += 2
                continue
            if source.startswith(state, i):
                out.append(' ' * len(state))
                i += len(state)
                state = None
                continue
            if char == '\n' and len(state) == 1:
                state = None  # an unterminated one-line string ends at the line break
            out.append('\n' if char == '\n' else ' ')
            i += 1
    return ''.join(out), ('string' if state else None)


def ends_operand(token):
    return token in LITERALS or token in CLOSERS or (
        is_name(token) and (not keyword.iskeyword(token) or token in ('True', 'False', 'None')))


def starts_operand(token):
    return token in LITERALS or (is_name(token) and token not in INFIX_WORDS)


def bracket_depth(tokens):
    depth = 0
    for token in tokens:
        if token in OPENERS:
            depth += 1
        elif token in CLOSERS:
            depth = max(0, depth - 1)
    return depth


def spacing(previous, token, depth, before_previous=None):
    """Space to put between two tokens, following common Python style."""
    if previous is None:
        return ''
    if token in NO_SPACE_BEFORE or previous in NO_SPACE_AFTER:
        return ''
    if token in ('(', '[') and (previous in (')', ']', '<STR>') or
                                (is_name(previous) and not keyword.iskeyword(previous))):
        return ''  # call or subscript
    if depth and (token == '=' or previous == '='):
        return ''  # keyword argument
    if previous in ('*', '**') and before_previous in (None, '(', ',', 'lambda'):
        return ''  # *args / **kwargs
    if previous == '@' and before_previous is None:
        return ''
    return ' '


def current_line(text):
    return text[text.rfind('\n') + 1:]


def opens_block(line, tokens, depth):
    """True after the ':' that ends a block header such as 'def f(x):' or 'else:'."""
    first = re.match(r'\s*([^\W\d]\w*)', line)
    return (bool(tokens) and tokens[-1] == ':' and depth == 0 and line.rstrip().endswith(':')
            and first is not None and first.group(1) in BLOCK_STARTERS)


def render(prefix, tokens, new_tokens):
    """Text that inserts new_tokens after prefix, with spaces, new lines and indents."""
    text, history = '', list(tokens)
    line = current_line(prefix)
    for token in new_tokens:
        depth = bracket_depth(history)
        if opens_block(line, history, depth):
            indent = re.match(r'\s*', line).group() + '    '
            piece = '\n' + indent
            line = indent
        elif not history or (prefix + text)[-1:].isspace():
            piece = ''
        else:
            piece = spacing(history[-1], token, depth, history[-2] if len(history) > 1 else None)
        piece += LITERALS.get(token, token)
        text += piece
        line += piece
        history.append(token)
    return text


def selection(insert, last_token):
    """Range to select after inserting a literal, so the user can type over it."""
    if last_token == '<STR>':
        return [len(insert) - 1, len(insert) - 1]
    if last_token == '<NUM>':
        return [len(insert) - 1, len(insert)]
    return None


# ---- per-model scoring -------------------------------------------------------

class Engine:
    """Adapter giving all three model families the same two operations."""

    def __init__(self, bundle, model_id):
        if model_id not in MODEL_IDS:
            raise ValueError('Unknown model')
        self.bundle, self.model_id = bundle, model_id
        self.kind = 'ast' if model_id == 'ast' else model_id.split('-')[0]
        self.n = None if self.kind == 'ast' else int(model_id.split('-')[1])
        self.model = bundle[self.kind]
        self._char_cache = {}

    def vocabulary(self):
        if self.kind == 'ast':
            return self.model.next_unigram
        if self.kind == 'word':
            return self.model.vocabulary
        return self.bundle['word'].vocabulary  # names the letter model can score directly

    # Letter model helpers.
    def char_distribution(self, history):
        key = history[-(self.n - 1):] if self.n > 1 else ''
        if key not in self._char_cache:
            order, matched = self.model.resolve(key, self.n)
            self._char_cache[key] = (order, matched, {
                c: self.model.smoothed(order, matched, c) for c in self.model.vocabulary})
        return self._char_cache[key]

    def word_probability(self, history, word):
        log = 0.0
        for char in word + ' ':
            log += math.log(self.char_distribution(history)[2].get(char, 1e-12))
            history += char
        return math.exp(log)

    def generate_words(self, history, k):
        """Beam search over characters until the model emits a word boundary."""
        beam, finished = [(0.0, '')], []
        for _ in range(MAX_WORD):
            expanded = []
            for log, text in beam:
                for char, p in self.char_distribution(history + text)[2].items():
                    if char == ' ':
                        if text:
                            finished.append((log + math.log(p), text))
                    else:
                        expanded.append((log + math.log(p), text + char))
            beam = heapq.nlargest(BEAM_WIDTH, expanded)
            best = heapq.nlargest(k, finished)
            if not beam or (len(best) == k and beam[0][0] < best[-1][0]):
                break
        return [(text, math.exp(log)) for log, text in heapq.nlargest(k, finished)]

    # Shared operations.
    def context(self, prefix, tokens):
        """Model-specific state at the slot after `tokens` (code before the cursor)."""
        if self.kind == 'letter':
            return {'history': character_context(tokens[-10:])}
        if self.kind == 'word':
            context = tuple(tokens[-(self.n - 1):]) if self.n > 1 else ()
            order, key = self.model.resolve(context, self.n)
            return {'context': context, 'order': order, 'key': key}
        structure, errors, status = slot_context(prefix)
        return {'structure': structure, 'errors': errors, 'status': status,
                'previous': tokens[-1] if tokens else ''}

    def score(self, state, words):
        """Probability (with tie-break keys) of each candidate word at this slot."""
        if self.kind == 'word':
            order, key, context = state['order'], state['key'], state['context']
            return {w: (self.model.smoothed(order, key, w),
                        self.model.backoff_counts(context, order, w)) for w in words}
        if self.kind == 'letter':
            return {w: (self.word_probability(state['history'], w), ()) for w in words}
        scored, state['level'] = self.model.score_tokens(state['structure'], state['previous'], words)
        return {w: (p, keys) for p, keys, w in scored}

    def next_tokens(self, state, prefix, k):
        """The k most likely next tokens, any kind, with probabilities."""
        if self.kind == 'word':
            ranked, _, _ = self.model.next_symbols(state['context'], self.n, k=k)
            return ranked
        if self.kind == 'letter':
            return self.generate_words(state['history'], k)
        scored, state['level'] = self.model.score_tokens(
            state['structure'], state['previous'], self.model.next_unigram)
        return self.syntax_filter(state, prefix, [(w, p) for p, _, w in scored], k)

    def syntax_filter(self, state, prefix, ranked, k, limit=20):
        """Prefer tokens whose insertion does not add parse errors (tolerant parser)."""
        tokens = [t.value for t in lex(prefix)]
        passed, failed = [], []
        for word, p in ranked[:limit]:
            trial = prefix + render(prefix, tokens, [word])
            ok = tree_errors(parser().parse(trial.encode()).root_node) <= state['errors']
            (passed if ok else failed).append((word, p))
        state['syntax_check'] = {'checked': min(limit, len(ranked)), 'passed': len(passed)}
        return (passed + failed + ranked[limit:])[:k]

    def inspect(self, state, top=None):
        info = {'model': self.model_id, 'family': self.kind}
        if top is not None:
            info['top_probability'] = top
        if self.kind == 'word':
            requested = len(state['context'])
            info.update({'n': self.n, 'requested_context': list(state['context']),
                         'matched_context': list(state['key']), 'matched_order': state['order'] + 1,
                         'backoff': state['order'] < requested})
        elif self.kind == 'letter':
            history = state['history'][-(self.n - 1):] if self.n > 1 else ''
            order, key, distribution = self.char_distribution(state['history'])
            info.update({'n': self.n, 'requested_context': history, 'matched_context': key,
                         'matched_order': order + 1, 'backoff': order < len(history)})
            if state.get('first_char'):
                info['first_char'] = state['first_char']
                info['first_char_probability'] = distribution.get(state['first_char'], 0)
        else:
            info.update({'syntax_path': list(state['structure']), 'parse_errors': state['errors'],
                         'slot': state['status'],
                         'recovery': RECOVERY[state['status']] if state['errors'] or
                         state['status'] != 'parsed' else 'not needed: the code before the cursor parses cleanly',
                         'context_level': self.model.LEVELS[state.get('level', -1)],
                         'previous_token': state['previous']})
            if 'syntax_check' in state:
                info['syntax_check'] = state['syntax_check']
        if 'cache' in state:
            info['file_names'] = state['cache']
        return info


# ---- public entry point -----------------------------------------------------

def local_names(code, skip_at=None, attributes=False):
    """Identifier counts in the user's code before the cursor (a small cache model).

    With attributes=True only names written after a dot are counted, otherwise only
    names that are not attributes; skip_at excludes the word being typed.
    """
    names = Counter()
    for match in NAME.finditer(code):
        after_dot = code[:match.start()].rstrip().endswith('.')
        if match.start() != skip_at and after_dot == attributes and not keyword.iskeyword(match.group()):
            names[match.group()] += 1
    return names


def cache_names(code, tokens):
    """Names from the file that could come next: none after an operand, attributes after a dot."""
    previous = tokens[-1] if tokens else None
    if previous is not None and ends_operand(previous):
        return Counter()  # two names in a row is never valid Python
    line = current_line(code)
    if re.match(r'\s*(async\s+)?def\s', line) and bracket_depth(tokens):
        return Counter()  # parameters are new names
    names = local_names(code, attributes=previous == '.')
    defined = re.match(r'\s*(?:async\s+)?(?:def|class)\s+([^\W\d]\w*)', line)
    if defined:
        names.pop(defined.group(1), None)  # not the name this line is defining
    return names


def rank_next(engine, state, prefix, names, k):
    """Next tokens from the model, with names already in the file boosted (cache model).

    The model's top candidates are renormalised; the probability they give to user
    names is the 'name share'. Half of that share is redistributed over names that
    appear before the cursor, in proportion to how often they appear. Contexts that
    expect an operator or bracket have a small name share, so the cache barely acts.
    Returns [(token, model probability, mixed score, from_file)].
    """
    options = engine.next_tokens(state, prefix, POOL if engine.kind != 'letter' else 10)
    total = sum(p for _, p in options) or 1
    share = {w: p / total for w, p in options}
    is_user_name = lambda w: is_name(w) and not keyword.iskeyword(w)
    name_mass = sum(p for w, p in share.items() if is_user_name(w))
    state['cache'] = {'names': len(names), 'name_share': name_mass}
    count = sum(names.values())
    if not count or not name_mass:
        return [(w, p, share[w], False) for w, p in options[:k]]
    model = dict(options)
    extra = [w for w in names if w not in model]
    if extra:
        model.update({w: p for w, (p, _) in engine.score(state, extra).items()})
    mixed = {}
    for word in set(share) | set(names):
        cache = names.get(word, 0) / count
        mixed[word] = (1 - NAME_CACHE) * share.get(word, 0) + NAME_CACHE * name_mass * cache
    ranked = sorted(mixed, key=lambda w: (-mixed[w], -model.get(w, 0), w))[:k]
    return [(w, model.get(w, 0), mixed[w], names.get(w, 0) > 0) for w in ranked]


def empty(model_id, reason, started):
    return {'model': model_id, 'mode': 'none', 'fragment': '', 'reason': reason,
            'suggestions': [], 'inspector': {'model': model_id},
            'latency_ms': round((time.perf_counter() - started) * 1000, 3)}


def suggest(bundle, model_id, source, cursor=None, k=5, max_tokens=4):
    """Suggestions for inserting code at `cursor` in `source`, using one model."""
    started = time.perf_counter()
    engine = Engine(bundle, model_id)
    cursor = len(source) if cursor is None else cursor
    if not 0 <= cursor <= len(source):
        raise ValueError('Cursor outside the source')
    prefix, suffix = source[:cursor], source[cursor:]
    code, inside = code_only(prefix)
    if inside:
        return empty(model_id, f'The cursor is inside a {inside}.', started)
    if suffix[:1] and (suffix[:1].isalnum() or suffix[:1] == '_'):
        return empty(model_id, 'The cursor is in the middle of a word.', started)
    match = FRAGMENT.search(prefix)
    fragment = match.group() if match else ''
    head = prefix[:len(prefix) - len(fragment)]
    tokens = [t.value for t in lex(head)]
    # Names from the code before the cursor, excluding the word being typed.
    names = local_names(code, skip_at=len(head) if fragment else None,
                        attributes=head.rstrip().endswith('.'))

    defining = bool(tokens) and tokens[-1] in ('def', 'class')
    if fragment and not defining:
        # Finish the typed word from known words (training tokens and names in the file),
        # ranked by each model's own probability at this position.
        state = engine.context(head, tokens)
        pool = {w for w in engine.vocabulary() if w.startswith(fragment)}
        pool |= {w for w in names if w.startswith(fragment)} | {fragment}
        scores = engine.score(state, pool)
        total = sum(names.values()) or 1
        mixed = {w: ((1 - CACHE_WEIGHT) * p + CACHE_WEIGHT * names[w] / total, keys)
                 for w, (p, keys) in scores.items()}
        ranked = sorted(mixed, key=lambda w: (-mixed[w][0], tuple(-c for c in mixed[w][1]),
                                              w != fragment, len(w), w))
        extensions = [w for w in ranked if w != fragment]
        # Stopping is an option only for a word the model or the file already knows;
        # then the word is finished only when an extension is strictly more likely.
        known = fragment in engine.vocabulary() or names[fragment] > 0 or keyword.iskeyword(fragment)
        if extensions and (not known or mixed[extensions[0]][0] > mixed[fragment][0]):
            suggestions = [{'token': w, 'label': w, 'insert': w[len(fragment):],
                            'probability': scores[w][0], 'from_file': names[w] > 0,
                            'select': None} for w in extensions[:k]]
            if engine.kind == 'letter':
                state['first_char'] = suggestions[0]['insert'][:1]
            inspector = engine.inspect(state, suggestions[0]['probability'])
            return {'model': model_id, 'mode': 'word', 'fragment': fragment,
                    'reason': f'Finishing the word “{fragment}”.', 'suggestions': suggestions,
                    'inspector': inspector,
                    'latency_ms': round((time.perf_counter() - started) * 1000, 3)}
    if fragment:
        tokens = tokens + [fragment]  # the typed word is complete: predict what follows it

    state = engine.context(prefix, tokens)
    options = rank_next(engine, state, prefix, cache_names(code_only(prefix)[0], tokens), k)
    suggestions = []
    for token, probability, score, from_file in options:
        sequence = continue_greedily(engine, prefix, tokens, token, max_tokens)
        insert = render(prefix, tokens, sequence)
        suggestions.append({'token': token, 'label': LITERALS.get(token, token),
                            'insert': insert, 'first': render(prefix, tokens, [token]),
                            'tokens': sequence, 'probability': probability, 'score': score,
                            'from_file': from_file, 'select': selection(insert, sequence[-1])})
    if engine.kind == 'letter' and suggestions:
        state['first_char'] = suggestions[0]['token'][:1]
    inspector = engine.inspect(state, suggestions[0]['probability'] if suggestions else None)
    reason = (f'“{fragment}” is a new name, so predicting what follows it.' if defining and fragment
              else f'Predicting what comes after “{fragment}”.' if fragment
              else 'Predicting the next piece of code.')
    return {'model': model_id, 'mode': 'next', 'fragment': fragment, 'reason': reason,
            'suggestions': suggestions, 'inspector': inspector,
            'latency_ms': round((time.perf_counter() - started) * 1000, 3)}


def continue_greedily(engine, prefix, tokens, first, max_tokens, confidence=CONFIDENCE):
    """Extend a suggestion with the model's most likely tokens, within one statement."""
    sequence, history, text = [first], list(tokens) + [first], prefix
    text += render(prefix, tokens, [first])
    while len(sequence) < max_tokens:
        if first in LITERALS or sequence[-1] in LITERALS:
            break
        depth = bracket_depth(history)
        if sequence[-1] == ':' and depth == 0:
            break  # the end of a block header; the body belongs on the next line
        state = engine.context(text, history)
        options = rank_next(engine, state, text, cache_names(code_only(text)[0], history), POOL)
        if not options:
            break
        token = options[0][0]
        if options[0][2] / (sum(o[2] for o in options) or 1) < confidence:
            break  # stop where the model is no longer confident
        if depth == 0 and (token in STATEMENT_WORDS or token in CLOSERS or
                           (ends_operand(history[-1]) and starts_operand(token))):
            break  # two operands in a row at depth 0 means a new statement
        if token == history[-1] or (len(history) >= 3 and history[-3:-1] == [history[-1], token]):
            break  # the model is repeating itself
        piece = render(text, history, [token])
        sequence.append(token)
        history.append(token)
        text += piece
    return sequence


def complete(bundle, models, source, cursor=None, k=5, max_tokens=4):
    return [suggest(bundle, model, source, cursor, k, max_tokens) for model in models]
