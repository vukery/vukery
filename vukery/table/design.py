"""A table's design, ``assets/table/design.yaml``: its parts, from which ``vuk out`` draws each
level's map (:mod:`vukery.table.maps`). vukery-sim edits it; it can be written by hand too.

Places are ``[x, y]``, fractions of the playfield from its bottom left, as the dashboard's
are. Sizes are in playfield widths, and angles in degrees counterclockwise from pointing right.
Each part is on the playfield unless it says ``level:``; a ramp is on the level it's named for
unless it says. Each section is a mapping of names to parts: a switch's part is named for its
switch (``s_pop_left``), a gate a coil opens for its coil.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any, cast

import yaml

from vukery.core.errors import ConfigError
from vukery.core.yaml_values import mapping, parse_yaml, yes_or_no
from vukery.table.config import PLAYFIELD

FORMAT = 1                    # the design's format: design: 1
BOXES = {                     # the parts drawn as a box: their width and depth if not given
    "drop_targets": (0.05, 0.012), "targets": (0.05, 0.012), "rollovers": (0.024, 0.048),
    "spinners": (0.08, 0.012),
}
POP = 0.04                    # a pop bumper's radius
POST = 0.0185                 # a post's radius: ¾" across, on a 20¼" playfield
GATE = 0.01                   # a gate's thickness (one-way: of each colour)
RAMP = 0.11                   # a ramp's width
FACING = 270.0                # a box's front looks down the table, at the flippers
# each kind of part, and the settings it takes
SETTINGS = {
    "walls": {"points", "width", "rubber", "level"},
    "posts": {"at", "radius", "rubber", "level"},
    "slingshots": {"points", "posts", "level"},
    "pops": {"at", "radius", "level"},
    **{kind: {"at", "width", "depth", "angle", "level"} for kind in BOXES},
    "gates": {"ends", "way", "thickness", "level"},
    "ramps": {"points", "width", "level"},
}
SECTIONS = frozenset({"design", "outline", *SETTINGS})
OUTLINE = frozenset({"edge", "arch"})

Point = tuple[float, float]


@dataclass(frozen=True)
class Outline:
    """The playfield's outer wall, ``edge`` thick, its top corners rounded to ``arch``."""

    edge: float
    arch: float


@dataclass(frozen=True)
class Polygon:
    """A wall, or a slingshot (whose kicking face runs from its first point to its last). A
    slingshot that gives ``posts``, their radius, has its points at its posts' middles, and its
    rubber wrapped round them (see :mod:`vukery.table.rubber`)."""

    points: tuple[Point, ...]
    posts: float | None = None


@dataclass(frozen=True)
class Box:
    """A target, drop target, rollover or spinner: ``width`` across its front, ``depth`` front
    to back, its front looking ``angle``."""

    at: Point
    width: float
    depth: float
    angle: float

    @property
    def is_square_on(self) -> bool:
        """Is it square to the table (its angle a multiple of 90)?"""
        return self.angle % 90 == 0

    def corners(self) -> tuple[Point, ...]:
        """Its four corners, as places."""
        front, side = _way(self.angle), _way(self.angle + 90)
        x, y = self.at[0], self.at[1] * 2              # in widths: the table is 2 long
        signs = ((1, 1), (1, -1), (-1, -1), (-1, 1))
        return tuple(
            (
                x + (f * front[0] * self.depth + s * side[0] * self.width) / 2,
                (y + (f * front[1] * self.depth + s * side[1] * self.width) / 2) / 2,
            )
            for f, s in signs
        )


@dataclass(frozen=True)
class Disc:
    """A pop bumper, or a post."""

    at: Point
    radius: float


@dataclass(frozen=True)
class Line:
    """A gate across an opening, ``thickness`` thick: one way, a ball coming through going
    ``way`` (degrees), or shut both ways (``way`` None) until a coil opens it."""

    ends: tuple[Point, Point]
    thickness: float
    way: float | None


@dataclass(frozen=True)
class Strip:
    """A ramp: floor ``width`` wide along ``points``, on its own level. Or a rail: a wall that
    gives ``width``, that wide along its points."""

    points: tuple[Point, ...]
    width: float


Shape = Polygon | Box | Disc | Line | Strip


@dataclass(frozen=True)
class Part:
    """One part of the table: its name, its kind (its section's name), its level and shape; and
    whether it's rubber (a wall or a post that says ``rubber: yes``), bouncier than bare."""

    name: str
    kind: str
    level: str
    shape: Shape
    is_rubber: bool = False


@dataclass(frozen=True)
class Design:
    """A table's design: its outline, and its parts."""

    outline: Outline | None
    parts: tuple[Part, ...]

    @property
    def levels(self) -> tuple[str, ...]:
        """Its levels, from the bottom up: the playfield, then the others, as they're named."""
        named = dict.fromkeys(part.level for part in self.parts if part.level != PLAYFIELD)
        return (PLAYFIELD, *named)


def read(path: Path) -> Design:
    """The design in the file at ``path``: or a ConfigError saying what's wrong with it."""
    return checked(parse_yaml(path.read_text()), path.name)


def written(design: Design, heading: str = "") -> str:
    """A design as its file: ``heading`` as a comment at the top, then a line for each part,
    in a section for each kind. Places and sizes are rounded to 4 places (a tenth of a
    millimetre)."""
    lines = [f"# {line}" for line in heading.splitlines()]
    lines.append(f"design: {FORMAT}")
    if design.outline:
        outline = {"edge": design.outline.edge, "arch": design.outline.arch}
        lines.append(f"outline: {_flow(outline)}")
    for kind in SETTINGS:
        parts = [part for part in design.parts if part.kind == kind]
        lines += [f"{kind}:"] * bool(parts)
        lines += [f"  {part.name}: {_flow(_settings(part))}" for part in parts]
    return "\n".join(lines) + "\n"


def _settings(part: Part) -> dict[str, Any]:
    """A part's settings, as its file gives them: its shape's, named as its fields are (a gate
    with no way leaves it out), and its level only when it isn't where its kind goes without
    one."""
    on = part.name if part.kind == "ramps" else PLAYFIELD
    shaped = {field.name: getattr(part.shape, field.name) for field in fields(part.shape)}
    level = {} if part.level == on else {"level": part.level}
    rubber = {"rubber": True} if part.is_rubber else {}
    settings = {**shaped, **rubber, **level}
    return {name: value for name, value in settings.items() if value is not None}


def _flow(settings: dict[str, Any]) -> str:
    """Settings on one line, ``{at: [0.33, 0.69], radius: 0.04}``."""
    rounded = {name: _rounded(value) for name, value in settings.items()}
    return yaml.safe_dump(rounded, default_flow_style=True, sort_keys=False, width=10_000).strip()


def _rounded(value: Any) -> Any:
    match value:
        case float():
            return round(value, 4) + 0.0         # + 0.0: never -0.0
        case tuple() | list():
            return [_rounded(item) for item in cast(list[Any], value)]
        case _:
            return value


def checked(data: Any, where: str = "design") -> Design:
    """A design from its YAML, every setting known and each value its kind."""
    section = mapping(data, where)
    if unknown := sorted(set(section) - SECTIONS):
        raise ConfigError(f"{where}: not a section of a design: {', '.join(unknown)}")
    if section.get("design") != FORMAT:
        raise ConfigError(f"{where}: design: {FORMAT} (the format it's written in) is needed")
    parts = [
        _part(kind, str(name), mapping(settings, f"{where}: {kind}: {name}"), where)
        for kind in SETTINGS
        for name, settings in mapping(section.get(kind), f"{where}: {kind}").items()
    ]
    return Design(_outline(section.get("outline"), where), tuple(parts))


def _outline(value: Any, where: str) -> Outline | None:
    if value is None:
        return None
    settings = mapping(value, f"{where}: outline")
    if unknown := sorted(set(settings) - OUTLINE):
        raise ConfigError(f"{where}: outline: not supported: {', '.join(unknown)}")
    return Outline(
        _size(settings.get("edge", 0.02), f"{where}: outline: edge"),
        _size(settings.get("arch", 0.0), f"{where}: outline: arch", can_be_nothing=True),
    )


def _part(kind: str, name: str, settings: dict[str, Any], where: str) -> Part:
    where = f"{where}: {kind}: {name}"
    if unknown := sorted(set(settings) - SETTINGS[kind]):
        raise ConfigError(f"{where}: not supported: {', '.join(unknown)}")
    on = name if kind == "ramps" else PLAYFIELD
    level, shape = str(settings.get("level", on)), _shape(kind, settings, where)
    return Part(name, kind, level, shape, yes_or_no(settings.get("rubber", False), where))


def _shape(kind: str, settings: dict[str, Any], where: str) -> Shape:
    return SHAPES.get(kind, _box)(kind, settings, where)


def _polygon(kind: str, settings: dict[str, Any], where: str) -> Polygon:
    """A wall, or a slingshot: round its posts, if it gives them."""
    posts = settings.get("posts")
    radius = None if posts is None else _size(posts, f"{where}: posts")
    return Polygon(_points(settings.get("points"), where, least=3), radius)


def _wall(kind: str, settings: dict[str, Any], where: str) -> Polygon | Strip:
    """A wall: the outline its points make; or, giving ``width``, a rail that wide along them."""
    if "width" not in settings:
        return _polygon(kind, settings, where)
    width = _size(settings["width"], f"{where}: width")
    return Strip(_points(settings.get("points"), where, least=2), width)


def _disc(kind: str, settings: dict[str, Any], where: str) -> Disc:
    """A pop bumper, or a post."""
    radius = settings.get("radius", POST if kind == "posts" else POP)
    return Disc(_at(settings, where), _size(radius, f"{where}: radius"))


def _strip(kind: str, settings: dict[str, Any], where: str) -> Strip:
    """A ramp."""
    width = _size(settings.get("width", RAMP), f"{where}: width")
    return Strip(_points(settings.get("points"), where, least=2), width)


def _box(kind: str, settings: dict[str, Any], where: str) -> Box:
    width, depth = BOXES[kind]
    return Box(
        _at(settings, where),
        _size(settings.get("width", width), f"{where}: width"),
        _size(settings.get("depth", depth), f"{where}: depth"),
        _angle(settings.get("angle", FACING), f"{where}: angle"),
    )


def _gate(kind: str, settings: dict[str, Any], where: str) -> Line:
    first, second = _points(settings.get("ends"), f"{where}: ends", least=2, most=2)
    way = settings.get("way")
    return Line(
        (first, second),
        _size(settings.get("thickness", GATE), f"{where}: thickness"),
        None if way is None else _angle(way, f"{where}: way"),
    )


def _at(settings: dict[str, Any], where: str) -> Point:
    if "at" not in settings:
        raise ConfigError(f"{where}: needs at: [x, y], where it is")
    return _point(settings["at"], f"{where}: at")


def _points(value: Any, where: str, least: int, most: int | None = None) -> tuple[Point, ...]:
    found = cast(list[Any], value) if isinstance(value, list) else []
    if not least <= len(found) <= (most or max(least, len(found))):
        many = f"{least}" if most == least else f"{least} or more"
        raise ConfigError(f"{where}: needs points: a list of {many} places, [x, y]")
    return tuple(_point(point, where) for point in found)


def _point(value: Any, where: str) -> Point:
    match value:
        case [int() | float() as x, int() | float() as y] if 0 <= x <= 1 and 0 <= y <= 1:
            return float(x), float(y)
        case _:
            raise ConfigError(f"{where}: {value!r} isn't a place: [x, y], each 0 to 1")


def _size(value: Any, where: str, can_be_nothing: bool = False) -> float:
    match value:
        case int() | float() if value > 0 or (can_be_nothing and value == 0):
            return float(value)
        case _:
            raise ConfigError(f"{where}: {value!r} isn't a size: playfield widths, more than 0")


def _angle(value: Any, where: str) -> float:
    match value:
        case int() | float():
            return float(value)
        case _:
            raise ConfigError(f"{where}: {value!r} isn't an angle, in degrees")


SHAPES: dict[str, Callable[[str, dict[str, Any], str], Shape]] = {
    "walls": _wall, "slingshots": _polygon, "pops": _disc, "posts": _disc, "gates": _gate,
    "ramps": _strip,
}


def _way(degrees: float) -> Point:
    """A unit step ``degrees`` round from pointing right: exact when square to the table."""
    square = {0: (1.0, 0.0), 90: (0.0, 1.0), 180: (-1.0, 0.0), 270: (0.0, -1.0)}
    if degrees % 90 == 0:
        return square[int(degrees % 360)]
    turned = math.radians(degrees)
    return math.cos(turned), math.sin(turned)
