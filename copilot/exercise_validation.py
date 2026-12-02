"""Pure static checks shared by exercise suggestions and the isolated runner.

This module never executes a candidate or inspects exercise test outcomes.
"""
import ast
import math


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


def _syntax_error(error):
    line = getattr(error, 'lineno', None)
    location = f'line {line}' if line else 'the code'
    return CodeSyntaxError(
        f'Check {location} for a missing keyword, colon, or incorrect indentation.', line)


def _read_names(expression, bound):
    for node in ast.walk(expression):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id not in bound:
            raise ValueError(f'The variable “{node.id}” on line {node.lineno} needs a value before it can be used.')


def _bound_names(statements, bound):
    """Reject reads before assignment, conservatively across branches and loops."""
    bound = set(bound)
    for statement in statements:
        if isinstance(statement, ast.Assign):
            _read_names(statement.value, bound)
            bound.update(target.id for target in statement.targets)
        elif isinstance(statement, ast.AugAssign):
            if statement.target.id not in bound:
                raise ValueError(f'The variable “{statement.target.id}” on line {statement.lineno} needs a value before it can be used.')
            _read_names(statement.value, bound)
        elif isinstance(statement, ast.For):
            _read_names(statement.iter, bound)
            _bound_names(statement.body, bound | {statement.target.id})
            _bound_names(statement.orelse, bound)
            # The list may be empty, so its loop variable is not bound afterward.
        elif isinstance(statement, ast.If):
            _read_names(statement.test, bound)
            bound = (_bound_names(statement.body, bound) &
                     _bound_names(statement.orelse, bound))
        elif isinstance(statement, (ast.Return, ast.Expr)):
            if statement.value is not None:
                _read_names(statement.value, bound)
    return bound


def validate(payload):
    code = payload['code']
    if not isinstance(code, str) or len(code) > 4000:
        raise ValueError('Keep this short exercise under 4,000 characters.')
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError) as error:
        raise _syntax_error(error) from None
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
    _bound_names(function.body, set(payload['arguments']))
    try:
        # Parsing alone permits break/continue outside a loop. Compile checks
        # placement without executing the function or applying worker limits.
        compile(tree, '<exercise>', 'exec')
    except (SyntaxError, ValueError) as error:
        raise _syntax_error(error) from None
    return tree
