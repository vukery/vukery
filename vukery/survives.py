"""vuk what survives: each function in a game's modes, broken in turn, and whether a spec notices.

Coverage says which code the specs ran, not what they checked. This breaks one function at a
time (a ``return`` at its top, so it does nothing) and runs the specs that run it. If they all
still pass, nothing checks what that function does: it needs a spec, or it does nothing a player
could notice and can go.

It works in a copy of the game (its ``modes/``, ``tests/`` and ``config/``; everything else is
linked), so the game's own files never change, whatever happens while it runs. One run of the
specs with coverage says which specs run each function; then, for each one broken, its most
focused specs run first (they're likeliest to notice), then the rest.

It takes a while (a minute or so for every 20 functions), so it's for before a release, like
``vuk you --entirely``. A path (``vuk what survives modes/pit``) breaks only what's under it.
"""

from __future__ import annotations

import ast
import importlib.util
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from coverage import CoverageData

COPIED = ("modes", "tests", "config")   # what a broken function's run can write to
LEFT_OUT = (".git", ".venv", "data", "log", "__pycache__", ".coverage", ".pytest_cache")
FOCUSED = 15           # the specs that run least of the code go first, one at a time
PARALLEL_FROM = 8      # more specs than this to run: on every core
FILES_FROM = 60        # more than this: run their files instead of naming each
SECONDS = 300          # a run that takes longer counts as caught: a spec would hang

Outcome = Literal["caught", "survived", "unrun"]


@dataclass(frozen=True)
class Function:
    """A function in a game's modes, and where a ``return`` goes to break it."""

    path: str          # modes/pit/mode.py
    line: int          # its ``def``
    name: str
    body_line: int     # its first statement after the docstring
    indent: int
    is_generator: bool

    @property
    def where(self) -> str:
        return f"{self.path}:{self.line} {self.name}"

    def broken(self, source: str) -> str:
        """Its file's source with this function doing nothing."""
        lines = source.splitlines(keepends=True)
        pad = " " * self.indent
        stub = f"{pad}return\n" + (f"{pad}yield\n" if self.is_generator else "")
        return "".join([*lines[: self.body_line - 1], stub, *lines[self.body_line - 1 :]])


@dataclass(frozen=True)
class Result:
    function: Function
    outcome: Outcome


def functions(game_dir: Path, under: str = "") -> list[Function]:
    """Every function in ``modes/`` that does something (not only a docstring, ``pass`` or a bare
    ``return``), in file order. ``under``: only those in that file or folder."""
    files = sorted((game_dir / "modes").rglob("*.py"))
    found = [function for file in files for function in _functions_in(game_dir, file, under)]
    return sorted(found, key=lambda f: (f.path, f.line))


def _functions_in(game_dir: Path, file: Path, under: str) -> Iterator[Function]:
    path = file.relative_to(game_dir).as_posix()
    if "__pycache__" in file.parts or not _is_under(path, under):
        return
    for node in ast.walk(ast.parse(file.read_text(), filename=path)):
        if (function := _function(path, node)) is not None:
            yield function


def _function(path: str, node: ast.AST) -> Function | None:
    """A function that does something, to break; None for anything else."""
    if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        return None
    body = node.body[1:] if _is_docstring(node.body[0]) else node.body
    if not body or _does_nothing(body):
        return None
    return Function(
        path=path,
        line=node.lineno,
        name=node.name,
        body_line=body[0].lineno,
        indent=body[0].col_offset,
        is_generator=any(isinstance(each, ast.Yield | ast.YieldFrom) for each in ast.walk(node)),
    )


def _is_under(path: str, under: str) -> bool:
    """``modes/pit`` is modes/pit/mode.py, not modes/pit_stop/mode.py."""
    under = under.rstrip("/")
    return not under or path == under or path.startswith(f"{under}/")


def _is_docstring(statement: ast.stmt) -> bool:
    return (
        isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
    )


def _does_nothing(body: list[ast.stmt]) -> bool:
    match body:
        case [ast.Pass()] | [ast.Return(value=None)]:
            return True
        case _:
            return False


def survives(game_dir: Path, under: str = "", say: Callable[[str], None] = print) -> list[Result]:
    """Break each function, in a copy of the game, and say what its specs made of it."""
    game_dir = game_dir.resolve()
    with tempfile.TemporaryDirectory(prefix="vukery-survives-") as folder:
        copy = Path(folder) / game_dir.name
        _copy(game_dir, copy)
        runs = _covering(copy, say)
        return [_tried(copy, function, runs, say) for function in functions(copy, under)]


def _tried(copy: Path, function: Function, runs: _Runs, say: Callable[[str], None]) -> Result:
    outcome = _try(copy, function, runs)
    say(f"{function.where}: {outcome}")
    return Result(function, outcome)


def _copy(game_dir: Path, copy: Path) -> None:
    """The game, for breaking: what a run writes to copied, the rest (sounds, pictures) linked."""
    copy.mkdir()
    for entry in game_dir.iterdir():
        if entry.name in LEFT_OUT:
            continue
        if entry.name in COPIED and entry.is_dir():
            shutil.copytree(entry, copy / entry.name, ignore=shutil.ignore_patterns(*LEFT_OUT))
        else:
            (copy / entry.name).symlink_to(entry)


@dataclass
class _Runs:
    """Which specs run each line of each file, and how much of the code each spec runs."""

    by_line: dict[str, dict[int, set[str]]]
    breadth: dict[str, int]

    def specs(self, function: Function, end: int) -> list[str]:
        lines = self.by_line.get(function.path, {})
        lines_run = range(function.body_line, end + 1)
        found = {spec for line in lines_run for spec in lines.get(line, ())}
        return sorted(found, key=lambda spec: (self.breadth.get(spec, 0), spec))


def _covering(copy: Path, say: Callable[[str], None]) -> _Runs:
    """Run the specs once with coverage, noting which spec ran each line."""
    say("Running the specs once, to see which run what...")
    subprocess.run(
        [
            *_pytest(),
            *(["-n", "auto"] if _has_xdist() and _spec_files(copy) > PARALLEL_FROM else []),
            "--cov=modes",
            "--cov-context=test",
            "--cov-report=",
        ],
        cwd=copy,
        env=_environment(copy),
        capture_output=True,
        check=False,
    )
    return _runs_of(copy)


def _runs_of(copy: Path) -> _Runs:
    """What the coverage run noted."""
    from coverage import CoverageData

    data = CoverageData(basename=str(copy / ".coverage"))
    data.read()
    by_line: dict[str, dict[int, set[str]]] = {}
    breadth: dict[str, int] = {}
    for measured in data.measured_files():
        path = Path(measured).resolve().relative_to(copy.resolve()).as_posix()
        by_line[path] = _specs_by_line(data, measured, breadth)
    return _Runs(by_line, breadth)


def _specs_by_line(
    data: CoverageData,
    measured: str,
    breadth: dict[str, int],
) -> dict[int, set[str]]:
    """The specs that ran each line of a file, counting into ``breadth`` how much each ran."""
    lines: dict[int, set[str]] = {}
    for line, contexts in (data.contexts_by_lineno(measured) or {}).items():
        specs = {context.split("|")[0] for context in contexts if context}
        lines[line] = specs
        for spec in specs:
            breadth[spec] = breadth.get(spec, 0) + 1
    return lines


def _try(copy: Path, function: Function, runs: _Runs) -> Outcome:
    """Break the function, run the specs that run it, and put it back."""
    file = copy / function.path
    source = file.read_text()
    specs = runs.specs(function, _end(source, function))
    if not specs:
        return "unrun"

    with _broken(file, function.broken(source), source):
        passes = _passes_all(copy, specs)
    return "survived" if passes else "caught"


@contextmanager
def _broken(file: Path, broken: str, source: str) -> Generator[None]:
    """The file broken, while it's used; then as it was."""
    file.write_text(broken)
    _forget_compiled(file)
    try:
        yield
    finally:
        file.write_text(source)
        _forget_compiled(file)


def _passes_all(copy: Path, specs: list[str]) -> bool:
    """The specs that run most of it first, alone; then the rest, by file when there are many.
    A run that takes too long counts as caught."""
    try:
        passes = _passes(copy, specs[:FOCUSED], parallel=False)
        rest = specs[FOCUSED:]
        if passes and rest:
            if len(rest) > FILES_FROM:
                rest = sorted({spec.split("::")[0] for spec in rest})
            passes = _passes(copy, rest, parallel=len(rest) > PARALLEL_FROM)
    except subprocess.TimeoutExpired:
        return False
    return passes


def _end(source: str, function: Function) -> int:
    for node in ast.walk(ast.parse(source)):
        is_function = isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        if is_function and node.lineno == function.line:
            return node.end_lineno or node.lineno
    return function.line


def _forget_compiled(file: Path) -> None:
    """Python would reuse a compiled copy of the file with the same size and second: drop it."""
    for compiled in (file.parent / "__pycache__").glob(f"{file.stem}.*.pyc"):
        compiled.unlink()


def _passes(copy: Path, specs: list[str], parallel: bool) -> bool:
    command = [*_pytest(), "-x", *(["-n", "auto"] if parallel and _has_xdist() else []), *specs]
    # its own process group: a run that hangs goes with its workers, not leaving them running
    running = subprocess.Popen(
        command,
        cwd=copy,
        env=_environment(copy),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        return running.wait(timeout=SECONDS) == 0
    except BaseException:   # too long, or Ctrl-C, which a group of its own doesn't hear
        os.killpg(running.pid, signal.SIGKILL)
        running.wait()
        raise


def _pytest() -> list[str]:
    # the game's own pytest settings (its addopts) left out: this run's are what count
    return [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        "-o",
        "addopts=",
        "--vukery-no-history",
    ]


def _spec_files(copy: Path) -> int:
    return sum(1 for _ in (copy / "tests").rglob("test_*.py"))


def _has_xdist() -> bool:
    return importlib.util.find_spec("xdist") is not None


def _environment(copy: Path) -> dict[str, str]:
    return {**os.environ, "VUK_ENV": "test", "PYTHONPATH": str(copy)}


def report(results: list[Result]) -> str:
    """What to tell the game's author."""
    if not results:
        return "No functions to break."
    survived = [r.function for r in results if r.outcome == "survived"]
    unrun = [r.function for r in results if r.outcome == "unrun"]
    caught = len(results) - len(survived) - len(unrun)
    return "\n".join(
        [
            f"{caught} of {len(results)} functions broken, and a spec noticed.",
            *_listed(
                "Broken, and every spec still passed: spec what they do, or take them out.",
                survived,
            ),
            *_listed("No spec runs these:", unrun),
        ]
    )


def _listed(title: str, found: list[Function]) -> list[str]:
    return ["", title, *(f"  {function.where}" for function in found)] if found else []
