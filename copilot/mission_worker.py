"""Isolated worker for five small, curated function exercises.

This is a restricted teaching runner, not a general-purpose Python sandbox.
Only the syntax required by the exercises is accepted, with no calls, imports,
attributes, subscripts, or access to builtins. The parent imposes a wall timeout.
"""
import importlib.util
from pathlib import Path
import json
import math
import sys

try:
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (1, 1))
    resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024, 256 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
except (ImportError, OSError, ValueError):
    # The syntax restrictions and parent wall timeout also apply on Windows.
    pass

# -I -S intentionally omits this script's directory from sys.path. Load only
# the owned sibling validator, without importing a package or touching limits
# in the parent web server.
_spec = importlib.util.spec_from_file_location(
    '_exercise_validation', Path(__file__).with_name('exercise_validation.py'))
_validator = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_validator)
CodeSyntaxError, validate = _validator.CodeSyntaxError, _validator.validate


def display(value):
    if value is None:
        return 'No value returned'
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return str(value) if value.bit_length() < 1024 else 'Result too large'
    if isinstance(value, float):
        return format(value, '.10g') if math.isfinite(value) else 'Result is not finite'
    if isinstance(value, str):
        return value[:120]
    if isinstance(value, list):
        return str(value[:20])[:120]
    return 'Unexpected value'


def run(payload):
    tree = validate(payload)
    namespace = {'__builtins__': {}}
    exec(compile(tree, '<exercise>', 'exec'), namespace)
    function = namespace[payload['function_name']]
    tests = []
    for label, arguments, expected in payload['tests']:
        try:
            actual = function(*arguments)
            passed = (type(actual) in (int, float) and math.isfinite(actual) and
                      math.isclose(actual, expected, rel_tol=1e-9, abs_tol=1e-9))
            shown = display(actual)
        except ZeroDivisionError:
            passed, shown = False, 'Division by zero'
        except (MemoryError, OverflowError):
            passed, shown = False, 'Calculation too large'
        except Exception:
            passed, shown = False, 'Could not calculate a result'
        tests.append({'label': label, 'passed': passed, 'expected': display(expected), 'actual': shown})
    return {'tests': tests}


if __name__ == '__main__':
    try:
        # JSON escapes can expand a 4,000-character Unicode comment substantially.
        payload = json.loads(sys.stdin.read(65536))
        result = run(payload)
    except CodeSyntaxError as error:
        result = {'error': str(error), 'error_kind': 'syntax', 'line': error.line}
    except ValueError as error:
        result = {'error': str(error)}
    except Exception:
        result = {'error': 'The check could not finish. Keep the original function and try a simple keyword.'}
    print(json.dumps(result))
