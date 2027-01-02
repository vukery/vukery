"""``vuk with``: a Python prompt in the running game (MPF: ``mpf service``).

The running game listens on a Unix socket in its ``data/`` folder, ``vuk-with.sock``, that only
whoever runs the game can open, in development and production (never in test). ``vuk with``
connects to it: a prompt, or, given a file, runs that and says what it printed::

    vuk with                      # a prompt: >>> machine.game.player.score (up: what was typed)
    vuk with scripts/rehearse.py  # a script, run in the game

The code runs inside the game, between everything else it does, with ``machine`` (the running
machine) and ``asyncio`` to hand; each connection keeps its own names. ``await`` works at the top
level, so a script can let the game play on and look again: ``await asyncio.sleep(2)``. What it
prints comes back as it's printed, and at the prompt so does an expression's value. An error comes
back as its traceback, and the game carries on. Code that doesn't ``await`` holds the game up while
it runs, as any of the game's own code would.

It's the game's own code, so it can do anything the game can: on real hardware, a coil it pulses
still keeps to its pulse and hold limits, as every coil does.

What's typed at the prompt is kept in ``data/vuk-with-history`` (the last 1000 lines), so up
brings back what was typed last time too.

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
HISTORY = "vuk-with-history"  # what was typed at the prompt, the game's own, next to its socket
HISTORY_LENGTH = 1000         # lines kept
LONGEST_PATH = 100        # bytes: a Unix socket's path can't be much longer (104 on macOS)
FILENAME = "<vuk with>"
AWAIT = ast.PyCF_ALLOW_TOP_LEVEL_AWAIT

Say = Callable[[str], None]
Stream = io.BufferedIOBase      # the connection, both ways


def socket_path(game_dir: Path) -> Path:
    return game_dir / "data" / SOCKET


def history_path(game_dir: Path) -> Path:
    return game_dir / "data" / HISTORY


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
        if not await self._is_free(path):
            return
        self._server = await _listen(path, self._connection)
        self.info_log("vuk with can connect: %s", path)

    async def _is_free(self, path: Path) -> bool:
        """Whether the game can listen at ``path``: its folder's there, and no other game is."""
        self._made_folder = not path.parent.exists()
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            return True
        if await _does_answer(path):
            self.warning_log("vuk with can't connect: another game is listening at %s", path)
            return False
        path.unlink()   # left by a game that didn't stop cleanly
        return True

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
        names: dict[str, Any] = {"machine": self.machine, "asyncio": asyncio}
        self.info_log("vuk with connected")
        try:
            while line := await reader.readline():
                await self._heard(json.loads(line), names, writer)
        except (ConnectionError, ValueError) as e:
            self.warning_log("vuk with's connection failed: %s", e)
        finally:
            await _hang_up(writer)
            self.info_log("vuk with disconnected")

    async def _heard(
        self,
        message: Any,
        names: dict[str, Any],
        writer: asyncio.StreamWriter,
    ) -> None:
        match message:
            case {"type": "run", "code": str() as source, **rest}:
                say = _sayer(writer)
                error = await run(source, names, say, prompt=rest.get("prompt") is True)
                _send(writer, {"type": "done", "error": error})
                await writer.drain()
            case other:
                self.debug_log("Ignoring a message from vuk with: %s", other)


async def _listen(path: Path, connection: Any) -> asyncio.Server:
    """Listen at ``path``: only whoever runs the game can connect."""
    mask = os.umask(0o177)
    try:
        return await asyncio.start_unix_server(connection, path=path)
    finally:
        os.umask(mask)


def _send(writer: asyncio.StreamWriter, message: dict[str, Any]) -> None:
    writer.write(json.dumps(message).encode() + b"\n")


def _sayer(writer: asyncio.StreamWriter) -> Say:
    """What the code prints, to vuk with as it's printed."""
    return lambda text: _send(writer, {"type": "output", "text": text})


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
            await _run_one(compiled, is_value, names, say)
    # anything the code raises is its own (and exit() at the prompt doesn't stop the game)
    except (Exception, SystemExit) as e:  # noqa: BLE001
        return _traceback(e)
    return None


async def _run_one(compiled: Any, is_value: bool, names: dict[str, Any], say: Say) -> None:
    result = eval(compiled, names)
    if compiled.co_flags & inspect.CO_COROUTINE:
        result = await result
    if is_value and result is not None:
        names["_"] = result
        say(f"{result!r}\n")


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
        return _failed(f"{game_dir} is too deep a folder for vuk with's socket")
    connection = _connected(path, game_dir)
    if connection is None:
        return 1
    with connection, connection.makefile("rwb") as stream:
        return _use(stream, file, history_path(game_dir.resolve()))


def _failed(problem: str) -> int:
    print(f"vuk with: {problem}", file=sys.stderr)
    return 1


def _connected(path: Path, game_dir: Path) -> socket.socket | None:
    """A connection to the game, or None (and why) if none is running."""
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        connection.connect(os.fspath(path))
    except (FileNotFoundError, ConnectionRefusedError):
        connection.close()
        _failed(f"no game is running in {game_dir} (start it with vuk me or vuk us)")
        return None
    return connection


def _use(stream: Stream, file: str | None, history: Path) -> int:
    """A prompt (remembering what was typed at it), or ``file`` run in the game."""
    if file is None:
        Console(stream, history).interact(banner=_banner(), exitmsg="")
        return 0
    try:
        source = Path(file).read_text()
    except OSError as e:
        return _failed(str(e))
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
        if (went := _answered(json.loads(line))) is not None:
            return went

    print("vuk with: the game stopped", file=sys.stderr)
    return False


def _answered(message: Any) -> bool | None:
    """Whether the code went well, once the game says it's done; None until then."""
    match message:
        case {"type": "output", "text": str() as text}:
            print(text, end="", flush=True)
        case {"type": "done", "error": (None | str()) as error}:
            if error is not None:
                sys.stderr.write(error)
            return error is None
        case _:
            pass
    return None


class Console(code.InteractiveConsole):
    """Python's own prompt, running each statement in the game instead of here."""

    def __init__(self, stream: Stream, history: Path | None = None):
        super().__init__(filename=FILENAME)
        self.stream, self.history = stream, history
        # await at the top level, as python -m asyncio's prompt has it
        self.compile.compiler.flags |= AWAIT
        self.readline = _readline()

    def interact(self, banner: str | None = None, exitmsg: str | None = None) -> None:
        """Python's prompt, with what was typed at it last time a press of up away."""
        self.remember()
        try:
            super().interact(banner=banner, exitmsg=exitmsg)
        finally:
            self.keep()

    def remember(self) -> None:
        """What was typed before, from its history file."""
        if self.readline is None or self.history is None:
            return
        self.readline.set_history_length(HISTORY_LENGTH)
        with contextlib.suppress(OSError):
            self.readline.read_history_file(self.history)

    def keep(self) -> None:
        """What was typed, in its history file, for next time."""
        if self.readline is None or self.history is None:
            return
        with contextlib.suppress(OSError):
            self.history.parent.mkdir(parents=True, exist_ok=True)
            self.readline.write_history_file(self.history)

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


def _readline() -> Any:
    """Line editing and history, where there are."""
    try:
        return importlib.import_module("readline")
    except ImportError:
        return None


async def _hang_up(writer: asyncio.StreamWriter) -> None:
    """Close the connection now, not whenever the event loop gets to it."""
    writer.close()
    with contextlib.suppress(ConnectionError):
        await writer.wait_closed()
