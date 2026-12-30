# Based on the Mission Pinball Framework (MPF) 0.57.6, reworked for vukery:
# https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/platforms/system11.py
# Copyright (c) The Mission Pinball Framework team and other contributors.
# MIT License: see vukery/_mpf/NOTICE.
"""A System 11 A/C relay overlay on a FAST controller (or any driver/switch platform).

Changes from MPF:
- Built from a ``PlatformHost``, a typed ``System11Config`` and the underlying
  platform (``FastHardwarePlatform``) instead of MPF's ``machine`` and config
  validator. Lifecycle is ``start(events, coils, switches)`` / ``stop()`` instead
  of ``init_phase_1`` and ``timer_tick`` events; the side-check tick runs on the
  host's clock at 100 Hz (MPF's ``default_platform_hz``).
- ``queue_c_side_while_preferred`` is ``will_queue_c_side_while_preferred`` in
  YAML and ``debug`` is ``is_debugging`` (vukery's yes-or-no naming).
- Relay coil and switch come from the machine's ``coils`` and ``switches`` by
  name; switch state uses the vukery switch's ``.state`` and ``<name>_active`` /
  ``<name>_inactive`` events instead of MPF's ``Switch.add_handler``. Delays use
  ``host.call_later`` and the clock is ``host.now()``.
- Refusals and bad config raise vukery's ``ConfigError`` instead of
  ``AssertionError``, and split across small classes to meet vukery's size rules.
  The A/C relay rules, queues and timings themselves follow MPF's line for line.
"""
from dataclasses import dataclass
from typing import Any

from vukery.core.errors import ConfigError, unknown_settings
from vukery.core.log import Logs
from vukery.core.yaml_values import yes_or_no
from vukery.platforms.fast.config import ms
from vukery.platforms.interfaces import PlatformHost

TICK_SECONDS = 0.01           # 100 Hz, MPF's default_platform_hz
RELAY_REPORT_MS = 20          # ms for FAST's virtual relay switch to report closed / open
RELAY_DELAY_CALL = 'system11_ac_relay'  # one named clock call, replaced on each transition

# A queued request: the board's driver (FAST's, untyped here) and what to do with it
Queued = tuple[Any, "DriverAction"]

SETTINGS = frozenset({
    "ac_relay_driver",
    "ac_relay_delay_ms",
    "ac_relay_debounce_ms",
    "ac_relay_switch",
    "prefer_a_side_event",
    "prefer_c_side_event",
    "will_queue_c_side_while_preferred",
    "platform",
    "is_debugging",
})


@dataclass(frozen=True)
class System11Config:
    """The ``system11:`` section of machine YAML: the A/C relay and when it switches."""

    ac_relay_driver: str
    ac_relay_delay_ms: int = 75
    ac_relay_debounce_ms: int = 0
    ac_relay_switch: str | None = None
    prefer_a_side_event: str = "game_ended"
    prefer_c_side_event: str = "game_will_start"
    will_queue_c_side_while_preferred: bool = True
    is_debugging: bool = False

    @classmethod
    def from_yaml(cls, data: dict[str, Any]) -> System11Config:
        """Build from YAML, refusing unknown settings and non-FAST ``platform``."""
        if unknown := sorted(set(data) - SETTINGS):
            raise unknown_settings("system11", unknown)
        delay_ms, debounce_ms = _delays(data)
        return cls(
            ac_relay_driver=_driver_name(data),
            ac_relay_delay_ms=delay_ms,
            ac_relay_debounce_ms=debounce_ms,
            ac_relay_switch=_switch_name(data),
            prefer_a_side_event=str(data.get("prefer_a_side_event", "game_ended")),
            prefer_c_side_event=str(data.get("prefer_c_side_event", "game_will_start")),
            will_queue_c_side_while_preferred=yes_or_no(
                data.get("will_queue_c_side_while_preferred", True),
                "system11: will_queue_c_side_while_preferred",
            ),
            is_debugging=yes_or_no(data.get("is_debugging", False), "system11: is_debugging"),
        )


def _driver_name(data: dict[str, Any]) -> str:
    """The required ``ac_relay_driver`` coil name."""
    name = data.get("ac_relay_driver")
    if not isinstance(name, str) or not name:
        raise ConfigError("system11: ac_relay_driver must be the name of the A/C relay coil")
    return name


def _switch_name(data: dict[str, Any]) -> str | None:
    """The optional ``ac_relay_switch`` switch name, and ``platform`` if set."""
    platform = data.get("platform")
    if platform not in (None, "fast"):
        raise ConfigError(
            f"system11: platform: vukery's System 11 overlay runs on FAST (got {platform!r})"
        )
    name = data.get("ac_relay_switch")
    if name is not None and not isinstance(name, str):
        raise ConfigError(f"system11: ac_relay_switch must be a switch name, got {name!r}")
    return name


def _delays(data: dict[str, Any]) -> tuple[int, int]:
    """``ac_relay_delay_ms`` and ``ac_relay_debounce_ms`` in ms, neither negative."""
    delay_ms = ms(data.get("ac_relay_delay_ms", 75))
    debounce_ms = ms(data.get("ac_relay_debounce_ms", 0))
    if delay_ms < 0 or debounce_ms < 0:
        raise ConfigError("system11: ac_relay_delay_ms and ac_relay_debounce_ms can't be negative")
    return delay_ms, debounce_ms


@dataclass(frozen=True)
class DriverAction:
    """One queued driver request (MPF's ``(pulse_settings, hold_settings, timed_enable)``)."""

    pulse_settings: Any
    hold_settings: Any
    timed_enable: bool = False


class _SideState(Logs):
    """The relay's two sides, their queues and which one is live (MPF's trackers)."""

    a_side_queue: set[Queued]
    c_side_queue: set[Queued]
    drivers_holding_a_side: set[Any]
    drivers_holding_c_side: set[Any]
    relay_switch: Any
    ac_relay_driver: Any
    drivers: dict[str, Any]
    handlers: list[Any]
    events: Any
    tick_timer: Any

    def __init__(self, host: PlatformHost, config: System11Config, platform: Any) -> None:
        """Initialize the board."""
        self.host, self.config, self.platform = host, config, platform
        self.configure_logging('system11', config.is_debugging)

        self.a_side_queue, self.c_side_queue = set(), set()
        self.a_side_done_time, self.c_side_done_time = 0.0, 0.0
        self.debounce_secs = config.ac_relay_debounce_ms / 1000.0
        self.drivers_holding_a_side, self.drivers_holding_c_side = set(), set()
        self._a_side_enabled, self._c_side_enabled = True, False
        self.ac_relay_in_transition, self.relay_switch = False, None
        self.prefer_a_side, self.ac_relay_driver = True, None
        self.drivers, self.handlers, self.events, self.tick_timer = {}, [], None, None

    # Each side's work, defined by the classes below: the relay switching, the queues, the tick
    def tick(self) -> None:
        """Service the queues (``_DriverQueues``)."""
        raise NotImplementedError

    def driver_action(self, driver: Any, action: DriverAction, side: str) -> None:
        """Queue a driver's action on its side (``_DriverQueues``)."""
        raise NotImplementedError

    def _enable_a_side(self) -> None:
        raise NotImplementedError

    def _enable_c_side(self) -> None:
        raise NotImplementedError

    def _on_a_side_enabled(self, **_: Any) -> None:
        raise NotImplementedError

    def _on_c_side_enabled(self, **_: Any) -> None:
        raise NotImplementedError

    def _service_a_side(self) -> None:
        raise NotImplementedError

    def _service_c_side(self) -> None:
        raise NotImplementedError

    def _disable_all_a_side_drivers(self) -> None:
        raise NotImplementedError

    def _disable_all_c_side_drivers(self) -> None:
        raise NotImplementedError

    @property
    def a_side_active(self) -> bool:
        """Return if A side cannot be switched off right away."""
        done = self.a_side_done_time + self.debounce_secs > self.host.now()
        return bool(self.drivers_holding_a_side or done)

    @property
    def a_side_busy(self) -> bool:
        """Return if A side has queued work or cannot be switched off."""
        return self.a_side_active or bool(self.a_side_queue)

    @property
    def a_side_enabled(self) -> bool:
        """Return true if the A side is currently enabled."""
        if self.ac_relay_in_transition:
            return False
        if self.relay_switch:
            return not self.relay_switch.state
        return self._a_side_enabled

    @property
    def c_side_active(self) -> bool:
        """Return if C side cannot be switched off right away."""
        done = self.c_side_done_time + self.debounce_secs > self.host.now()
        return bool(self.drivers_holding_c_side or done)

    @property
    def c_side_busy(self) -> bool:
        """Return if C side has queued work or cannot be switched off."""
        return self.c_side_active or bool(self.c_side_queue)

    @property
    def c_side_enabled(self) -> bool:
        """Return true if the C side is currently enabled."""
        if self.relay_switch:
            # Never enabled if the relay is in transition
            return not self.ac_relay_in_transition and bool(self.relay_switch.state)
        return self._c_side_enabled


class _Lifecycle(_SideState):
    """Starting and stopping the overlay: relay driver, switch and preference events."""

    def start(self, events: Any, coils: Any, switches: Any) -> None:
        """Attach to the machine's events, relay coil and relay switch, and start ticking."""
        self.ac_relay_driver = self._relay_coil(coils)
        name = self.config.ac_relay_switch
        self.relay_switch = switches[name] if name else None
        self.events = events
        self.debounce_secs = self.config.ac_relay_debounce_ms / 1000.0
        self._listen_relay(events)
        self._listen_preferences(events)
        self.tick_timer = self.host.schedule_interval(self.tick, TICK_SECONDS)

    def stop(self) -> None:
        """Stop the overlay's tick, pending relay timer and event handlers."""
        if self.tick_timer is not None:
            self.tick_timer.cancel()
            self.tick_timer = None
        self.host.cancel_call(RELAY_DELAY_CALL)
        if self.events is not None:
            self.events.remove_handlers(self.handlers)
        self.handlers = []
        self.events = None

    def _relay_coil(self, coils: Any) -> Any:
        """The A/C relay coil, verified able to hold at full power (MPF's check)."""
        coil = coils.get(self.config.ac_relay_driver)
        if coil is None:
            raise ConfigError(
                f"system11: ac_relay_driver: no coil named {self.config.ac_relay_driver!r}"
            )
        coil.hold_power(1.0)
        return coil

    def _listen_relay(self, events: Any) -> None:
        """Watch the relay switch and set FAST's virtual relay switch (mode 25) on it."""
        if self.relay_switch is None:
            return

        name = self.config.ac_relay_switch
        self.handlers.append(events.add_handler(f'{name}_inactive', self._on_a_side_enabled))
        self.handlers.append(events.add_handler(f'{name}_active', self._on_c_side_enabled))

        driver = self.ac_relay_driver.hw_driver
        if hasattr(driver, 'set_relay'):
            self.log.debug("Configuring A/C Select Relay switch %s", self.relay_switch)
            driver.set_relay(self.relay_switch.hw, RELAY_REPORT_MS, RELAY_REPORT_MS)

    def _listen_preferences(self, events: Any) -> None:
        """Listen for the prefer-A and prefer-C events."""
        self.handlers.append(
            events.add_handler(self.config.prefer_a_side_event, self._prefer_a_side)
        )
        self.handlers.append(
            events.add_handler(self.config.prefer_c_side_event, self._prefer_c_side)
        )
        self.log.info(
            "System11 overlay prefers A on %s and C on %s",
            self.config.prefer_a_side_event, self.config.prefer_c_side_event,
        )

    def _prefer_a_side(self, **_: Any) -> None:
        """Prefer A side from now on and switch to it when free."""
        self.prefer_a_side = True
        self._enable_a_side()

    def _prefer_c_side(self, **_: Any) -> None:
        """Prefer C side from now on and switch to it when free."""
        self.prefer_a_side = False
        self._enable_c_side()


class _Rules(_Lifecycle):
    """Coils and hardware rules on the overlay (MPF's pass-through and System11Driver wrap)."""

    async def get_hw_switch_states(self) -> Any:
        """Get initial hardware state from the underlying platform."""
        return await self.platform.get_hw_switch_states()

    def configure_switch(self, number: str, config: Any, platform_settings: Any = None) -> Any:
        """Configure switch on the underlying platform."""
        return self.platform.configure_switch(number, config, platform_settings)

    def configure_driver(self, config: Any, number: str, platform_settings: Any = None) -> Any:
        """Configure a driver; ``...a`` and ``...c`` numbers share an A/C relay side."""
        number_str = str(number)
        if number_str and number_str[-1].lower() in ('a', 'c'):
            side = number_str[-1].upper()
            number_str = number_str[:-1]
            self._cache_driver(config, number_str, platform_settings)
            return System11Driver(number, self.drivers[number_str], self, side)
        return self.platform.configure_driver(config, number_str, platform_settings)

    def _cache_driver(self, config: Any, number_str: str, platform_settings: Any) -> None:
        """Configure the underlying driver once, the first time its base number is seen."""
        if number_str not in self.drivers:
            self.drivers[number_str] = self.platform.configure_driver(
                config, number_str, platform_settings
            )

    @staticmethod
    def _check_if_driver_is_capable_for_rule(driver: Any) -> None:
        """Refuse a hardware rule on an A/C-switched driver (its relay must switch first)."""
        if isinstance(driver, System11Driver):
            raise ConfigError(
                f"Can't set a hardware rule on {driver.number}: A/C-switched coils "
                "(numbers ending in a or c) can't use board rules. Drive it in a mode "
                "(@on.switch + coil.pulse()) or put a hardware rule on a non-switched coil."
            )

    def set_pulse_on_hit_and_release_rule(self, enable_switch: Any, coil: Any) -> None:
        """Configure a pulse-on-hit-and-release rule on a non-switched driver."""
        self._check_if_driver_is_capable_for_rule(coil.hw_driver)
        self.platform.set_pulse_on_hit_and_release_rule(enable_switch, coil)

    def set_pulse_on_hit_and_enable_and_release_rule(self, enable_switch: Any, coil: Any) -> None:
        """Configure a pulse-then-hold rule on a non-switched driver."""
        self._check_if_driver_is_capable_for_rule(coil.hw_driver)
        self.platform.set_pulse_on_hit_and_enable_and_release_rule(enable_switch, coil)

    def set_pulse_on_hit_and_release_and_disable_rule(
        self,
        enable_switch: Any,
        eos_switch: Any,
        coil: Any,
        repulse_settings: Any = None,
    ) -> None:
        """Configure a pulse rule cut by an off switch on a non-switched driver."""
        self._check_if_driver_is_capable_for_rule(coil.hw_driver)
        self.platform.set_pulse_on_hit_and_release_and_disable_rule(
            enable_switch, eos_switch, coil, repulse_settings
        )

    def set_pulse_on_hit_and_enable_and_release_and_disable_rule(
        self,
        enable_switch: Any,
        eos_switch: Any,
        coil: Any,
        repulse_settings: Any = None,
    ) -> None:
        """Configure a pulse-then-hold rule cut by EOS on a non-switched driver."""
        self._check_if_driver_is_capable_for_rule(coil.hw_driver)
        self.platform.set_pulse_on_hit_and_enable_and_release_and_disable_rule(
            enable_switch, eos_switch, coil, repulse_settings
        )

    def set_pulse_on_hit_rule(self, enable_switch: Any, coil: Any) -> None:
        """Configure a pulse-on-hit rule on a non-switched driver."""
        self._check_if_driver_is_capable_for_rule(coil.hw_driver)
        self.platform.set_pulse_on_hit_rule(enable_switch, coil)

    def clear_hw_rule(self, switch: Any, coil: Any) -> None:
        """Clear a rule on a non-switched driver."""
        self._check_if_driver_is_capable_for_rule(coil.hw_driver)
        self.platform.clear_hw_rule(switch, coil)


class _DriverQueues(_Rules):
    """Side queues, their priorities and the 100 Hz tick (MPF's ``tick`` / ``driver_action``)."""

    def tick(self) -> None:
        """Service queues and return to the preferred side when the other is idle."""
        if self.prefer_a_side:
            self._tick_prefer_a()
        else:
            self._tick_prefer_c()

    def _tick_prefer_a(self) -> None:
        """Tick when A side is preferred."""
        if self.a_side_queue:
            self._service_a_side()
        elif self.c_side_queue:
            self._service_c_side()
        elif self.c_side_enabled and not self.c_side_active:
            self._enable_a_side()

    def _tick_prefer_c(self) -> None:
        """Tick when C side is preferred."""
        if self.c_side_queue:
            self._service_c_side()
        elif self.a_side_queue:
            self._service_a_side()
        elif self.a_side_enabled and not self.a_side_active:
            self._enable_c_side()

    def driver_action(self, driver: Any, action: DriverAction, side: str) -> None:
        """Queue a driver action on its side and run it now if that side can run."""
        if side not in ('A', 'C'):
            raise ConfigError(f"Invalid side {side}")
        if self.prefer_a_side:
            self._queue_prefer_a(driver, action, side)
        else:
            self._queue_prefer_c(driver, action, side)

    def _queue_prefer_a(self, driver: Any, action: DriverAction, side: str) -> None:
        """Queue an action when A side is preferred (MPF's prefer_a_side branch)."""
        if side == 'A':
            self.a_side_queue.add((driver, action))
            if not self.ac_relay_in_transition:
                self._service_a_side()
        else:
            self.c_side_queue.add((driver, action))
            if not self.ac_relay_in_transition and not self.a_side_busy:
                self._service_c_side()

    def _queue_prefer_c(self, driver: Any, action: DriverAction, side: str) -> None:
        """Queue an action when C side is preferred (MPF's not prefer_a_side branch)."""
        if side == 'C':
            self._queue_c_when_c_preferred(driver, action)
        else:
            self._queue_a_when_c_preferred(driver, action)

    def _queue_c_when_c_preferred(self, driver: Any, action: DriverAction) -> None:
        """Queue a C-side flasher action, dropping it if A is busy and not queued."""
        queue_c = self.config.will_queue_c_side_while_preferred
        if (self.a_side_queue or not self.c_side_enabled) and not queue_c:
            return
        self.c_side_queue.add((driver, action))
        if not self.ac_relay_in_transition:
            self._service_c_side()

    def _queue_a_when_c_preferred(self, driver: Any, action: DriverAction) -> None:
        """Queue an A-side action, dropping queued C actions to switch faster."""
        self.a_side_queue.add((driver, action))
        if not self.config.will_queue_c_side_while_preferred:
            self.c_side_queue.clear()
        if not self.ac_relay_in_transition and not self.c_side_busy:
            self._service_a_side()


class _RelaySwitching(_DriverQueues):
    """Switching the A/C relay and moving work between the A and C sides (MPF's switching)."""

    def _enable_ac_relay(self) -> None:
        """Energize the A/C relay (C side on) and mark both sides off until it settles."""
        self.ac_relay_driver.enable()
        self.ac_relay_in_transition = True
        self._a_side_enabled = False
        self._c_side_enabled = False
        if not self.relay_switch:
            self.host.call_later(
                RELAY_DELAY_CALL, self.config.ac_relay_delay_ms, self._on_c_side_enabled
            )

    def _disable_ac_relay(self) -> None:
        """De-energize the A/C relay (A side on) and mark both sides off until it settles."""
        self.ac_relay_driver.disable()
        self.ac_relay_in_transition = True
        self._a_side_enabled = False
        self._c_side_enabled = False
        if not self.config.will_queue_c_side_while_preferred:
            self.c_side_queue.clear()
        if not self.relay_switch:
            self.host.call_later(
                RELAY_DELAY_CALL, self.config.ac_relay_delay_ms, self._on_a_side_enabled
            )

    def _enable_a_side(self) -> None:
        if self.prefer_a_side:
            self._enable_a_side_when_preferred()
        else:
            self._enable_a_side_when_c_preferred()

    def _enable_a_side_when_preferred(self) -> None:
        """Switch to A when preferred, once C is no longer active."""
        if self.a_side_enabled or self.ac_relay_in_transition:
            return
        if self.c_side_active:
            self._disable_all_c_side_drivers()
            self._disable_ac_relay()
            return
        if self.c_side_enabled:
            self._disable_ac_relay()
        else:
            self._on_a_side_enabled()

    def _enable_a_side_when_c_preferred(self) -> None:
        """Switch to A while C is preferred only when C is idle."""
        if not self.ac_relay_in_transition and not self.a_side_enabled and not self.c_side_busy:
            self._disable_ac_relay()
        elif self.a_side_enabled and self.a_side_queue:
            self._service_a_side()

    def _on_a_side_enabled(self, **_: Any) -> None:
        self.ac_relay_in_transition = False
        # If A side has no queue and is not preferred, return to C side
        if not self.a_side_queue and not self.prefer_a_side:
            self._enable_c_side()
            return
        self._c_side_enabled = False
        self._a_side_enabled = True
        self._service_a_side()

    def _enable_c_side(self) -> None:
        if self.prefer_a_side:
            self._enable_c_side_when_a_preferred()
        else:
            self._enable_c_side_when_c_preferred()

    def _enable_c_side_when_a_preferred(self) -> None:
        """Switch to C when A is preferred, once A is no longer active."""
        if self.c_side_enabled or self.ac_relay_in_transition:
            return
        if self.a_side_active:
            self._disable_all_a_side_drivers()
            self._enable_ac_relay()
            return
        if self.a_side_enabled:
            self._enable_ac_relay()
        else:
            self._on_c_side_enabled()

    def _enable_c_side_when_c_preferred(self) -> None:
        """Switch to C while C is preferred only when A is idle."""
        if not self.ac_relay_in_transition and not self.c_side_enabled and not self.a_side_busy:
            self._enable_ac_relay()
        elif self.c_side_enabled and self.c_side_queue:
            self._service_c_side()

    def _on_c_side_enabled(self, **_: Any) -> None:
        self.ac_relay_in_transition = False
        # If C side is not preferred and has no queue, return to A side
        if not self.c_side_queue and self.prefer_a_side:
            self._enable_a_side()
            return
        self._a_side_enabled = False
        self._c_side_enabled = True
        self._service_c_side()


class System11OverlayPlatform(_RelaySwitching):
    """Overlay platform to drive System 11 machines using a FAST Retro controller."""

    def _service_a_side(self) -> None:
        if not self.a_side_queue:
            return
        if not self.a_side_enabled:
            self._enable_a_side()
            return
        while self.a_side_queue:
            driver, action = self.a_side_queue.pop()
            self._run_a_side_action(driver, action)

    def _run_a_side_action(self, driver: Any, action: DriverAction) -> None:
        """Run one A-side action on its driver and track holds or busy-until time."""
        if action.timed_enable:
            self._a_timed_or_pulse(driver, action, timed=True)
        elif action.hold_settings is None and action.pulse_settings:
            self._a_timed_or_pulse(driver, action, timed=False)
        elif action.hold_settings and action.pulse_settings:
            driver.enable(action.pulse_settings, action.hold_settings)
            self.drivers_holding_a_side.add(driver)
        else:  # disable
            driver.disable()
            self.drivers_holding_a_side.discard(driver)

    def _a_timed_or_pulse(self, driver: Any, action: DriverAction, timed: bool) -> None:
        """Pulse or timed-enable on A, holding the A side until it's due to be done."""
        if timed:
            wait_ms = driver.timed_enable(action.pulse_settings, action.hold_settings) or 0
            duration = action.pulse_settings.duration + action.hold_settings.duration
        else:
            wait_ms = driver.pulse(action.pulse_settings) or 0
            duration = action.pulse_settings.duration
        wait_secs = (duration + wait_ms) / 1000.0
        self.a_side_done_time = max(self.a_side_done_time, self.host.now() + wait_secs)

    def _service_c_side(self) -> None:
        if not self.c_side_queue:
            return
        if self.ac_relay_in_transition or self.a_side_busy:
            return
        if not self.c_side_enabled:
            self._enable_c_side()
            return
        while self.c_side_queue:
            driver, action = self.c_side_queue.pop()
            self._run_c_side_action(driver, action)

    def _run_c_side_action(self, driver: Any, action: DriverAction) -> None:
        """Run one C-side action on its driver and track holds or busy-until time."""
        if action.timed_enable:
            self._c_timed_or_pulse(driver, action, timed=True)
        elif action.hold_settings is None and action.pulse_settings:
            self._c_timed_or_pulse(driver, action, timed=False)
        elif action.hold_settings and action.pulse_settings:
            driver.enable(action.pulse_settings, action.hold_settings)
            self.drivers_holding_c_side.add(driver)
        else:
            driver.disable()
            self.drivers_holding_c_side.discard(driver)

    def _c_timed_or_pulse(self, driver: Any, action: DriverAction, timed: bool) -> None:
        """Pulse or timed-enable on C, holding the C side for the pulse duration."""
        if timed:
            driver.timed_enable(action.pulse_settings, action.hold_settings)
        else:
            driver.pulse(action.pulse_settings)
        self._mark_c_pulse(action.pulse_settings.duration)

    def _mark_c_pulse(self, duration_ms: int) -> None:
        """Hold the C side busy for the pulse duration (MPF's C-side busy time)."""
        self.c_side_done_time = max(self.c_side_done_time, self.host.now() + duration_ms / 1000.0)

    def _disable_all_c_side_drivers(self) -> None:
        if self.c_side_active:
            for driver in self.drivers_holding_c_side:
                driver.disable()
            self.drivers_holding_c_side = set()
            self.c_side_done_time = 0

    def _disable_all_a_side_drivers(self) -> None:
        if self.a_side_active:
            for driver in self.drivers_holding_a_side:
                driver.disable()
            self.drivers_holding_a_side = set()
            self.a_side_done_time = 0


class System11Driver:
    """One driver on the A or C side of the System 11 overlay (MPF's ``System11Driver``).

    Two of these may wrap one ``platform_driver``. All work goes through the overlay's
    queues so the A/C relay switches sides first.
    """

    def __init__(
        self,
        number: str,
        platform_driver: Any,
        overlay: _SideState,
        side: str,
    ) -> None:
        """Initialize driver."""
        self.number = number
        self.config = platform_driver.config
        self.platform_driver = platform_driver
        self.overlay = overlay
        self.side = side

    def __repr__(self) -> str:
        """Pretty print."""
        return f"System11Driver.{self.number}"

    def get_board_name(self) -> str:
        """Return name of driver board."""
        return self.platform_driver.get_board_name()

    def pulse(self, pulse_settings: Any) -> int:
        """Pulse driver through the relay; returns -1 since the start time depends on the relay."""
        self.overlay.driver_action(
            self.platform_driver, DriverAction(pulse_settings, None), self.side
        )
        return -1

    def enable(self, pulse_settings: Any, hold_settings: Any) -> None:
        """Enable driver through the relay."""
        self.overlay.driver_action(
            self.platform_driver, DriverAction(pulse_settings, hold_settings), self.side
        )

    def disable(self) -> None:
        """Disable driver through the relay."""
        self.overlay.driver_action(self.platform_driver, DriverAction(None, None), self.side)

    def timed_enable(self, pulse_settings: Any, hold_settings: Any) -> None:
        """Pulse and hold for a duration through the relay."""
        self.overlay.driver_action(
            self.platform_driver, DriverAction(pulse_settings, hold_settings, True), self.side
        )
