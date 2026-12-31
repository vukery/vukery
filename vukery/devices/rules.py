"""Flippers (MPF: ``flippers:``) and autofire coils (MPF: ``autofire_coils:``).

Both are hardware rules: the controller fires the coil when the switch
goes active, without waiting for vukery. They're switched on at ``ball_started``
and off at ``ball_will_end`` and ``service_mode_entered``, MPF's defaults.

Flippers: single- and dual-wound, with or without an EOS switch, as MPF's.
Autofire coils: plain ones (slingshots, pop bumpers).

A flipper logs each press of its button (debug): whether its rule was on, how soon after the last
press it came, what the boards were last told to do with it, and how long it was held. The boards
never say when a rule fires a coil, so that's what there is to go on when a flip goes missing.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar, cast

from vukery.core.errors import ConfigError, RenamedState, left_out
from vukery.core.log import Logs
from vukery.core.shows import seconds
from vukery.core.yaml_values import names
from vukery.platforms.interfaces import (
    DriverSettings,
    HoldSettings,
    PulseSettings,
    RepulseSettings,
    SwitchSettings,
)

if TYPE_CHECKING:
    from vukery.core.machine import Machine
    from vukery.devices.coil import Coil

DEFAULT_ENABLE = ("ball_started",)
NO_REPULSE = RepulseSettings(enable_repulse=False, debounce_ms=500)   # MPF's defaults
DEFAULT_DISABLE = ("ball_will_end", "service_mode_entered")


def _ms(value: Any, where: str) -> int:
    """MPF's ms settings: a number is milliseconds; "500ms" or "0.5s" also work."""
    return (
        int(value)
        if isinstance(value, int | float) and not isinstance(value, bool)
        else round(seconds(value, where) * 1000)
    )


def _events(value: Any, default: tuple[str, ...]) -> tuple[str, ...]:
    return default if value is None else names(value, "enable_events / disable_events")


@dataclass(frozen=True)
class RuleConfig:
    name: str
    coil: str
    switch: str
    is_switch_reversed: bool = False
    enable_events: tuple[str, ...] = DEFAULT_ENABLE
    disable_events: tuple[str, ...] = DEFAULT_DISABLE


@dataclass(frozen=True)
class FlipperConfig:
    """What a flipper has besides its main coil and button."""

    hold_coil: str | None = None
    eos_switch: str | None = None
    will_use_eos: bool = False
    repulse: RepulseSettings = NO_REPULSE
    label: str | None = None


class _Rule(RenamedState, Logs):

    renamed_state: ClassVar[dict[str, str]] = {"enabled": "is_enabled"}
    kind = "rule"

    def __init__(self, config: RuleConfig, machine: Machine):
        self.config, self.name, self.machine = config, config.name, machine
        self.is_enabled = False
        self.configure_logging(f"devices.{self.kind}.{self.name}")
        self.coil = machine.coils[config.coil]
        self.switch = machine.switches[config.switch]
        self.platform = machine.platform_for(self.coil, self.switch)
        self._listen()

    def _listen(self) -> None:
        for event in self.config.enable_events:
            self.machine.events.add_handler(event, self._on_enable_event)
        for event in self.config.disable_events:
            self.machine.events.add_handler(event, self._on_disable_event)

    def _on_enable_event(self, **_: Any) -> None:
        self.enable()

    def _on_disable_event(self, **_: Any) -> None:
        self.disable()

    def _settings(self) -> tuple[SwitchSettings, DriverSettings]:
        switch = SwitchSettings(
            hw_switch=self.switch.hw,
            invert=self.switch.invert ^ self.config.is_switch_reversed,
            debounce=False,
        )
        return switch, self._driver_settings()

    def _driver_settings(self) -> DriverSettings:
        raise NotImplementedError

    def enable(self) -> None:
        raise NotImplementedError

    def disable(self) -> None:
        if self.is_enabled:
            self.platform.clear_hw_rule(*self._settings())
            self.is_enabled = False


class AutofireCoil(_Rule):
    """Fires its coil whenever its switch goes active (slingshots, pop bumpers)."""

    kind = "autofire"
    SETTINGS = frozenset(
        {
            "coil",
            "switch",
            "is_switch_reversed",
            "enable_events",
            "disable_events",
            "ball_search_order",
        }
    )

    @classmethod
    def from_yaml(cls, name: str, data: dict[str, Any], machine: Machine) -> AutofireCoil:
        unsupported = sorted(set(data) - cls.SETTINGS)
        if unsupported:
            raise ConfigError(
                f"autofire_coils: {name}: not supported yet: {', '.join(unsupported)}"
                f"{left_out(unsupported)}"
            )
        autofire = cls(
            RuleConfig(
                name=name,
                coil=data["coil"],
                switch=data["switch"],
                is_switch_reversed=bool(data.get("is_switch_reversed", False)),
                enable_events=_events(data.get("enable_events"), DEFAULT_ENABLE),
                disable_events=_events(data.get("disable_events"), DEFAULT_DISABLE),
            ),
            machine,
        )
        # MPF's default; 0: left out
        autofire.ball_search_order = int(data.get("ball_search_order", 100))
        return autofire

    ball_search_order = 100
    _searched_until = 0.0

    def ball_search(self, phase: int, iteration: int) -> bool:
        """Pulse the coil; a hit on its switch in the next 200 ms is the pulse, not the ball (as
        MPF's)."""
        self._searched_until = self.machine.clock.now() + 0.2
        self.coil.pulse()
        return True

    def is_hit_by_ball(self) -> bool:
        """Whether a hit on its switch now is the ball (not ball search's own pulse)."""
        return self.machine.clock.now() >= self._searched_until

    def _driver_settings(self) -> DriverSettings:
        return DriverSettings(
            hw_driver=self.coil.hw_driver,
            pulse_settings=PulseSettings(
                power=self.coil.pulse_power(),
                duration=self.coil.pulse_ms(),
            ),
            hold_settings=None,
            recycle=True,
        )

    def enable(self) -> None:
        if not self.is_enabled:
            self.platform.set_pulse_on_hit_rule(*self._settings())
            self.is_enabled = True


class _Flipping(_Rule):
    """A flipper's hardware rules: what the button and EOS do to its coils."""

    hold_coil: Coil | None
    eos_switch: Any
    will_use_eos: bool
    repulse: RepulseSettings

    @property
    def is_dual_wound(self) -> bool:
        return self.hold_coil is not None

    def coils(self) -> list[Coil]:
        return [self.coil, *([self.hold_coil] if self.hold_coil is not None else [])]

    def _driver(self, coil: Coil, hold: bool) -> DriverSettings:
        power = coil.hold_power() if hold else None
        return DriverSettings(
            hw_driver=coil.hw_driver,
            pulse_settings=PulseSettings(power=coil.pulse_power(), duration=coil.pulse_ms()),
            hold_settings=HoldSettings(power=power) if power else None,
            recycle=False,
        )

    def _driver_settings(self) -> DriverSettings:
        return self._driver(self.coil, hold=not self.is_dual_wound)

    def _switch(self, switch: Any) -> SwitchSettings:
        return SwitchSettings(hw_switch=switch.hw, invert=switch.invert, debounce=False)

    def enable(self) -> None:
        if self.is_enabled:
            return
        button = self._switch(self.switch)
        self._set_main_rule(button)
        if self.hold_coil is not None:
            self.platform.set_pulse_on_hit_and_enable_and_release_rule(
                button,
                self._driver(self.hold_coil, hold=True),
            )
        self.is_enabled = True
        self.info_log("On")

    def _set_main_rule(self, button: SwitchSettings) -> None:
        """The main coil's rule: held on unless there's a hold coil, and cut by EOS if it's used."""
        platform = self.platform
        main = self._driver(self.coil, hold=not self.is_dual_wound)
        if self.will_use_eos:
            eos_rule = (
                platform.set_pulse_on_hit_and_release_and_disable_rule
                if self.is_dual_wound
                else platform.set_pulse_on_hit_and_enable_and_release_and_disable_rule
            )
            eos_rule(button, self._switch(self.eos_switch), main, self.repulse)
            return
        rule = (
            platform.set_pulse_on_hit_and_release_rule
            if self.is_dual_wound
            else platform.set_pulse_on_hit_and_enable_and_release_rule
        )
        rule(button, main)

    def disable(self) -> None:
        """Clear every rule it set, as MPF's does: the button's and EOS's on the main coil, the
        button's on the hold coil."""
        if not self.is_enabled:
            return
        main = self._driver(self.coil, hold=not self.is_dual_wound)
        eos = [self.eos_switch] if self.will_use_eos and self.eos_switch is not None else []
        for switch in (self.switch, *eos):
            self.platform.clear_hw_rule(self._switch(switch), main)
        if self.hold_coil is not None:
            self.platform.clear_hw_rule(
                self._switch(self.switch),
                self._driver(self.hold_coil, hold=True),
            )
        self.is_enabled = False
        self.info_log("Off")

    def driven(self) -> set[str]:
        """The coils its rules hold on right now (for vuk me): the hold coil while the button is
        down, and the main coil until EOS goes active."""
        if not (self.is_enabled and self.switch.state):
            return set()
        on: set[str] = {self.hold_coil.name} if self.hold_coil is not None else set()
        if not (
            self.will_use_eos
            and self.eos_switch is not None
            and self.eos_switch.state
            and self.is_dual_wound
        ):
            on.add(self.coil.name)
        return on


class Flipper(_Flipping):
    """A flipper, as MPF's: the button fires the coils through hardware rules.

    | Flipper | Main coil | Hold coil |
    |---|---|---|
    | single-wound | pulse, then hold, until it's let go | |
    | dual-wound | pulse until it's let go | pulse, then hold, until it's let go |
    | dual-wound, ``will_use_eos`` | pulse until it's let go or EOS goes active | pulse, then hold |
    | single-wound, ``will_use_eos`` | pulse, then hold; EOS going active cuts it to hold | |

    ``will_repulse_on_eos_open`` (with ``eos_active_ms_before_repulse``) pulses the
    main coil again when EOS opens while the button is held: the ball knocked
    the flipper down.
    """

    kind = "flipper"
    SETTINGS = frozenset(
        {
            "main_coil",
            "hold_coil",
            "activation_switch",
            "eos_switch",
            "will_use_eos",
            "will_repulse_on_eos_open",
            "eos_active_ms_before_repulse",
            "enable_events",
            "disable_events",
            "label",
        }
    )

    def __init__(
        self,
        config: RuleConfig,
        machine: Machine,
        flipper: FlipperConfig = FlipperConfig(),
    ):
        super().__init__(config, machine)
        self.hold_coil = machine.coils[flipper.hold_coil] if flipper.hold_coil else None
        self.eos_switch = machine.switches[flipper.eos_switch] if flipper.eos_switch else None
        self.will_use_eos, self.repulse = flipper.will_use_eos, flipper.repulse
        self.label = flipper.label or config.name
        eos = self.eos_switch if self.will_use_eos else None
        self.platform = machine.platform_for(self.coil, self.switch, self.hold_coil, eos)
        if self.hold_coil is not None and not self.hold_coil.hold_power():
            raise ConfigError(
                f"flippers: {config.name}: hold_coil {self.hold_coil.name} can't be held on: "
                "give it default_hold_power, max_hold_power or allow_enable: true"
            )
        self._log_presses()

    @classmethod
    def from_yaml(cls, name: str, data: dict[str, Any], machine: Machine) -> Flipper:
        unsupported = sorted(set(data) - cls.SETTINGS)
        if unsupported:
            raise ConfigError(f"flippers: {name}: not supported yet: {', '.join(unsupported)}")
        will_use_eos = bool(data.get("will_use_eos", False))
        if will_use_eos and not data.get("eos_switch"):
            raise ConfigError(f"flippers: {name}: will_use_eos needs an eos_switch")
        repulse = RepulseSettings(
            enable_repulse=bool(data.get("will_repulse_on_eos_open", False)),
            debounce_ms=_ms(
                data.get("eos_active_ms_before_repulse", 500),
                f"flippers: {name}: eos_active_ms_before_repulse",
            ),
        )
        return cls(
            RuleConfig(
                name=name,
                coil=data["main_coil"],
                switch=data["activation_switch"],
                enable_events=_events(data.get("enable_events"), DEFAULT_ENABLE),
                disable_events=_events(data.get("disable_events"), DEFAULT_DISABLE),
            ),
            machine,
            FlipperConfig(
                hold_coil=data.get("hold_coil"),
                eos_switch=data.get("eos_switch"),
                will_use_eos=will_use_eos,
                repulse=repulse,
                label=data.get("label"),
            ),
        )

    # --- its log

    def _log_presses(self) -> None:
        self._pressed_at: float | None = None
        self._let_go_at: float | None = None
        self.machine.events.add_handler(f"{self.switch.name}_active", self._pressed)
        self.machine.events.add_handler(f"{self.switch.name}_inactive", self._let_go)

    def _pressed(self, **_: Any) -> None:
        """The button went active: whether anything fires, how soon after the last press, and
        what the boards were told to do."""
        pressed_at = self.switch.last_change
        self._pressed_at = pressed_at
        if not self.is_enabled:
            self.debug_log("Pressed while it's off: nothing fires it")
            return

        soon = ""
        if self._let_go_at is not None:
            soon = f", {round((pressed_at - self._let_go_at) * 1000)} ms after it was let go"
        told = [report() for report in self._reports()]
        self.debug_log("Pressed%s%s", soon, "".join(f"; {line}" for line in told))

    def _let_go(self, **_: Any) -> None:
        let_go_at = self.switch.last_change
        self._let_go_at = let_go_at
        if self._pressed_at is None:
            return

        held_ms = round((let_go_at - self._pressed_at) * 1000)
        pulse_ms = self.coil.pulse_ms()
        short = f": shorter than its {pulse_ms} ms pulse" if held_ms < pulse_ms else ""
        self.debug_log("Let go after %d ms%s", held_ms, short)

    def _reports(self) -> list[Callable[[], str]]:
        """Each coil's ``report()``, on platforms whose coils have one (CobraPin's)."""
        found: list[Callable[[], str]] = []
        for coil in self.coils():
            report = getattr(coil.hw_driver, "report", None)
            if callable(report):
                found.append(cast("Callable[[], str]", report))
        return found

