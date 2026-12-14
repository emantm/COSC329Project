"""Editor autocompletion on a tiny in-memory corpus (no dataset download needed)."""
import unittest
from unittest.mock import patch

from copilot.autocomplete import (cache_names, code_only, local_names, render, spacing,
                                  suggest)
from copilot.models import NGram, SyntaxModel, slot_context
from copilot.predict import MODEL_IDS
from copilot.tokens import lex

CORPUS = [
    'def total(scores):\n    result = 0\n    for score in scores:\n        result += score\n    return result\n',
    'def average(scores):\n    if len(scores) == 0:\n        return 0\n    return total(scores) / len(scores)\n',
    'class Team:\n    def __init__(self, name):\n        self.name = name\n        self.scores = []\n',
    'def best(players):\n    return max(players, key=lambda player: player.score)\n',
]


def tiny_bundle():
    letter, word, syntax = NGram('letter'), NGram('word'), SyntaxModel()
    for source in CORPUS:
        tokens = lex(source)
        values = tuple(t.value for t in tokens)
        word.add(values)
        letter.add(' '.join(values) + ' ')
        syntax.add(source, tokens)
        syntax.add_tokens(source, tokens)
    return {'letter': letter, 'word': word, 'ast': syntax, 'candidates': sorted(word.vocabulary)}


class FormattingTests(unittest.TestCase):
    def test_python_spacing(self):
        self.assertEqual(render('x = foo', ['x', '=', 'foo'], ['(', 'a', ',', 'b', ')']), '(a, b)')
        self.assertEqual(render('return', ['return'], ['total', '(', 'scores', ')']), ' total(scores)')
        self.assertEqual(render('f(', ['f', '('], ['key', '=', '<NUM>']), 'key=0')
        self.assertEqual(render('if x', ['if', 'x'], ['==', '<STR>', ':']), ' == "":')
        self.assertEqual(spacing('return', '(', 0), ' ')
        self.assertEqual(spacing('self', '.', 0), '')

    def test_block_header_moves_to_an_indented_line(self):
        self.assertEqual(render('    def f(a):', ['def', 'f', '(', 'a', ')', ':'], ['return']), '\n        return')
        # A lambda's colon is not a block header.
        self.assertEqual(render('g = lambda x:', ['g', '=', 'lambda', 'x', ':'], ['x']), ' x')

    def test_strings_and_comments_are_detected(self):
        self.assertEqual(code_only('x = "abc')[1], 'string')
        self.assertEqual(code_only('x = 1  # note')[1], 'comment')
        self.assertEqual(code_only('x = """doc\nmore')[1], 'string')
        self.assertEqual(code_only('x = "a#b"\ny')[1], None)

    def test_file_name_cache_respects_python_positions(self):
        code = code_only('team = Team()\nteam.name = "x"\n')[0]
        self.assertEqual(local_names(code), {'team': 2, 'Team': 1})
        self.assertEqual(local_names(code, attributes=True), {'name': 1})
        self.assertFalse(cache_names(code + 'y = team', ['y', '=', 'team']))  # name after name
        self.assertEqual(cache_names('class Team', ['class', 'Team', '(']), {})
        self.assertNotIn('add', cache_names('def add(', ['def', 'add', '(']))


class ModelExtensionTests(unittest.TestCase):
    def test_fast_word_ranking_matches_brute_force(self):
        bundle = tiny_bundle()
        model = bundle['word']
        for context in [('return',), ('for', 'score', 'in'), ('unseen', 'words'), ()]:
            for n in (1, 2, 3, 5):
                fast, order, key = model.next_symbols(context, n, k=6)
                brute, _, _ = model.next_symbols(context, n, candidates=model.vocabulary, k=6)
                self.assertEqual(fast, brute, (context, n))
                expected = model.probability(context, fast[0][0], n)
                self.assertAlmostEqual(fast[0][1], expected)

    def test_slot_recovery_names_the_construct(self):
        path, errors, status = slot_context('for item in ')
        self.assertEqual(status, 'recovered')
        self.assertIn('for_statement~', path)
        path, errors, status = slot_context('def f(x):\n    return ')
        self.assertEqual((status, errors), ('parsed', 0))
        self.assertIn('return_statement', path)
        # The marker never merges with a name typed right before it.
        self.assertIn('function_definition~', slot_context('def add')[0])

    def test_ast_token_training_parses_only_prefixes(self):
        source = 'team = score\n'
        with patch('copilot.models.slot_context', return_value=(('identifier',), 0, 'parsed')) as context:
            SyntaxModel().add_tokens(source, lex(source))
        self.assertEqual([c.args[0] for c in context.call_args_list], ['', 'team ', 'team = '])

    def test_ast_token_tables_cover_operators(self):
        syntax = tiny_bundle()['ast']
        self.assertGreater(syntax.token_examples, 0)
        self.assertIn('(', syntax.next_unigram)
        self.assertIn(':', syntax.next_unigram)


class SuggestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = tiny_bundle()

    def test_every_model_finishes_a_keyword(self):
        for model in MODEL_IDS:
            result = suggest(self.bundle, model, 'def f(scores):\n    ret')
            self.assertEqual(result['mode'], 'word', model)
            self.assertEqual(result['suggestions'][0]['insert'], 'urn', model)

    def test_every_model_suggests_insertable_next_code(self):
        for model in MODEL_IDS:
            result = suggest(self.bundle, model, 'def best(players):\n    return ')
            self.assertEqual(result['mode'], 'next', model)
            self.assertTrue(result['suggestions'], model)
            for suggestion in result['suggestions']:
                self.assertNotIn('<STR>', suggestion['insert'])
                self.assertNotIn('<NUM>', suggestion['insert'])
                self.assertTrue(suggestion['insert'].strip(), model)

    def test_new_name_after_def_predicts_what_follows(self):
        result = suggest(self.bundle, 'ast', 'def tot')
        self.assertEqual(result['mode'], 'next')
        self.assertIn('(', [s['token'] for s in result['suggestions']])

    def test_completes_names_from_the_users_file(self):
        result = suggest(self.bundle, 'word-3', 'goals_scored = 3\nprint(goals_')
        self.assertEqual(result['suggestions'][0]['token'], 'goals_scored')
        self.assertTrue(result['suggestions'][0]['from_file'])

    def test_only_code_before_the_cursor_is_used(self):
        before = suggest(self.bundle, 'word-3', 'return ', cursor=7)
        after = suggest(self.bundle, 'word-3', 'return \nsecret_name = 1', cursor=7)
        self.assertEqual(before['suggestions'], after['suggestions'])

    def test_no_suggestions_inside_strings_comments_or_words(self):
        for source, cursor in [('x = "ret', None), ('# ret', None), ('return', 3)]:
            result = suggest(self.bundle, 'ast', source, cursor)
            self.assertEqual(result['mode'], 'none')
            self.assertEqual(result['suggestions'], [])

    def test_inspector_reports_context_and_backoff(self):
        word = suggest(self.bundle, 'word-4', 'zzz yyy return ')['inspector']
        self.assertEqual(word['requested_context'], ['zzz', 'yyy', 'return'])
        self.assertTrue(word['backoff'])
        self.assertEqual(word['matched_context'], ['return'])
        letter = suggest(self.bundle, 'letter-3', 'return ')['inspector']
        self.assertIn('first_char_probability', letter)
        ast = suggest(self.bundle, 'ast', 'for item in ')['inspector']
        self.assertEqual(ast['slot'], 'recovered')
        self.assertIn('context_level', ast)

    def test_literal_suggestions_select_their_placeholder(self):
        result = suggest(self.bundle, 'word-2', 'x = ', max_tokens=1)
        for suggestion in result['suggestions']:
            if suggestion['token'] == '<NUM>':
                start, end = suggestion['select']
                self.assertEqual(suggestion['insert'][start:end], '0')

    def test_cursor_must_be_inside_source(self):
        with self.assertRaises(ValueError):
            suggest(self.bundle, 'ast', 'abc', cursor=4)


if __name__ == '__main__':
    unittest.main()
