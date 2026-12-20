"""``vuk over``: a game the machine recorded, played again on this computer.

Run in the game's folder, it pulls the machine's newest recording (``vuk over --list`` shows the
others, and ``vuk over 2026-12-18-183345`` pulls that one) into ``tests/recordings/``, and replays
it in the test environment, on virtual time: the switches change when they did, and
``machine.random`` picks what it picked. The replay's log goes next to the recording
(``<name>.replay.log``), with every event, mode, ball, score and light the game's code brought
back, and it says whether the replay ended where the machine did: the same scores.

``vuk over --logs`` also pulls the machine's own log for the game's time span
(``<name>.machine.log``): the hardware's side, which a replay can't show (a flip the board
dropped, a coil that didn't fire). ``vuk over tests/recordings/<name>.jsonl`` replays one that's
here already.

The machine is ``<the game folder's name>.local`` (``grand-prix.local``), or ``--from`` another
address; vukery-os keeps the game in ``game/``, in the ``vukery`` user's home. Everything goes
through the computer's own ``ssh`` and ``scp``: with your SSH key on the machine (``vuk in`` sends
it), nothing asks for a password.
"""

from __future__ import annotations

import gzip
import json
import logging
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from vukery.core.chance import ReplayedPicks
from vukery.core.log import FORMAT, ROOT, ShortNames, describe_game
from vukery.core.recording import FIRST, SUFFIX

FOLDER = Path("tests") / "recordings"     # in the game's folder
USER = "vukery"                           # vukery-os's
REMOTE_GAME = "game"                      # in its home
REMOTE_RECORDINGS = f"{REMOTE_GAME}/log/recordings"
REMOTE_LOG = f"{REMOTE_GAME}/log/production.log"
LOG_MARGIN = 5.0                          # seconds of the machine's log before and after a game
SETTLE = 2.0                              # seconds the replay goes on after the last input
IDLE = 1.0                                # seconds idle before the game, once the balls are counted
SSH_SECONDS = 60
TIMESTAMP = "%Y-%m-%d %H:%M:%S,%f"
TIMESTAMP_LENGTH = 23                     # 2026-12-18 18:33:45,836


class OverError(Exception):
    """Something vuk over can't do, said plainly."""


# --- a recording


@dataclass
class Recording:
    """A recording, as read from its file. A game still going has no ``end``, and its last line
    may be cut off: it's left out."""

    path: Path
    header: dict[str, Any]
    data: dict[str, str]
    switches: dict[str, int]
    inputs: list[dict[str, Any]]
    end: dict[str, Any] | None

    @classmethod
    def read(cls, path: Path) -> Recording:
        lines: list[dict[str, Any]] = []
        for text in path.read_text(encoding="utf-8").splitlines():
            try:
                lines.append(json.loads(text))
            except json.JSONDecodeError:
                break            # the line being written as it was pulled
        if len(lines) < 3 or "recording" not in lines[0]:
            raise OverError(f"{path} isn't a recording")

        header, data, switches, *rest = lines
        end = next((line for line in rest if "end" in line), None)
        inputs = [line for line in rest if "t" in line and "end" not in line]
        return cls(path, header, data["data"], switches["switches"], inputs, end)

    @property
    def name(self) -> str:
        return self.path.name.removesuffix(SUFFIX)

    @property
    def played(self) -> datetime:
        return datetime.fromisoformat(self.header["played"])

    @property
    def seconds(self) -> float:
        """How long it went on: to its end, or to the last input of a game still going."""
        last = self.end or (self.inputs[-1] if self.inputs else {"t": 0.0})
        return float(last["t"])

    @property
    def scores(self) -> list[int] | None:
        """The players' scores as the game ended on the machine; None for a game still going."""
        if self.end is None:
            return None
        recorded: list[Any] = self.end.get("scores", [])
        return [int(score) for score in recorded]

    @property
    def picks(self) -> list[dict[str, Any]]:
        return [line for line in self.inputs if "pick" in line]


# --- the machine


@dataclass(frozen=True)
class Machine:
    """A machine over SSH, as ``vukery``."""

    address: str

    def run(self, command: str) -> str:
        done = self._call(["ssh", *_OPTIONS, f"{USER}@{self.address}", command])
        return done.stdout

    def fetch(self, remote: str, local: Path) -> None:
        self._call(["scp", "-q", *_OPTIONS, f"{USER}@{self.address}:{remote}", str(local)])

    def _call(self, command: list[str]) -> subprocess.CompletedProcess[str]:
        try:
            done = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=SSH_SECONDS,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as e:
            raise OverError(f"Can't reach {self.address}: {e}") from e
        if done.returncode:
            said = done.stderr.strip() or f"{command[0]} failed"
            raise OverError(f"{self.address}: {said}")
        return done


_OPTIONS = ("-o", "ConnectTimeout=10")


def recordings_on(machine: Machine) -> list[str]:
    """The machine's recordings, newest first, by name."""
    listed = machine.run(f"ls -1 {REMOTE_RECORDINGS} 2>/dev/null || true")
    names = [line.removesuffix(SUFFIX) for line in listed.split() if line.endswith(SUFFIX)]
    return sorted(names, reverse=True)


def pull(machine: Machine, name: str | None, folder: Path) -> Path:
    """A recording from the machine (its newest, with no name) into ``folder``."""
    names = recordings_on(machine)
    if not names:
        raise OverError(f"{machine.address} hasn't recorded a game yet")
    if name is None:
        name = names[0]
    elif name not in names:
        raise OverError(f"{machine.address} has no recording {name}: vuk over --list shows them")

    folder.mkdir(parents=True, exist_ok=True)
    local = folder / f"{name}{SUFFIX}"
    machine.fetch(f"{REMOTE_RECORDINGS}/{name}{SUFFIX}", local)
    return local


def pull_logs(machine: Machine, recording: Recording, folder: Path) -> Path:
    """The machine's log lines from just before the game to just after it, into
    ``<name>.machine.log``. The log before the current one is read too if the game started in
    it (it's gzipped as the log is rotated)."""
    start = recording.played - timedelta(seconds=LOG_MARGIN)
    stop = recording.played + timedelta(seconds=recording.seconds + LOG_MARGIN)

    with tempfile.TemporaryDirectory(prefix="vuk-over-") as scratch:
        current = Path(scratch) / "current.log"
        machine.fetch(REMOTE_LOG, current)
        text = current.read_text(encoding="utf-8", errors="replace")
        first = _first_time(text)
        if first is None or first > start:
            older = Path(scratch) / "older.log.gz"
            try:
                machine.fetch(f"{REMOTE_LOG}.1.gz", older)
                text = gzip.decompress(older.read_bytes()).decode("utf-8", "replace") + text
            except OverError:
                pass          # there's no older log: the machine's newer than the game

    path = folder / f"{recording.name}.machine.log"
    path.write_text("".join(lines_between(text, start, stop)), encoding="utf-8")
    return path


def lines_between(text: str, start: datetime, stop: datetime) -> list[str]:
    """A log's lines from ``start`` to ``stop``. A line without a time of its own (a traceback's)
    goes with the one before it."""
    kept: list[str] = []
    keeping = False
    for line in text.splitlines(keepends=True):
        when = _time(line)
        if when is not None:
            keeping = start <= when <= stop
        if keeping:
            kept.append(line)
    return kept


def _time(line: str) -> datetime | None:
    try:
        return datetime.strptime(line[:TIMESTAMP_LENGTH], TIMESTAMP)
    except ValueError:
        return None


def _first_time(text: str) -> datetime | None:
    for line in text.splitlines():
        if (when := _time(line)) is not None:
            return when
    return None


# --- replaying it


@dataclass
class Replayed:
    """How a replay went."""

    reached: float                       # seconds into the game
    game: str                            # the game it was replayed on, as the log names it
    scores: list[int] | None             # at game_ended; None: it didn't end
    log: Path
    unrecorded: list[str] = field(default_factory=list[str])   # picks made from the seed
    left: list[str] = field(default_factory=list[str])         # recorded picks not made

    def is_same_as(self, recording: Recording) -> bool | None:
        """Whether it ended with the machine's scores; None for a game still going."""
        if recording.scores is None:
            return None
        return self.scores == recording.scores


def replay(game_dir: Path, recording: Recording, log: Path) -> Replayed:
    """Play ``recording`` again from ``game_dir``, logging everything (debug) into ``log``."""
    # the test environment, on virtual time
    from vukery.testing import GameRig

    data_dir = Path(tempfile.mkdtemp(prefix="vuk-over-"))
    for name, text in recording.data.items():
        (data_dir / name).write_text(text, encoding="utf-8")
    root = logging.getLogger(ROOT)
    level = root.level
    handler = _log_into(log)
    try:
        rig = GameRig(
            game_dir,
            will_simulate_balls=False,
            will_fill_troughs=False,
            data_dir=data_dir,
        )
        try:
            return _replay(rig, recording, log)
        finally:
            rig.stop()
    finally:
        _stop_logging(handler)
        root.setLevel(level)
        shutil.rmtree(data_dir, ignore_errors=True)


def _replay(rig: Any, recording: Recording, log: Path) -> Replayed:
    machine = rig.machine
    for name, state in recording.switches.items():
        if name in machine.switches.switches and machine.switches[name].state != state:
            machine.set_switch(name, state)
    # the ball devices count what they hold, as they had on the machine, idle before the game
    rig.settle()
    rig.advance(IDLE)

    scores: list[int] | None = None

    def ended(**_: Any) -> None:
        nonlocal scores
        game = machine.game
        scores = [player.score for player in game.players] if game is not None else []

    machine.events.add_handler("game_ended", ended, priority=FIRST)
    picks = ReplayedPicks(recording.picks)
    machine.random.seed(recording.header["seed"])
    machine.random.replaying = picks

    machine.events.post("game_start")
    started = rig.clock.now()
    rig.advance()
    for line in recording.inputs:
        rig.advance(max(line["t"] - (rig.clock.now() - started), 0.0))
        match line:
            case {"switch": str() as name, "state": int() as state}:
                if name in machine.switches.switches:
                    machine.set_switch(name, state)
                    rig.advance()
            case {"sound_finished": str() as name}:
                try:
                    rig.finish_sound(name)
                except AssertionError:
                    pass          # the replay had stopped it already
            case {"event": str() as name}:
                machine.events.post(name, **line.get("params", {}))
                rig.advance()
            case _:
                pass              # a pick: made as the game asks for it
    # on to where the machine ended it (the match and the high scores have no input), and a bit more
    rig.advance(max(recording.seconds - (rig.clock.now() - started), 0.0) + SETTLE)

    return Replayed(
        reached=rig.clock.now() - started,
        game=describe_game(machine.config.game_dir, machine.config.name),
        scores=scores,
        log=log,
        unrecorded=picks.unrecorded,
        left=picks.left,
    )


def _log_into(path: Path) -> logging.Handler:
    """Everything the replay logs, in the machine's own format, so the two logs read alike."""
    handler = logging.FileHandler(path, mode="w", encoding="utf-8")
    handler.setFormatter(logging.Formatter(FORMAT))
    handler.addFilter(ShortNames())
    root = logging.getLogger(ROOT)
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    return handler


def _stop_logging(handler: logging.Handler) -> None:
    logging.getLogger(ROOT).removeHandler(handler)
    handler.close()


# --- vuk over


def main(
    game_dir: Path,
    recording: str | None,
    address: str | None,
    list_only: bool,
    logs: bool,
) -> int:
    game_dir = game_dir.resolve()
    machine = Machine(address or f"{game_dir.name}.local")
    folder = game_dir / FOLDER
    try:
        if list_only:
            return _list(machine)
        here = Path(recording) if recording else None
        if here is not None and here.suffix == SUFFIX and here.exists():
            path = here
        else:
            print(f"Pulling {recording or 'the newest game'} from {machine.address}…")
            path = pull(machine, recording, folder)
        played = Recording.read(path)
        machine_log = pull_logs(machine, played, path.parent) if logs else None
        replayed = replay(game_dir, played, path.parent / f"{played.name}.replay.log")
    except OverError as e:
        print(f"vuk over: {e}", file=sys.stderr)
        return 1

    print(_report(game_dir, played, replayed, machine_log))
    return 0 if replayed.is_same_as(played) is not False else 1


def _list(machine: Machine) -> int:
    names = recordings_on(machine)
    if not names:
        print(f"{machine.address} hasn't recorded a game yet.")
        return 0
    print(f"{machine.address}'s games, newest first (vuk over NAME replays one):")
    for name in names:
        print(f"  {name}")
    return 0


def _report(
    game_dir: Path,
    recording: Recording,
    replayed: Replayed,
    machine_log: Path | None,
) -> str:
    header = recording.header
    played = f"{header['game']}, vukery {header['vukery']}"
    lines = [f"{recording.name}: {played}, {recording.seconds:.1f} s"]
    from vukery import __version__

    here = f"{replayed.game}, vukery {__version__}"
    if here != played:
        lines.append(f"  replayed on {here}")

    match replayed.is_same_as(recording):
        case None:
            lines.append(f"  a game still going: replayed to {replayed.reached:.1f} s")
        case True:
            lines.append(f"  it ended as it did on the machine: {_scores(replayed.scores)}")
        case False:
            lines.append(
                f"  it ended differently: the machine's {_scores(recording.scores)}, "
                f"the replay's {_scores(replayed.scores)}",
            )
    if replayed.unrecorded:
        places = ", ".join(sorted(set(replayed.unrecorded)))
        lines.append(f"  picks the recording hasn't, made at random: {places}")
    if replayed.left:
        lines.append(f"  recorded picks it didn't make: {', '.join(sorted(set(replayed.left)))}")

    lines.append(f"  the replay's log: {_shown(replayed.log, game_dir)}")
    if machine_log is not None:
        lines.append(f"  the machine's log: {_shown(machine_log, game_dir)}")
    return "\n".join(lines)


def _scores(scores: list[int] | None) -> str:
    if scores is None:
        return "no end"
    return ", ".join(f"{score:,}" for score in scores) or "no players"


def _shown(path: Path, game_dir: Path) -> str:
    return str(path.relative_to(game_dir)) if path.is_relative_to(game_dir) else str(path)
