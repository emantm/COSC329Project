"""The game filters syntax, never exercise outcomes or benchmark predictions."""
import pickle
import unittest
from unittest.mock import patch

from copilot.exercise_validation import CodeSyntaxError, validate
from copilot.game_suggestions import complete_game
from copilot.missions import MISSIONS, check_mission, get_mission
from copilot.models import NGram, SyntaxModel
from copilot.predict import MODEL_IDS, complete
from copilot.tokens import lex


def small_bundle():
    # A tiny independent training fixture; no downloaded artifacts are needed.
    source = ('def pick(items, value):\n    total = 0\n    for item in items:\n'
              '        if item >= value and value > 0 or item == 0:\n'
              '            total += item\n        else:\n            pass\n    return total\n')
    tokens = lex(source)
    values = tuple(token.value for token in tokens)
    word, letter, syntax = NGram('word'), NGram('letter'), SyntaxModel()
    word.add(values)
    letter.add(' '.join(values) + ' ')
    syntax.add(source, tokens)
    return {'word': word, 'letter': letter, 'ast': syntax,
            'candidates': sorted({token.value for token in tokens if token.identifier})}


class GameSuggestionTests(unittest.TestCase):
    def test_all_models_offer_a_valid_completion_for_each_exercise(self):
        bundle = small_bundle()
        for model_id in MODEL_IDS:
            for mission, answer in zip(MISSIONS, ('return', 'for', 'if', 'else', 'and')):
                with self.subTest(model=model_id, mission=mission['id']):
                    result = complete_game(bundle, model_id, mission['id'], mission['starter_code'])
                    self.assertIn(answer, result['predictions'])
                    for word in result['predictions']:
                        tree = validate({'code': mission['starter_code'].replace('___', word),
                                         'function_name': mission['function_name'],
                                         'arguments': mission['arguments']})
                        compile(tree, '<test-game-candidate>', 'exec')

    def test_logically_wrong_bonus_choice_is_not_filtered_by_answers(self):
        mission = get_mission('earns-bonus')
        bundle = small_bundle()
        for model_id in ('word-6', 'ast'):
            result = complete_game(bundle, model_id, mission['id'], mission['starter_code'])
            self.assertIn('or', result['predictions'])
            self.assertIn('and', result['predictions'])
        result = check_mission(mission['id'], mission['starter_code'].replace('___', 'or'))
        self.assertFalse(result['passed'])
        self.assertEqual(result['passed_count'], 3)

    def test_full_training_vocabulary_is_ranked_before_filtering(self):
        candidates = [f'option{i}' for i in range(254)] + ['or', 'and']

        class RankingFixture:
            def rank(self, tokens, words, n, k):
                self.requested = (list(words), n, k)
                return words[:k]

            def ranked_candidates(self, source, tokens, words):
                self.requested = list(words)
                return words

        for model_id in ('letter-6', 'word-6', 'ast'):
            ranker = RankingFixture()
            bundle = {'candidates': candidates, 'letter': ranker, 'word': ranker, 'ast': ranker}
            mission = get_mission('earns-bonus')
            # Deliberately omit tests, examples, hints, and any answer metadata.
            metadata = {key: mission[key] for key in ('function_name', 'arguments')}
            with patch('copilot.game_suggestions.get_mission', return_value=metadata):
                result = complete_game(bundle, model_id, mission['id'], mission['starter_code'])
            self.assertEqual(result['predictions'], ['or', 'and'])
            if model_id == 'ast':
                self.assertEqual(ranker.requested, candidates)
            else:
                self.assertEqual(ranker.requested, (candidates, 6, 256))

    def test_raw_predictions_and_trained_state_are_unchanged(self):
        bundle = small_bundle()
        before_state = pickle.dumps(bundle)
        for mission in MISSIONS:
            prefix = mission['starter_code'].split('___')[0]
            for model_id in MODEL_IDS:
                before = complete(bundle, model_id, prefix)
                complete_game(bundle, model_id, mission['id'], mission['starter_code'])
                after = complete(bundle, model_id, prefix)
                for key in ('model', 'fragment', 'predictions', 'syntax_errors'):
                    self.assertEqual(before[key], after[key])
        self.assertEqual(before_state, pickle.dumps(bundle))

    def test_missing_training_keyword_is_not_injected(self):
        bundle = small_bundle()
        bundle['candidates'].remove('for')
        mission = get_mission('team-total')
        for model_id in ('word-6', 'ast'):
            self.assertEqual(complete_game(bundle, model_id, mission['id'],
                                           mission['starter_code'])['predictions'], [])

    def test_undefined_names_and_unbounded_syntax_are_excluded(self):
        payload = {'function_name': 'team_total', 'arguments': ['scores']}
        for code in (
                'def team_total(scores):\n    total = 0\n    if score in scores:\n        total += score\n    return total',
                'def team_total(scores):\n    total = 0\n    if score == 1:\n        total += score\n    return total',
                'def team_total(scores):\n    for score in scores:\n        pass\n    return score',
                'def team_total(scores):\n    while True:\n        pass',
                'def team_total(scores):\n    return sum(scores)'):
            with self.subTest(code=code), self.assertRaises(ValueError):
                validate(dict(payload, code=code))
        for keyword in ('break', 'continue'):
            with self.subTest(keyword=keyword), self.assertRaises(CodeSyntaxError):
                validate(dict(payload, code=f'def team_total(scores):\n    {keyword}'))


if __name__ == '__main__':
    unittest.main()
