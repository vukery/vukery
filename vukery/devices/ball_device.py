"""Ball devices (MPF: ``ball_devices:``): troughs, plunger lanes, kickers, VUKs and locks.

As MPF's ball device, written for vukery: same settings, events and
outcomes, as one class with an eject loop instead of MPF's handlers.

**Counting.** With ``ball_switches``, a device counts the switches that are
active, once each has been still for ``entrance_count_delay`` (active) or
``exit_count_delay`` (inactive), 500ms each by default. A ``jam_switch`` counts as
a ball too. With an ``entrance_switch`` and a ``ball_capacity`` instead, each
time the switch goes active is one more ball, and an eject is one less.

**A new ball** is expected (one a device sent here: its eject is confirmed),
or unexpected: captured from the playfield. Either way
``balldevice_<name>_ball_enter`` is posted as a relay, and a ball hold, a
lock or the drain claims it by lowering ``unclaimed_balls``. Balls nobody
claims stay in a trough, go to the trough from a drain, and are ejected to
the playfield from anything else (``will_auto_fire_on_unexpected_ball``).

**Ejecting**, one ball at a time, in order. The device waits for a ball and
for its target to have room, posts ``balldevice_<name>_ball_eject_attempt``,
fires ``eject_coil``, and waits for the ball to leave. It's confirmed when
the target gets it (a device counts it; the playfield: a playfield switch, a
capture, or ``eject_timeouts`` passing without it coming back). If it doesn't
leave in time, or comes back, that's a failed eject, and it tries again:
with ``eject_coil_jam_pulse`` while the jam switch is active (the first
three tries), with ``eject_coil_retry_pulse`` from try
``retries_before_increasing_pulse``, and giving up after
``max_eject_attempts`` (0: never). A ball that never gets to a device within
``ball_missing_timeouts`` is missing: the playfield gets it.

``is_mechanical_eject`` (MPF's ``mechanical_eject``): the player can shoot the ball out too. A
ball served for the player (``add_ball(player_controlled=True)``) waits for them; with an eject
coil, every other eject is still the coil's, as a ball landing in a scoop is. A device with no
eject coil always waits for the player.

**Ejects chain:** asking the shooter lane for a ball to the playfield when
it's empty asks the trough for one first. ``eject()``, ``eject_all()`` and
the playfield's ``add_ball()`` all work this way.

Events (MPF's): ``balldevice_<name>_ball_enter`` (relay: ``new_balls``,
``unclaimed_balls``, ``device``), ``_ball_entered``, ``_ball_eject_attempt``
(queue), ``_ejecting_ball``, ``_ball_eject_success``, ``_ball_eject_failed``
(``retry``, ``num_attempts``), ``_broken``, ``_ball_missing``;
``balldevice_captured_from_playfield``, ``balldevice_ball_missing``,
``balldevice_balls_available``. Each names its target, source and device.

On the simulated platforms, an eject moves the ball, as MPF's smart_virtual
platform does: it leaves the device and lands in its target device.
"""

import asyncio
import itertools
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, cast

from vukery.core.errors import ConfigError, left_out
from vukery.core.log import Logs
from vukery.core.yaml_values import ms_time, ms_times, names
from vukery.devices.playfield import NAME as PLAYFIELD
from vukery.devices.playfield import Incoming, Playfield

if TYPE_CHECKING:
    from vukery.core.machine import Machine
    from vukery.devices.coil import Coil

SIMULATED_EJECT_SECONDS = 0.1
ENTRANCE_SETTLE_SECONDS = 2.0     # MPF's settle_time_ms, for entrance switches
# an entrance-switch device: the ball's gone this soon after the pulse
BALL_LEFT_SECONDS = 0.01
DEFAULT_EJECT_TIMEOUT = 10.0
DEFAULT_BALL_MISSING_TIMEOUT = 20.0
STILL = 1e-6                      # float slack when checking how long a switch has been still
FIRED = ("ejecting", "ball_left", "failed_confirm")   # an eject's states once it has fired

SETTINGS = frozenset(
    {
        "ball_switches",
        "entrance_switch",
        "ball_capacity",
        "jam_switch",
        "entrance_count_delay",
        "exit_count_delay",
        "eject_coil",
        "eject_coil_jam_pulse",
        "eject_coil_retry_pulse",
        "retries_before_increasing_pulse",
        "eject_targets",
        "eject_timeouts",
        "ball_missing_timeouts",
        "max_eject_attempts",
        "tags",
        "is_mechanical_eject",
        "will_auto_fire_on_unexpected_ball",
        "eject_events",
        "eject_all_events",
        "ball_search_order",
        "is_debugging",
    }
)  # a ball device's settings in ball_devices:


def _pulses(value: Any, where: str) -> tuple[int, ...]:
    """MPF's pulse lists (one per ball count, the last for more): ms."""
    return tuple(round(seconds * 1000) for seconds in ms_times(value, where))


def _per_target(
    value: Any,
    targets: tuple[str, ...],
    default: float,
    where: str,
) -> tuple[float, ...]:
    """MPF's eject_timeouts and ball_missing_timeouts: one per eject target, padded with the
    default."""
    given = ms_times(value, where)
    return (*given, *[default] * (len(targets) - len(given)))[: len(targets)]


@dataclass(frozen=True)
class BallDeviceConfig:
    """One entry of the ``ball_devices:`` section. Keys and defaults are MPF's."""

    name: str
    ball_switches: tuple[str, ...] = ()
    entrance_switch: tuple[str, ...] = ()
    ball_capacity: int | None = None
    jam_switch: str | None = None
    entrance_count_delay: float = 0.5
    exit_count_delay: float = 0.5
    eject_coil: str | None = None
    eject_coil_jam_pulse: tuple[int, ...] = ()
    eject_coil_retry_pulse: tuple[int, ...] = ()
    retries_before_increasing_pulse: int = 4
    eject_targets: tuple[str, ...] = (PLAYFIELD,)
    eject_timeouts: tuple[float, ...] = (DEFAULT_EJECT_TIMEOUT,)
    ball_missing_timeouts: tuple[float, ...] = (DEFAULT_BALL_MISSING_TIMEOUT,)
    max_eject_attempts: int = 0
    tags: tuple[str, ...] = ()
    # a plunger the player pulls: the ball leaves when they shoot it
    is_mechanical_eject: bool = False
    will_auto_fire_on_unexpected_ball: bool = True
    eject_events: tuple[str, ...] = ()           # eject one ball on these
    eject_all_events: tuple[str, ...] = ()
    ball_search_order: int = 200     # 0 leaves it out of ball search
    is_debugging: bool = False

    @classmethod
    def from_yaml(cls, name: str, data: dict[str, Any]) -> BallDeviceConfig:
        return _config(name, data)

    def check(self, where: str) -> None:
        """MPF's rules for a ball device's settings."""
        self._check_counting(where)
        if not self.eject_coil and not self.is_mechanical_eject:
            raise ConfigError(f"{where}: needs an eject_coil, or is_mechanical_eject: true")
        if self.is_mechanical_eject and len(self.ball_switches) > 1:
            raise ConfigError(f"{where}: is_mechanical_eject is for a device with one ball switch")
        self._check_timeouts(where)

    def _check_counting(self, where: str) -> None:
        if not self.ball_switches and not self.entrance_switch:
            raise ConfigError(
                f"{where}: needs ball_switches, or an entrance_switch and a ball_capacity"
            )
        if self.ball_switches and self.entrance_switch:
            raise ConfigError(
                f"{where}: counts balls with ball_switches or an entrance_switch, not both"
            )
        if self.ball_switches and self.ball_capacity is not None:
            raise ConfigError(
                f"{where}: ball_capacity is for an entrance_switch; ball_switches "
                "count the capacity themselves"
            )
        if self.entrance_switch and self.ball_capacity is None:
            raise ConfigError(f"{where}: an entrance_switch needs a ball_capacity")

    def _check_timeouts(self, where: str) -> None:
        if self.ball_switches and min(self.eject_timeouts) < max(
            self.entrance_count_delay,
            self.exit_count_delay,
        ):
            raise ConfigError(
                f"{where}: every eject_timeout must be longer than entrance_count_delay "
                "and exit_count_delay"
            )
        if max(self.eject_timeouts) > min(self.ball_missing_timeouts):
            raise ConfigError(
                f"{where}: every ball_missing_timeout must be longer than every eject_timeout"
            )

    def eject_timeout(self, target: str) -> float:
        return self.eject_timeouts[self.eject_targets.index(target)]

    def ball_missing_timeout(self, target: str) -> float:
        return self.ball_missing_timeouts[self.eject_targets.index(target)]


def _config(name: str, data: dict[str, Any]) -> BallDeviceConfig:
    """A ``ball_devices:`` entry, checked."""
    where = f"ball_devices: {name}"
    if unknown := sorted(set(data) - SETTINGS):
        raise ConfigError(f"{where}: not supported: {', '.join(unknown)}{left_out(unknown)}")
    targets = names(data.get("eject_targets"), f"{where}: eject_targets") or (PLAYFIELD,)
    capacity = data.get("ball_capacity")
    jam = None if data.get("jam_switch") is None else str(data["jam_switch"])
    switches = names(data.get("ball_switches"), f"{where}: ball_switches")
    config = BallDeviceConfig(
        name=name,
        # MPF lists the jam switch in ball_switches too: one ball, counted once
        ball_switches=tuple(switch for switch in switches if switch != jam),
        entrance_switch=names(data.get("entrance_switch"), f"{where}: entrance_switch"),
        ball_capacity=None if capacity is None else int(capacity),
        jam_switch=jam,
        entrance_count_delay=ms_time(
            data.get("entrance_count_delay", 500),
            f"{where}: entrance_count_delay",
        ),
        exit_count_delay=ms_time(
            data.get("exit_count_delay", 500),
            f"{where}: exit_count_delay",
        ),
        eject_coil=None if data.get("eject_coil") is None else str(data["eject_coil"]),
        eject_coil_jam_pulse=_pulses(
            data.get("eject_coil_jam_pulse"),
            f"{where}: eject_coil_jam_pulse",
        ),
        eject_coil_retry_pulse=_pulses(
            data.get("eject_coil_retry_pulse"),
            f"{where}: eject_coil_retry_pulse",
        ),
        retries_before_increasing_pulse=int(data.get("retries_before_increasing_pulse", 4)),
        eject_targets=targets,
        eject_timeouts=_per_target(
            data.get("eject_timeouts"),
            targets,
            DEFAULT_EJECT_TIMEOUT,
            f"{where}: eject_timeouts",
        ),
        ball_missing_timeouts=_per_target(
            data.get("ball_missing_timeouts"),
            targets,
            DEFAULT_BALL_MISSING_TIMEOUT,
            f"{where}: ball_missing_timeouts",
        ),
        max_eject_attempts=int(data.get("max_eject_attempts", 0)),
        tags=names(data.get("tags"), f"{where}: tags"),
        is_mechanical_eject=bool(data.get("is_mechanical_eject", False)),
        will_auto_fire_on_unexpected_ball=bool(
            data.get("will_auto_fire_on_unexpected_ball", True),
        ),
        eject_events=names(data.get("eject_events"), f"{where}: eject_events"),
        eject_all_events=names(data.get("eject_all_events"), f"{where}: eject_all_events"),
        ball_search_order=int(data.get("ball_search_order", 200)),
        is_debugging=bool(data.get("is_debugging", False)),
    )
    config.check(where)
    return config


@dataclass
class Eject:
    """One ball to send to the next device (or the playfield) on its way."""

    target: BallDevice | Playfield
    player_controlled: bool = False
    already_left: bool = False   # a plunger shot while nothing asked for it
    lost: bool = False           # its ball never got here: there's nothing to send on
    destination: BallDevice | Playfield | None = None    # where it's going in the end
    incoming: Incoming | None = None    # its target was told it's coming, as it left early


@dataclass
class _Watch:
    """Waiting for the ball to leave: the switches that had a ball when the eject began."""

    switches: frozenset[str]
    left: asyncio.Future[bool]
    timers: list[Any] = field(default_factory=list[Any])


class _SwitchCounter:
    """``ball_switches``: a ball per active switch, counted once each switch has been still long
    enough."""

    def __init__(self, device: BallDevice):
        self.device = device
        config = device.config
        self.switches = (
            *config.ball_switches,
            *((config.jam_switch,) if config.jam_switch else ()),
        )
        self.capacity = len(config.ball_switches)
        for name in self.switches:
            self._watch_switch(name)

    def _watch_switch(self, name: str) -> None:
        """Its changes, and once it's been still long enough to count."""
        device, config = self.device, self.device.config
        switches = device.machine.switches
        switches[name]   # fail early on a typo
        switches.add_timed_handler(name, device.recount, config.entrance_count_delay, state=1)
        switches.add_timed_handler(name, device.recount, config.exit_count_delay, state=0)
        for state, suffix in ((1, "active"), (0, "inactive")):
            device.machine.events.add_handler(
                f"{name}_{suffix}",
                device.switch_changed,
                switch=name,
                state=state,
            )

    def count(self) -> int | None:
        """The balls, or None while a switch changed too recently to trust."""
        config, switches, now = (
            self.device.config,
            self.device.machine.switches,
            self.device.machine.now(),
        )
        balls = 0
        for name in self.switches:
            switch = switches[name]
            still = now - switch.last_change + STILL
            if switch.state and still >= config.entrance_count_delay:
                balls += 1
            elif switch.state or still < config.exit_count_delay:
                return None
        return balls

    def count_now(self) -> int:
        return sum(1 for name in self.switches if self.device.machine.switches[name].state)

    def known(self) -> int | None:
        """The balls the device should believe in: here, only a count it can trust."""
        return self.count()

    def is_jammed(self) -> bool:
        jam = self.device.config.jam_switch
        return bool(jam) and self.device.machine.switches.is_active(
            jam,
            self.device.config.entrance_count_delay,
        )

    def is_ready_to_receive(self) -> bool:
        balls = self.count()
        return balls is not None and balls < self.capacity

    def watch(self, left: asyncio.Future[bool]) -> _Watch:
        """The ball has left when any switch with a ball now opens."""
        return _Watch(
            frozenset(n for n in self.switches if self.device.machine.switches[n].state),
            left,
        )

    def ball_left(self) -> None: ...


class _EntranceCounter:
    """An ``entrance_switch`` and a ``ball_capacity``: each time the switch goes active is one more
    ball."""

    _settle: Any = None

    def __init__(self, device: BallDevice):
        self.device = device
        config = device.config
        assert config.ball_capacity is not None
        self.switches = config.entrance_switch
        self.capacity = config.ball_capacity
        self._balls, self._settled = 0, True
        for name in self.switches:
            device.machine.switches[name]
            device.machine.events.add_handler(f"{name}_active", self._entered, switch=name)
            device.machine.events.add_handler(f"{name}_inactive", self._released)

    def _entered(self, switch: str, **_: Any) -> None:
        if self._balls >= self.capacity:
            self.device.warning_log("A ball came in, but the device is already full")
            return
        self._balls += 1
        self._settled = False
        if self._settle is not None:
            self._settle.cancel()
        self._settle = self.device.machine.clock.call_later(ENTRANCE_SETTLE_SECONDS, self._released)
        self.device.recount()
        self.device.wake_all()

    def _released(self, **_: Any) -> None:
        self._settled = True
        self.device.wake_all()

    def count(self) -> int | None:
        """The balls, once they've settled (or it's full): only then can it eject."""
        return self._balls if self._settled or self._balls >= self.capacity else None

    def count_now(self) -> int:
        return self._balls

    def known(self) -> int | None:
        """Each time the switch goes active is a ball, at once (MPF)."""
        return self._balls

    def is_jammed(self) -> bool:
        return False

    def is_ready_to_receive(self) -> bool:
        return not all(self.device.machine.switches[name].state for name in self.switches)

    def watch(self, left: asyncio.Future[bool]) -> _Watch:
        """No switch shows the ball leaving: it's gone right after the pulse (or, for the player,
        never)."""
        return _Watch(frozenset(), left)

    def ball_left(self) -> None:
        self._balls -= 1


class _Holding(Logs):
    """What a ball device holds, and waiting for what it waits on."""

    is_playfield = False
    _watch: _Watch | None = None
    _returned: asyncio.Future[bool] | None = None
    _plunging: Any = None          # a plunge not yet posted: its exit_count_delay timer
    _did_post_plunge = False       # so a ball back in the lane rolled back
    _wake: asyncio.Future[bool] | None = None
    _task: asyncio.Task[None] | None = None
    _started = False
    config: BallDeviceConfig
    name: str
    machine: Machine
    coil: Coil | None
    counter: _SwitchCounter | _EntranceCounter
    counted: int
    available: int
    state: str
    sources: list[BallDevice]
    _queue: deque[Eject]
    _requests: deque[tuple[BallDevice | Playfield, bool]]
    _incoming: list[Incoming]

    @property
    def _device(self) -> BallDevice:
        """Itself, as the ball device its parts make: a ``_Holding`` is only ever one."""
        return cast("BallDevice", self)

    @property
    def balls(self) -> int:
        """The balls in it (MPF: less one that's left but isn't confirmed yet)."""
        return self.counted

    @property
    def capacity(self) -> int:
        return self.counter.capacity

    @property
    def is_full(self) -> bool:
        return self.balls >= self.capacity

    @property
    def targets(self) -> list[BallDevice | Playfield]:
        return [
            self.machine.playfield if name == PLAYFIELD else self.machine.ball_devices[name]
            for name in self.config.eject_targets
        ]

    def baseline(self) -> None:
        """The balls in it now are where the machine started: no events, nothing to eject."""
        self.counted = self.available = self.counter.count_now()

    def is_ready_to_receive(self) -> bool:
        return self.counter.is_ready_to_receive()

    def expect_ball(self, source: BallDevice) -> Incoming:
        incoming = Incoming(source, self._device, self.machine.loop)
        self._incoming.append(incoming)
        return incoming

    def forget(self, incoming: Incoming) -> None:
        if incoming in self._incoming:
            self._incoming.remove(incoming)

    def wake_all(self) -> None:
        """Something changed: every device's eject loop looks again."""
        for device in self.machine.ball_devices.values():
            device._wake_up()

    def _wake_up(self) -> None:
        if self._wake is not None and not self._wake.done():
            self._wake.set_result(True)

    async def _until(self, ready: Callable[[], bool]) -> None:
        while not ready():
            self._wake = self.machine.loop.create_future()
            await self._wake

    async def _first(
        self,
        futures: Iterable[asyncio.Future[bool]],
        seconds: float | None,
    ) -> asyncio.Future[bool] | None:
        """Wait for the first of ``futures`` to finish, for at most ``seconds``. None: the time
        ran out."""
        waiting = list(futures)
        done: asyncio.Future[asyncio.Future[bool] | None] = self.machine.loop.create_future()

        def finish(future: asyncio.Future[bool] | None) -> None:
            if not done.done():
                done.set_result(future)

        for future in waiting:
            future.add_done_callback(finish)
        timer = (
            self.machine.clock.call_later(seconds, finish, None) if seconds is not None else None
        )
        try:
            return await done
        finally:
            _stop_waiting(waiting, finish, timer)

    async def _missing(self) -> None:
        self.machine.playfield.add_missing(1)
        await self.machine.events.post_async(f"balldevice_{self.name}_ball_missing", balls=1)
        await self.machine.events.post_async("balldevice_ball_missing", balls=1, name=self.name)


class _Routing(_Holding):
    """Which device a ball comes from and goes through, and the ejects that send it."""

    def eject(self, balls: int = 1, target: BallDevice | Playfield | None = None) -> int:
        """Send balls to ``target`` (default: the playfield). Returns how many could be set up now;
        the rest go once balls are available."""
        target = target or self.machine.playfield
        self.info_log("Eject %s ball(s) to %s", balls, target.name)
        return sum(1 for _ in range(balls) if self.setup_eject(target))

    def eject_all(self, target: BallDevice | Playfield | None = None) -> bool:
        if self.available <= 0:
            return False
        self.eject(self.available, target)
        return True

    def _eject_event(self, **_: Any) -> None:
        self.eject()

    def _eject_all_event(self, **_: Any) -> None:
        self.eject_all()

    def path_to(self, target: BallDevice | Playfield) -> list[BallDevice | Playfield] | None:
        """The devices a ball goes through from here to ``target``, both ends included."""
        if target.name in self.config.eject_targets:
            return [self._device, target]
        for device in self.targets:
            if isinstance(device, BallDevice) and (path := device.path_to(target)):
                return [self._device, *path]
        return None

    def _find_available_ball(
        self,
        after: tuple[BallDevice, ...] = (),
    ) -> list[BallDevice | Playfield] | None:
        """The path from the nearest device before this one with a ball to spare, to this one."""
        if self in after:
            return None
        path = (self._device, *after)
        if self.available > 0 and after:
            return list(path)
        for source in self.sources:
            if found := source._find_available_ball(path):
                return found
        return None

    def setup_eject(self, target: BallDevice | Playfield, player_controlled: bool = False) -> bool:
        """MPF's ``_setup_or_queue_eject_to_target``: eject from here, or bring a ball here
        first."""
        path = None if target is self else self.path_to(target)
        if target is not self and not path:
            raise ConfigError(
                f"ball_devices: {self.name} can't get a ball to {target.name} (eject_targets)"
            )
        chain = self._chain(target, path, player_controlled)
        if chain is None:
            return False
        first = chain[0]
        assert isinstance(first, BallDevice)
        first._eject_chain(chain, player_controlled)
        return True

    def _chain(
        self,
        target: BallDevice | Playfield,
        path: list[BallDevice | Playfield] | None,
        player_controlled: bool,
    ) -> list[BallDevice | Playfield] | None:
        """The devices from one with a ball to ``target``. None: no ball yet, so it waits."""
        if self.available > 0 and path is not None:
            return path
        found = self._find_available_ball()
        if not found:
            self.debug_log("No ball available for %s yet: waiting for one", target.name)
            self._requests.append((target, player_controlled))
            return None
        return found if path is None else [*found, *path[1:]]

    def _eject_chain(self, chain: list[BallDevice | Playfield], player_controlled: bool) -> None:
        self.available -= 1
        chain[-1].available += 1
        self._queue_hops(chain[1:], player_controlled)
        self.machine.events.post_boolean("balldevice_balls_available")

    def _queue_hops(self, rest: list[BallDevice | Playfield], player_controlled: bool) -> None:
        next_hop = rest[0]
        self._queue.append(Eject(next_hop, player_controlled, destination=rest[-1]))
        self.wake_all()
        if len(rest) > 1:
            assert isinstance(next_hop, BallDevice)
            next_hop._queue_hops(rest[1:], player_controlled)

    def lost_on_the_way(self) -> None:
        """A ball a device was sending here never came: the eject waiting for it here (and on from
        here) won't happen, so the next ball here gets its own (a ball save's launch isn't left
        for the player's next ball)."""
        # ejects whose balls are here, or on their way out, come first
        in_hand = self.counted + (1 if self.state in ("ball_left", "failed_confirm") else 0)
        waiting = [eject for eject in self._queue if not eject.already_left and not eject.lost]
        if len(waiting) <= in_hand:
            return

        eject = waiting[in_hand]
        eject.lost = True
        self.info_log("Not sending a ball on to %s: it never got here", eject.target.name)
        if isinstance(eject.target, BallDevice):
            eject.target.lost_on_the_way()
        self._wake_up()

    def forget_requests(self) -> None:
        """Drop the ejects still waiting for a ball to become available."""
        if self._requests:
            self.info_log("%s ball(s) asked for never came", len(self._requests))
        self._requests.clear()

    def _serve_requests(self, **_: Any) -> None:
        """A ball became available somewhere: serve the oldest request waiting for one."""
        if self._requests and (self.available > 0 or self._find_available_ball()):
            target, player_controlled = self._requests.popleft()
            self.setup_eject(target, player_controlled)


class _Claiming(_Routing):
    """A new ball posted for its claim (a hold, a lock, the drain), and the rest sent on."""

    async def _entered(self, expected: bool) -> None:
        events = self.machine.events
        if not expected:
            self.info_log("Captured a ball from the playfield")
            self.machine.playfield.captured()
            await events.post_async("balldevice_captured_from_playfield", balls=1)
        result = await events.post_relay_async(
            f"balldevice_{self.name}_ball_enter",
            new_balls=1,
            unclaimed_balls=0 if expected else 1,
            new_available_balls=0 if expected else 1,
            device=self.name,
        )
        self._balls_added(0 if expected else 1, int(result.get("unclaimed_balls", 0)))

    def _balls_added(self, new_balls: int, unclaimed: int) -> None:
        self.available += new_balls
        if unclaimed > 0 and self.available > 0:
            self._send_on(unclaimed)
        for _ in range(new_balls):
            self.machine.events.post_boolean("balldevice_balls_available")
        self.machine.events.post(
            f"balldevice_{self.name}_ball_entered",
            new_balls=new_balls,
            device=self.name,
        )

    def _send_on(self, unclaimed: int) -> None:
        """Balls nobody claimed: a trough keeps them, a drain sends them to the trough, and
        anything else ejects them to the playfield."""
        tags = self.config.tags
        if "trough" in tags:
            return
        if "drain" in tags:
            self._to_trough(unclaimed)
            return
        self.info_log("Ejecting %s unexpected ball(s)", unclaimed)
        for _ in range(unclaimed):
            self.setup_eject(
                self.machine.playfield,
                player_controlled=not self.config.will_auto_fire_on_unexpected_ball,
            )

    def _to_trough(self, balls: int) -> None:
        trough = self.machine.trough()
        if trough is None:
            raise ConfigError(f"ball_devices: {self.name} is a drain, but there's no trough")
        for _ in range(balls):
            self.setup_eject(trough)


class _Counting(_Claiming):
    """Balls coming and going, expected or not, and claimed or sent on."""

    def switch_changed(self, switch: str, state: int, **_: Any) -> None:
        if state == 0 and self._watch is not None and switch in self._watch.switches:
            self._ball_left()
        if state == 1 and self._plunging is not None and switch in self.config.ball_switches:
            self.info_log("The lane's switch bounced: not a plunge")
            self._plunging.cancel()
            self._plunging = None
        self.wake_all()

    def recount(self) -> None:
        """A switch has been still long enough: see whether balls came or went."""
        if not self._started:
            return
        balls = self.counter.known()
        if balls is None:
            return
        self._count_to(balls)
        self.wake_all()

    def _count_to(self, balls: int) -> None:
        while balls > self.counted:
            self.counted += 1
            self._ball_came()
        while balls < self.counted:
            self.counted -= 1
            self._ball_went()

    def _ball_came(self) -> None:
        """A ball a device said it was sending, else the one this device is ejecting coming back,
        else a ball from the playfield."""
        if self._incoming:
            self._incoming[0].arrived()
            self.machine.create_task(self._entered(expected=True))
        elif self._returned is not None and not self._returned.done():
            self.info_log("The ball came back")
            self._returned.set_result(True)
            if self._did_post_plunge:
                self._did_post_plunge = False
                self.machine.events.post("ball_rolled_back", device=self.name)
        else:
            self.machine.create_task(self._entered(expected=False))

    def _ball_went(self) -> None:
        """A ball left while nothing was ejecting it."""
        target = self.targets[0]

        if self.config.is_mechanical_eject:
            self._plunged()
            self._player_shot(target)
            return
        if self._left_with_the_ejected():
            return
        self.available -= 1
        self.warning_log("A ball disappeared while the device was idle")
        self.machine.create_task(self._missing())

    def _left_with_the_ejected(self) -> bool:
        """A ball that left with the one being ejected, as from a lock whose post lets every ball
        out at once (MPF #2099): the next eject waiting to the same place is its, on its way."""
        its = self._next_eject_with_the_ejected()
        if its is None:
            return False
        self.info_log("A ball left with the one ejected: the next eject to %s", its.target.name)
        self._on_its_way(its)
        return True

    def _on_its_way(self, eject: Eject) -> None:
        """An eject whose ball has left: next, its target told now, before the ball gets there."""
        eject.already_left = True
        if isinstance(eject.target, BallDevice):
            eject.incoming = eject.target.expect_ball(self._device)
        self._queue.remove(eject)
        self._queue.insert(1, eject)

    def _next_eject_with_the_ejected(self) -> Eject | None:
        """While a ball's being ejected, the next eject waiting to the same place."""
        if not self._queue or self.state not in FIRED:
            return None
        going = self._queue[0].target
        waiting = [eject for eject in list(self._queue)[1:] if not eject.already_left]
        return next((e for e in waiting if not e.lost and e.target is going), None)

    def _player_shot(self, target: BallDevice | Playfield) -> None:
        """The player shot a ball while this device was busy with another, or before it fired for
        it. A ball it was to launch (an eject it hasn't fired for yet), once every ball sent here
        has arrived, is the one that went: its eject is done. Otherwise it's a ball nobody asked
        for."""
        waiting = self._not_fired_for()
        sent_here = next((eject for eject in waiting if eject.target is target), None)

        if sent_here is not None and not self._incoming:
            self.info_log("The player shot a ball before it was launched")
            sent_here.already_left = True
            return
        self.info_log("The player shot the ball")
        self.available -= 1
        target.available += 1
        self._queue.append(Eject(target, player_controlled=True, already_left=True))

    def _not_fired_for(self) -> list[Eject]:
        """The ejects whose balls haven't been fired at yet: the one in progress too, until it
        fires (a ball that left as it was counted, say, before its eject began)."""
        first = 1 if self.state in FIRED else 0
        return [eject for eject in list(self._queue)[first:] if not eject.already_left]

    def _ball_left(self) -> None:
        watch = self._watch
        if watch is None or watch.left.done():
            return
        self.info_log("Ball left")
        self.counted -= 1
        self.counter.ball_left()
        self.state = "ball_left"
        watch.left.set_result(True)
        if self.config.is_mechanical_eject:
            self._plunging_soon()

    def _plunging_soon(self) -> None:
        """It's a plunge once the lane's switch has stayed open (it can bounce)."""
        self._did_post_plunge = False
        self._plunging = self.machine.clock.call_later(self.config.exit_count_delay, self._plunged)

    def _plunged(self) -> None:
        """A ball left a plunger lane: shot by the player, or launched by its coil."""
        self._plunging = None
        self._did_post_plunge = True
        self.machine.events.post("ball_plunged", device=self.name)


class _Confirming(_Counting):
    """Whether an eject got there: confirmed, back, or missing."""

    async def _confirm(self, eject: Eject, incoming: Incoming, tries: int) -> bool:
        """Wait for the ball to get to its target, or come back. False: it came back."""
        self._returned = self.machine.loop.create_future()
        try:
            outcome = await self._outcome(eject, incoming, tries)
            if outcome == "returned":
                incoming.did_not_arrive()
        finally:
            self._returned = None
        if outcome != "arrived":
            return outcome == "missing"
        await self._confirmed(eject.target, incoming)
        return True

    async def _outcome(self, eject: Eject, incoming: Incoming, tries: int) -> str:
        """``arrived``, ``returned``, or ``missing`` (and dealt with)."""
        assert self._returned is not None
        waits = [incoming.confirmed, self._returned]
        finished = await self._first(waits, self.config.eject_timeout(eject.target.name))
        if finished is None:
            finished = await self._overdue(eject.target, incoming, waits)
        if finished is None:
            await self._went_missing(eject, incoming, tries)
            return "missing"
        return "returned" if finished is self._returned else "arrived"

    async def _overdue(
        self,
        target: BallDevice | Playfield,
        incoming: Incoming,
        waits: list[asyncio.Future[bool]],
    ) -> asyncio.Future[bool] | None:
        """It didn't get there in time: on the playfield, that's how it's confirmed (it didn't
        come back); a device gets until ``ball_missing_timeouts``."""
        self.state = "failed_confirm"
        if isinstance(target, Playfield):
            self.info_log("Confirming the eject: the ball didn't come back")
            incoming.arrived()
            return incoming.confirmed
        return await self._first(waits, self.config.ball_missing_timeout(target.name))

    async def _went_missing(self, eject: Eject, incoming: Incoming, tries: int) -> None:
        target = eject.target
        assert isinstance(target, BallDevice)   # the playfield is never late: it's confirmed
        self.warning_log("The ball never got to %s: it's missing", target.name)
        incoming.did_not_arrive()
        target.lost_on_the_way()
        await self._post_failed(eject, tries, retry=True)
        target.available -= 1
        await self._missing()

    async def _confirmed(self, target: BallDevice | Playfield, incoming: Incoming) -> None:
        self.info_log("Eject to %s confirmed", target.name)
        if isinstance(target, Playfield):
            target.eject_confirmed(incoming)
        await self.machine.events.post_async(
            f"balldevice_{self.name}_ball_eject_success",
            balls=1,
            target=target.name,
        )

    async def _post(self, what: str, eject: Eject, tries: int) -> None:
        await self.machine.events.post_async(
            f"balldevice_{self.name}_{what}",
            balls=1,
            target=eject.target.name,
            source=self.name,
            is_mechanical_eject=eject.player_controlled,
            num_attempts=tries,
        )

    async def _post_failed(self, eject: Eject, tries: int, retry: bool) -> None:
        await self.machine.events.post_async(
            f"balldevice_{self.name}_ball_eject_failed",
            target=eject.target.name,
            balls=1,
            retry=retry,
            num_attempts=tries,
        )


class _Firing(_Confirming):
    """A try's pulse, the coil's or the jam or retry pulse, and whether the ball left."""

    def _expect_early(self, target: BallDevice | Playfield) -> Incoming | None:
        """A device knows the ball's coming before it's fired: a ball that drained in behind it
        can hide that it left, but not that it got there."""
        return self._expect(target) if isinstance(target, BallDevice) else None

    def _expect(self, target: BallDevice | Playfield) -> Incoming:
        return target.expect_ball(self._device)

    async def _fire(
        self,
        eject: Eject,
        tries: int,
        early: Incoming | None,
    ) -> tuple[asyncio.Future[bool] | None, asyncio.Future[bool]]:
        """Pulse the coil (unless it's the player's to shoot), and wait for the ball to leave or
        to get there: what finished first (None: neither, in time), and its leaving."""
        left: asyncio.Future[bool] = self.machine.loop.create_future()
        self._watch = self.counter.watch(left)
        waits_for_player = self.coil is None or (
            eject.player_controlled and self.config.is_mechanical_eject
        )
        if not waits_for_player:
            self._fire_coil(tries)
        timeout = None if waits_for_player else self.config.eject_timeout(eject.target.name)
        waits = [left] if early is None else [left, early.confirmed]
        return await self._first(waits, timeout), left

    def _fire_coil(self, tries: int) -> None:
        self._pulse(tries)
        if isinstance(self.counter, _EntranceCounter) and self._watch is not None:
            self._watch.timers.append(
                self.machine.clock.call_later(BALL_LEFT_SECONDS, self._ball_left)
            )

    def _has_left(self, finished: asyncio.Future[bool] | None, early: Incoming | None) -> bool:
        if early is not None and finished is early.confirmed:
            self.info_log(
                "The ball got to %s: it left, and another took its place",
                early.target.name,
            )
            self._ball_left()
        self._stop_watching()
        if finished is None:
            self.info_log("The ball didn't leave")
            if early is not None:
                early.did_not_arrive()
            return False
        return True

    def _stop_watching(self) -> None:
        if self._watch is not None:
            for timer in self._watch.timers:
                timer.cancel()
            self._watch = None

    def _pulse(self, tries: int) -> None:
        assert self.coil is not None
        self.coil.pulse(self._pulse_ms(tries))

    def _pulse_ms(self, tries: int) -> int | None:
        """The jam pulse while it's jammed (the first three tries), the retry pulse from
        ``retries_before_increasing_pulse``, or the coil's own (None)."""
        config = self.config
        balls = max(self.counted, 1)
        if tries <= 2 and config.eject_coil_jam_pulse and self.counter.is_jammed():
            self.info_log("Jammed: the jam pulse")
            return _for_balls(config.eject_coil_jam_pulse, balls)
        if tries >= config.retries_before_increasing_pulse and config.eject_coil_retry_pulse:
            return _for_balls(config.eject_coil_retry_pulse, balls)
        return None


class _Ejecting(_Firing):
    """The eject loop: a ball at a time, a try at a time."""

    async def _run(self) -> None:
        while True:
            self.state = "idle"
            await self._until(lambda: bool(self._queue))
            if not await self._eject(self._queue[0]):
                return   # broken: max_eject_attempts
            self._queue.popleft()

    async def _eject(self, eject: Eject) -> bool:
        """Send one ball on, trying again until it gets there. False: it's broken."""
        if eject.lost or (eject.already_left and await self._confirm_shot(eject)):
            return True
        for tries in itertools.count():
            if not await self._ready(eject, tries):
                # its ball never got here, or the player shot it first
                return eject.lost or await self._eject(eject)
            if await self._attempt(eject, tries):
                return True
            if await self._failed(eject, tries + 1):
                return False
        return False

    async def _confirm_shot(self, eject: Eject) -> bool:
        """A ball the player shot before anything asked: whether it got there."""
        await self._post("ejecting_ball", eject, 1)
        self.state = "ball_left"
        incoming = eject.incoming or eject.target.expect_ball(self._device)
        eject.incoming = None
        if await self._confirm(eject, incoming, 1):
            return True
        eject.already_left = False
        return False

    async def _ready(self, eject: Eject, tries: int) -> bool:
        """Wait for a ball to eject, and for its target to have room. False: the ball it was
        waiting for was lost on its way, or the player shot it."""
        await self._until(lambda: self.counter.count() is not None)
        if self.counted <= 0:
            self.state = "waiting_for_ball"
            await self._until(
                lambda: eject.lost
                or eject.already_left
                or (self.counted > 0 and self.counter.count() is not None),
            )
        if eject.lost or eject.already_left:
            return False
        self.state = "waiting_for_target_ready"
        await self.machine.events.post_queue_async(
            f"balldevice_{self.name}_ball_eject_attempt",
            balls=1,
            target=eject.target.name,
            source=self.name,
            is_mechanical_eject=eject.player_controlled,
            num_attempts=tries,
        )
        await self._until(eject.target.is_ready_to_receive)
        return True

    async def _failed(self, eject: Eject, tries: int) -> bool:
        """A failed try: posted, and whether that was the last (``max_eject_attempts``)."""
        if self.config.max_eject_attempts and tries >= self.config.max_eject_attempts:
            self.state = "eject_broken"
            self.error_log("Giving up after %s tries to eject to %s", tries, eject.target.name)
            self._kept(eject)
            await self._post_failed(eject, tries, retry=False)
            self.machine.events.post(f"balldevice_{self.name}_broken")
            return True
        await self._post_failed(eject, tries, retry=True)
        return False

    def _kept(self, eject: Eject) -> None:
        """The ball it gave up on stays here (MPF #2023): where it was going no longer expects
        it, and nothing on the way waits to send it on."""
        (eject.destination or eject.target).available -= 1
        if isinstance(eject.target, BallDevice):
            eject.target.lost_on_the_way()

    async def _attempt(self, eject: Eject, tries: int) -> bool:
        """One try: fire, wait for the ball to leave, then for it to get there."""
        self.state = "ejecting"
        await self._post("ejecting_ball", eject, tries)
        early = self._expect_early(eject.target)
        finished, left = await self._fire(eject, tries, early)
        if not self._has_left(finished, early):
            return False
        confirmed = await self._confirm(eject, early or self._expect(eject.target), tries)
        if finished is not left:
            self.recount()   # the ball that took its place
        return confirmed

class BallDevice(_Ejecting):
    """A trough, a plunger lane, a kicker, a VUK or a lock (see above)."""

    def __init__(self, config: BallDeviceConfig, machine: Machine):
        self.config, self.name, self.machine = config, config.name, machine
        self.configure_logging(f"devices.ball_device.{self.name}")
        self.coil = machine.coils[config.eject_coil] if config.eject_coil else None
        self.counter = _SwitchCounter(self) if config.ball_switches else _EntranceCounter(self)
        self.counted = 0             # the balls it has counted (less one that's just left)
        # balls in it, or on their way, that aren't promised to an eject (MPF)
        self.available = 0
        self.state = "idle"
        self.sources: list[BallDevice] = []   # the devices that eject to this one
        self._nothing_yet()
        self._listen()

    def _nothing_yet(self) -> None:
        self._queue: deque[Eject] = deque()
        self._requests: deque[tuple[BallDevice | Playfield, bool]] = deque()
        self._incoming: list[Incoming] = []

    def _listen(self) -> None:
        machine = self.machine
        for event in self.config.eject_events:
            machine.events.add_handler(event, self._eject_event)
        for event in self.config.eject_all_events:
            machine.events.add_handler(event, self._eject_all_event)
        machine.events.add_handler("balldevice_balls_available", self._serve_requests)
        if self.coil and machine.will_platform_simulate_balls():
            machine.platform.on_driver_fired(self.coil.hw_driver, self._simulate_eject)

    def __repr__(self) -> str:
        return f"<BallDevice {self.name}>"

    def start(self) -> None:
        """Count what's in it now (the machine's starting state) and start ejecting when asked."""
        self.baseline()
        self._started = True
        self._task = self.machine.create_task(self._run())

    # --- ball search

    def ball_search(self, phase: int, iteration: int) -> bool:
        """MPF's default ball device search: phase 1, pulse if empty; then pulse anyway, except
        the trough."""
        if self.coil is None or "no-eject-on-ballsearch" in self.config.tags:
            return False
        if phase == 1 and self.balls > 0:
            return False
        if phase > 1 and "trough" in self.config.tags:
            return False
        self.coil.pulse()
        return True

    # --- simulated balls

    def _simulate_eject(self, _driver: Any) -> None:
        """Simulated: the ball rolls out of the eject position (the first switch with a ball),
        then into its eject target, if that's a ball device."""
        if not self._rolls_out():
            return
        target = self._ejecting_to()
        if isinstance(target, BallDevice):
            self.machine.clock.call_later(
                2 * SIMULATED_EJECT_SECONDS,
                target.receive_simulated_ball,
            )

    def _rolls_out(self) -> bool:
        """Its ball leaves (the first switch with one opens). False: it had none."""
        machine = self.machine
        if not isinstance(self.counter, _SwitchCounter):
            return self.counter.count_now() > 0
        switch = next((s for s in self.config.ball_switches if machine.switches[s].state), None)
        if switch is None:
            return False
        machine.clock.call_later(SIMULATED_EJECT_SECONDS, machine.set_switch, switch, 0)
        return True

    def _ejecting_to(self) -> BallDevice | Playfield:
        return self._queue[0].target if self._queue else self.targets[0]

    def receive_simulated_ball(self) -> None:
        """Simulated: a ball arrives, on the first empty ball switch, or over the entrance
        switch."""
        machine = self.machine
        if isinstance(self.counter, _EntranceCounter):
            self._roll_over(self.config.entrance_switch[0])
            return
        for switch in self.config.ball_switches:
            if not machine.switches[switch].state:
                machine.set_switch(switch, 1)
                return
        self.warning_log("A simulated ball arrived, but the device is full")

    def _roll_over(self, switch: str) -> None:
        self.machine.set_switch(switch, 1)
        self.machine.clock.call_later(SIMULATED_EJECT_SECONDS, self.machine.set_switch, switch, 0)


def _for_balls(pulses: tuple[int, ...], balls: int) -> int:
    """MPF: a pulse per ball count, the last one for more balls."""
    return pulses[balls - 1] if len(pulses) >= balls else pulses[-1]


def _stop_waiting(
    waiting: list[asyncio.Future[bool]],
    finish: Callable[[asyncio.Future[bool] | None], None],
    timer: Any,
) -> None:
    if timer is not None:
        timer.cancel()
    for future in waiting:
        future.remove_done_callback(finish)
