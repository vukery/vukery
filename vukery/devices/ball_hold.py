"""Ball holds (MPF: ``ball_holds:``): keep balls that land in ball devices, and let them go on
events.

As MPF's ball hold device. While it's enabled, a ball coming into one of
its ``hold_devices`` is held (claimed from ``balldevice_<name>_ball_enter``,
so the device doesn't eject it), up to ``balls`` (default: the
devices' capacity). ``release_one_events``, ``release_all_events`` and
``release_one_if_full_events`` eject them to the playfield, the last held
first.

``reset_events`` (the ball's start and end, by default) release them all;
those balls then don't count as drains, and the ball doesn't end until they
have drained.

As in MPF's machine-wide config, it's enabled on ``ball_started`` and
disabled on ``ball_will_end`` unless its ``enable_events`` and
``disable_events`` say otherwise. Any event can take a delay::

    ball_holds:
      missile_hold:
        hold_devices: bd_missile
        balls: 1
        enable_events: ball_starting
        release_one_events:
          s_kicker_missile_active: 1s     # a second after the ball lands

From code: ``machine.ball_holds["missile_hold"].release_one()``.

Events (MPF's): ``ball_hold_<name>_held_ball`` (``balls_held``,
``total_balls_held``), ``ball_hold_<name>_full`` (``balls``),
``ball_hold_<name>_balls_released`` (``balls_released``).
"""

from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar

from vukery.core.errors import ConfigError, RenamedState, unknown_settings
from vukery.core.events import Handler
from vukery.core.log import Logs
from vukery.core.yaml_values import names, timed_events
from vukery.devices.device_events import on_events

if TYPE_CHECKING:
    from vukery.core.machine import Machine
    from vukery.devices.ball_device import BallDevice

TimedEvents = tuple[tuple[str, float], ...]
SETTINGS = frozenset(
    {
        "balls",
        "hold_devices",
        "enable_events",
        "disable_events",
        "priority",
        "reset_events",
        "release_one_events",
        "release_all_events",
        "release_one_if_full_events",
        "is_debugging",
    }
)
LATER = frozenset({"source_playfield"})
RESET_EVENTS: TimedEvents = (
    ("machine_reset_phase_3", 0.0),
    ("ball_starting", 0.0),
    ("ball_will_end", 0.0),
    ("service_mode_entered", 0.0),
)


@dataclass(frozen=True)
class BallHoldConfig:
    name: str
    hold_devices: tuple[str, ...]
    balls: int
    enable_events: TimedEvents = (("ball_started", 0.0),)
    disable_events: TimedEvents = (("ball_will_end", 0.0),)
    reset_events: TimedEvents = RESET_EVENTS
    release_one_events: TimedEvents = ()
    release_all_events: TimedEvents = ()
    release_one_if_full_events: TimedEvents = ()
    priority: int = 0

    @classmethod
    def from_yaml(
        cls,
        name: str,
        data: dict[str, Any],
        devices: dict[str, BallDevice],
    ) -> BallHoldConfig:
        where = f"ball_holds: {name}"
        if later := sorted(set(data) & LATER):
            raise ConfigError(f"{where}: not supported yet: {', '.join(later)}")
        if unknown := sorted(set(data) - SETTINGS):
            raise unknown_settings(f"{where}", unknown)
        holds = _hold_devices(data.get("hold_devices"), devices, where)
        balls = data.get("balls")

        def timed(key: str, default: TimedEvents = ()) -> TimedEvents:
            return timed_events(data[key], f"{where}: {key}") if key in data else default

        return cls(
            name=name,
            hold_devices=holds,
            balls=int(balls)
            if balls is not None
            else sum(devices[d].capacity for d in holds),
            enable_events=timed("enable_events", cls.enable_events),
            disable_events=timed("disable_events", cls.disable_events),
            reset_events=timed("reset_events", RESET_EVENTS),
            release_one_events=timed("release_one_events"),
            release_all_events=timed("release_all_events"),
            release_one_if_full_events=timed("release_one_if_full_events"),
            priority=int(data.get("priority", 0)),
        )


def _hold_devices(value: Any, devices: dict[str, BallDevice], where: str) -> tuple[str, ...]:
    holds = names(value, f"{where}: hold_devices")
    if not holds:
        raise ConfigError(f"{where}: needs hold_devices")
    if missing := [device for device in holds if device not in devices]:
        raise ConfigError(f"{where}: hold_devices: no ball device named {', '.join(missing)}")
    return holds


class _Holding(RenamedState, Logs):
    """While it's on, the balls that land in its devices are held, as many as it has room for."""

    renamed_state: ClassVar[dict[str, str]] = {"enabled": "is_enabled"}
    config: BallHoldConfig
    name: str
    machine: Machine
    devices: list[BallDevice]
    is_enabled: bool
    balls_held: int
    _queue: deque[tuple[BallDevice, int]]
    _handlers: list[Handler]

    # --- on and off

    def enable(self) -> None:
        """Hold balls that come into its devices, up to ``balls``."""
        if self.is_enabled:
            return
        self.is_enabled = True
        self.debug_log("Enabled")
        events = self.machine.events
        for device in self.devices:
            self._handlers += [
                events.add_handler(
                    f"balldevice_{device.name}_ball_enter",
                    self._hold,
                    priority=self.config.priority,
                    hold_device=device,
                ),
                events.add_handler(
                    f"balldevice_{device.name}_ball_missing",
                    self._lost,
                    priority=self.config.priority,
                ),
            ]

    def disable(self) -> None:
        """Hold no more balls (the ones it has stay held)."""
        if not self.is_enabled:
            return
        self.is_enabled = False
        self.debug_log("Disabled")
        self.machine.events.remove_handlers(self._handlers)
        self._handlers = []

    # --- holding

    @property
    def remaining_space(self) -> int:
        """How many more balls it can hold."""
        return max(self.config.balls - self.balls_held, 0)

    def is_full(self) -> bool:
        """It holds as many balls as it can."""
        return self.remaining_space == 0

    def is_holding(self, device: str) -> bool:
        """It holds a ball in this ball device."""
        return any(held_in.name == device for held_in, _ in self._queue)

    def _hold(self, hold_device: BallDevice, unclaimed_balls: int = 0, **_: Any) -> dict[str, Any]:
        if self.is_full() or unclaimed_balls <= 0:
            return {"unclaimed_balls": unclaimed_balls}
        held = min(unclaimed_balls, self.remaining_space)
        self.balls_held += held
        self._queue.append((hold_device, held))
        self.info_log("Holding %s ball(s) in %s (%s held)", held, hold_device.name, self.balls_held)
        self.machine.events.post(
            f"ball_hold_{self.name}_held_ball",
            balls_held=held,
            total_balls_held=self.balls_held,
        )
        if self.is_full():
            self.machine.events.post(f"ball_hold_{self.name}_full", balls=self.balls_held)
        return {"unclaimed_balls": unclaimed_balls - held}

    def _lost(self, balls: int = 0, **_: Any) -> None:
        if self.balls_held:
            self.balls_held = max(self.balls_held - balls, 0)
            self.info_log("A held ball went missing: %s held", self.balls_held)


class BallHold(_Holding):
    """MPF's ball hold: keeps balls that come into its devices, and lets them go on events or from
    code. On a mode, ``BallHold(...)`` is one of these as the mode runs."""
    _ball_ending: Any = None


    def __init__(self, config: BallHoldConfig, machine: Machine):
        self.config, self.name, self.machine = config, config.name, machine
        self.configure_logging(f"devices.ball_hold.{self.name}")
        self.devices = [machine.ball_devices[name] for name in config.hold_devices]
        self.is_enabled = False
        self.balls_held = 0
        self._queue: deque[tuple[BallDevice, int]] = deque()   # (device, balls) as they were held
        self._handlers: list[Handler] = []
        self._released = 0               # released by a reset, not drained yet
        self._draining: list[Handler] = []
        self._listen()

    def _listen(self) -> None:
        machine, config = self.machine, self.config
        on_events(machine, config.enable_events, self.enable)
        on_events(machine, config.disable_events, self.disable)
        on_events(machine, config.reset_events, self.reset)
        on_events(machine, config.release_one_events, self.release_one)
        on_events(machine, config.release_all_events, self.release_all)
        on_events(machine, config.release_one_if_full_events, self.release_one_if_full)

    def __repr__(self) -> str:
        return f"<BallHold {self.name}: {self.balls_held}/{self.config.balls}>"

    # --- releasing

    def release_one(self) -> int:
        """Release the last ball held: how many went (0 or 1)."""
        return self.release(1)

    def release_one_if_full(self) -> int:
        """Release one ball, only if it's full: how many went."""
        return self.release(1) if self.is_full() else 0

    def release_all(self) -> int:
        """Release every ball it holds: how many went."""
        return self.release(self.balls_held)

    def release(self, balls: int) -> int:
        """Eject up to ``balls`` held balls to the playfield, the last held first."""
        released = self._eject_held(balls)
        if released:
            self.balls_held -= released
            self.info_log("Released %s ball(s)", released)
            self.machine.events.post(
                f"ball_hold_{self.name}_balls_released",
                balls_released=released,
            )
        return released

    def _eject_held(self, balls: int) -> int:
        released = 0
        while self._queue and released < balls:
            released += self._eject_last(balls - released)
        return released

    def _eject_last(self, wanted: int) -> int:
        """Up to ``wanted`` of the balls held last; the rest of them stay held."""
        device, held = self._queue.pop()
        # MPF: a ball the device no longer has is forgotten
        count = min(held, device.balls)
        if count > wanted:
            self._queue.append((device, held - wanted))
            count = wanted
        if count > 0:
            device.eject(count)
        return count

    # --- resetting

    def reset(self) -> None:
        """Release everything. Those balls don't count as drains, and the ball waits for them."""
        released = self.release_all()
        self.balls_held = 0
        self._queue.clear()
        if released and not self._draining:
            events = self.machine.events
            self._draining = [
                events.add_handler("ball_drain", self._released_drained, priority=10000),
                events.add_handler("ball_ending", self._hold_ball_ending, priority=-2),
            ]
        self._released += released

    def _released_drained(self, balls: int = 0, **_: Any) -> dict[str, Any]:
        if balls <= 0:
            return {"balls": balls}
        ours = min(balls, self._released)
        self._released -= ours
        if self._released <= 0:
            self._all_drained()
        return {"balls": balls - ours}

    def _all_drained(self) -> None:
        """Every ball a reset released has drained: the ball can end."""
        self.machine.events.remove_handlers(self._draining)
        self._draining = []
        if self._ball_ending is not None:
            queue, self._ball_ending = self._ball_ending, None
            queue.clear()

    def _hold_ball_ending(self, queue: Any, **_: Any) -> None:
        if self._released > 0:
            queue.wait()
            self._ball_ending = queue
