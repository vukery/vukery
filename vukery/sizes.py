"""Sandi Metz's rules, measured: a class of 100 lines of code at most, a function of 10 steps, and
4 parameters.

Her rules are for Ruby, and five lines a method; here a function's size is its statements, so a
call laid out one argument a line is one step, and there are 10 of them (a looser start than
hers). A docstring, a comment or a blank line isn't code. A function or class inside another
is one step of it, and measured on its own. ``self``, ``cls``, ``*args`` and ``**kwargs`` aren't
counted as parameters: what's passed through untouched isn't what the function is about.

``vuk what smells`` holds a game to them, and vukery's own specs hold vukery (``_mpf`` aside).
"""

import ast
from collections.abc import Iterator
from dataclasses import dataclass

CLASS_LINES = 100
FUNCTION_STEPS = 10
PARAMETERS = 4

Function = ast.FunctionDef | ast.AsyncFunctionDef
NOT_PARAMETERS = ("self", "cls")


@dataclass(frozen=True)
class TooBig:
    """A class, function or list of parameters past its rule."""

    kind: str       # "class", "function" or "parameters"
    name: str
    line: int       # its class or def line, where a "# smells fine" goes
    size: int
    most: int


def too_big(tree: ast.Module, lines: list[str]) -> Iterator[TooBig]:
    """Every class, function and list of parameters in a file that's past its rule."""
    words = _docstring_lines(tree)
    for node in ast.walk(tree):
        match node:
            case ast.ClassDef() if (size := _code_lines(node, lines, words)) > CLASS_LINES:
                yield TooBig("class", node.name, node.lineno, size, CLASS_LINES)
            case ast.FunctionDef() | ast.AsyncFunctionDef():
                yield from _function(node)
            case _:
                pass


def _function(node: Function) -> Iterator[TooBig]:
    if (size := steps(node)) > FUNCTION_STEPS:
        yield TooBig("function", node.name, node.lineno, size, FUNCTION_STEPS)
    if (count := parameters(node)) > PARAMETERS:
        yield TooBig("parameters", node.name, node.lineno, count, PARAMETERS)


def steps(function: Function) -> int:
    """Its statements, and theirs (an ``if``'s body, say), but not a docstring's, nor those of a
    function or class inside it."""
    return sum(_steps(statement) for statement in function.body if not _is_docstring(statement))


def _steps(statement: ast.stmt) -> int:
    if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        return 1
    inside = [
        child
        for field in ("body", "orelse", "finalbody", "handlers", "cases")
        for child in getattr(statement, field, [])
    ]
    return 1 + sum(_steps(_as_statement(child)) for child in inside)


def _as_statement(child: ast.AST) -> ast.stmt:
    """An ``except`` or a ``case`` is a step, with its body inside it."""
    if isinstance(child, ast.stmt):
        return child
    return ast.If(test=ast.Constant(True), body=getattr(child, "body", []), orelse=[])


def parameters(function: Function) -> int:
    arguments = function.args
    named = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
    return len([argument for argument in named if argument.arg not in NOT_PARAMETERS])


def _code_lines(node: ast.stmt, lines: list[str], words: set[int]) -> int:
    first, last = node.lineno, node.end_lineno or node.lineno
    return sum(
        1
        for number in range(first, last + 1)
        if number not in words and _is_code(lines[number - 1])
    )


def _is_code(line: str) -> bool:
    stripped = line.strip()
    return bool(stripped) and not stripped.startswith("#")


def _docstring_lines(tree: ast.Module) -> set[int]:
    """The lines of every bare string: a docstring, or one that says something between steps."""
    return {
        number
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr) and _is_docstring(node)
        for number in range(node.lineno, (node.end_lineno or node.lineno) + 1)
    }


def _is_docstring(statement: ast.stmt) -> bool:
    return isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant) and (
        isinstance(statement.value.value, str)
    )
