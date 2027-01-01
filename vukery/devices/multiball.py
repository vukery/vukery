"""Multiballs (MPF: ``multiballs:``): put more balls in play, and give drained ones back for a
while.

As MPF's multiball device. ``start()`` (or a ``start_events`` event), while
it's enabled, puts balls in play: up to ``balls`` in all, or ``balls`` more
with ``will_add`` (MPF's ``balls`` and ``will_add: add``).
They come from its ``ball_locks`` devices first, then from the trough. If the
trough doesn't have enough, ball holds let go of theirs: a multiball never
asks for more balls than there are.

For ``shoot_again`` (10s by default; 0: not at all; below 0: until it's stopped), a ball that
drains is given back, with ``hurry_up_time`` and ``grace_period`` as a ball save's.
After that, each drain is a ball lost, and the multiball ends when one
ball is left.

As in MPF's machine-wide config, it's enabled on ``ball_started`` and
disabled on ``ball_will_end`` unless its ``enable_events`` and
``disable_events`` say otherwise::

    multiballs:
      multi_bombs:
        balls: 2
        shoot_again: 0
        start_events: mode_multiball_started

From code: ``machine.multiballs["multi_bombs"].start()``.

**Add-a-ball:** ``add_a_ball()`` (or an ``add_a_ball_events`` event), while it's running, puts one
more ball in play; if shoot again is over, drained balls come back again for
``add_a_ball_shoot_again`` (5s), with its ``add_a_ball_hurry_up_time`` and
``add_a_ball_grace_period``. ``balls_added`` (vukery's): how many each time, 1 by default.
``start_or_add_a_ball()`` does whichever fits.

Events (MPF's): ``multiball_<name>_started`` (``balls``), ``_shoot_again``
(``balls``), ``_hurry_up``, ``_grace_period``, ``_shoot_again_ended``,
``_ball_lost``, ``_ended``; ``ball_save_<name>_timer_start`` and
``_add_a_ball_timer_start``. vukery's: ``multiball_<name>_ball_added`` (``balls``: in play now).
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar

from vukery.core.errors import ConfigError, RenamedState, unknown_settings
from vukery.core.events import Handler
from vukery.core.log import Logs
from vukery.core.yaml_values import ms_time, names, timed_events, yes_or_no
from vukery.devices.device_events import on_events
from vukery.devices.multiball_lock import MultiballLock

if TYPE_CHECKING:
    from vukery.core.machine import Machine
    from vukery.devices.ball_device import BallDevice
    from vukery.modes.game import Game

TimedEvents = tuple[tuple[str, float], ...]
SETTINGS = frozenset(
    {
        "balls",
        "will_add",
        "shoot_again",
        "hurry_up_time",
        "grace_period",
        "ball_locks",
        "enable_events",
        "disable_events",
        "reset_events",
        "start_events",
        "stop_events",
        "add_a_ball_events",
        "add_a_ball_shoot_again",
        "add_a_ball_hurry_up_time",
        "add_a_ball_grace_period",
        "start_or_add_a_ball_events",
        "balls_added",
        "is_debugging",
    }
)
LATER = frozenset(
    {
        "replace_balls_in_play",
        "source_playfield",
        "restart_grace_period",
    }
)


@dataclass(frozen=True)
class MultiballConfig:
    name: str
    balls: int
    will_add: bool = False
    shoot_again: float = 10.0
    hurry_up_time: float = 0.0
    grace_period: float = 0.0
    ball_locks: tuple[str, ...] = ()
    enable_events: TimedEvents = (("ball_started", 0.0),)
    disable_events: TimedEvents = (("ball_will_end", 0.0),)
    reset_events: TimedEvents = (("machine_reset_phase_3", 0.0), ("ball_starting", 0.0))
    start_events: TimedEvents = ()
    stop_events: TimedEvents = ()
    add_a_ball_events: TimedEvents = ()
    start_or_add_a_ball_events: TimedEvents = ()
    add_a_ball_shoot_again: float = 5.0
    add_a_ball_hurry_up_time: float = 0.0
    add_a_ball_grace_period: float = 0.0
    balls_added: int = 1                  # each add-a-ball (vukery's)

    @classmethod
    def from_yaml(
        cls,
        name: str,
        data: dict[str, Any],
        devices: dict[str, BallDevice],
    ) -> MultiballConfig:
        where = f"multiballs: {name}"
        if later := sorted(set(data) & LATER):
            raise ConfigError(f"{where}: not supported yet: {', '.join(later)}")
        if unknown := sorted(set(data) - SETTINGS):
            raise unknown_settings(f"{where}", unknown)
        count, will_add = _balls(data, where)
        locks = _locks(data.get("ball_locks"), devices, where)

        def timed(key: str, default: TimedEvents = ()) -> TimedEvents:
            return timed_events(data[key], f"{where}: {key}") if key in data else default

        def seconds(key: str, default: str | int) -> float:
            return ms_time(data.get(key, default), f"{where}: {key}")

        return cls(
            name=name,
            balls=count,
            will_add=will_add,
            shoot_again=seconds("shoot_again", "10s"),
            hurry_up_time=seconds("hurry_up_time", 0),
            grace_period=seconds("grace_period", 0),
            ball_locks=locks,
            enable_events=timed("enable_events", cls.enable_events),
            disable_events=timed("disable_events", cls.disable_events),
            reset_events=timed("reset_events", cls.reset_events),
            start_events=timed("start_events"),
            stop_events=timed("stop_events"),
            add_a_ball_events=timed("add_a_ball_events"),
            start_or_add_a_ball_events=timed("start_or_add_a_ball_events"),
            add_a_ball_shoot_again=seconds("add_a_ball_shoot_again", "5s"),
            add_a_ball_hurry_up_time=seconds("add_a_ball_hurry_up_time", 0),
            add_a_ball_grace_period=seconds("add_a_ball_grace_period", 0),
            balls_added=int(data.get("balls_added", 1)),
        )


def _balls(data: dict[str, Any], where: str) -> tuple[int, bool]:
    """How many balls, and whether that many more."""
    if "balls" not in data:
        raise ConfigError(f"{where}: needs balls")
    count = int(data["balls"])
    will_add = yes_or_no(data.get("will_add", False), f"{where}: will_add")
    if not will_add and count <= 1:
        raise ConfigError(f"{where}: balls must be at least 2 (or say will_add)")
    if will_add and count <= 0:
        raise ConfigError(f"{where}: with will_add, balls must be at least 1")
    return count, will_add


def _locks(value: Any, devices: dict[str, BallDevice], where: str) -> tuple[str, ...]:
    locks = names(value, f"{where}: ball_locks")
    if missing := [device for device in locks if device not in devices]:
        raise ConfigError(f"{where}: ball_locks: no ball device named {', '.join(missing)}")
    return locks


class _ShootingAgain(RenamedState, Logs):
    """Its drained balls back while its clock runs, and its end once one ball's left."""

    renamed_state: ClassVar[dict[str, str]] = {
        "enabled": "is_enabled",
        "shoot_again": "is_shooting_again",
    }
    _shoot_again_handler: Handler | None = None
    _count_handler: Handler | None = None
    config: MultiballConfig
    name: str
    machine: Machine
    is_shooting_again: bool
    balls_added_live: int
    balls_live_target: int
    _timers: dict[str, Any]

    def _shoot_again(self) -> None:
        config = self.config
        if config.shoot_again == 0:
            self.stop()
            return
        self._give_balls_back()
        self.machine.events.post(f"ball_save_{self.name}_timer_start")
        if config.shoot_again > 0:                  # below 0: until it's stopped (MPF's -1)
            self._start_timers(config.shoot_again, config.grace_period, config.hurry_up_time)

    def _give_balls_back(self) -> None:
        self.is_shooting_again = True
        self._shoot_again_handler = self.machine.events.add_handler(
            "ball_drain",
            self._give_back,
            priority=1000,
        )

    def _start_timers(self, shoot_again: float, grace: float, hurry: float) -> None:
        later = self.machine.clock.call_later
        self._timers["stop"] = later(shoot_again + grace, self.stop)
        if grace > 0:
            self._timers["grace_period"] = later(shoot_again, self._grace_period)
        if hurry > 0:
            self._timers["hurry_up"] = later(max(shoot_again - hurry, 0), self._hurry_up)

    def _hurry_up(self) -> None:
        self._timers.pop("hurry_up", None)
        self.machine.events.post(f"multiball_{self.name}_hurry_up")

    def _grace_period(self) -> None:
        self._timers.pop("grace_period", None)
        self.machine.events.post(f"multiball_{self.name}_grace_period")

    def _give_back(self, balls: int = 0, **_: Any) -> dict[str, Any]:
        """Shoot again: a drained ball comes back, up to the balls the multiball is for."""
        game = self.machine.game
        if game is None:
            return {"balls": balls}
        saving = min(self.balls_live_target - game.balls_in_play + balls, balls)
        if saving <= 0:
            return {"balls": balls}
        self.info_log("Shoot again: %s ball(s)", saving)
        self.machine.events.post(f"multiball_{self.name}_shoot_again", balls=saving)
        self.machine.playfield.add_ball(saving)
        return {"balls": balls - saving}

    def stop(self) -> None:
        """Stop giving balls back (the balls stay in play)."""
        self.debug_log("Shoot again is over")
        self.is_shooting_again = False
        if self._shoot_again_handler is not None:
            self.machine.events.remove_handler(self._shoot_again_handler)
            self._shoot_again_handler = None
        self._end_timers()
        self.machine.events.post(f"multiball_{self.name}_shoot_again_ended")
        if self._count_handler is None and self.balls_live_target > 0:
            # after the game counts the drain (its handler runs at -1000)
            self._count_handler = self.machine.events.add_handler(
                "ball_drain",
                self._ball_lost,
                priority=-1001,
            )

    def _end_timers(self) -> None:
        """Its clock stops: a hurry-up or a grace period still to come is posted now."""
        for name, timer in list(self._timers.items()):
            timer.cancel()
            del self._timers[name]
            ending = {"grace_period": self._grace_period, "hurry_up": self._hurry_up}.get(name)
            if ending is not None:
                ending()

    def _ball_lost(self, balls: int = 0, **_: Any) -> None:
        if balls <= 0:
            return
        self.machine.events.post(f"multiball_{self.name}_ball_lost")
        game = self.machine.game
        if game is None or game.balls_in_play < 2:
            self._end()

    def _end(self) -> None:
        self.info_log("Ended")
        self.balls_added_live = self.balls_live_target = 0
        if self._count_handler is not None:
            self.machine.events.remove_handler(self._count_handler)
            self._count_handler = None
        self.machine.events.post(f"multiball_{self.name}_ended")


class _AddingABall(_ShootingAgain):
    """More balls while it's running (MPF's add-a-ball)."""

    def add_a_ball(self, balls: int | None = None) -> None:
        """``balls`` more (``balls_added``: 1), while it's running; drained balls come back again
        if they'd stopped."""
        balls = self.config.balls_added if balls is None else balls
        game = self.machine.game
        if game is None or self.balls_live_target <= 0 or balls <= 0:
            return
        self._count_in_more(game, balls)
        self.machine.playfield.add_ball(balls)
        self.machine.events.post(f"multiball_{self.name}_ball_added", balls=game.balls_in_play)
        if not self.is_shooting_again and self.config.add_a_ball_shoot_again > 0:
            self._shoot_again_for_a_ball()

    def _count_in_more(self, game: Game, balls: int) -> None:
        self.balls_live_target += balls
        self.balls_added_live += balls
        game.balls_in_play += balls

    def _shoot_again_for_a_ball(self) -> None:
        self._give_balls_back()
        self.machine.events.post(f"ball_save_{self.name}_add_a_ball_timer_start")
        config = self.config
        self._start_timers(
            config.add_a_ball_shoot_again,
            config.add_a_ball_grace_period,
            config.add_a_ball_hurry_up_time,
        )


class Multiball(_AddingABall):
    """MPF's multiball: more balls in play, and a shoot again for its first seconds. On a mode,
    ``Multiball(...)`` is one of these as the mode runs."""

    def __init__(self, config: MultiballConfig, machine: Machine):
        self.config, self.name, self.machine = config, config.name, machine
        self.configure_logging(f"devices.multiball.{self.name}")
        self.is_enabled = self.is_shooting_again = False
        self.balls_added_live = 0
        self.balls_live_target = 0     # >0: running
        self._timers: dict[str, Any] = {}
        self._listen()

    def _listen(self) -> None:
        machine, config = self.machine, self.config
        on_events(machine, config.enable_events, self.enable)
        on_events(machine, config.disable_events, self.disable)
        on_events(machine, config.reset_events, self.reset)
        on_events(machine, config.start_events, self.start)
        on_events(machine, config.stop_events, self.stop)
        on_events(machine, config.add_a_ball_events, self.add_a_ball)
        on_events(machine, config.start_or_add_a_ball_events, self.start_or_add_a_ball)

    def __repr__(self) -> str:
        return f"<Multiball {self.name}>"

    def enable(self) -> None:
        """It can start."""
        self.is_enabled = True

    def disable(self) -> None:
        """It can't start (one going goes on)."""
        self.is_enabled = False

    def reset(self) -> None:
        """Start the ball afresh: one that was still running when the last ball ended is over."""
        self.disable()
        self.is_shooting_again = False
        self.balls_added_live = self.balls_live_target = 0
        for timer in self._timers.values():
            timer.cancel()
        self._timers = {}
        for handler in (self._shoot_again_handler, self._count_handler):
            if handler is not None:
                self.machine.events.remove_handler(handler)
        self._shoot_again_handler = self._count_handler = None

    # --- starting

    def start(self) -> None:
        """Start it, if it's enabled and not running already: posts ``multiball_<name>_started``."""
        game = self.machine.game
        if not self.is_enabled or game is None:
            return
        if self.balls_live_target > 0:
            self.debug_log("Can't start: it's still running (%s balls)", self.balls_live_target)
            return
        self._count_in(game)
        self._serve(self.balls_added_live)
        self._shoot_again()
        self.machine.events.post(f"multiball_{self.name}_started", balls=self.balls_live_target)

    def start_or_add_a_ball(self) -> None:
        """Start it, or add a ball if it's running."""
        if self.balls_live_target > 0:
            self.add_a_ball()
        else:
            self.start()

    def _count_in(self, game: Game) -> None:
        """Its balls, or that many more, are in play now, and come back as they drain."""
        self.is_shooting_again = True
        count = self.config.balls
        if not self.config.will_add:
            self.balls_added_live = max(count - game.balls_in_play, 0)
            game.balls_in_play = max(game.balls_in_play, count)
            self.balls_live_target = count
        else:
            self.balls_added_live = count
            game.balls_in_play += count
            self.balls_live_target = game.balls_in_play
        self.info_log(
            "Starting with %s balls (%s more)",
            self.balls_live_target,
            self.balls_added_live,
        )

    def _serve(self, balls: int) -> None:
        """From its ball locks first, then the holds, then the trough. A locked ball nothing
        replaced is in play already: it goes too, without counting."""
        held = _held_in_play(self.machine, set(self.config.ball_locks))
        added = self._from_locks(balls + held) - held
        added += self._from_holds(balls - added)
        if balls > added:
            self.machine.playfield.add_ball(balls - added)

    def _from_locks(self, balls: int) -> int:
        added = self._from_lock_holds(balls)
        for lock in (self.machine.ball_devices[name] for name in self.config.ball_locks):
            from_lock = max(min(lock.available, balls - added), 0)
            if from_lock:
                self.machine.playfield.add_ball(from_lock, source_device=lock)
                added += from_lock
        return added

    def _from_lock_holds(self, balls: int) -> int:
        """Balls in its ball locks, through the hold (a multiball lock) that keeps them, if one
        does, so it knows they've gone. How many."""
        locks = set(self.config.ball_locks)
        added = 0
        for hold in self.machine.ball_holds.values():
            if added < balls and {d.name for d in hold.devices} <= locks:
                added += hold.release(balls - added)
        return added

    def _from_holds(self, balls: int) -> int:
        """Held balls come out for the ones the trough doesn't have. How many did."""
        trough = self.machine.trough()
        short = balls - (trough.available if trough is not None else 0)
        released = 0
        for hold in self.machine.ball_holds.values():
            if released >= short:
                break
            released += hold.release(short - released)
        return released


def _held_in_play(machine: Machine, locks: set[str]) -> int:
    """Balls the multiball's locks hold that are the ones in play (none was left to replace
    them), taken from the locks' count as they go."""
    held = 0
    for hold in machine.ball_holds.values():
        if isinstance(hold, MultiballLock) and {d.name for d in hold.devices} <= locks:
            held += hold.unreplaced
            hold.unreplaced = 0
    return held
