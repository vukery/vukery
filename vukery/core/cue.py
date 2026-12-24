"""Cues: the steps that get the machine to where a mode starts.

Every mode has a ``cue``: ``vuk me`` runs it when its name is clicked in the
mode list, and specs run it with ``game.cue("name")``. By default it starts a
game (for a game mode), shoots the ball, and starts the mode. A mode that needs
more says how, in the calls a spec would make::

    class Grooveline(Mode):
        def cue(self, cue):
            cue.mode("green_flag")                 # that mode's cue first
            cue.player(grooveline_chain=4)
            cue.switch("s_target_multiball")

The steps are written down first, then run one after another on the
machine's clock: each waits for what it needs (a game, a ball in the plunger
lane) for up to ``PATIENCE`` seconds. Only on the simulated platforms, since
switches are set by code.

A mode is *elevated* when it starts on the game's own events (a qualifier hit,
a full chain), not with the machine or a game and its ball: those make sense
only with some state behind them. The default cue won't start an elevated mode
by itself: it needs a cue of its own.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from vukery.core.errors import ConfigError
from vukery.core.log import Logs

if TYPE_CHECKING:
    from vukery.core.machine import Machine

PATIENCE = 10.0        # seconds a step waits for what it needs
POLL = 0.1             # how often it looks
TAP = 0.05             # a tapped switch stays active this long
BALL_STARTS = 1.0      # seconds after the first ball starts, as game.start_game() lets pass


# what vukery posts at power-on, and as a game and its ball start: a mode that starts on one of
# these, or as such a mode starts, comes with the machine or the game
LIFECYCLE = frozenset(
    {
        "init_done",
        "reset_complete",
        "game_start",
        "game_will_start",
        "game_starting",
        "game_started",
        "game_ended",
        "player_will_add",
        "player_adding",
        "player_added",
        "player_turn_will_start",
        "player_turn_starting",
        "player_turn_started",
        "ball_will_start",
        "ball_starting",
        "ball_started",
        "single_player_ball_started",
        "multi_player_ball_started",
    }
)
MODE_STARTS = re.compile(r"mode_(\w+?)_(?:will_start|starting|started)")


def elevated(
    starts: Mapping[str, Iterable[str]],
    tags: Mapping[str, Iterable[str]] | None = None,
) -> set[str]:
    """The elevated modes, from each mode's ``start_on`` events (``starts``) and its ``tags``.

    A mode isn't elevated when one of its events is in ``LIFECYCLE``, or is another such mode's
    (or tag's) ``mode_<name>_started``. One that starts on nothing (code starts it) is elevated.
    """
    tagged = _by_tag(tags or {})
    comes_along: set[str] = set()

    def is_along(event: str) -> bool:
        if event in LIFECYCLE:
            return True
        match MODE_STARTS.fullmatch(event):
            case None:
                return False
            case started:
                name = started.group(1)
                return name in comes_along or bool(tagged.get(name, set()) & comes_along)

    while _grew(starts, comes_along, is_along):
        pass
    return set(starts) - comes_along


def _by_tag(tags: Mapping[str, Iterable[str]]) -> dict[str, set[str]]:
    tagged: dict[str, set[str]] = {}
    for mode, names in tags.items():
        for tag in names:
            tagged.setdefault(tag, set()).add(mode)
    return tagged


def _grew(
    starts: Mapping[str, Iterable[str]],
    comes_along: set[str],
    is_along: Callable[[str], bool],
) -> bool:
    """Whether another mode comes along, now that these do."""
    grew = False
    for mode, events in starts.items():
        if mode not in comes_along and any(is_along(event) for event in events):
            comes_along.add(mode)
            grew = True
    return grew


def _always() -> bool:
    return True


@dataclass(frozen=True)
class _Step:
    what: str                                   # for the log
    act: Callable[[_Running], None]             # given the cue that's running it
    ready: Callable[[], bool] = _always         # waited for before it acts
    after: float = 0.0                          # seconds before the next step


class _Running(Logs):
    """A cue's steps, run in order: and what the steps do, as the running cue (the steps they
    add go next)."""

    def __init__(self, machine: Machine) -> None:
        self.machine = machine
        self.steps: list[_Step] = []
        self.target: str | None = None          # the mode it's for
        self.is_running = False
        self.is_finished = False
        self._waited = 0.0
        self.configure_logging("cue")

    def _add(
        self,
        what: str,
        act: Callable[[_Running], None],
        ready: Callable[[], bool] = _always,
        after: float = 0.0,
    ) -> None:
        self.steps.append(_Step(what, act, ready, after))

    def _next(self) -> None:
        if not self.steps:
            self._finish()
            return

        step = self.steps[0]
        if not step.ready():
            self._wait_for(step)
            return

        self.steps.pop(0)
        self._act(step)

    def _act(self, step: _Step) -> None:
        self._waited = 0.0
        self.debug_log("%s", step.what)
        step.act(self)
        self.machine.clock.call_later(step.after, self._next)

    def _wait_for(self, step: _Step) -> None:
        """A step not ready yet: looked at again soon, or given up on after a while."""
        if self._waited >= PATIENCE:
            self.warning_log("Gave up cueing %s: %s waited too long", self.target, step.what)
            self._stop()
            return
        self._waited += POLL
        self.machine.clock.call_later(POLL, self._next)

    def _finish(self) -> None:
        self._stop()
        mode = self.machine.modes.modes.get(self.target or "")
        if mode is not None and not (mode.is_active or mode.is_starting):
            self.warning_log(
                "Cued %s, but it didn't start: its cue (def cue) may need more",
                self.target,
            )
        else:
            self.info_log("Cued %s", self.target)

    def _stop(self) -> None:
        self.steps.clear()
        self.is_running = False
        self.is_finished = True

    def cue_now(self, name: str) -> None:
        mode = self.machine.modes[name]
        if mode.is_active or mode.is_starting:
            return
        if not mode.has_own_cue() and self.machine.modes.is_elevated(name):
            self.warning_log(
                "%s needs a cue: it starts on %s",
                name,
                ", ".join(_start_events(mode)) or "what its code says",
            )
            self._stop()
            return

        inner = Cue(self.machine)
        mode.cue(inner)
        self.steps[0:0] = inner.steps

    def start_game_now(self, players: int) -> None:
        if self.machine.game is not None:
            return

        start = self.machine.switches.tagged("start")
        if not start:
            raise ConfigError("cue: no switch is tagged start")

        taps = Cue(self.machine)
        taps.switch(start[0].name, times=players)
        taps._add("the first ball", lambda _: None, ready=self._has_ball_started, after=BALL_STARTS)
        self.steps[0:0] = taps.steps

    def plunge_now(self) -> None:
        for name in self._waiting_to_plunge()[:1]:
            self.machine.set_switch(name, 0)

    def _has_player(self) -> bool:
        game = self.machine.game
        return game is not None and game.player is not None

    def _has_ball_started(self) -> bool:
        game = self.machine.game
        return game is not None and game.balls_in_play > 0

    def _waiting_to_plunge(self) -> list[str]:
        """The ball switches of plunger lanes holding a ball they've counted."""
        return [
            switch
            for device in self.machine.ball_devices.values()
            if device.config.is_mechanical_eject and device.balls
            for switch in device.config.ball_switches
            if self.machine.switches[switch].state
        ]


class Cue(_Running):
    """The steps a mode's ``cue`` writes down, run in order with :meth:`run`."""

    def start_game(self, players: int = 1) -> None:
        """A game with ``players``, its first ball started, unless one is already on."""
        self._add("start a game", lambda running: running.start_game_now(players))

    def plunge(self) -> None:
        """Shoot the ball waiting in a plunger lane (``is_mechanical_eject``), once it's there."""
        lanes = [
            device
            for device in self.machine.ball_devices.values()
            if device.config.is_mechanical_eject
        ]
        if not lanes:
            return             # the machine launches its balls itself

        self._add(
            "plunge",
            lambda running: running.plunge_now(),
            ready=lambda: bool(self._waiting_to_plunge()),
        )

    def switch(self, name: str, state: str | None = None, times: int = 1) -> None:
        """A switch tapped (``times`` over), or ``state="active"`` / ``"inactive"`` and left."""
        self.machine.switches[name]                # fails now on a typo
        for value in _changes(state, times):
            self._add(
                f"{name} {'active' if value else 'inactive'}",
                lambda _, value=value: self.machine.set_switch(name, value),
                after=TAP,
            )

    def post(self, event: str, **kwargs: Any) -> None:
        self._add(f"post {event}", lambda _: self.machine.events.post(event, **kwargs))

    def player(self, **values: Any) -> None:
        """Set the current player's variables (each in its mode's ``player_vars``)."""

        def put(_: _Running) -> None:
            game = self.machine.game
            player = game.player if game is not None else None
            for name, value in values.items():
                setattr(player, name, value)

        self._add(f"player {values}", put, ready=self._has_player)

    def mode(self, name: str) -> None:
        """That mode's own cue, unless it's running by the time this step comes."""
        if name not in self.machine.modes.modes:
            raise ConfigError(f"cue: there's no mode named {name}")

        self._add(f"cue {name}", lambda running: running.cue_now(name))

    def start(self, name: str) -> None:
        """Start the mode itself, as its ``start_on`` event would, unless it's running."""
        if name not in self.machine.modes.modes:
            raise ConfigError(f"cue: there's no mode named {name}")

        self._add(f"start {name}", lambda _: self.machine.modes[name].start())

    def wait(self, seconds: float) -> None:
        self._add(f"wait {seconds}s", lambda _: None, after=seconds)

    def run(self, name: str) -> None:
        """Cue the mode ``name``: its cue's steps, one after another."""
        self.target = name
        self.mode(name)
        self.is_running = True
        self.info_log("Cueing %s", name)
        self._next()


def _changes(state: str | None, times: int) -> list[int]:
    """A tap (``times`` over), or a switch left ``"active"`` or ``"inactive"``."""
    match state:
        case None:
            return [1, 0] * times
        case "active":
            return [1]
        case "inactive":
            return [0]
        case _:
            raise ValueError(f"state must be 'active' or 'inactive', got {state!r}")


def _start_events(mode: Any) -> tuple[str, ...]:
    return (mode.start_on,) if isinstance(mode.start_on, str) else tuple(mode.start_on)
