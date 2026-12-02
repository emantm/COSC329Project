import json
import subprocess
import unittest
from unittest.mock import patch

from copilot.missions import (MISSIONS, check_mission, get_mission, public_missions,
                              suggestion_prefix)


class MissionTests(unittest.TestCase):
    def test_public_missions_have_examples_but_no_runner_inputs(self):
        missions = public_missions()
        self.assertEqual(len(missions), 5)
        self.assertEqual(len({mission['id'] for mission in missions}), 5)
        self.assertEqual([mission['title'] for mission in missions],
                         ['Win percentage', 'Total score', 'Count wins', 'Match points', 'Bonus points'])
        for mission in missions:
            self.assertEqual(mission['starter_code'].count('___'), 1)
            self.assertTrue(mission['examples'])
            self.assertNotIn('tests', mission)
            self.assertNotIn('arguments', mission)

    def test_every_intended_answer_passes_real_python_checks(self):
        self.assertEqual(len(MISSIONS), 5)
        for mission, keyword in zip(MISSIONS, ('return', 'for', 'if', 'else', 'and')):
            with self.subTest(mission=mission['id']):
                result = check_mission(mission['id'], mission['starter_code'].replace('___', keyword))
                self.assertTrue(result['passed'], result)
                self.assertEqual(result['passed_count'], result['total'])
                self.assertEqual(len(result['tests']), 5)
                self.assertEqual(result['message'], 'All checks passed.')

    def test_match_points_checks_both_branches_and_equality(self):
        mission = get_mission('award-points')
        code = mission['starter_code'].replace('___', 'else').replace('scored >= target', 'scored > target')
        result = check_mission(mission['id'], code)
        self.assertFalse(result['passed'])
        self.assertFalse(result['tests'][1]['passed'])
        self.assertEqual(result['tests'][1]['actual'], '0')
        self.assertEqual(result['tests'][1]['expected'], '3')

    def test_bonus_points_requires_both_conditions(self):
        mission = get_mission('earns-bonus')
        result = check_mission(mission['id'], mission['starter_code'].replace('___', 'or'))
        self.assertFalse(result['passed'])
        self.assertEqual(result['passed_count'], 3)
        self.assertFalse(result['tests'][2]['passed'])
        self.assertFalse(result['tests'][3]['passed'])

    def test_wrong_return_value_fails_expected_outputs(self):
        mission = get_mission('win-percentage')
        code = mission['starter_code'].replace('___ wins / games * 100', 'return wins')
        result = check_mission(mission['id'], code)
        self.assertFalse(result['passed'])
        self.assertEqual(result['passed_count'], 2)
        self.assertEqual(result['tests'][0]['actual'], '2')
        self.assertEqual(result['tests'][0]['expected'], '50')

    def test_zero_game_case_finds_division_by_zero(self):
        result = check_mission('win-percentage',
                               'def win_percentage(wins, games):\n    return wins / games * 100\n')
        self.assertFalse(result['passed'])
        self.assertEqual(result['tests'][1]['actual'], 'Division by zero')

    def test_unicode_comments_do_not_truncate_worker_payload(self):
        mission = get_mission('team-total')
        code = '# ' + '球' * 2500 + '\n' + mission['starter_code'].replace('___', 'for')
        self.assertTrue(check_mission(mission['id'], code)['passed'])

    def test_blank_and_syntax_errors_are_friendly(self):
        mission = get_mission('team-total')
        blank = check_mission(mission['id'], mission['starter_code'])
        self.assertIn('still a blank', blank['message'])
        syntax = check_mission(mission['id'], 'def team_total(scores)\n    return 0')
        self.assertIn('line 1', syntax['message'])
        self.assertNotIn('Traceback', json.dumps(syntax))

    def test_wrong_suggestion_explains_retry_and_correct_answer_passes(self):
        mission = get_mission('win-percentage')
        wrong = check_mission(mission['id'], mission['starter_code'].replace('___', 'self'))
        self.assertFalse(wrong['passed'])
        self.assertIn('“self” does not complete line 4', wrong['message'])
        self.assertIn('select Hint', wrong['message'])
        self.assertNotIn('Copilot suggestions can be wrong', wrong['message'])
        self.assertNotIn('return', wrong['message'])
        self.assertTrue(all(test['actual'] == 'Not run' for test in wrong['tests']))
        corrected = check_mission(mission['id'], mission['starter_code'].replace('___', 'return'))
        self.assertTrue(corrected['passed'])
        self.assertEqual(corrected['passed_count'], 5)

    def test_edited_indentation_is_not_reported_as_a_bad_suggestion(self):
        mission = get_mission('win-percentage')
        source = mission['starter_code'].replace('___', 'return').replace(
            '    return wins / games * 100', '  return wins / games * 100')
        result = check_mission(mission['id'], source)
        self.assertFalse(result['passed'])
        self.assertIn('line 4', result['message'])
        self.assertIn('indentation', result['message'])
        self.assertNotIn('“return” does not complete', result['message'])

    def test_calls_imports_attributes_and_infinite_loops_are_rejected(self):
        bodies = ['import os\n    return 0', 'return sum(scores)',
                  'return scores.__class__', 'while True:\n        pass']
        for body in bodies:
            with self.subTest(body=body):
                result = check_mission('team-total', 'def team_total(scores):\n    ' + body)
                self.assertFalse(result['passed'])
                self.assertEqual(result['passed_count'], 0)
                self.assertIn('basic Python', result['message'])

    def test_top_level_effects_and_changed_function_signature_are_rejected(self):
        for code in ['def other(scores):\n    return 0',
                     'def team_total(scores=[]):\n    return 0',
                     'def team_total(scores):\n    return 0\nvalue = 2']:
            result = check_mission('team-total', code)
            self.assertFalse(result['passed'])
            self.assertEqual(result['passed_count'], 0)

    def test_parent_timeout_stops_worker(self):
        with patch('copilot.missions.subprocess.run', side_effect=subprocess.TimeoutExpired('worker', 2)):
            result = check_mission('team-total', 'def team_total(scores):\n    return 0')
        self.assertFalse(result['passed'])
        self.assertIn('took too long', result['message'])

    def test_large_code_and_unknown_missions_are_rejected(self):
        for mission_id, code in [('missing', 'x'), ('team-total', 'x' * 4001),
                                 ([], 'x'), ('team-total', None)]:
            with self.assertRaises(ValueError):
                check_mission(mission_id, code)

    def test_suggestion_uses_only_prefix_with_complete_token_boundary(self):
        for mission in MISSIONS:
            prefix = suggestion_prefix(mission['id'], mission['starter_code'])
            self.assertEqual(prefix, mission['starter_code'].split('___')[0])
            self.assertTrue(prefix[-1].isspace())
            self.assertNotIn('___', prefix)
        for code in ['no blank here', '___ + ___', 'team.___']:
            with self.assertRaises(ValueError):
                suggestion_prefix('team-total', code)


if __name__ == '__main__':
    unittest.main()
