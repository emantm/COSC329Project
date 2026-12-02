import io
import unittest
from unittest.mock import patch

from copilot.evaluate import edit_distance
from copilot.models import NGram, SyntaxModel, UNK, syntax_context
from copilot.predict import MODEL_IDS, complete
from copilot.tokens import lex, split_fragment


class NGramTests(unittest.TestCase):
    def test_all_orders_have_normalized_smoothed_distributions(self):
        for kind, sequence, context in [('letter', 'ababc', 'ab'),
                                        ('word', ('a', 'b', 'a', 'b', 'c'), ('a', 'b'))]:
            model = NGram(kind)
            model.add(sequence)
            for n in range(1, 11):
                probabilities = [model.probability(context, symbol, n)
                                 for symbol in sorted(model.vocabulary) + [UNK]]
                self.assertAlmostEqual(sum(probabilities), 1)
                self.assertTrue(all(p > 0 for p in probabilities))

    def test_add_one_and_unseen_context_backoff(self):
        model = NGram('letter')
        model.add('aab')
        self.assertAlmostEqual(model.probability('', 'a', 1), 3 / 6)
        self.assertAlmostEqual(model.probability('a', 'b', 2), 2 / 5)
        self.assertAlmostEqual(model.probability('zz', 'b', 3), model.probability('', 'b', 1))

    def test_documents_do_not_create_cross_file_ngrams(self):
        model = NGram('word')
        model.add(('home', 'wins'))
        model.add(('away', 'loses'))
        self.assertNotIn(('wins',), model.tables[1])
        self.assertEqual(model.tables[1][('home',)]['wins'], 1)

    def test_order_changes_prediction_and_unigram_ignores_history(self):
        model = NGram('word')
        model.add(('a', 'x', 'a', 'x', 'b', 'y'))
        self.assertEqual(model.rank(('b',), ['x', 'y'], 2, 1), ['y'])
        self.assertEqual(model.rank(('b',), ['x', 'y'], 1, 1), ['x'])

    def test_invalid_order_and_alpha(self):
        with self.assertRaises(ValueError):
            NGram('letter', alpha=0)
        with self.assertRaises(ValueError):
            NGram('letter').probability('', 'a', 11)


class SyntaxTests(unittest.TestCase):
    def test_error_recovery_and_unicode_byte_offsets(self):
        structure, errors = syntax_context('équipe = []\nfor item in [')
        self.assertTrue(structure)
        self.assertGreater(errors, 0)
        self.assertIn('identifier', syntax_context('équipe.')[0])

    def test_ast_training_parses_only_prefixes(self):
        source = 'team = score\n'
        with patch('copilot.models.syntax_context', return_value=(('identifier',), 0)) as context:
            model = SyntaxModel()
            model.add(source, lex(source))
        self.assertEqual([c.args[0] for c in context.call_args_list], ['', 'team = '])
        self.assertEqual(model.training_examples, 2)

    def test_ast_prediction_on_incomplete_function(self):
        model = SyntaxModel()
        source = 'def goals(team):\n    return team\n'
        model.add(source, lex(source))
        options = model.rank('def goals(team):\n    ', ['def', 'goals', '(', 'team', ')', ':'],
                             ['return', 'team'])
        self.assertTrue(options)
        self.assertTrue(set(options) <= {'return', 'team'})


class TokenAndMetricTests(unittest.TestCase):
    def test_literals_comments_and_offsets(self):
        source = '# comment\nteam = "named player"\nscore = 42\n'
        tokens = lex(source)
        self.assertEqual([t.value for t in tokens], ['team', '=', '<STR>', 'score', '=', '<NUM>'])
        for token in tokens:
            if token.identifier:
                self.assertTrue(source[token.offset:].startswith(token.value))

    def test_incomplete_prefix_and_fragment(self):
        self.assertEqual(split_fragment('team.sc'), ('team.', 'sc'))
        self.assertEqual(split_fragment('team.équi'), ('team.', 'équi'))
        self.assertEqual([t.value for t in lex('for team in [')], ['for', 'team', 'in', '['])

    def test_edit_distance(self):
        for left, right, expected in [('', 'goal', 4), ('team', 'team', 0),
                                      ('kitten', 'sitting', 3), ('win', 'wins', 1)]:
            self.assertEqual(edit_distance(left, right), expected)

    def test_exactly_twenty_one_configurations(self):
        self.assertEqual(len(MODEL_IDS), 21)
        self.assertEqual(len(set(MODEL_IDS)), 21)


if __name__ == '__main__':
    unittest.main()
