"""Recording every game: what went into it, so ``vuk over`` can play it again on a laptop.

A machine (in any environment but ``test``) records each game it plays into
``log/recordings/<when it started>.jsonl``, keeping the last ``KEEP``. A recording is the game's
inputs, one JSON line each, with their time in seconds since ``game_start``:

- what it started from: the versions, a seed for the machine's random, the ``data/`` files
  (settings, machine variables, high scores…) and every switch's state;
- each switch change, each pick of ``machine.random`` (where in the code it was made, and what it
  got), each sound that got to its end, and each event from vuk me's keyboard;
- ``game_ended``, with the players' scores, for the replay to check against.

Nothing the game did is in it: replaying it runs the game's own code again, which brings back
every event, ball, score and light. Each line is written as it happens, so a game still going can
be pulled too.
"""

from __future__ import annotations

import json
import random
from datetime import datetime
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any

from vukery.core.log import Logs, describe_game

if TYPE_CHECKING:
    from vukery.core.machine import Machine

FORMAT = 1                 # a recording's format, in its first line
KEEP = 50                  # recordings kept on the machine, the newest
SUFFIX = ".jsonl"
DATA_FILES = "*.yaml"      # what's kept in data/: settings, machine variables, high scores…
FIRST = 1_000_000          # before anything else that reacts to game_start or game_ended


def recording_name(when: datetime) -> str:
    """A recording's name: when its game started, as the log names the game (2026-12-18-183345)."""
    return f"{when:%Y-%m-%d-%H%M%S}"


class Recorder(Logs):
    """Records each game the machine plays into ``folder``."""

    def __init__(self, machine: Machine, folder: Path):
        self.machine = machine
        self.folder = folder
        self._file: IO[str] | None = None
        self._started = 0.0
        self.configure_logging("recording")

    def start(self) -> None:
        events = self.machine.events
        events.add_handler("game_start", self._game_start, priority=FIRST)
        events.add_handler("game_ended", self._game_ended, priority=FIRST)
        self.machine.switches.monitors.append(self._switch)

    def stop(self) -> None:
        """The machine's stopping: a game that's still going ends here, with no end line."""
        self._close()

    @property
    def is_recording(self) -> bool:
        return self._file is not None

    # --- what goes into a game

    def _switch(self, name: str, state: int) -> None:
        self._write({"switch": name, "state": state})

    def pick(self, where: str, call: str, outcomes: tuple[Any, ...], got: Any) -> None:
        """A pick of ``machine.random``: a choice by its place among what was offered."""
        line: dict[str, Any] = {"pick": call, "where": where}
        if call.startswith("choice"):
            line["index"] = outcomes.index(got)
            line["got"] = _readable(got)
        else:
            line["got"] = got
        self._write(line)

    def sound_finished(self, name: str) -> None:
        """A sound (or a pool's) that reports back got to its end: only the media controller
        knows when."""
        self._write({"sound_finished": name})

    def event(self, name: str, params: dict[str, Any]) -> None:
        """An event from vuk me's keyboard."""
        line: dict[str, Any] = {"event": name}
        if params:
            line["params"] = {key: _readable(value) for key, value in params.items()}
        self._write(line)

    # --- a game

    def _game_start(self, **_: Any) -> None:
        self._close()
        self.folder.mkdir(parents=True, exist_ok=True)
        started = datetime.now()
        path = self._new_path(recording_name(started))
        self._file = path.open("w", encoding="utf-8")
        self._started = self.machine.clock.now()
        self._header(started, self._seeded())
        self.info_log("Recording the game into %s", path.name)
        self._prune()

    def _seeded(self) -> int:
        """The game's chance, from a seed the recording keeps (and each pick it makes)."""
        seed = random.SystemRandom().randrange(2**32)
        self.machine.random.seed(seed)
        self.machine.random.recorder = self.pick
        return seed

    def _header(self, started: datetime, seed: int) -> None:
        from vukery import __version__

        game_dir = self.machine.config.game_dir
        data_dir = self.machine.data_dir
        # machine variables wait a second to be written: a coin just before the start is in it
        self.machine.variables.save()
        data = {path.name: path.read_text() for path in sorted(data_dir.glob(DATA_FILES))}
        switches = {
            name: switch.state for name, switch in sorted(self.machine.switches.switches.items())
        }

        self._put(
            {
                "recording": FORMAT,
                "game": describe_game(game_dir, self.machine.config.name),
                "vukery": __version__,
                "played": started.isoformat(timespec="seconds"),
                "seed": seed,
            },
        )
        self._put({"data": data})
        self._put({"switches": switches})

    def _game_ended(self, **_: Any) -> None:
        game = self.machine.game
        scores = [player.score for player in game.players] if game is not None else []
        self._write({"end": "game_ended", "scores": scores})
        self._close()

    # --- the file

    def _write(self, line: dict[str, Any]) -> None:
        if self._file is None:
            return
        elapsed = round(self.machine.clock.now() - self._started, 3)
        self._put({"t": elapsed, **line})

    def _put(self, line: dict[str, Any]) -> None:
        if self._file is None:
            return
        self._file.write(json.dumps(line, default=repr) + "\n")
        self._file.flush()        # a game still going can be pulled

    def _close(self) -> None:
        self.machine.random.recorder = None
        if self._file is not None:
            self._file.close()
            self._file = None

    def _new_path(self, name: str) -> Path:
        """``name``, or ``name-2``… for a second game started within the same second."""
        path = self.folder / f"{name}{SUFFIX}"
        again = 2
        while path.exists():
            path = self.folder / f"{name}-{again}{SUFFIX}"
            again += 1
        return path

    def _prune(self) -> None:
        recordings = sorted(self.folder.glob(f"*{SUFFIX}"), key=lambda path: path.stat().st_mtime)
        for old in recordings[:-KEEP]:
            old.unlink(missing_ok=True)


def _readable(value: Any) -> Any:
    """A value as JSON has it, or as Python writes it."""
    match value:
        case None | bool() | int() | float() | str():
            return value
        case _:
            return repr(value)
