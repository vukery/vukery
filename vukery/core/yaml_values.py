"""Small, typed readers for values that come from YAML config."""

from typing import Any, cast

import yaml

from vukery.core.errors import ConfigError

# PyYAML's C parser (libyaml) when it's there, as its wheels have it: several times faster on a
# small computer than the pure Python one, which reads the same YAML the same way
SafeLoader: type[yaml.SafeLoader] = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def parse_yaml(text: str) -> Any:
    """YAML, as ``yaml.safe_load`` reads it."""
    return yaml.load(text, Loader=SafeLoader)


def names(value: Any, where: str = "") -> tuple[str, ...]:
    """A name, a comma-separated string of names, or a list of names (MPF accepts all three)."""
    match value:
        case None:
            return ()
        case str():
            return tuple(part.strip() for part in value.split(",") if part.strip())
        case list() | tuple():
            return tuple(str(part) for part in cast(list[Any], value))
        case _:
            raise ConfigError(f"{where}: expected a name or a list of names, got {value!r}")


def mapping(value: Any, where: str = "") -> dict[str, Any]:
    """A YAML mapping (or nothing, as an empty one)."""
    match value:
        case None:
            return {}
        case dict():
            return {str(key): item for key, item in cast(dict[Any, Any], value).items()}
        case _:
            raise ConfigError(f"{where}: expected a mapping, got {value!r}")


def yes_or_no(value: Any, where: str = "") -> bool:
    match value:
        case bool():
            return value
        case _:
            raise ConfigError(f"{where}: expected true or false, got {value!r}")


def number_of(name: str, data: dict[str, Any]) -> str:
    """A device's ``number``. One that isn't wired yet (``is_wired: false``) may not have one:
    its name stands in."""
    number = data.get("number")
    if number is None and data.get("is_wired") is False:
        return name
    return "" if number is None else str(number)


def ms_time(value: Any, where: str = "") -> float:
    """An MPF ms setting, as seconds: a bare number is milliseconds; ``"15ms"`` and ``"1.5s"``
    say which."""
    match value:
        case bool():
            raise ConfigError(f"{where}: expected a time, got {value!r}")
        case int() | float():
            return float(value) / 1000
        case str() as text:
            return _text_time(text.strip(), where)
        case _:
            raise ConfigError(f"{where}: expected a time, got {value!r}")


def _text_time(text: str, where: str) -> float:
    try:
        if text.endswith("ms"):
            return float(text[:-2]) / 1000
        if text.endswith("s"):
            return float(text[:-1])
        return float(text) / 1000
    except ValueError:
        raise ConfigError(f"{where}: {text!r} isn't a time (e.g. 500ms or 1.5s)") from None


def ms_times(value: Any, where: str = "") -> tuple[float, ...]:
    """One MPF ms setting or a list of them (``eject_timeouts: 3s, 10s``), as seconds."""
    match value:
        case None:
            return ()
        case list() | tuple():
            return tuple(ms_time(item, where) for item in cast(list[Any], value))
        case str() if "," in value:
            return tuple(ms_time(part, where) for part in value.split(",") if part.strip())
        case _:
            return (ms_time(value, where),)


def timed_events(value: Any, where: str = "") -> tuple[tuple[str, float], ...]:
    """MPF's event settings: names (``a, b``, or a list), or a mapping of each event to a delay
    (``s_kicker_active: 1s``). Each event comes with its delay in seconds (0: at once)."""
    match value:
        case dict():
            return tuple(
                (str(event), ms_time(delay, f"{where}: {event}") if delay is not None else 0.0)
                for event, delay in cast(dict[Any, Any], value).items()
            )
        case _:
            return tuple((event, 0.0) for event in names(value, where))
