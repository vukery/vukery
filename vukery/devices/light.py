"""Lights (MPF: ``lights:``): channel mapping, colors and fades.

Channel mapping follows MPF's ``Light`` device so migrated configs map to the
same hardware channels:
https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/devices/light.py

Each light keeps a **stack** of colors, as in MPF: every ``color()`` call has
a priority and a key. The highest priority shows (the latest, on a tie).
Setting a key that's there replaces it; removing a key reveals what's below,
which is how a show gives the light back when it stops. A plain
``light.color("ff0000")`` is priority 0 with no key.

Not here yet: color correction and gamma.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from itertools import count
from typing import Any, cast

from vukery.core.errors import ConfigError, unknown_settings
from vukery.core.log import Logs
from vukery.core.yaml_values import names, number_of, yes_or_no
from vukery.devices.color_names import NAMED_RGB_COLORS

COLOR_NAMES = {"r": "red", "g": "green", "b": "blue", "w": "white"}
DEFAULT_ORDERS = {1: "w", 3: "rgb"}   # the order of channels of a light without a type
CHANNELS = {"red": 0, "green": 1, "blue": 2}   # where each is in a color

Color = tuple[int, int, int]


def parse_color(value: Any) -> Color:
    """A color from config or code: ``"ff8800"``, ``(255, 136, 0)``, ``[255, 136, 0]``, or one of
    MPF's color names (the web's: ``orange``, ``red``, ``off``…)."""
    match value:
        case str() as text if text.lower() in NAMED_RGB_COLORS:
            red, green, blue = NAMED_RGB_COLORS[text.lower()]
            return red, green, blue
        case str() as text if len(text) == 6:
            return _from_hex(text)
        case (int() as red, int() as green, int() as blue) | [
            int() as red,
            int() as green,
            int() as blue,
        ]:
            return _checked((red, green, blue), value)
        case _:
            raise ConfigError(f"Not a color: {value!r}")


def _from_hex(text: str) -> Color:
    try:
        return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)
    except ValueError:
        raise ConfigError(f"Not a color: {text!r}") from None


def _checked(color: Color, value: Any) -> Color:
    if not all(0 <= c <= 255 for c in color):
        raise ConfigError(f"Color components must be 0-255: {value!r}")
    return color


# the settings that say where a light is connected
CONNECTION = ("number", "type", "subtype", "previous", "start_channel", "channels")


@dataclass(frozen=True)
class LightConfig:
    """One entry of the ``lights:`` section. Keys match MPF."""

    name: str
    number: str | None = None
    type: str | None = None  # channel order, e.g. "rgb", "grb", "rgbw"
    subtype: str | None = None
    previous: str | None = None
    start_channel: str | None = None
    channels: dict[str, Any] | None = None
    platform_settings: dict[str, Any] | None = None
    default_on_color: str = "ffffff"
    fade_ms: int | None = None
    is_wired: bool = True   # false: not yet, so the hardware never hears of it
    tags: tuple[str, ...] = ()  # each tag is a light group of the lights with it, in config order

    @classmethod
    def from_yaml(cls, name: str, data: dict[str, Any]) -> LightConfig:
        known = set(cls.__dataclass_fields__) - {"name"}
        unknown = sorted(set(data) - known)
        if unknown:
            raise unknown_settings(f"lights: {name}", unknown)
        values: dict[str, Any] = {
            key: (str(value) if key in ("number", "start_channel") else value)
            for key, value in data.items()
        }
        values["tags"] = names(data.get("tags"), f"lights: {name}: tags")
        if not yes_or_no(data.get("is_wired", True), f"lights: {name}: is_wired"):
            # how it's going to be connected (its channels, the light before it…) comes later
            values = {key: value for key, value in values.items() if key not in CONNECTION}
            values["number"] = number_of(name, data)
        return cls(name=name, **values)


@dataclass(frozen=True)
class StackEntry:
    """One color on a light's stack (MPF: LightStackEntry)."""

    priority: int
    key: str | None
    color: Color
    order: int  # breaks ties: the latest wins


SHOW_KEY = "show:"   # the start of a running show's key: its frames aren't logged, the show is


class _Channels(Logs):
    """Its hardware channels, a color each (MPF's _load_hw_drivers /
    _load_hw_driver_sequentially)."""

    config: LightConfig
    name: str
    platform: Any
    hw_drivers: dict[str, list[Any]]

    def _load_channels(self, lights: Mapping[str, Light]) -> None:
        self.hw_drivers = {}
        match self.config:
            case LightConfig(previous=str()) | LightConfig(start_channel=str()):
                self._load_sequentially(self._first_channel(lights))
            case LightConfig(channels=dict() as channels):
                self._load_given(channels)
            case LightConfig(number=str() as number):
                self._load_number(number)
            case _:
                raise ConfigError(
                    f"Light {self.name} needs a number, channels, start_channel or previous"
                )

    def _first_channel(self, lights: Mapping[str, Light]) -> str:
        """The channel after its ``previous:`` light's last, or its ``start_channel``."""
        if self.config.previous is not None:
            return self._previous(self.config.previous, lights).successor_number()
        assert self.config.start_channel is not None
        return self.config.start_channel

    def _previous(self, previous: str, lights: Mapping[str, Light]) -> Light:
        """The light this one's channels follow on from."""
        if previous == self.name:
            raise ConfigError(f"Light {self.name}: 'previous' can't refer to itself")
        if previous not in lights:
            raise ConfigError(
                f"Light {self.name}: previous light {previous!r} must be defined first"
            )
        if self.config.is_wired and not lights[previous].config.is_wired:
            raise ConfigError(
                f"Light {self.name}: previous light {previous!r} isn't wired yet, so "
                "there's no telling where this one is: give it a number"
            )
        return lights[previous]

    def _load_given(self, channels: dict[str, Any]) -> None:
        """``channels:``, each color's numbers."""
        if self.config.number:
            raise ConfigError(f"Light {self.name} can't have both number and channels")
        for color, entries in channels.items():
            listed: list[Any] = cast(list[Any], entries) if isinstance(entries, list) else [entries]
            for entry in listed:
                self._add(color, str(entry["number"]))

    def _load_number(self, number: str) -> None:
        """A ``number:`` its platform turns into channels, in the order its ``type`` says."""
        channel_list = [
            c["number"]
            for c in self.platform.parse_light_number_to_channels(number, self.config.subtype)
        ]
        for color, channel in zip(
            self._color_order(len(channel_list)),
            channel_list,
            strict=True,
        ):
            self._add(color, channel)

    def _color_order(self, channel_count: int) -> list[str]:
        order = self.config.type
        if order is None and channel_count not in DEFAULT_ORDERS:
            raise ConfigError(
                f"Light {self.name}: give it a type; there's no default for {channel_count} "
                "channels"
            )
        order = DEFAULT_ORDERS[channel_count] if order is None else order
        if len(order) != channel_count:
            raise ConfigError(
                f"Light {self.name}: type {order!r} doesn't match its {channel_count} channels"
            )
        return [self._color_name(letter) for letter in order]

    def _color_name(self, letter: str) -> str:
        try:
            return COLOR_NAMES[letter]
        except KeyError:
            raise ConfigError(
                f"Light {self.name}: invalid letter {letter!r} in type {self.config.type!r}"
            ) from None

    def _load_sequentially(self, next_channel: str) -> None:
        if self.config.number or self.config.channels:
            raise ConfigError(
                f"Light {self.name}: can't use start_channel/previous with number or channels"
            )
        if not self.config.type:
            raise ConfigError(
                f"Light {self.name}: start_channel and previous need a type, e.g. type: rgb"
            )
        for letter in self.config.type:
            driver = self._add(self._color_name(letter), next_channel)
            next_channel = driver.get_successor_number()

    def _add(self, color: str, number: str) -> Any:
        driver = self.platform.configure_light(
            number,
            self.config.subtype,
            self.config,
            self.config.platform_settings,
        )
        self.hw_drivers.setdefault(color, []).append(driver)
        return driver

    def successor_number(self) -> str:
        """The channel after this light's last one (for the next light's ``previous:``)."""
        last = max(driver for drivers in self.hw_drivers.values() for driver in drivers)
        return last.get_successor_number()


class Light(_Channels):
    """A light made of one or more hardware channels. Logged (debug) as ``devices.light.<name>``:
    a color a mode puts on it or takes off (a show's frames aren't: the show is), and every change
    in what it shows during a game."""

    def __init__(
        self,
        config: LightConfig,
        platform: Any,
        lights: Mapping[str, Light],
        now: Callable[[], float],
    ):
        self.config = config
        # what it shows is logged only in a game: attract's light shows change hundreds a second
        self.in_game: Callable[[], bool] = lambda: True
        self.name = config.name
        self.configure_logging(f"devices.light.{config.name}")
        self.platform, self.now = platform, now
        # (start color, start time, target color, target time); target time < 0 means "no fade"
        self._fade: tuple[Color, float, Color, float] = ((0, 0, 0), 0.0, (0, 0, 0), -1.0)
        self.stack: list[StackEntry] = []   # highest priority first; the first one shows
        self._order = count()
        self._load_channels(lights)

    # --- color

    def on(self, fade_ms: int | None = None, priority: int = 0, key: str | None = None) -> None:
        self.color(self.config.default_on_color, fade_ms, priority, key)

    def off(self, fade_ms: int | None = None, priority: int = 0, key: str | None = None) -> None:
        self.color((0, 0, 0), fade_ms, priority, key)

    def color(
        self,
        color: Any,
        fade_ms: int | None = None,
        priority: int = 0,
        key: str | None = None,
    ) -> None:
        """Put a color on the stack. It shows if nothing higher is there."""
        target = parse_color(color)
        fade_ms = self.config.fade_ms or 0 if fade_ms is None else fade_ms
        now = self.now()
        entry = StackEntry(priority, key, target, next(self._order))
        self.stack = [e for e in self.stack if e.key != key]
        self.stack.append(entry)
        self.stack.sort(key=lambda e: (e.priority, e.order), reverse=True)
        self._log_put(entry)
        if self.stack[0] is entry:
            self._fade_to(target, now, fade_ms)

    def _log_put(self, entry: StackEntry) -> None:
        if not _is_from_show(entry.key):
            self.debug_log(
                "%s from %s, priority %s%s",
                _hex(entry.color),
                entry.key,
                entry.priority,
                "" if self.stack[0] is entry else ", under another",
            )

    def remove(self, key: str | None, fade_ms: int | None = None) -> None:
        """Take ``key``'s color off the stack, showing what's under it (MPF:
        remove_from_stack_by_key)."""
        if not any(e.key == key for e in self.stack):
            return
        was_top = self.stack[0].key == key
        self.stack = [e for e in self.stack if e.key != key]

        if not _is_from_show(key):
            showing = _hex(self.stack[0].color) if self.stack else "off"
            self.debug_log("%s's color taken off: showing %s", key, showing)
        if was_top:
            fade_ms = self.config.fade_ms or 0 if fade_ms is None else fade_ms
            self._fade_to(self.stack[0].color if self.stack else (0, 0, 0), self.now(), fade_ms)

    def _fade_to(self, target: Color, now: float, fade_ms: int) -> None:
        start = self.current_color(now)
        was = self._fade[2]
        if target != was and self.in_game():
            # whatever changed it (a mode or a show's frame), and nothing if it's the same
            self.debug_log("now %s (was %s)", _hex(target), _hex(was))

        target_time = now + fade_ms / 1000 if fade_ms > 0 else -1.0
        self._fade = (start, now, target, target_time)
        self._send(start, now, target, target_time)

    def current_color(self, now: float | None = None) -> Color:
        start, start_time, target, target_time = self._fade
        now = self.now() if now is None else now
        if target_time < 0 or now >= target_time:
            return target
        ratio = (now - start_time) / (target_time - start_time)
        return tuple(round(s + (t - s) * ratio) for s, t in zip(start, target, strict=True))  # type: ignore[return-value]

    def _send(self, start: Color, start_time: float, target: Color, target_time: float) -> None:
        rgbw = {"red", "green", "blue", "white"} == set(self.hw_drivers)
        for color, drivers in self.hw_drivers.items():
            start_brightness = self._brightness(color, start, rgbw)
            target_brightness = self._brightness(color, target, rgbw)
            for driver in drivers:
                driver.set_fade(start_brightness, start_time, target_brightness, target_time)

    @staticmethod
    def _brightness(channel: str, color: Color, rgbw: bool) -> float:
        """One channel's brightness. RGBW lights use MPF's default ``duck_rgb``:
        white gets the minimum of R, G and B, and the color channels get the rest."""
        if channel == "white":
            return min(color) / 255
        if channel not in CHANNELS:
            raise ConfigError(f"Invalid light channel {channel!r}")
        white = min(color) if rgbw else 0
        return (color[CHANNELS[channel]] - white) / 255


def _is_from_show(key: str | None) -> bool:
    return key is not None and key.startswith(SHOW_KEY)


def _hex(color: Color) -> str:
    red, green, blue = color
    return f"{red:02x}{green:02x}{blue:02x}"
