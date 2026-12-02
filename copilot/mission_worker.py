"""Isolated worker for five small, curated function exercises.

This is a restricted teaching runner, not a general-purpose Python sandbox.
Only the syntax required by the exercises is accepted, with no calls, imports,
attributes, subscripts, or access to builtins. The parent imposes a wall timeout.
"""
import ast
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

ALLOWED = {
    ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Return, ast.Assign,
    ast.AugAssign, ast.For, ast.If, ast.Compare, ast.BinOp, ast.Name, ast.Load,
    ast.Store, ast.Constant, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv,
    ast.Mod, ast.Eq, ast.NotEq, ast.Gt, ast.GtE, ast.Lt, ast.LtE, ast.And,
    ast.Or, ast.BoolOp, ast.UnaryOp, ast.Not, ast.UAdd, ast.USub, ast.Pass,
    ast.Break, ast.Continue, ast.Expr,
}


class CodeSyntaxError(ValueError):
    def __init__(self, message, line):
        super().__init__(message)
        self.line = line


def validate(payload):
    code = payload['code']
    if not isinstance(code, str) or len(code) > 4000:
        raise ValueError('Keep this short exercise under 4,000 characters.')
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError) as error:
        line = getattr(error, 'lineno', None)
        location = f'line {line}' if line else 'the code'
        raise CodeSyntaxError(
            f'Check {location} for a missing keyword, colon, or incorrect indentation.', line
        ) from None
    nodes = list(ast.walk(tree))
    if len(nodes) > 300:
        raise ValueError('This exercise needs only a few lines. Try a shorter version.')
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        raise ValueError('Keep one function for this exercise, with no code outside it.')
    function = tree.body[0]
    if function.name != payload['function_name']:
        raise ValueError(f'Keep the function name {payload["function_name"]} so the checks can find it.')
    args = function.args
    if ([a.arg for a in args.args] != payload['arguments'] or args.posonlyargs or
            args.kwonlyargs or args.defaults or args.kw_defaults or args.vararg or args.kwarg or
            function.decorator_list or function.returns or any(a.annotation for a in args.args)):
        raise ValueError('Keep the original function name and inputs from the exercise.')
    for node in nodes:
        if type(node) not in ALLOWED:
            raise ValueError('Use the exercise’s basic Python only: calculations, loops, conditions, and return. Imports and function calls are not needed.')
        if isinstance(node, ast.FunctionDef) and node is not function:
            raise ValueError('One function is enough for this exercise.')
        if isinstance(node, ast.Name) and (node.id.startswith('_') or len(node.id) > 40):
            raise ValueError('Use simple variable names for this exercise.')
        if isinstance(node, ast.Constant):
            value = node.value
            if type(value) not in (int, float, str, bool, type(None)):
                raise ValueError('Use ordinary numbers or short text in this exercise.')
            if isinstance(value, str) and len(value) > 64:
                raise ValueError('This exercise needs only short text values.')
            if isinstance(value, (int, float)) and (not math.isfinite(value) or abs(value) > 10000):
                raise ValueError('Keep numbers between -10,000 and 10,000 for this exercise.')
        if isinstance(node, ast.For):
            if not isinstance(node.iter, ast.Name) or node.iter.id not in payload['arguments']:
                raise ValueError('Loop directly over the list supplied to the function.')
            if any(isinstance(child, ast.For) for statement in node.body for child in ast.walk(statement)):
                raise ValueError('This exercise only needs one loop at a time.')
    return tree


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
