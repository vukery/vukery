"""The ``table:`` section of ``config/dashboard.yaml``, checked as the game starts: the engine
reads only this of the table, never its physics."""

from typing import Any

from vukery.core.errors import ConfigError
from vukery.core.yaml_values import mapping

SECTIONS = frozenset(
    {"levels", "portals", "flippers", "devices", "switches", "drop_targets", "banks", "plunger",
     "keys", "gates", "pace"},
)
SLOPE = 6.5                   # degrees: a playfield's usual pitch
PLAYFIELD = "playfield"       # the bottom level, that every table has


def check(data: Any) -> dict[str, Any]:
    """The ``table:`` section, its settings known: or a ConfigError saying which isn't."""
    section = mapping(data, "dashboard: table")
    if unknown := sorted(set(section) - SECTIONS):
        raise ConfigError(f"dashboard: table: not supported: {', '.join(unknown)}")
    _check_levels(mapping(section.get("levels"), "dashboard: table: levels"))
    portals = mapping(section.get("portals"), "dashboard: table: portals")
    _check_portals(portals, set(slopes(section)))
    _check_parts(section)
    return section


def _check_parts(section: dict[str, Any]) -> None:
    """Its gates and banks."""
    for coil, settings in mapping(section.get("gates"), "dashboard: table: gates").items():
        gate_place(coil, settings, set(slopes(section)))
    for name, settings in mapping(section.get("banks"), "dashboard: table: banks").items():
        _check_bank(name, mapping(settings, f"dashboard: table: banks: {name}"))


def _check_bank(name: str, settings: dict[str, Any]) -> None:
    match settings.get("targets"):
        case int() as count if count >= 1:
            pass
        case _:
            raise ConfigError(f"dashboard: table: banks: {name}: targets: how many, 1 or more")


def gate_place(coil: str, settings: Any, levels: set[str]) -> tuple[str, float, float]:
    """Where a coil's gate is said to be: its level, and [x, y] (fractions); ``settings``, the
    place, or ``at:`` and ``level:``."""
    where = f"dashboard: table: gates: {coil}"
    given = mapping(settings, where) if isinstance(settings, dict) else {"at": settings}
    x, y = _place(given.get("at"), where)
    level = str(given.get("level", PLAYFIELD))
    if level not in levels:
        raise ConfigError(f"{where}: no level {level!r}: levels has {', '.join(levels)}")
    return level, x, y


def _place(value: Any, where: str) -> tuple[float, float]:
    match value:
        case [int() | float() as x, int() | float() as y]:
            return float(x), float(y)
        case _:
            raise ConfigError(f"{where}: give its place, [x, y], near the gate it opens")


def _check_levels(levels: dict[str, Any]) -> None:
    for name, level in levels.items():
        mapping(level, f"dashboard: table: levels: {name}")
    if levels and PLAYFIELD not in levels:
        raise ConfigError(f"dashboard: table: levels: the bottom one is called {PLAYFIELD}")


def _check_portals(portals: dict[str, Any], levels: set[str]) -> None:
    """Each portal goes to a level there is, from one there is, and says where it is."""
    for name, portal in portals.items():
        where = f"dashboard: table: portals: {name}"
        portal = mapping(portal, where)
        if "at" not in portal or "to" not in portal:
            raise ConfigError(f"{where}: needs at: [x, y] and to: (a level)")
        for level in (portal["to"], portal.get("from", PLAYFIELD)):
            if level not in levels:
                raise ConfigError(f"{where}: no level {level!r}: levels has {', '.join(levels)}")


def slopes(section: dict[str, Any]) -> dict[str, float]:
    """Each level's slope, in degrees, from the bottom up: just the playfield, at its usual
    pitch, if none's named."""
    levels = mapping(section.get("levels")) or {PLAYFIELD: {}}
    bottom_up = sorted(levels, key=lambda name: name != PLAYFIELD)
    return {str(name): float(mapping(levels[name]).get("slope", SLOPE)) for name in bottom_up}
