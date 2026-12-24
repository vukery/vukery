"""Coils (MPF: ``coils:``), with limits enforced in the engine.

Defaults follow MPF's ``Driver`` device so migrated configs behave the same:
https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/devices/driver.py

vukery checks every pulse power, hold power and pulse time against the
coil's limits before anything reaches the hardware, and raises
``CoilLimitError`` instead of firing.

An operator can make a coil softer or stronger (``STRENGTHS``) in maintenance.
It scales every pulse the coil gets, the config's and a game's own, and never
past the coil's limit.
"""

from dataclasses import dataclass
from typing import Any, ClassVar

from vukery.core.errors import CoilLimitError, RenamedState, unknown_settings
from vukery.core.log import Logs
from vukery.core.yaml_values import number_of, yes_or_no
from vukery.platforms.interfaces import DriverConfig, HoldSettings, PulseSettings

DEFAULT_PULSE_MS = 10  # MPF's mpf: default_pulse_ms
DEFAULT_TIMED_ENABLE_MS = 0  # MPF's mpf: default_timed_enable_ms

# An operator's choices, in steps of STRENGTH_STEP from the config's pulse: 70% to 130%. Most
# machines' coils are within that of what's usual for their kind (docs/devices/coils.md).
NORMAL = "normal"
STRENGTHS = {"softest": -2, "soft": -1, NORMAL: 0, "strong": 1, "strongest": 2}
STRENGTH_STEP = 0.15


@dataclass(frozen=True)
class CoilConfig:
    """One entry of the ``coils:`` section. Keys match MPF."""

    name: str
    number: str
    default_pulse_ms: int | None = None
    default_pulse_power: float | None = None
    default_hold_power: float | None = None
    default_timed_enable_ms: int | None = None
    will_recycle: bool | None = None
    max_pulse_ms: int | None = None
    max_pulse_power: float = 1.0
    max_hold_power: float | None = None
    can_enable: bool = False
    will_pulse_with_timed_enable: bool = False
    platform_settings: dict[str, Any] | None = None
    is_wired: bool = True   # false: not yet, so the hardware never hears of it

    @classmethod
    def from_yaml(cls, name: str, data: dict[str, Any]) -> CoilConfig:
        known = set(cls.__dataclass_fields__) - {"name"}
        unknown = sorted(set(data) - known)
        if unknown:
            raise unknown_settings(f"coils: {name}", unknown)
        yes_or_no(data.get("is_wired", True), f"coils: {name}: is_wired")
        # numbers are strings, as with switches and lights: 1 means "1"
        values: dict[str, Any] = {**data, "number": number_of(name, data)}
        return cls(name=name, **values)


def _power(value: float, what: str, coil: str) -> float:
    match value:
        case int() | float() if 0.0 <= value <= 1.0:
            return float(value)
        case _:
            raise CoilLimitError(f"Coil {coil}: {what} must be between 0.0 and 1.0, got {value!r}")


def _at_strength(pulse_ms: int, strength: str) -> int:
    """A pulse, softer or stronger: at least a millisecond a step, so short ones change too."""
    steps = STRENGTHS[strength]
    if not steps or not pulse_ms:
        return pulse_ms

    change = max(abs(steps), round(pulse_ms * STRENGTH_STEP * abs(steps)))
    return pulse_ms + change if steps > 0 else max(1, pulse_ms - change)


class _Settings(Logs):
    """What a coil does, worked out from its config and the call (MPF's get_and_verify_* rules,
    with real range checks)."""

    config: CoilConfig
    name: str
    strength: str
    platform_max_pulse_ms: int

    def pulse_ms(self, pulse_ms: int | None = None, strength: str | None = None) -> int:
        """How long a pulse is, at the coil's strength (or at another, to compare)."""
        if pulse_ms is None:
            default = self.config.default_pulse_ms
            pulse_ms = DEFAULT_PULSE_MS if default is None else default
        limit = self.config.max_pulse_ms or self.platform_max_pulse_ms
        if not 0 <= pulse_ms <= limit:
            raise CoilLimitError(f"Coil {self.name}: pulse of {pulse_ms}ms is outside 0-{limit}ms")
        return min(limit, _at_strength(pulse_ms, strength or self.strength))

    def configured_pulse(self) -> dict[str, float]:
        """The config's pulse, whatever the strength."""
        return {"pulse_ms": self.pulse_ms(strength=NORMAL), "pulse_power": self.pulse_power()}

    def strengths(self) -> dict[str, int]:
        """The strengths that make a difference here, softest first, each with its pulse. A coil
        that's at its limit already has no stronger ones."""
        normal = self.pulse_ms(strength=NORMAL)
        choices: dict[str, int] = {}
        for strength in STRENGTHS:
            ms = self.pulse_ms(strength=strength)
            if strength == NORMAL or (ms != normal and ms not in choices.values()):
                choices[strength] = ms
        return choices

    def pulse_power(self, pulse_power: float | None = None) -> float:
        if pulse_power is None:
            pulse_power = (
                self.config.default_pulse_power
                if self.config.default_pulse_power is not None
                else 1.0
            )
        power = _power(pulse_power, "pulse power", self.name)
        if power > self.config.max_pulse_power:
            raise CoilLimitError(
                f"Coil {self.name}: pulse power {power} is above max_pulse_power "
                f"{self.config.max_pulse_power}"
            )
        return power

    def max_hold_power(self) -> float:
        match self.config:
            case CoilConfig(max_hold_power=float() | int() as limit) if limit:
                return float(limit)
            case CoilConfig(can_enable=True):
                return 1.0
            case CoilConfig(default_hold_power=float() | int() as default) if default:
                return float(default)
            case _:
                return 0.0

    def hold_power(self, hold_power: float | None = None) -> float:
        if hold_power is None:
            hold_power = self._default_hold_power()
        power = _power(hold_power, "hold power", self.name)
        if power > self.max_hold_power():
            raise CoilLimitError(
                f"Coil {self.name}: hold power {power} is above its limit {self.max_hold_power()}"
            )
        return power

    def _default_hold_power(self) -> float:
        """Its ``default_hold_power``, or else its ``max_hold_power``, or full for one that
        ``can_enable``: none for any other."""
        match self.config:
            case CoilConfig(default_hold_power=float() | int() as default) if default:
                return default
            case CoilConfig(max_hold_power=float() | int() as limit) if limit:
                return limit
            case CoilConfig(can_enable=True):
                return 1.0
            case _:
                return 0.0

    def timed_enable_ms(self, timed_enable_ms: int | None = None) -> int:
        if timed_enable_ms is None:
            timed_enable_ms = self.config.default_timed_enable_ms or DEFAULT_TIMED_ENABLE_MS
        if timed_enable_ms < 0:
            raise CoilLimitError(
                f"Coil {self.name}: timed enable of {timed_enable_ms}ms is negative"
            )
        return timed_enable_ms

    def driver_config(self) -> DriverConfig:
        """What the platform needs to configure the hardware driver."""
        return DriverConfig(
            name=self.name,
            default_pulse_ms=self.pulse_ms(),
            default_pulse_power=self.pulse_power(),
            default_hold_power=self.hold_power(),
            default_timed_enable_ms=self.timed_enable_ms(),
            default_recycle=self.config.will_recycle,   # the platform interface keeps MPF's name
            max_pulse_ms=self.config.max_pulse_ms,
            max_pulse_power=self.config.max_pulse_power,
            max_hold_power=self.config.max_hold_power,
        )


class Coil(RenamedState, _Settings):
    """A coil. ``pulse``, ``enable`` and ``timed_enable`` check limits before touching hardware.
    Each one is logged (debug), as ``devices.coil.<name>``."""

    renamed_state: ClassVar[dict[str, str]] = {"enabled": "is_enabled"}

    def __init__(self, config: CoilConfig, platform: Any, max_pulse_ms: int):
        self.config = config
        self.configure_logging(f"devices.coil.{config.name}")
        self.strength = NORMAL        # an operator's choice, one of STRENGTHS
        self.name = config.name
        self.platform_max_pulse_ms = max_pulse_ms
        self.pulses = 0        # how many times the engine has pulsed it (for vuk me)
        self.is_enabled = False   # held on by the engine
        self.hw_driver = platform.configure_driver(
            self.driver_config(),
            config.number,
            config.platform_settings,
        )

    # --- actions

    def pulse(self, pulse_ms: int | None = None, pulse_power: float | None = None) -> None:
        if self.config.will_pulse_with_timed_enable:
            self.timed_enable(pulse_ms=pulse_ms, pulse_power=pulse_power)
            return
        ms, power = self.pulse_ms(pulse_ms), self.pulse_power(pulse_power)
        self.debug_log("Pulse: %s ms at %s, %s", ms, power, self.strength)
        self.hw_driver.pulse(PulseSettings(power=power, duration=ms))
        self.pulses += 1

    def enable(
        self,
        pulse_ms: int | None = None,
        pulse_power: float | None = None,
        hold_power: float | None = None,
    ) -> None:
        ms, power, hold = (
            self.pulse_ms(pulse_ms),
            self.pulse_power(pulse_power),
            self.hold_power(hold_power),
        )
        if hold == 0.0:
            raise CoilLimitError(
                f"Coil {self.name} can't be enabled: it has no hold power "
                "(set default_hold_power, max_hold_power or can_enable)"
            )
        self.debug_log("On: %s ms at %s, then holding at %s", ms, power, hold)
        self.hw_driver.enable(PulseSettings(power=power, duration=ms), HoldSettings(power=hold))
        self.is_enabled = True

    def timed_enable(
        self,
        timed_enable_ms: int | None = None,
        hold_power: float | None = None,
        pulse_ms: int | None = None,
        pulse_power: float | None = None,
    ) -> None:
        pulse = PulseSettings(power=self.pulse_power(pulse_power), duration=self.pulse_ms(pulse_ms))
        hold = HoldSettings(
            power=self.hold_power(hold_power),
            duration=self.timed_enable_ms(timed_enable_ms),
        )

        self.debug_log(
            "On for %s ms: %s ms at %s, then holding at %s",
            hold.duration,
            pulse.duration,
            pulse.power,
            hold.power,
        )
        self.hw_driver.timed_enable(pulse, hold)
        self.pulses += 1

    def disable(self) -> None:
        self.debug_log("Off")
        self.hw_driver.disable()
        self.is_enabled = False
