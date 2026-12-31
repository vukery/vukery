"""Switches (MPF: ``switches:``) and the switch controller.

Switch events keep MPF's names, so migrated code and tests read the same:

- ``<switch>_active`` / ``<switch>_inactive`` on every change;
- for each tag: ``sw_<tag>`` and ``sw_<tag>_active`` when the switch goes
  active, ``sw_<tag>_inactive`` when it goes inactive;
- ``events_when_activated`` / ``events_when_deactivated`` from config.

Reference: MPF's switch controller and switch device,
https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/core/switch_controller.py
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from vukery.core.clock import Clock, Timer
from vukery.core.errors import ConfigError, unknown_settings
from vukery.core.events import EventManager
from vukery.core.log import get_logger
from vukery.core.yaml_values import names, number_of, yes_or_no
from vukery.platforms.interfaces import SwitchConfig as PlatformSwitchConfig

log = get_logger("switches")


SETTINGS = frozenset(
    {
        "number",
        "type",
        "debounce",
        "tags",
        "events_when_activated",
        "events_when_deactivated",
        "platform_settings",
        "label",
        "is_wired",
        "ignore_window_ms",
    }
)  # a switch's settings in switches:


@dataclass(frozen=True)
class SwitchConfig:
    """One entry of the ``switches:`` section. Keys match MPF."""

    name: str
    number: str
    type: str = "NO"  # NO (normally open) or NC (normally closed)
    debounce: str = "auto"  # auto, quick or normal
    tags: tuple[str, ...] = ()
    events_when_activated: tuple[str, ...] = ()
    events_when_deactivated: tuple[str, ...] = ()
    platform_settings: dict[str, Any] | None = None
    is_wired: bool = True   # false: not yet, so the hardware never hears of it
    ignore_window_ms: int = 0   # after a change posts its events, the next ones wait this long

    @classmethod
    def from_yaml(cls, name: str, data: dict[str, Any]) -> SwitchConfig:
        unknown = sorted(set(data) - SETTINGS)
        if unknown:
            raise unknown_settings(f"switches: {name}", unknown)
        return cls(
            name=name,
            number=number_of(name, data),
            type=_switch_type(name, data.get("type", "NO")),
            debounce=str(data.get("debounce", "auto")),
            tags=names(data.get("tags"), f"switches: {name}: tags"),
            events_when_activated=names(data.get("events_when_activated"), f"switches: {name}"),
            events_when_deactivated=names(data.get("events_when_deactivated"), f"switches: {name}"),
            platform_settings=data.get("platform_settings"),
            is_wired=yes_or_no(data.get("is_wired", True), f"switches: {name}: is_wired"),
            ignore_window_ms=_ms(name, data.get("ignore_window_ms", 0)),
        )


@dataclass
class Switch:
    config: SwitchConfig
    hw: Any
    state: int = 0  # logical: 1 is active
    last_change: float = 0.0
    window: Timer | None = None   # while its ignore_window_ms runs: its events wait

    @property
    def name(self) -> str:
        return self.config.name

    @property
    def invert(self) -> bool:
        return self.config.type == "NC"


@dataclass
class _TimedHandler:
    switch: str
    state: int
    seconds: float
    callback: Callable[[], Any]
    timer: Timer | None = field(default=None)


@dataclass(frozen=True)
class Taken:
    """The switches, handed to something else: each change goes to ``handler(name, is_active)``,
    and only those it's ``sharing`` are seen by the machine's devices and modes too. ``by``: the
    mode that took them."""

    by: str
    handler: Callable[[str, bool], Any]
    sharing: frozenset[str] = frozenset()


class _Timing:
    """The switches, by name, and the handlers waiting for one to stay in a state a while."""

    clock: Clock
    switches: dict[str, Switch]
    _timed: list[_TimedHandler]

    def __getitem__(self, name: str) -> Switch:
        try:
            return self.switches[name]
        except KeyError:
            raise ConfigError(f"There's no switch named {name!r}") from None

    def _time(self, name: str, state: int) -> None:
        """Each timed handler on the switch starts over, if it's waiting for this state."""
        for timed in self._timed:
            if timed.switch != name:
                continue
            if timed.timer:
                timed.timer.cancel()
                timed.timer = None
            if timed.state == state:
                timed.timer = self.clock.call_later(timed.seconds, timed.callback)

    def add_timed_handler(
        self,
        name: str,
        callback: Callable[[], Any],
        seconds: float,
        state: int = 1,
    ) -> _TimedHandler:
        """Call ``callback`` once the switch has been in ``state`` for ``seconds``."""
        self[name]
        timed = _TimedHandler(name, state, seconds, callback)
        if self.switches[name].state == state:
            remaining = max(seconds - (self.clock.now() - self.switches[name].last_change), 0.0)
            timed.timer = self.clock.call_later(remaining, callback)
        self._timed.append(timed)
        return timed

    def remove_timed_handler(self, timed: _TimedHandler) -> None:
        if timed.timer:
            timed.timer.cancel()
        if timed in self._timed:
            self._timed.remove(timed)


class _Windows:
    """MPF's ``ignore_window_ms``: once a switch's change has posted its events, its next changes
    post nothing until the window ends; then, if it's in the other state, that state's events."""

    clock: Clock

    def _post_seen(self, switch: Switch, state: int) -> None:
        """A change's events, now, or once its window has passed."""
        if switch.config.ignore_window_ms:
            self._post_in_window(switch, state)
        else:
            self._post(switch, state)

    def _post_in_window(self, switch: Switch, state: int) -> None:
        if switch.window is not None:
            return
        seconds = switch.config.ignore_window_ms / 1000
        switch.window = self.clock.call_later(seconds, self._window_passed, switch, state)
        self._post(switch, state)

    def _window_passed(self, switch: Switch, state: int) -> None:
        switch.window = None
        if switch.state != state:
            self._post(switch, switch.state)

    _post: Callable[[Switch, int], None]


class SwitchController(_Timing, _Windows):
    """Tracks switch states and posts switch events."""

    def __init__(self, events: EventManager, clock: Clock):
        self.events = events
        self.clock = clock
        self.switches: dict[str, Switch] = {}
        self._by_hw: dict[tuple[int, int], Switch] = {}
        self._timed: list[_TimedHandler] = []
        self.monitors: list[Callable[[str, int], Any]] = []   # told of every change (the auditor)
        self.taken: Taken | None = None       # by a mode handing the machine to something else

    def add(self, config: SwitchConfig, platform: Any) -> Switch:
        if config.name in self.switches:
            raise ConfigError(f"switches: {config.name} is defined twice")
        hw = platform.configure_switch(
            config.number,
            PlatformSwitchConfig(
                name=config.name,
                invert=config.type == "NC",
                debounce=config.debounce,
            ),
            config.platform_settings,
        )
        switch = Switch(config, hw)
        self.switches[config.name] = switch
        self._by_hw[(id(platform), hw.number)] = switch
        return switch

    def is_active(self, name: str, seconds: float | None = None) -> bool:
        switch = self[name]
        held = self.clock.now() - switch.last_change
        return switch.state == 1 and (seconds is None or held >= seconds)

    def tagged(self, tag: str) -> list[Switch]:
        return [s for s in self.switches.values() if tag in s.config.tags]

    # --- changes from the platform

    def hw_changed(self, platform: Any, number: int, state: int) -> None:
        """A platform reports a logical switch change."""
        switch = self._by_hw.get((id(platform), number))
        if switch is None:
            log.debug("Change on unconfigured switch %s", number)
            return
        self.set_state(switch.name, state)

    def hw_sync(self, platform: Any, hw_states: dict[int, int]) -> None:
        """A platform reports every raw switch state at once (e.g. at startup)."""
        for (platform_id, number), switch in self._by_hw.items():
            if platform_id == id(platform) and number in hw_states:
                switch.state = int(switch.invert) ^ hw_states[number]
                switch.last_change = self.clock.now()

    def set_state(self, name: str, state: int) -> None:
        """Change a switch's logical state and post its events."""
        switch, state = self[name], 1 if state else 0
        if switch.state == state:
            log.debug("Ignoring duplicate state %s for switch %s", state, name)
            return
        switch.state, switch.last_change = state, self.clock.now()
        log.info("<<<<<<< %s %s >>>>>>>", name, "active" if state else "inactive")
        self._tell(switch, state)

    def _tell(self, switch: Switch, state: int) -> None:
        """A change, to whatever's told of it: the monitors, and the machine's devices and modes
        (its events), or a mode that's taken the switches."""
        name, taken = switch.config.name, self.taken
        is_seen = taken is None or name in taken.sharing   # by the machine's devices and modes
        if is_seen:
            self._time(name, state)
        for monitor in list(self.monitors):
            monitor(name, state)
        if taken is not None:
            taken.handler(name, bool(state))
        if is_seen:
            self._post_seen(switch, state)

    def _post(self, switch: Switch, state: int) -> None:
        """The switch's events, its tags' (``sw_start``), and those its config lists."""
        config = switch.config
        suffix = "active" if state else "inactive"
        self.events.post(f"{config.name}_{suffix}")
        for tag in config.tags:
            if state:
                self.events.post(f"sw_{tag}")
            self.events.post(f"sw_{tag}_{suffix}")
        for event in config.events_when_activated if state else config.events_when_deactivated:
            self.events.post(event)



def _ms(name: str, value: Any) -> int:
    match value:
        case int() as ms if ms >= 0 and not isinstance(ms, bool):
            return ms
        case other:
            raise ConfigError(f"switches: {name}: ignore_window_ms is a whole number of ms, "
                              f"not {other!r}")


def _switch_type(name: str, value: Any) -> str:
    match value:
        case False:   # YAML reads a bare NO as false
            return "NO"
        case str() as text if text.upper() in ("NO", "NC"):
            return text.upper()
        case other:
            raise ConfigError(f"switches: {name}: type must be NO or NC, got {other!r}")
