"""Typed config for the FAST platform: the ``fast:`` section of machine YAML.

Keys and defaults match MPF's ``fast:`` config section, so existing MPF
configs load unchanged:
https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/config_spec.yaml
"""

import re
from dataclasses import dataclass, field
from typing import Any, cast

from vukery.core.errors import ConfigError, unknown_settings
from vukery.core.yaml_values import mapping

CONTROLLERS = ("nano", "neuron", "sys11")
# FAST Retro's WPC controllers: no vukery game has a WPC machine to try them on yet
NOT_YET = ("wpc89", "wpc95")
UNSUPPORTED_PORTS = {"aud", "dmd", "seg", "emu", "exp_int"}
# Every setting each part of fast: takes (MPF's names); anything else is refused.
SETTINGS = frozenset({"net", "rgb", "is_debugging"})
NET_SETTINGS = frozenset(
    {
        "controller",
        "port",
        "io_loop",
        "baud",
        "is_debugging",
        "watchdog",
        "gi_hz",
        "lamp_hz",
        "default_quick_debounce_open",
        "default_quick_debounce_close",
        "default_normal_debounce_open",
        "default_normal_debounce_close",
        "will_mute_unconfigured_switches",
    }
)
IO_BOARD_SETTINGS = frozenset({"model", "order"})
RGB_SETTINGS = frozenset({"port", "baud", "is_debugging", "led_hz", "will_ignore_reboot"})


def _known(data: dict[str, Any], settings: frozenset[str], where: str) -> None:
    if unknown := sorted(set(data) - settings):
        raise unknown_settings(f"{where}", unknown)


def ms(value: Any) -> int:
    """Parse a time to milliseconds: ``250``, ``"250ms"``, ``"1s"``, ``"1.5s"``."""
    if isinstance(value, bool):
        raise ConfigError(f"Not a time: {value!r}")
    if isinstance(value, int | float):
        return int(value)
    match = re.fullmatch(r"\s*([0-9.]+)\s*(ms|s)?\s*", str(value))
    if not match:
        raise ConfigError(f"Not a time: {value!r}")
    number, unit = float(match.group(1)), match.group(2) or "ms"
    return int(number * 1000) if unit == "s" else int(number)


def ports(value: Any) -> list[str]:
    if value is None:
        return ["auto"]
    match value:
        case list():
            return [str(port) for port in cast(list[Any], value)]
        case _:
            return [str(value)]


@dataclass(frozen=True)
class IoBoardConfig:
    name: str
    model: str
    order: int


@dataclass(frozen=True)
class NetConfig:
    controller: str
    port: list[str] = field(default_factory=lambda: ["auto"])
    io_loop: dict[str, IoBoardConfig] = field(default_factory=dict[str, IoBoardConfig])
    baud: int = 921600
    debug: bool = False
    watchdog: int = 1000  # ms
    gi_hz: int = 30  # GI brightness updates per second while fading (Retro)
    lamp_hz: int = 30  # matrix lamp updates per second while fading (Retro)
    default_quick_debounce_open: int = 2
    default_quick_debounce_close: int = 2
    default_normal_debounce_open: int = 4
    default_normal_debounce_close: int = 4
    mute_unconfigured_switches: bool = False

    @classmethod
    def from_yaml(cls, data: dict[str, Any]) -> NetConfig:
        _known(data, NET_SETTINGS, "fast: net")
        return cls(
            controller=_controller(data),
            port=ports(data.get("port")),
            io_loop=_io_loop(data),
            baud=int(data.get("baud", 921600)),
            debug=bool(data.get("is_debugging", False)),
            watchdog=ms(data.get("watchdog", 1000)),
            gi_hz=_hz(data, "gi_hz"),
            lamp_hz=_hz(data, "lamp_hz"),
            default_quick_debounce_open=ms(data.get("default_quick_debounce_open", 2)),
            default_quick_debounce_close=ms(data.get("default_quick_debounce_close", 2)),
            default_normal_debounce_open=ms(data.get("default_normal_debounce_open", 4)),
            default_normal_debounce_close=ms(data.get("default_normal_debounce_close", 4)),
            mute_unconfigured_switches=bool(data.get("will_mute_unconfigured_switches", False)),
        )

    def board_names_in_order(self) -> list[str]:
        return [b.name for b in sorted(self.io_loop.values(), key=lambda b: b.order)]


def _hz(data: dict[str, Any], key: str) -> int:
    value = data.get(key, 30)
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ConfigError(f"fast: net: {key} must be a whole number above 0, got {value!r}")
    return value


def _controller(data: dict[str, Any]) -> str:
    controller = str(data.get("controller", ""))
    if controller in NOT_YET:
        raise ConfigError(
            f"fast: net: controller: {controller} (FAST Retro on WPC) isn't supported by vukery "
            "yet: it comes with the first vukery game on a WPC machine. sys11 is"
        )
    if controller not in CONTROLLERS:
        raise ConfigError(
            f"fast: net: controller must be one of {', '.join(CONTROLLERS)}, got {controller!r}"
        )
    return controller


def _io_loop(data: dict[str, Any]) -> dict[str, IoBoardConfig]:
    """The I/O boards, by name, numbered in order from 1."""
    io_loop: dict[str, IoBoardConfig] = {}
    for name, board in mapping(data.get("io_loop"), "fast: net: io_loop").items():
        _known(board, IO_BOARD_SETTINGS, f"fast: net: io_loop: {name}")
        io_loop[str(name)] = IoBoardConfig(
            name=str(name),
            model=str(board["model"]),
            order=int(board["order"]),
        )
    orders = sorted(board.order for board in io_loop.values())
    if orders != list(range(1, len(orders) + 1)):
        raise ConfigError("fast: net: io_loop order values must be sequential, starting at 1")
    return io_loop


@dataclass(frozen=True)
class RgbConfig:
    """The Nano's RGB (LED) port."""

    port: list[str] = field(default_factory=lambda: ["auto"])
    baud: int = 921600
    debug: bool = False
    led_hz: int = 30  # LED updates per second (FAST's maximum is 30)
    ignore_reboot: bool = True

    @classmethod
    def from_yaml(cls, data: dict[str, Any]) -> RgbConfig:
        _known(data, RGB_SETTINGS, "fast: rgb")
        return cls(
            port=ports(data.get("port")),
            baud=int(data.get("baud", 921600)),
            debug=bool(data.get("is_debugging", False)),
            led_hz=min(int(data.get("led_hz", 30)), 30),
            ignore_reboot=bool(data.get("will_ignore_reboot", True)),
        )


@dataclass(frozen=True)
class FastConfig:
    net: NetConfig | None = None
    rgb: RgbConfig | None = None
    debug: bool = False

    @classmethod
    def from_yaml(cls, data: dict[str, Any]) -> FastConfig:
        unsupported = sorted(set(data) & UNSUPPORTED_PORTS)
        if unsupported:
            raise ConfigError(
                f"fast: these FAST ports aren't supported by vukery yet: {', '.join(unsupported)}"
            )
        _known(data, SETTINGS, "fast")
        return cls(
            net=NetConfig.from_yaml(data["net"]) if data.get("net") else None,
            rgb=RgbConfig.from_yaml(data["rgb"]) if data.get("rgb") else None,
            debug=bool(data.get("is_debugging", False)),
        )
