"""A game's table, from ``config/dashboard.yaml``'s ``table:`` section and what's placed on the
playfield; or vukery's own, on vukery's own playfield picture.

Every place is ``[x, y]``, fractions of the playfield from its bottom left, as the dashboard's
positions are; every size is in playfield widths, every angle in degrees counterclockwise from
pointing right (90 is up the table).

::

    table:
      levels:
        playfield: {slope: 6.5}          # its map: assets/table/playfield.png; its plastics,
        ramp: {slope: 10}                # drawn over its balls: assets/table/playfield_over.png
      flippers:
        left_flipper: {pivot: [0.29, 0.21], rest: -30, up: 30}
        upper_left: {follows: left_flipper, pivot: [0.2, 0.6], length: 0.1}
      devices:
        bd_hole_grand: {eject: {angle: 250, speed: 1.2}}
        bd_trough: {mouth: [0.5, 0.06], radius: 0.05}
      switches:
        s_target: {radius: 0.03}
        s_coin: false                    # placed, but not on the table
      plunger: {speed: 4.5}
      keys: {plunger: enter, nudge_left: left, nudge_right: right, nudge_up: up}

- **A flipper** follows the machine's flipper by its name, or ``follows``: up while its button's
  held and the game has it on. Several can follow one.
- **A ball device's mouth** is where its first switch is placed, unless it says; a ball rolling
  in makes its next switch active. One that ejects to the playfield puts a ball out at its mouth (or
  ``eject: at``), going ``angle`` at ``speed``. A mechanical one (a shooter lane) keeps its ball
  on the table, where its switch is placed, for the plunger.
- **Every other switch placed on the playfield** is hit by a ball over it, but flipper
  buttons and the start, tilt and coin switches. Slingshots, pop bumpers, spinners and drop
  targets: :mod:`vukery.table.parts`.
"""

from dataclasses import dataclass, field, replace
from typing import Any

from vukery.core.errors import ConfigError
from vukery.core.yaml_values import mapping
from vukery.table.config import PLAYFIELD
from vukery.table.flipper import Flipper, FlipperShape
from vukery.table.parts import RUBBER, Parts, parts
from vukery.table.table import Spot

KEYS = {"plunger": "enter", "nudge_left": "left", "nudge_right": "right", "nudge_up": "up",
        "flip_left": "lshift", "flip_right": "rshift"}
FLIPS = {"flip_left": "left_flipper", "flip_right": "right_flipper"}   # the switches' tags
OFF_TABLE = frozenset({"start", "tilt", "slam_tilt", "tilt_warning", "coin", "service"})
SPOT = 0.025                  # a switch's reach, in widths
MOUTH = 0.035                 # a device's
EJECTS = (270.0, 1.0)         # down the table, gently: the way the slope takes a ball
PACE = 0.8                    # of life's speed vuk me plays the table at: life's too quick to
                              # follow on a screen
PLUNGES = 4.5                 # widths a second, pulled all the way back
# vukery's own playfield picture's flippers and drain (vukery/assets/table/playfield.png's, and the
# dashboard's: vukery.dashboard.layout.flipper_spots)
VUKERYS_LEFT = {"pivot": [0.24, 0.215], "length": 0.17, "rest": -34.0, "up": 28.0}
VUKERYS_RIGHT = {"pivot": [0.72, 0.215], "length": 0.17, "rest": 214.0, "up": 152.0}
VUKERYS_DRAIN = {
    "mouth": [0.48, 0.04],
    "radius": 0.06,
    "eject": {"at": [0.85, 0.5], "angle": 100.0, "speed": 2.8},
}


@dataclass(frozen=True)
class Eject:
    at: tuple[float, float]
    angle: float
    speed: float


@dataclass(frozen=True)
class Device:
    """A ball device, as the table sees it."""

    name: str
    switches: tuple[str, ...]
    entrance: str = ""
    mouth: Spot | None = None
    eject: Eject | None = None
    rests: Spot | None = None     # a mechanical one's ball, kept on the table here
    is_auto_launch: bool = False  # a shooter lane its coil launches: ejected, its ball goes


@dataclass
class Setup:
    """What a table's made of, before it's played."""

    length: float = 2.0
    flippers: list[Flipper] = field(default_factory=list[Flipper])
    follows: dict[str, str] = field(default_factory=dict[str, str])   # flipper: the machine's
    devices: dict[str, Device] = field(default_factory=dict[str, Device])
    switches: list[Spot] = field(default_factory=list[Spot])
    tilt_bob: str = ""            # the tilt_warning switch, that a nudge too many makes active
    plunges: float = PLUNGES
    pace: float = PACE
    keys: dict[str, str] = field(default_factory=lambda: dict(KEYS))
    parts: Parts = field(default_factory=Parts)
    flips: dict[str, str] = field(default_factory=dict[str, str])  # a flip key's: its switch


def setup(section: dict[str, Any], layout: dict[str, Any], length: float) -> Setup:
    """The table: from its section, the machine's ``layout`` (as the dashboard gets it) and the
    length of its playfield, in widths."""
    placed = _placed(layout, length)
    where = _Where(placed, length)
    devices = {
        d["name"]: _device(d, mapping(section.get("devices")), where)
        for d in layout.get("ball_devices", [])
    }
    flippers = mapping(section.get("flippers"))
    made = parts(section, layout, placed, length)
    return Setup(
        length=length,
        flippers=_flippers(flippers, layout, length),
        follows={name: str(mapping(s).get("follows", name)) for name, s in flippers.items()},
        devices=devices,
        switches=_switches(mapping(section.get("switches")), placed, made,
                           _on(layout, section, devices, made)),
        tilt_bob=_tagged(layout, "tilt_warning"),
        plunges=float(mapping(section.get("plunger")).get("speed", PLUNGES)),
        pace=float(section.get("pace", PACE)),
        keys=KEYS | {k: str(v) for k, v in mapping(section.get("keys")).items()},
        parts=made,
        flips=_flips(layout),
    )


def _placed(layout: dict[str, Any], length: float) -> dict[str, tuple[float, float]]:
    playfield = mapping(mapping(layout.get("positions")).get("playfield"))
    return {name: _at(xy, length) for name, xy in playfield.items()}


def _at(xy: Any, length: float) -> tuple[float, float]:
    """A place in the config (fractions of the playfield) on the table (widths)."""
    return float(xy[0]), float(xy[1]) * length


def _flippers(section: dict[str, Any], layout: dict[str, Any], length: float) -> list[Flipper]:
    switches = {f["name"]: f["switch"] for f in layout.get("flippers", [])}
    flippers: list[Flipper] = []
    for name, settings in section.items():
        settings = mapping(settings)
        follows = str(settings.get("follows", name))
        if follows not in switches:
            raise ConfigError(f"dashboard: table: flippers: {name}: no flipper {follows!r}")
        flippers.append(Flipper(name, _shape(settings, length), switches[follows]))
    return flippers


def _shape(settings: dict[str, Any], length: float) -> FlipperShape:
    if "pivot" not in settings:
        raise ConfigError("dashboard: table: flippers: each needs a pivot: [x, y]")
    usual = FlipperShape((0.0, 0.0))
    return FlipperShape(
        _at(settings["pivot"], length),
        float(settings.get("length", usual.length)),
        float(settings.get("base", usual.base)),
        float(settings.get("tip", usual.tip)),
        float(settings.get("rest", usual.rest)),
        float(settings.get("up", usual.up)),
        str(settings.get("level", PLAYFIELD)),
    )


@dataclass(frozen=True)
class _Where:
    """What a device's places come from: what's placed, and the table's length."""

    placed: dict[str, tuple[float, float]]
    length: float

    def of(self, given: Any, default: str) -> tuple[float, float] | None:
        return _at(given, self.length) if given is not None else self.placed.get(default)


def _device(device: dict[str, Any], section: dict[str, Any], where: _Where) -> Device:
    name, settings = device["name"], mapping(section.get(device["name"]))
    switches, entrance = tuple(device.get("switches", ())), str(device.get("entrance") or "")
    base = Device(name, switches, entrance)
    xy = where.of(settings.get("mouth"), switches[0] if switches else entrance)
    if xy is None:
        return base

    mouth = Spot(name, *xy, float(settings.get("radius", MOUTH)), _level(settings))
    if device.get("is_mechanical_eject") and switches:
        return replace(base, rests=replace(mouth, name=switches[0]),
                       is_auto_launch=_is_auto_launch(device, settings))
    return replace(base, mouth=mouth, eject=_eject(device, settings, where, mouth))


def _is_auto_launch(device: dict[str, Any], settings: dict[str, Any]) -> bool:
    """Whether a shooter lane's ball goes by itself once the game ejects it: as the section says,
    or if the lane has a coil to launch it (an auto-kicker); without, only the plunger shoots."""
    return bool(settings.get("is_auto_launch", bool(device.get("eject_coil"))))


def _level(settings: dict[str, Any]) -> str:
    return str(settings.get("level", PLAYFIELD))


def _eject(device: dict[str, Any], settings: dict[str, Any], where: _Where,
           mouth: Spot) -> Eject | None:
    if "playfield" not in device.get("eject_targets", ()):
        return None
    eject = mapping(settings.get("eject"))
    return Eject(
        where.of(eject.get("at"), "") or (mouth.x, mouth.y),
        float(eject.get("angle", EJECTS[0])),
        float(eject.get("speed", EJECTS[1])),
    )


def _switches(
    section: dict[str, Any],
    placed: dict[str, tuple[float, float]],
    made: Parts,
    on: set[str],
) -> list[Spot]:
    """The switches placed on the playfield that a ball hits (those ``on``): a rubber's only
    with the ball against it."""
    spots: list[Spot] = []
    for name in (name for name in placed if name in on):
        is_rubber = name in made.kicks
        reach = float(mapping(section.get(name)).get("radius", RUBBER if is_rubber else SPOT))
        level = str(mapping(section.get(name)).get("level", PLAYFIELD))
        spots.append(Spot(name, *placed[name], reach, level, is_rubber))
    return spots


def _on(layout: dict[str, Any], section: dict[str, Any], devices: dict[str, Device],
        made: Parts) -> set[str]:
    """The machine's switches a ball hits by rolling over: all but those ``_off`` says, those
    the section says aren't on the table, and the drop targets' (a bank's, both its switches)."""
    known = {str(mapping(s).get("name")) for s in layout.get("switches", [])}
    switches = mapping(section.get("switches"))
    not_on = {name for name, settings in switches.items() if settings is False}
    targets = {target.name for target in made.targets} | {b.all_down for b in made.banks.values()}
    return known - _off(layout, devices) - not_on - targets


def _off(layout: dict[str, Any], devices: dict[str, Device]) -> set[str]:
    """Switches a ball never hits on the table: buttons, tilts, coins; and the devices', which
    their mouths stand for."""
    switches = [mapping(s) for s in layout.get("switches", [])]
    off = {str(s.get("name")) for s in switches if OFF_TABLE & set(s.get("tags", ()))}
    off |= {str(mapping(f).get("switch")) for f in layout.get("flippers", [])}
    return off | {s for d in devices.values() for s in (*d.switches, d.entrance) if s}


def _flips(layout: dict[str, Any]) -> dict[str, str]:
    """The flipper buttons the table gives keys to (left and right shift): those tagged
    ``left_flipper`` and ``right_flipper`` that the game's ``keyboard:`` gives none."""
    keyed = {str(mapping(key).get("switch")) for key in mapping(layout.get("keyboard")).values()}
    tagged = {flip: _tagged(layout, tag) for flip, tag in FLIPS.items()}
    return {flip: name for flip, name in tagged.items() if name and name not in keyed}


def _tagged(layout: dict[str, Any], tag: str) -> str:
    switches = [mapping(s) for s in layout.get("switches", [])]
    return next((str(s.get("name")) for s in switches if tag in s.get("tags", ())), "")


def vukerys_own(layout: dict[str, Any]) -> dict[str, Any]:
    """The ``table:`` section for vukery's own playfield picture: its two flippers, drawn on it,
    following the machine's first two (left by name, or the first), and the drain between them,
    for the device tagged ``drain``, which puts a ball out up the right side if it ejects to the
    playfield."""
    flippers: dict[str, Any] = {}
    for index, flipper in enumerate(layout.get("flippers", [])[:2]):
        name = str(mapping(flipper).get("name"))
        is_left = "left" in name or ("right" not in name and index == 0)
        flippers[name] = VUKERYS_LEFT if is_left else VUKERYS_RIGHT
    drains = [mapping(d) for d in layout.get("ball_devices", [])
              if "drain" in mapping(d).get("tags", ())]
    return {"flippers": flippers, "devices": {str(d["name"]): VUKERYS_DRAIN for d in drains}}
