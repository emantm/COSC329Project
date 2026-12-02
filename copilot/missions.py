"""Five Code Quest exercises and a bounded, isolated Python test runner."""
import json
from pathlib import Path
import re
import subprocess
import sys

MAX_CODE_LENGTH = 4000
BLANK = '___'

MISSIONS = [
    {
        'id': 'win-percentage',
        'title': 'Win percentage',
        'description': 'Calculate wins as a percentage of games played.',
        'instruction': 'Replace ___ with the keyword that sends the answer back.',
        'starter_code': ('def win_percentage(wins, games):\n'
                         '    if games == 0:\n'
                         '        return 0\n'
                         '    ___ wins / games * 100\n'),
        'hint': 'Use return to send the calculated percentage back from the function.',
        'explanation': 'return sends a value back to the code that called a function. The zero-game check avoids division by zero.',
        'function_name': 'win_percentage',
        'arguments': ['wins', 'games'],
        'concept': 'Returning a value',
        'difficulty': 'Basic',
        'examples': [{'input': 'win_percentage(2, 4)', 'expected': '50'},
                     {'input': 'win_percentage(0, 0)', 'expected': '0'}],
        'tests': [
            ('Two wins out of four games', [2, 4], 50),
            ('No games played', [0, 0], 0),
            ('No wins in five games', [0, 5], 0),
            ('Five wins out of five games', [5, 5], 100),
            ('Three wins out of eight games', [3, 8], 37.5),
        ],
    },
    {
        'id': 'team-total',
        'title': 'Total score',
        'description': 'Find the total points scored across several games.',
        'instruction': 'Replace ___ with the keyword that visits each score.',
        'starter_code': ('def team_total(scores):\n'
                         '    total = 0\n'
                         '    ___ score in scores:\n'
                         '        total += score\n'
                         '    return total\n'),
        'hint': 'Use a for loop to visit each score in the list, one at a time.',
        'explanation': 'A for loop repeats its body once for each item. Adding each score to total produces the sum; an empty list leaves total at zero.',
        'function_name': 'team_total',
        'arguments': ['scores'],
        'concept': 'Looping through a list',
        'difficulty': 'Basic',
        'examples': [{'input': 'team_total([10, 20, 15])', 'expected': '45'},
                     {'input': 'team_total([])', 'expected': '0'}],
        'tests': [
            ('Three game scores', [[10, 20, 15]], 45),
            ('An empty score list', [[]], 0),
            ('A zero-point game', [[0]], 0),
            ('A score adjustment', [[-3, 8]], 5),
            ('Fractional practice points', [[1.5, 2.5]], 4),
        ],
    },
    {
        'id': 'count-wins',
        'title': 'Count wins',
        'description': 'Results use W for a win and L for a loss. Count only the wins.',
        'instruction': 'Replace ___ with the keyword that checks whether a result is W.',
        'starter_code': ('def count_wins(results):\n'
                         '    wins = 0\n'
                         '    for result in results:\n'
                         '        ___ result == "W":\n'
                         '            wins += 1\n'
                         '    return wins\n'),
        'hint': 'Use an if statement to add a win only when result == "W" is true.',
        'explanation': 'An if statement runs its body only when the condition is true. Here, the counter increases for W and stays unchanged for L.',
        'function_name': 'count_wins',
        'arguments': ['results'],
        'concept': 'Making a decision',
        'difficulty': 'Basic',
        'examples': [{'input': 'count_wins(["W", "L", "W"])', 'expected': '2'},
                     {'input': 'count_wins([])', 'expected': '0'}],
        'tests': [
            ('Two wins and a loss', [['W', 'L', 'W']], 2),
            ('No games yet', [[]], 0),
            ('Three wins in a row', [['W', 'W', 'W']], 3),
            ('A season without a win', [['L', 'L']], 0),
            ('A single win', [['W']], 1),
        ],
    },
    {
        'id': 'award-points',
        'title': 'Match points',
        'description': 'Award three points when a score reaches the target, and zero otherwise.',
        'instruction': 'Replace ___ with the keyword for the alternative case.',
        'starter_code': ('def award_points(scored, target):\n'
                         '    if scored >= target:\n'
                         '        return 3\n'
                         '    ___:\n'
                         '        return 0\n'),
        'hint': 'Use else for the branch that runs when the if condition is false.',
        'explanation': 'else runs its branch when the preceding if condition is false. A score at or above the target returns three points; a lower score returns zero.',
        'function_name': 'award_points',
        'arguments': ['scored', 'target'],
        'concept': 'Choosing an alternative',
        'difficulty': 'Basic',
        'examples': [{'input': 'award_points(12, 10)', 'expected': '3'},
                     {'input': 'award_points(9, 10)', 'expected': '0'}],
        'tests': [
            ('Score above the target', [12, 10], 3),
            ('Score equal to the target', [10, 10], 3),
            ('Score below the target', [9, 10], 0),
            ('Zero score and zero target', [0, 0], 3),
            ('Fractional score below the target', [4.5, 5], 0),
        ],
    },
    {
        'id': 'earns-bonus',
        'title': 'Bonus points',
        'description': 'Return one when a player has at least ten points and five assists, or zero otherwise.',
        'instruction': 'Replace ___ with the keyword that requires both conditions to be true.',
        'starter_code': ('def earns_bonus(points, assists):\n'
                         '    if points >= 10 ___ assists >= 5:\n'
                         '        return 1\n'
                         '    else:\n'
                         '        return 0\n'),
        'hint': 'Use and to require both points >= 10 and assists >= 5.',
        'explanation': 'and is true only when both conditions are true. Meeting just the points threshold or just the assists threshold is not enough.',
        'function_name': 'earns_bonus',
        'arguments': ['points', 'assists'],
        'concept': 'Combining conditions',
        'difficulty': 'Basic',
        'examples': [{'input': 'earns_bonus(10, 5)', 'expected': '1'},
                     {'input': 'earns_bonus(10, 4)', 'expected': '0'}],
        'tests': [
            ('Both thresholds met exactly', [10, 5], 1),
            ('Both thresholds exceeded', [20, 8], 1),
            ('Points below the threshold', [9, 5], 0),
            ('Assists below the threshold', [10, 4], 0),
            ('Both values below the thresholds', [0, 0], 0),
        ],
    },
]


def get_mission(mission_id):
    if not isinstance(mission_id, str):
        raise ValueError('Choose an exercise to continue.')
    for mission in MISSIONS:
        if mission['id'] == mission_id:
            return mission
    raise ValueError('That exercise could not be found. Choose one of the five exercises.')


def public_missions():
    hidden = {'arguments', 'tests'}
    return [dict({key: value for key, value in mission.items() if key not in hidden}, blank=BLANK)
            for mission in MISSIONS]


def validate_code(code):
    if not isinstance(code, str) or not code.strip():
        raise ValueError('Add some Python code before checking it.')
    if len(code) > MAX_CODE_LENGTH:
        raise ValueError('Keep this exercise under 4,000 characters.')


def suggestion_prefix(mission_id, code):
    get_mission(mission_id)
    validate_code(code)
    blanks = list(re.finditer(r'\b___\b', code))
    if len(blanks) != 1:
        raise ValueError('Keep exactly one ___ in the code to ask for suggestions.')
    # The complete() interface recognizes a trailing identifier as a partial word.
    # A valid exercise blank follows whitespace, so complete tokens stay complete.
    prefix = code[:blanks[0].start()]
    if prefix and not prefix[-1].isspace():
        raise ValueError('Put a space before ___ so the copilot can read the earlier words.')
    return prefix


def failed_checks(mission, message, actual='Not run'):
    return {'passed': False, 'passed_count': 0, 'total': len(mission['tests']),
            'tests': [{'label': label, 'passed': False, 'expected': str(expected), 'actual': actual}
                      for label, _, expected in mission['tests']], 'message': message}


def check_mission(mission_id, code):
    mission = get_mission(mission_id)
    validate_code(code)
    if re.search(r'\b___\b', code):
        return failed_checks(mission, 'There is still a blank. Choose a suggestion or replace ___ with a word first.')
    payload = {'code': code, 'function_name': mission['function_name'],
               'arguments': mission['arguments'], 'tests': mission['tests']}
    worker = Path(__file__).with_name('mission_worker.py')
    try:
        process = subprocess.run([sys.executable, '-I', '-S', '-B', str(worker)],
                                 input=json.dumps(payload), capture_output=True, text=True,
                                 timeout=2, check=False)
    except subprocess.TimeoutExpired:
        return failed_checks(mission, 'The check took too long and was stopped. Keep the code to the exercise.')
    if process.returncode != 0:
        return failed_checks(mission, 'The check was stopped. Try a shorter calculation or reset this exercise.')
    try:
        result = json.loads(process.stdout)
    except (ValueError, TypeError):
        return failed_checks(mission, 'The check could not finish. Reset the exercise and try again.')
    if result.get('error'):
        message = result['error']
        if result.get('error_kind') == 'syntax':
            before, _, after = mission['starter_code'].partition(BLANK)
            if code.startswith(before) and code.endswith(after):
                end = len(code) - len(after) if after else len(code)
                word = code[len(before):end]
                if word.isidentifier():
                    location = f' on line {result["line"]}' if result.get('line') else ''
                    message = (f'The word “{word}” does not fit this gap{location}. '
                               'Copilot suggestions can be wrong. Try another word or open Hint.')
        return failed_checks(mission, message)
    tests = result['tests']
    passed_count = sum(test['passed'] for test in tests)
    passed = passed_count == len(tests)
    message = ('All checks passed.' if passed else
               f'{passed_count} of {len(tests)} checks passed. Try another word or adjust your code.')
    return {'passed': passed, 'passed_count': passed_count, 'total': len(tests),
            'tests': tests, 'message': message}
