"""What the engine tells the ``vuk me`` dashboard: the machine's layout once, then its state.

The dashboard is a media controller with ``"dashboard": true`` in its hello.
Besides scenes and player variables, it gets:

- ``layout(machine)`` in its welcome: every switch, light, segment display,
  coil, ball device, flipper, autofire coil and mode; the panes' sizes; and which switches and
  lights are placed in the backbox and on the playfield. The last two are
  the ``dashboard:`` section, usually in ``config/dashboard.yaml``, which
  the dashboard rewrites when you change the layout;
- ``snapshot(machine)`` in ``state`` messages whenever something changes.

The only thing a dashboard can send back is a switch change, and only on the
simulated platforms. There's no message for coils, so it can never fire one.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from vukery.core.assets import ARTWORK, artwork
from vukery.core.config import load_game_config
from vukery.core.errors import ConfigError
from vukery.core.yaml_values import mapping
from vukery.media.arrangement import PLACES, Arrangement
from vukery.media.table_file import ENVIRONMENT, table_file
from vukery.table import config as table_config

if TYPE_CHECKING:
    from vukery.core.machine import Machine


SETTINGS = frozenset(                     # dashboard:'s
    {*PLACES, "panes", "is_arrangement_locked", "is_full_screen", "table"},
)
VUKERYS_TABLE = Path(__file__).parents[1] / "assets" / "table"   # its map, for vukery's picture
SPRITES = ("ball", "ball_shadow", "flipper")      # what balls and flippers are drawn with


@dataclass(frozen=True)
class DashboardConfig:
    """The ``dashboard:`` section (see ``vukery.media.arrangement``).

    - ``panes:``: each pane's size;
    - ``is_arrangement_locked:``: true stops vuk me from changing the layout;
    - ``is_full_screen:``: true opens vuk me's window full screen (F11 toggles it);
    - ``backbox:`` and ``playfield:``: switches, lights and segment displays
      placed in those panes, as ``[x, y]`` fractions from the pane's
      bottom-left corner (a segment display's middle).
      Anything not placed is only in the list.
    - ``table:``: balls on the playfield (``vukery.table.setup``); None without one.
    """

    positions: dict[str, dict[str, tuple[float, float]]]
    arrangement: Arrangement = field(default_factory=Arrangement)
    is_arrangement_locked: bool = False
    table: dict[str, Any] | None = None
    is_full_screen: bool = False

    @classmethod
    def from_yaml(cls, data: dict[str, Any], displays: Sequence[str] = ()) -> DashboardConfig:
        unknown = sorted(set(data) - SETTINGS)
        if unknown:
            raise ConfigError(f"dashboard: not supported: {', '.join(unknown)}")
        positions = {place: _positions(place, data.get(place)) for place in PLACES}
        if both := sorted(set(positions["backbox"]) & set(positions["playfield"])):
            raise ConfigError(
                f"dashboard: {', '.join(both)} can be in the backbox or on the playfield, not both"
            )
        lock = _yes_or_no(data, "is_arrangement_locked")
        arrangement = Arrangement.from_panes(
            mapping(data.get("panes"), "dashboard: panes"),
            displays,
        )
        table = table_config.check(data["table"]) if "table" in data else None
        return cls(positions, arrangement, lock, table, _yes_or_no(data, "is_full_screen"))


def _table_section(machine: Machine, settings: DashboardConfig) -> dict[str, Any] | None:
    """The ``table:`` section, written once, in the development environment's config: specs
    (test) play it as vuk me does, and production, a real machine, never has one."""
    environment = machine.config.environment
    if environment == "production":
        if settings.table is not None:
            raise ConfigError(f"dashboard: table: goes in {_where(machine)}, not in production's")
        return None
    if environment == ENVIRONMENT:
        return settings.table
    development = load_game_config(machine.config.game_dir, ENVIRONMENT).data
    table = mapping(development.get("dashboard")).get("table")
    return table_config.check(table) if table is not None else None


def _with_coils(machine: Machine, section: dict[str, Any] | None) -> dict[str, Any] | None:
    """The table's section, each gate it opens with a coil a coil the machine has, and each bank's
    switches and coil the machine's."""
    for coil in mapping(section).get("gates", {}) if section else ():
        if coil not in machine.coils:
            raise ConfigError(f"dashboard: table: gates: {coil}: no coil named {coil}")
    for name, bank in mapping(mapping(section).get("banks")).items():
        _check_bank(machine, str(name), mapping(bank))
    return section


def _check_bank(machine: Machine, name: str, bank: dict[str, Any]) -> None:
    where = f"dashboard: table: banks: {name}"
    for switch in (name, bank.get("all_down")):
        if switch and switch not in machine.switches.switches:
            raise ConfigError(f"{where}: no switch named {switch}")
    if (coil := bank.get("reset_coil")) and coil not in machine.coils:
        raise ConfigError(f"{where}: reset_coil: no coil named {coil}")


def _where(machine: Machine) -> str:
    return str(table_file(machine.config.game_dir).relative_to(machine.config.game_dir))


def _yes_or_no(data: dict[str, Any], name: str) -> bool:
    value = data.get(name, False)
    if not isinstance(value, bool):
        raise ConfigError(f"dashboard: {name}: use true or false, got {value!r}")
    return value


def _positions(place: str, placed: Any) -> dict[str, tuple[float, float]]:
    """Where the switches and lights in the backbox or on the playfield are: [x, y], each 0 to 1."""
    positions: dict[str, tuple[float, float]] = {}
    for name, value in mapping(placed, f"dashboard: {place}").items():
        match value:
            case [int() | float() as x, int() | float() as y] if 0 <= x <= 1 and 0 <= y <= 1:
                positions[str(name)] = (float(x), float(y))
            case _:
                raise ConfigError(
                    f"dashboard: {place}: {name}: use [x, y], each from 0 to 1, got {value!r}"
                )
    return positions


def config(machine: Machine) -> DashboardConfig:
    """The machine's ``dashboard:`` config, checked against its switches, lights, segment displays
    and displays."""
    displays = list(machine.config.section("displays"))
    if clash := sorted(set(displays) & {"list", *PLACES}):
        raise ConfigError(f"displays: {', '.join(clash)}: that name is taken by a vuk me pane")
    result = DashboardConfig.from_yaml(machine.config.section("dashboard"), displays)
    known = set(machine.switches.switches) | set(machine.lights) | set(machine.segment_displays)
    for place, placed in result.positions.items():
        if unknown := sorted(set(placed) - known):
            raise ConfigError(
                f"dashboard: {place}: no switch, light or segment display named "
                f"{', '.join(unknown)}"
            )
    return result


def layout(machine: Machine) -> dict[str, Any]:
    """Everything that doesn't change while the machine runs."""
    settings = config(machine)
    return {
        "switches": [
            {"name": s.name, "number": s.config.number, "tags": list(s.config.tags)}
            for s in machine.switches.switches.values()
        ],
        "lights": [{"name": name} for name in machine.lights],
        "segment_displays": [
            {"name": name, "size": d.config.size, "color": _hex(d.config.default_color)}
            for name, d in machine.segment_displays.items()
        ],
        "coils": [{"name": name} for name in machine.coils],
        "ball_devices": [
            {
                "name": name,
                "switches": list(d.config.ball_switches),
                "entrance": d.config.entrance_switch[0] if d.config.entrance_switch else "",
                "tags": list(d.config.tags),
                "eject_targets": list(d.config.eject_targets),
                "is_mechanical_eject": d.config.is_mechanical_eject,
                "eject_coil": d.config.eject_coil or "",
            }
            for name, d in machine.ball_devices.items()
        ],
        "flippers": [
            {"name": name, "coil": (f.hold_coil or f.coil).name, "switch": f.switch.name}
            for name, f in machine.flippers.items()
        ],
        "autofire_coils": [
            {"name": name, "coil": a.coil.name, "switch": a.switch.name}
            for name, a in machine.autofire_coils.items()
        ],
        "drop_targets": [_drop_target(target) for target in machine.drop_targets.values()],
        # highest priority first, as they stack
        # needs_cue: elevated, with no cue to get to it, so a click can't (vukery.core.cue)
        "modes": [
            {
                "name": mode.name,
                "priority": mode.priority,
                "needs_cue": machine.modes.is_elevated(mode.name) and not mode.has_own_cue(),
            }
            for mode in sorted(machine.modes.modes.values(), key=lambda m: -m.priority)
        ],
        "max_players": int(machine.config.section("game").get("max_players", 4)),
        "positions": {
            place: {name: list(xy) for name, xy in placed.items()}
            for place, placed in settings.positions.items()
        },
        "panes": settings.arrangement.to_panes(),
        "is_arrangement_locked": settings.is_arrangement_locked,
        "is_full_screen": settings.is_full_screen,
        # where vuk me saves the layout
        "config_file": str(machine.config.game_dir / "config" / "dashboard.yaml"),
        "table_file": str(table_file(machine.config.game_dir)),   # and where F3 saves the table
        "switch_input": machine.is_platform_simulated(),
        # keys that press switches
        "keyboard": {name: key.to_data() for name, key in machine.keyboard.items()},
        # the machine's assets/images/playfield.png and backbox.png, or vukery's own
        "artwork": {
            name: {"file": str(path), "own": own}
            for name in ARTWORK
            for path, own in [artwork(machine.config.game_dir, name)]
        },
        "table": table(
            machine.config.game_dir,
            _with_coils(machine, _table_section(machine, settings)),
            machine.data_dir,
        ),
    }


def table(
    game_dir: Path,
    section: dict[str, Any] | None,
    data_dir: Path,
) -> dict[str, Any] | None:
    """Balls on the playfield: each level's map, slope and plastics (drawn over its balls), and
    the ``table:`` section. None without a map for each: a game's own
    (``assets/table/<level>.png``, its plastics ``<level>_over.png``), or, on vukery's own
    playfield picture, vukery's; with vukery's flippers and drain if there's no section."""
    is_vukerys_picture = not artwork(game_dir, "playfield")[1]
    slopes = table_config.slopes(section or {})
    maps = {name: _map(game_dir, name, is_vukerys_picture) for name in slopes}
    if missing := [name for name, found in maps.items() if found is None]:
        if section is not None:
            raise ConfigError(f"dashboard: table: no map for {', '.join(missing)}: draw "
                              f"assets/table/{missing[0]}.png")
        return None
    return {
        "section": section or {},
        "is_vukerys": section is None and is_vukerys_picture,
        "levels": {name: _level(game_dir, maps[name], slopes[name]) for name in slopes},
        "cache": str(data_dir / "table"),      # the maps' fields, worked out once
        "sprites": {name: str(_own_or_vukerys(game_dir, name)) for name in SPRITES},
    }


def _own_or_vukerys(game_dir: Path, name: str) -> Path:
    own = game_dir / "assets" / "table" / f"{name}.png"
    return own if own.is_file() else VUKERYS_TABLE / f"{name}.png"


def _level(game_dir: Path, map_: Path | None, slope: float) -> dict[str, Any]:
    over = game_dir / "assets" / "table" / f"{map_.stem if map_ else ''}_over.png"
    return {"map": str(map_), "slope": slope, "over": str(over) if over.is_file() else ""}


def _map(game_dir: Path, level: str, is_vukerys_picture: bool) -> Path | None:
    own = game_dir / "assets" / "table" / f"{level}.png"
    if own.is_file():
        return own
    is_vukerys = is_vukerys_picture and level == table_config.PLAYFIELD
    return VUKERYS_TABLE / f"{level}.png" if is_vukerys else None


def _drop_target(target: Any) -> dict[str, Any]:
    """A drop target, for the table: its switch, the coils that raise it (its own, its banks')
    and the one that drops it."""
    own = [target.reset_coil] if target.reset_coil else []
    raising = [*own, *(coil for bank in target.banks for coil in bank.reset_coils)]
    return {
        "name": target.name,
        "switch": target.switch.name,
        "reset_coils": list(dict.fromkeys(coil.name for coil in raising)),
        "knockdown_coil": target.knockdown_coil.name if target.knockdown_coil else "",
    }


def _hex(color: tuple[int, ...]) -> str:
    return "".join(f"{max(0, min(255, int(c))):02x}" for c in color[:3])


def snapshot(machine: Machine) -> dict[str, Any]:
    """The machine's state right now. The server sends it when it differs from the last one."""
    rules = [*machine.flippers.values(), *machine.autofire_coils.values()]
    autofires = machine.autofire_coils.values()
    driven = {r.coil.name for r in autofires if r.is_enabled and r.switch.state}
    # held on by a hardware rule
    driven |= {name for f in machine.flippers.values() for name in f.driven()}
    return {
        "switches": {name: s.state for name, s in machine.switches.switches.items()},
        "lights": {name: _hex(light.current_color()) for name, light in machine.lights.items()},
        # what each shows, digit by digit, and whether it's flashing
        "segment_displays": {
            name: [d.digits, d.is_flashing] for name, d in machine.segment_displays.items()
        },
        "coils": {
            name: {"pulses": c.pulses, "on": c.is_enabled or name in driven}
            for name, c in machine.coils.items()
        },
        "rules": {r.name: r.is_enabled for r in rules},
        "ball_devices": {name: [d.balls, d.capacity] for name, d in machine.ball_devices.items()},
        "modes": [[m.name, m.priority] for m in machine.modes.running()],
    }
