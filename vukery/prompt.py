"""``vuk with``: a Python prompt in the running game (MPF: ``mpf service``).

The running game listens on a Unix socket in its ``data/`` folder, ``vuk-with.sock``, that only
whoever runs the game can open, in development and production (never in test). ``vuk with``
connects to it: a prompt, or, given a file, runs that and says what it printed::

    vuk with                      # a prompt: >>> machine.game.player.score
    vuk with scripts/rehearse.py  # a script, run in the game

The code runs inside the game, between everything else it does, with ``machine`` (the running
machine) and ``asyncio`` to hand; each connection keeps its own names. ``await`` works at the top
level, so a script can let the game play on and look again: ``await asyncio.sleep(2)``. What it
prints comes back as it's printed, and at the prompt so does an expression's value. An error comes
back as its traceback, and the game carries on. Code that doesn't ``await`` holds the game up while
it runs, as any of the game's own code would.

It's the game's own code, so it can do anything the game can: on real hardware, a coil it pulses
still keeps to its pulse and hold limits, as every coil does.

Messages are JSON, a line each::

    {"type": "run", "code": "...", "prompt": true}     # from vuk with
    {"type": "output", "text": "..."}                  # from the game, as it's printed
    {"type": "done", "error": null}                    # or the traceback, as text
"""

from __future__ import annotations

import ast
import asyncio
import builtins
import code
import contextlib
import importlib
import inspect
import io
import json
import os
import socket
import sys
import traceback
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any

from vukery.core.log import Logs

if TYPE_CHECKING:
    from vukery.core.machine import Machine

SOCKET = "vuk-with.sock"
LONGEST_PATH = 100        # bytes: a Unix socket's path can't be much longer (104 on macOS)
FILENAME = "<vuk with>"
AWAIT = ast.PyCF_ALLOW_TOP_LEVEL_AWAIT

Say = Callable[[str], None]
Stream = io.BufferedIOBase      # the connection, both ways


def socket_path(game_dir: Path) -> Path:
    return game_dir / "data" / SOCKET


# --- in the game


class PromptServer(Logs):
    """What ``vuk with`` connects to, in the running game."""

    def __init__(self, machine: Machine):
        self.machine = machine
        self._server: asyncio.Server | None = None
        self._made_folder = False     # data/ wasn't there: it goes again, if nothing else is in it
        self.configure_logging("prompt")

    @property
    def path(self) -> Path:
        return self.machine.data_dir / SOCKET

    async def serve(self) -> None:
        """Listen, unless the path's too long for a socket or another game's listening there."""
        path = self.path
        if len(os.fsencode(path)) > LONGEST_PATH:
            self.warning_log("vuk with can't connect: the game's folder is too deep (%s)", path)
            return

        self._made_folder = not path.parent.exists()
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            if await _does_answer(path):
                self.warning_log("vuk with can't connect: another game is listening at %s", path)
                return
            path.unlink()   # left by a game that didn't stop cleanly

        # only whoever runs the game can connect
        mask = os.umask(0o177)
        try:
            self._server = await asyncio.start_unix_server(self._connection, path=path)
        finally:
            os.umask(mask)
        self.info_log("vuk with can connect: %s", path)

    def stop(self) -> None:
        if self._server is None:
            return

        self._server.close()
        self._server = None
        self.path.unlink(missing_ok=True)
        if self._made_folder:
            try:
                self.path.parent.rmdir()
            except OSError:
                pass        # the game kept something there (high scores, audits)

    async def _connection(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        def send(message: dict[str, Any]) -> None:
            writer.write(json.dumps(message).encode() + b"\n")

        def say(text: str) -> None:
            send({"type": "output", "text": text})

        names: dict[str, Any] = {"machine": self.machine, "asyncio": asyncio}
        self.info_log("vuk with connected")
        try:
            while line := await reader.readline():
                match json.loads(line):
                    case {"type": "run", "code": str() as source, **rest}:
                        error = await run(source, names, say, prompt=rest.get("prompt") is True)
                        send({"type": "done", "error": error})
                        await writer.drain()
                    case other:
                        self.debug_log("Ignoring a message from vuk with: %s", other)
        except (ConnectionError, ValueError) as e:
            self.warning_log("vuk with's connection failed: %s", e)
        finally:
            writer.close()
            self.info_log("vuk with disconnected")


async def _does_answer(path: Path) -> bool:
    """Whether something's listening on the socket at ``path``."""
    try:
        _, writer = await asyncio.open_unix_connection(path)
    except OSError:
        return False

    writer.close()
    return True


async def run(source: str, names: dict[str, Any], say: Say, prompt: bool = False) -> str | None:
    """Run ``source`` with ``names``, saying what it prints (and at the ``prompt``, its last
    expression's value, as ``_``). The traceback of what went wrong, or None."""
    names["print"] = _printer(say)
    try:
        for compiled, is_value in _compiled(source, prompt):
            result = eval(compiled, names)
            if compiled.co_flags & inspect.CO_COROUTINE:
                result = await result
            if is_value and result is not None:
                names["_"] = result
                say(f"{result!r}\n")
    # anything the code raises is its own (and exit() at the prompt doesn't stop the game)
    except (Exception, SystemExit) as e:  # noqa: BLE001
        return _traceback(e)
    return None


def _compiled(source: str, prompt: bool) -> Iterator[tuple[Any, bool]]:
    """The code, and at the prompt its last expression apart, to say its value."""
    tree = ast.parse(source, FILENAME)
    last = tree.body.pop() if prompt and tree.body and isinstance(tree.body[-1], ast.Expr) else None

    yield compile(tree, FILENAME, "exec", flags=AWAIT), False
    if isinstance(last, ast.Expr):
        value = ast.Expression(last.value)
        yield compile(value, FILENAME, "eval", flags=AWAIT), True


def _printer(say: Say) -> Callable[..., None]:
    """``print``, to ``vuk with`` (or to a file, as it was asked to)."""

    def printed(*values: object, sep: str | None = " ", end: str | None = "\n",
                file: Any = None, flush: bool = False) -> None:
        if file is not None:
            builtins.print(*values, sep=sep, end=end, file=file, flush=flush)
            return

        say((sep if sep is not None else " ").join(map(str, values)) + (end or ""))

    return printed


def _traceback(error: BaseException) -> str:
    """What went wrong, from the code that was sent: none of this module's own frames."""
    lines = traceback.format_exception(error)
    frames = traceback.extract_tb(error.__traceback__)
    ours = sum(1 for frame in frames if frame.filename == __file__)
    if ours and len(lines) > 1:   # "Traceback…", then two lines a frame
        lines = [lines[0], *lines[1 + ours:]]
    return "".join(lines)


# --- vuk with


def main(game_dir: Path, file: str | None = None) -> int:
    """Connect to the game running in ``game_dir``: run ``file`` there, or give a prompt."""
    path = socket_path(game_dir.resolve())
    if len(os.fsencode(path)) > LONGEST_PATH:
        print(f"vuk with: {game_dir} is too deep a folder for vuk with's socket", file=sys.stderr)
        return 1

    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        connection.connect(os.fspath(path))
    except (FileNotFoundError, ConnectionRefusedError):
        connection.close()
        print(f"vuk with: no game is running in {game_dir} (start it with vuk me or vuk us)",
              file=sys.stderr)
        return 1

    with connection, connection.makefile("rwb") as stream:
        if file is None:
            Console(stream).interact(banner=_banner(), exitmsg="")
            return 0

        try:
            source = Path(file).read_text()
        except OSError as e:
            print(f"vuk with: {e}", file=sys.stderr)
            return 1
        return 0 if send(stream, source, prompt=False) else 1


def _banner() -> str:
    return (
        "vuk with: Python in the running game. machine is the machine; await works here "
        "(await asyncio.sleep(1) lets it play on). Ctrl-D to leave: the game carries on."
    )


def send(stream: Stream, source: str, prompt: bool) -> bool:
    """Run ``source`` in the game, printing what comes back as it comes. Whether it went well."""
    stream.write(json.dumps({"type": "run", "code": source, "prompt": prompt}).encode() + b"\n")
    stream.flush()

    while line := stream.readline():
        match json.loads(line):
            case {"type": "output", "text": str() as text}:
                sys.stdout.write(text)
                sys.stdout.flush()
            case {"type": "done", "error": None}:
                return True
            case {"type": "done", "error": str() as error}:
                sys.stderr.write(error)
                return False
            case _:
                pass

    print("vuk with: the game stopped", file=sys.stderr)
    return False


class Console(code.InteractiveConsole):
    """Python's own prompt, running each statement in the game instead of here."""

    def __init__(self, stream: Stream):
        super().__init__(filename=FILENAME)
        self.stream = stream
        # await at the top level, as python -m asyncio's prompt has it
        self.compile.compiler.flags |= AWAIT
        with contextlib.suppress(ImportError):   # history and editing, where there are
            importlib.import_module("readline")

    def runsource(self, source: str, filename: str = FILENAME, symbol: str = "single") -> bool:
        """Send a whole statement to the game; ask for more of one that isn't finished."""
        try:
            compiled = self.compile(source, filename, symbol)
        except (OverflowError, SyntaxError, ValueError):
            self.showsyntaxerror(filename)
            return False

        if compiled is None:
            return True

        if not send(self.stream, source, prompt=True):
            self.resetbuffer()
        return False
