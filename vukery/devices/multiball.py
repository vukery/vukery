"""Multiballs (MPF: ``multiballs:``): put more balls in play, and give drained ones back for a
while.

As MPF's multiball device. ``start()`` (or a ``start_events`` event), while
it's enabled, puts balls in play: up to ``ball_count`` in all
(``ball_count_type: total``, the default) or ``ball_count`` more (``add``).
They come from its ``ball_locks`` devices first, then from the trough. If the
trough doesn't have enough, ball holds let go of theirs: a multiball never
asks for more balls than there are.

For ``shoot_again`` (10s by default; 0: not at all), a ball that drains is
given back, with ``hurry_up_time`` and ``grace_period`` as a ball save's.
After that, each drain is a ball lost, and the multiball ends when one
ball is left.

As in MPF's machine-wide config, it's enabled on ``ball_started`` and
disabled on ``ball_will_end`` unless its ``enable_events`` and
``disable_events`` say otherwise::

    multiballs:
      multi_bombs:
        ball_count: 2
        shoot_again: 0
        start_events: mode_multiball_started

From code: ``machine.multiballs["multi_bombs"].start()``.

Events (MPF's): ``multiball_<name>_started`` (``balls``), ``_shoot_again``
(``balls``), ``_hurry_up``, ``_grace_period``, ``_shoot_again_ended``,
``_ball_lost``, ``_ended``; ``ball_save_<name>_timer_start``.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from vukery.core.errors import ConfigError
from vukery.core.events import Handler
from vukery.core.log import Logs
from vukery.core.yaml_values import ms_time, names, timed_events
from vukery.devices.device_events import on_events

if TYPE_CHECKING:
    from vukery.core.machine import Machine
    from vukery.devices.ball_device import BallDevice

TimedEvents = tuple[tuple[str, float], ...]
SETTINGS = frozenset(
    {
        "ball_count",
        "ball_count_type",
        "shoot_again",
        "hurry_up_time",
        "grace_period",
        "ball_locks",
        "enable_events",
        "disable_events",
        "reset_events",
        "start_events",
        "stop_events",
        "debug",
    }
)
LATER = frozenset(
    {
        "replace_balls_in_play",
        "source_playfield",
        "restart_grace_period",
        "add_a_ball_events",
        "add_a_ball_shoot_again",
        "add_a_ball_hurry_up_time",
        "add_a_ball_grace_period",
        "start_or_add_a_ball_events",
    }
)
COUNT_TYPES = ("total", "add")


@dataclass(frozen=True)
class MultiballConfig:
    name: str
    ball_count: int
    ball_count_type: str = "total"
    shoot_again: float = 10.0
    hurry_up_time: float = 0.0
    grace_period: float = 0.0
    ball_locks: tuple[str, ...] = ()
    enable_events: TimedEvents = (("ball_started", 0.0),)
    disable_events: TimedEvents = (("ball_will_end", 0.0),)
    reset_events: TimedEvents = (("machine_reset_phase_3", 0.0), ("ball_starting", 0.0))
    start_events: TimedEvents = ()
    stop_events: TimedEvents = ()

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
            raise ConfigError(f"{where}: unknown setting(s): {', '.join(unknown)}")
        if "ball_count" not in data:
            raise ConfigError(f"{where}: needs a ball_count")
        count, kind = int(data["ball_count"]), str(data.get("ball_count_type", "total"))
        if kind not in COUNT_TYPES:
            raise ConfigError(f"{where}: ball_count_type is total or add, not {kind!r}")
        if kind == "total" and count <= 1:
            raise ConfigError(f"{where}: with ball_count_type total, ball_count must be at least 2")
        if kind == "add" and count <= 0:
            raise ConfigError(f"{where}: with ball_count_type add, ball_count must be at least 1")
        locks = names(data.get("ball_locks"), f"{where}: ball_locks")
        if missing := [device for device in locks if device not in devices]:
            raise ConfigError(f"{where}: ball_locks: no ball device named {', '.join(missing)}")

        def timed(key: str, default: TimedEvents = ()) -> TimedEvents:
            return timed_events(data[key], f"{where}: {key}") if key in data else default

        return cls(
            name=name,
            ball_count=count,
            ball_count_type=kind,
            shoot_again=ms_time(data.get("shoot_again", "10s"), f"{where}: shoot_again"),
            hurry_up_time=ms_time(data.get("hurry_up_time", 0), f"{where}: hurry_up_time"),
            grace_period=ms_time(data.get("grace_period", 0), f"{where}: grace_period"),
            ball_locks=locks,
            enable_events=timed("enable_events", cls.enable_events),
            disable_events=timed("disable_events", cls.disable_events),
            reset_events=timed("reset_events", cls.reset_events),
            start_events=timed("start_events"),
            stop_events=timed("stop_events"),
        )


class Multiball(Logs):
    def __init__(self, config: MultiballConfig, machine: Machine):
        self.config = config
        self.name = config.name
        self.machine = machine
        self.configure_logging(f"devices.multiball.{self.name}")
        self.enabled = False
        self.shoot_again = False
        self.balls_added_live = 0
        self.balls_live_target = 0     # >0: running
        self._timers: dict[str, Any] = {}
        self._shoot_again_handler: Handler | None = None
        self._count_handler: Handler | None = None
        on_events(machine, config.enable_events, self.enable)
        on_events(machine, config.disable_events, self.disable)
        on_events(machine, config.reset_events, self.reset)
        on_events(machine, config.start_events, self.start)
        on_events(machine, config.stop_events, self.stop)

    def __repr__(self) -> str:
        return f"<Multiball {self.name}>"

    def enable(self) -> None:
        self.enabled = True

    def disable(self) -> None:
        self.enabled = False

    def reset(self) -> None:
        """Start the ball afresh: one that was still running when the last ball ended is over."""
        self.disable()
        self.shoot_again = False
        self.balls_added_live = 0
        self.balls_live_target = 0
        for timer in self._timers.values():
            timer.cancel()
        self._timers = {}
        for handler in (self._shoot_again_handler, self._count_handler):
            if handler is not None:
                self.machine.events.remove_handler(handler)
        self._shoot_again_handler = self._count_handler = None

    # --- starting

    def start(self) -> None:
        game = self.machine.game
        if not self.enabled or game is None:
            return
        if self.balls_live_target > 0:
            self.debug_log("Can't start: it's still running (%s balls)", self.balls_live_target)
            return
        self.shoot_again = True
        count = self.config.ball_count
        if self.config.ball_count_type == "total":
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
        added = 0
        for lock in (self.machine.ball_devices[name] for name in self.config.ball_locks):
            balls = max(min(lock.available, self.balls_added_live - added), 0)
            if balls:
                self.machine.playfield.add_ball(balls, source_device=lock)
                added += balls
        added += self._from_holds(self.balls_added_live - added)
        if self.balls_added_live > added:
            self.machine.playfield.add_ball(self.balls_added_live - added)
        if self.config.shoot_again <= 0:
            self.stop()
        else:
            self._shoot_again_handler = self.machine.events.add_handler(
                "ball_drain",
                self._give_back,
                priority=1000,
            )
            self._start_timers()
        self.machine.events.post(f"multiball_{self.name}_started", balls=self.balls_live_target)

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

    def _start_timers(self) -> None:
        self.machine.events.post(f"ball_save_{self.name}_timer_start")
        later = self.machine.clock.call_later
        shoot_again, grace, hurry = (
            self.config.shoot_again,
            self.config.grace_period,
            self.config.hurry_up_time,
        )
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

    # --- while it runs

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
        self.shoot_again = False
        if self._shoot_again_handler is not None:
            self.machine.events.remove_handler(self._shoot_again_handler)
            self._shoot_again_handler = None
        for name, timer in list(self._timers.items()):
            timer.cancel()
            del self._timers[name]
            match name:
                case "grace_period":
                    self._grace_period()
                case "hurry_up":
                    self._hurry_up()
                case _:
                    pass
        self.machine.events.post(f"multiball_{self.name}_shoot_again_ended")
        if self._count_handler is None and self.balls_live_target > 0:
            # after the game counts the drain (its handler runs at -1000)
            self._count_handler = self.machine.events.add_handler(
                "ball_drain",
                self._ball_lost,
                priority=-1001,
            )

    def _ball_lost(self, balls: int = 0, **_: Any) -> None:
        if balls <= 0:
            return
        self.machine.events.post(f"multiball_{self.name}_ball_lost")
        game = self.machine.game
        if game is None or game.balls_in_play < 2:
            self._end()

    def _end(self) -> None:
        self.info_log("Ended")
        self.balls_added_live = 0
        self.balls_live_target = 0
        if self._count_handler is not None:
            self.machine.events.remove_handler(self._count_handler)
            self._count_handler = None
        self.machine.events.post(f"multiball_{self.name}_ended")
