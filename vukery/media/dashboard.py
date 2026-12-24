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
from typing import TYPE_CHECKING, Any

from vukery.core.assets import ARTWORK, artwork
from vukery.core.errors import ConfigError
from vukery.core.yaml_values import mapping
from vukery.media.arrangement import PLACES, Arrangement

if TYPE_CHECKING:
    from vukery.core.machine import Machine


SETTINGS = frozenset({*PLACES, "panes", "is_arrangement_locked"})   # dashboard:


@dataclass(frozen=True)
class DashboardConfig:
    """The ``dashboard:`` section (see ``vukery.media.arrangement``).

    - ``panes:``: each pane's size;
    - ``is_arrangement_locked:``: true stops vuk me from changing the layout;
    - ``backbox:`` and ``playfield:``: switches, lights and segment displays
      placed in those panes, as ``[x, y]`` fractions from the pane's
      bottom-left corner (a segment display's middle).
      Anything not placed is only in the list.
    """

    positions: dict[str, dict[str, tuple[float, float]]]
    arrangement: Arrangement = field(default_factory=Arrangement)
    is_arrangement_locked: bool = False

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
        lock = _is_locked(data)
        arrangement = Arrangement.from_panes(
            mapping(data.get("panes"), "dashboard: panes"),
            displays,
        )
        return cls(positions, arrangement, lock)


def _is_locked(data: dict[str, Any]) -> bool:
    lock = data.get("is_arrangement_locked", False)
    if not isinstance(lock, bool):
        raise ConfigError(f"dashboard: is_arrangement_locked: use true or false, got {lock!r}")
    return lock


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
            {"name": name, "switches": list(d.config.ball_switches)}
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
        # where vuk me saves the layout
        "config_file": str(machine.config.game_dir / "config" / "dashboard.yaml"),
        "switch_input": machine.is_platform_simulated(),
        # keys that press switches
        "keyboard": {name: key.to_data() for name, key in machine.keyboard.items()},
        # the machine's assets/images/playfield.png and backbox.png, or vukery's own
        "artwork": {
            name: {"file": str(path), "own": own}
            for name in ARTWORK
            for path, own in [artwork(machine.config.game_dir, name)]
        },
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
