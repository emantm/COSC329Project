"""Add-one n-grams and a tolerant, syntax-context identifier predictor."""
from collections import Counter, defaultdict
from functools import lru_cache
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


class SyntaxModel:
    def __init__(self):
        self.specific = defaultdict(Counter)
        self.structural = defaultdict(Counter)
        self.unigram = Counter()
        self.training_examples = 0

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
