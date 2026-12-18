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
"""

from __future__ import annotations

from collections.abc import Callable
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


def _always() -> bool:
    return True


@dataclass(frozen=True)
class _Step:
    what: str                                   # for the log
    act: Callable[[Cue], None]                  # given the cue that's running it
    ready: Callable[[], bool] = _always         # waited for before it acts
    after: float = 0.0                          # seconds before the next step


class Cue(Logs):
    """The steps a mode's ``cue`` writes down, run in order with :meth:`run`."""

    def __init__(self, machine: Machine) -> None:
        self.machine = machine
        self.steps: list[_Step] = []
        self.target: str | None = None          # the mode it's for
        self.running = False
        self.finished = False
        self._waited = 0.0
        self.configure_logging("cue")

    # --- the steps a mode's cue writes

    def start_game(self, players: int = 1) -> None:
        """A game with ``players``, its first ball started, unless one is already on."""
        self._add("start a game", lambda running: running.start_game_now(players))

    def plunge(self) -> None:
        """Shoot the ball waiting in a plunger lane (``mechanical_eject``), once it's there."""
        lanes = [
            device
            for device in self.machine.ball_devices.values()
            if device.config.mechanical_eject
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
        match state:
            case None:
                changes = [1, 0] * times
            case "active":
                changes = [1]
            case "inactive":
                changes = [0]
            case _:
                raise ValueError(f"state must be 'active' or 'inactive', got {state!r}")

        for value in changes:
            self._add(
                f"{name} {'active' if value else 'inactive'}",
                lambda _, value=value: self.machine.set_switch(name, value),
                after=TAP,
            )

    def post(self, event: str, **kwargs: Any) -> None:
        self._add(f"post {event}", lambda _: self.machine.events.post(event, **kwargs))

    def player(self, **values: Any) -> None:
        """Set the current player's variables (each in its mode's ``player_vars``)."""

        def put(_: Cue) -> None:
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

    # --- running them

    def run(self, name: str) -> None:
        """Cue the mode ``name``: its cue's steps, one after another."""
        self.target = name
        self.mode(name)
        self.running = True
        self.info_log("Cueing %s", name)
        self._next()

    def _add(
        self,
        what: str,
        act: Callable[[Cue], None],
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
            if self._waited >= PATIENCE:
                self.warning_log("Gave up cueing %s: %s waited too long", self.target, step.what)
                self._stop()
                return
            self._waited += POLL
            self.machine.clock.call_later(POLL, self._next)
            return

        self.steps.pop(0)
        self._waited = 0.0
        self.debug_log("%s", step.what)
        step.act(self)
        self.machine.clock.call_later(step.after, self._next)

    def _finish(self) -> None:
        self._stop()
        mode = self.machine.modes.modes.get(self.target or "")
        if mode is not None and not (mode.active or mode.starting):
            self.warning_log(
                "Cued %s, but it didn't start: its cue (def cue) may need more",
                self.target,
            )
        else:
            self.info_log("Cued %s", self.target)

    def _stop(self) -> None:
        self.steps.clear()
        self.running = False
        self.finished = True

    # --- what the steps do, as the running cue: steps they add go next

    def cue_now(self, name: str) -> None:
        mode = self.machine.modes[name]
        if mode.active or mode.starting:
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
        taps._add("the first ball", lambda _: None, ready=self._ball_started, after=BALL_STARTS)
        self.steps[0:0] = taps.steps

    def _has_player(self) -> bool:
        game = self.machine.game
        return game is not None and game.player is not None

    def _ball_started(self) -> bool:
        game = self.machine.game
        return game is not None and game.balls_in_play > 0

    def plunge_now(self) -> None:
        for name in self._waiting_to_plunge()[:1]:
            self.machine.set_switch(name, 0)

    def _waiting_to_plunge(self) -> list[str]:
        """The ball switches of plunger lanes holding a ball they've counted."""
        return [
            switch
            for device in self.machine.ball_devices.values()
            if device.config.mechanical_eject and device.balls
            for switch in device.config.ball_switches
            if self.machine.switches[switch].state
        ]
