"""Add-one n-grams and a tolerant, syntax-context identifier predictor."""
from collections import Counter, defaultdict
from functools import lru_cache
import keyword
import math

from .tokens import character_context, lex

UNK = '<UNK>'


class NGram:
    def __init__(self, kind, max_n=10, alpha=1.0):
        if kind not in ('letter', 'word') or not 1 <= max_n <= 10 or alpha <= 0:
            raise ValueError('Invalid n-gram configuration')
        self.kind, self.max_n, self.alpha = kind, max_n, alpha
        self.tables = [{} for _ in range(max_n)]
        self.totals = [{} for _ in range(max_n)]
        self.vocabulary = set()

    def add(self, sequence):
        self.vocabulary.update(sequence)
        for index, symbol in enumerate(sequence):
            for order in range(min(index + 1, self.max_n)):
                context = sequence[index - order:index] if order else sequence[:0]
                table = self.tables[order]
                if context not in table:
                    table[context] = Counter()
                table[context][symbol] += 1
                self.totals[order][context] = self.totals[order].get(context, 0) + 1

    def probability(self, context, symbol, n):
        if not 1 <= n <= self.max_n:
            raise ValueError('n outside trained range')
        symbol = symbol if symbol in self.vocabulary else UNK
        for order in range(min(n - 1, len(context)), -1, -1):
            key = context[-order:] if order else context[:0]
            counts = self.tables[order].get(key)
            if counts:
                return (counts.get(symbol, 0) + self.alpha) / (
                    self.totals[order][key] + self.alpha * (len(self.vocabulary) + 1))
        return 1 / (len(self.vocabulary) + 1)

    def resolve(self, context, n):
        """Longest observed context suffix an n-gram may use: (order, key)."""
        if not 1 <= n <= self.max_n:
            raise ValueError('n outside trained range')
        for order in range(min(n - 1, len(context)), -1, -1):
            key = context[-order:] if order else context[:0]
            if self.tables[order].get(key):
                return order, key
        return 0, context[:0]

    def smoothed(self, order, key, symbol):
        """Add-one probability of symbol after an already resolved context."""
        counts = self.tables[order].get(key) or {}
        symbol = symbol if symbol in self.vocabulary else UNK
        return (counts.get(symbol, 0) + self.alpha) / (
            self.totals[order].get(key, 0) + self.alpha * (len(self.vocabulary) + 1))

    def backoff_counts(self, context, order, symbol):
        """Counts from the matched order down to unigrams, used to break ties."""
        return tuple(self.tables[o].get(context[-o:] if o else context[:0], {}).get(symbol, 0)
                     for o in range(order, -1, -1))

    def next_symbols(self, context, n, candidates=None, k=5):
        """Rank possible next symbols by smoothed probability (open vocabulary)."""
        order, key = self.resolve(context, n)
        pool = candidates
        if pool is None:
            # Unseen symbols tie at the matched order and are ordered by shorter
            # contexts, so collecting observed symbols order by order is exact.
            pool = set()
            for lower in range(order, -1, -1):
                pool.update(self.tables[lower].get(context[-lower:] if lower else context[:0], ()))
                if len(pool) >= k:
                    break
        scored = sorted(((self.smoothed(order, key, s), self.backoff_counts(context, order, s), s)
                         for s in pool), key=lambda item: (-item[0], tuple(-c for c in item[1]), item[2]))
        return [(s, p) for p, _, s in scored[:k]], order, key

    def rank(self, tokens, candidates, n, k=3):
        if not candidates:
            return []
        if self.kind == 'word':
            context = tuple(tokens[-(n - 1):]) if n > 1 else ()
            scores = [(self.probability(context, word, n), word) for word in candidates]
        else:
            context = character_context(tokens[-10:])
            cache = {}

            def log_probability(history, char):
                key = (history[-(n - 1):] if n > 1 else '', char)
                if key not in cache:
                    cache[key] = math.log(self.probability(key[0], char, n))
                return cache[key]

            scores = []
            for word in candidates:
                history, score = context, 0.0
                # Space marks the lexical boundary after a complete identifier.
                for char in word + ' ':
                    score += log_probability(history, char)
                    history += char
                scores.append((score, word))
        return [word for _, word in sorted(scores, key=lambda pair: (-pair[0], pair[1]))[:k]]


@lru_cache(maxsize=1)
def parser():
    from tree_sitter import Language, Parser
    import tree_sitter_python
    return Parser(Language(tree_sitter_python.language()))


def tree_errors(node):
    pending, errors = [node], 0
    while pending:
        current = pending.pop()
        errors += int(current.type == 'ERROR' or current.is_missing)
        pending.extend(current.children)
    return errors


def syntax_context(source):
    marker = '__COSC_CURSOR__'
    raw = (source + marker).encode('utf-8')
    tree = parser().parse(raw)
    start = len(source.encode('utf-8'))
    node = tree.root_node.descendant_for_byte_range(start, start + len(marker))
    ancestors = []
    while node is not None and len(ancestors) < 4:
        if node.is_named:
            ancestors.append(node.type)
        node = node.parent
    return tuple(ancestors), tree_errors(tree.root_node)


CONSTRUCTS = {'for': 'for_statement', 'if': 'if_statement', 'elif': 'elif_clause',
              'else': 'else_clause', 'while': 'while_statement', 'def': 'function_definition',
              'class': 'class_definition', 'with': 'with_statement', 'return': 'return_statement',
              'import': 'import_statement', 'from': 'import_from_statement', 'try': 'try_statement',
              'except': 'except_clause', 'raise': 'raise_statement', 'assert': 'assert_statement',
              'lambda': 'lambda', 'del': 'delete_statement', 'async': 'function_definition',
              '@': 'decorator'}
BRACKETS = {'(': 'argument_list', '[': 'list_or_subscript', '{': 'dictionary_or_set'}


def recover(error, slot):
    """Name the construct an ERROR node was probably meant to be, from its children.

    Returns recovered node types (innermost first), each marked with '~', or [].
    """
    children = [c for c in error.children if c.end_byte <= slot]
    if not children:
        return []
    recovered, stack = [], []
    for child in children:
        if child.type in BRACKETS:
            stack.append(child.type)
        elif child.type in (')', ']', '}') and stack:
            stack.pop()
    if stack:
        recovered.append(BRACKETS[stack[-1]] + '~')
    first = children[0].type
    if first in CONSTRUCTS:
        recovered.append(CONSTRUCTS[first] + '~')
    elif any(c.type in ('=', 'augmented_assignment') for c in children):
        recovered.append('assignment~')
    return recovered


def slot_context(source):
    """Syntax path at a completion slot, its parse errors, and the recovery status.

    Unlike syntax_context, the marker never merges with a name typed just before it,
    so 'def add' is parsed as a complete name followed by an empty slot. An ERROR
    ancestor is replaced by the construct recovered from its children when possible.
    Status is 'parsed', 'recovered' or 'unparsed'.
    """
    marker = '__COSC_CURSOR__'
    gap = ' ' if source[-1:].isalnum() or source[-1:] == '_' else ''
    prefix = (source + gap).encode('utf-8')
    tree = parser().parse(prefix + marker.encode())
    current = tree.root_node.descendant_for_byte_range(len(prefix), len(prefix) + len(marker))
    path, status = [], 'parsed'
    while current is not None and len(path) < 4:
        if current.type == 'ERROR':
            recovered = recover(current, len(prefix))
            path.extend(recovered or ['ERROR'])
            status = 'recovered' if recovered and status != 'unparsed' else 'unparsed'
        elif current.is_named:
            path.append(current.type)
        current = current.parent
    return tuple(path[:4]), tree_errors(tree.root_node), status


def token_kind(token):
    """Generalise a previous token: user names share one class, keywords stay exact."""
    if token[:1].isalpha() or token[:1] == '_':
        return token if keyword.iskeyword(token) else '<NAME>'
    return token


class SyntaxModel:
    # Most specific first; prediction uses the first level whose context was observed.
    LEVELS = ('syntax path + previous token', 'parent node + previous token',
              'syntax path + previous token kind', 'parent node + previous token kind',
              'syntax path only', 'token frequency only')

    def __init__(self):
        self.specific = defaultdict(Counter)
        self.structural = defaultdict(Counter)
        self.unigram = Counter()
        self.training_examples = 0
        # Next-token tables over every token kind (names, keywords, operators, literals).
        self.next_tables = [defaultdict(Counter) for _ in self.LEVELS]
        self.token_examples = 0

    @staticmethod
    def level_keys(structure, previous):
        kind = token_kind(previous)
        return [(structure, previous), (structure[:2], previous), (structure, kind),
                (structure[:2], kind), structure, ()]

    def add_tokens(self, source, tokens, limit=400):
        """Learn next-token counts at evenly spread positions, parsing prefixes only."""
        positions = list(range(len(tokens)))
        if len(positions) > limit:
            positions = [positions[i * len(positions) // limit] for i in range(limit)]
        for index in positions:
            token = tokens[index]
            structure, _, _ = slot_context(source[:token.offset])
            previous = tokens[index - 1].value if index else ''
            for table, key in zip(self.next_tables, self.level_keys(structure, previous)):
                table[key][token.value] += 1
            self.token_examples += 1

    @property
    def next_unigram(self):
        return self.next_tables[-1][()]

    def score_tokens(self, structure, previous, candidates):
        """Add-one probabilities at the most specific observed context, plus tie-breaks."""
        levels = [table.get(key) for table, key in
                  zip(self.next_tables, self.level_keys(structure, previous))]
        level = next(i for i, counts in enumerate(levels) if counts)
        counts = levels[level]
        denominator = sum(counts.values()) + len(self.next_unigram) + 1
        scored = []
        for word in candidates:
            keys = tuple((levels[i] or {}).get(word, 0) for i in range(level, len(levels)))
            scored.append(((counts.get(word, 0) + 1) / denominator, keys, word))
        scored.sort(key=lambda item: (-item[0], tuple(-c for c in item[1]), item[2]))
        return scored, level

    def add(self, source, tokens, limit=64):
        targets = [i for i, token in enumerate(tokens) if token.identifier]
        # Evenly spread prefix-only training probes. No future source is parsed.
        if len(targets) > limit:
            targets = [targets[i * len(targets) // limit] for i in range(limit)]
        for index in targets:
            token = tokens[index]
            structure, _ = syntax_context(source[:token.offset])
            previous = tokens[index - 1].value if index else ''
            self.specific[(structure, previous)][token.value] += 1
            self.structural[structure][token.value] += 1
            self.unigram[token.value] += 1
            self.training_examples += 1

    def ranked_candidates(self, source, tokens, candidates):
        """Return the learned ordering before the prefix-only parser filter."""
        structure, _ = syntax_context(source)
        previous = tokens[-1] if tokens else ''
        counts = (self.specific.get((structure, previous)) or
                  self.structural.get(structure) or self.unigram)
        # Add-one smoothing; unigram frequency provides a deterministic tie break.
        return sorted(candidates, key=lambda w: (-counts.get(w, 0), -self.unigram[w], w))

    def rank(self, source, tokens, candidates, k=3):
        if not candidates:
            return []
        _, base_errors = syntax_context(source)
        ranked = self.ranked_candidates(source, tokens, candidates)
        valid = []
        for word in ranked[:20]:
            errors = tree_errors(parser().parse((source + word).encode()).root_node)
            if errors <= base_errors:
                valid.append(word)
            if len(valid) == k:
                return valid
        return valid or ranked[:k]
