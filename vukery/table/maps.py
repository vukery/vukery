"""Each level's map, drawn from a table's design (:mod:`vukery.table.design`), in the paints
the table reads (:mod:`vukery.table.painted`): white rolls, black is a wall and navy a rubber
one (a wall or a post that's rubber); blue kicks,
yellow is a target, magenta a drop target, cyan a rollover, green alone a spinner, green beside
red a one-way gate and red alone a gate shut both ways.

The playfield is floor, inside its outline, with walls on it; a level up is wall, with its
ramps' floor on it. The walls go down first, then what's painted on them, so paint is never
covered.
"""

import math

from PIL import Image, ImageDraw

from vukery.table.config import PLAYFIELD
from vukery.table.design import Box, Design, Disc, Line, Outline, Part, Point, Polygon, Strip
from vukery.table.field import ACROSS
from vukery.table.rubber import face, outline

BLACK, WHITE, NAVY = (0, 0, 0), (255, 255, 255), (0, 0, 128)
PAINTS = {
    "slingshots": (0, 0, 255), "pops": (0, 0, 255), "targets": (255, 255, 0),
    "drop_targets": (255, 0, 255), "rollovers": (0, 255, 255), "spinners": (0, 255, 0),
}
GREEN, RED = (0, 255, 0), (255, 0, 0)
FACE = 0.01                   # widths: a slingshot's kicking face, painted along its wall

Colour = tuple[int, int, int]


def maps(design: Design, across: int = ACROSS) -> dict[str, Image.Image]:
    """Each level's map, ``across`` pixels wide and twice as long, by its level's name."""
    return {level: _map(design, level, across) for level in design.levels}


def _map(design: Design, level: str, across: int) -> Image.Image:
    image, pen = _ground(design, level, across)
    parts = [part for part in design.parts if part.level == level]
    for part in parts:
        _under(pen, part)
    for part in parts:
        _painted(pen, part)
    return image


def _ground(design: Design, level: str, across: int) -> tuple[Image.Image, _Pen]:
    """A level's map before its parts: the playfield floor in its outline, a level up wall."""
    is_playfield = level == PLAYFIELD
    image = Image.new("RGB", (across, 2 * across), WHITE if is_playfield else BLACK)
    pen = _Pen(ImageDraw.Draw(image), across)
    if is_playfield and design.outline:
        pen.outline(design.outline)
    return image, pen


def _under(pen: _Pen, part: Part) -> None:
    """A wall, a slingshot or a post: black, or navy if it's rubber; or a ramp's floor."""
    wall = NAVY if part.is_rubber else BLACK
    match part.shape:
        case Polygon() as shape:
            pen.polygon(outline(shape), wall)              # a slingshot's, round its posts
        case Strip(points, width):                         # a ramp's floor, or a rail
            pen.strip(points, width, WHITE if part.kind == "ramps" else wall)
        case Disc(at, radius) if part.kind == "posts":
            pen.disc(at, radius, wall)
        case _:
            pass


def _painted(pen: _Pen, part: Part) -> None:
    """What's painted on the walls: a slingshot's face, a pop, a box, a gate."""
    paint = PAINTS.get(part.kind, RED)
    match part.shape:
        case Polygon() as sling if part.kind == "slingshots":   # its face: first post to last
            pen.line(face(sling), FACE, paint)
        case Disc() | Box() as patch if part.kind in PAINTS:
            pen.patch(patch, paint)
        case Line() as gate:
            _gate(pen, gate)
        case _:
            pass


def _gate(pen: _Pen, gate: Line) -> None:
    """Red alone across the opening, shut both ways; or one way, green on the side a ball
    comes from and red on the side it goes to."""
    if gate.way is None:
        pen.line(gate.ends, gate.thickness, RED)
        return
    (x1, y1), (x2, y2) = gate.ends
    left = (-(y2 - y1) * 2, x2 - x1)                 # in widths: the table is 2 long
    goes_left = _toward(gate.way, left) > 0
    for colour, side in ((GREEN, -1 if goes_left else 1), (RED, 1 if goes_left else -1)):
        pen.polygon(_side(gate, left, side), colour)


def _side(gate: Line, left: Point, side: int) -> tuple[Point, ...]:
    """One half of a one-way gate: from its ends, ``thickness`` to its right (``side`` -1) or
    its left (1)."""
    (x1, y1), (x2, y2) = gate.ends
    size = (left[0] ** 2 + left[1] ** 2) ** 0.5
    step = gate.thickness * side
    nx, ny = left[0] / size * step, left[1] / size * step / 2
    return ((x1, y1), (x2, y2), (x2 + nx, y2 + ny), (x1 + nx, y1 + ny))


def _toward(degrees: float, way: Point) -> float:
    """How much going ``degrees`` goes ``way``: more than 0, toward it."""
    turned = math.radians(degrees)
    return math.cos(turned) * way[0] + math.sin(turned) * way[1]


class _Pen:
    """Draws places, sizes in widths, on a map ``across`` pixels wide."""

    def __init__(self, draw: ImageDraw.ImageDraw, across: int):
        self.draw, self.across = draw, across

    def pixel(self, point: Point) -> Point:
        x, y = point
        return x * self.across, (1 - y) * 2 * self.across

    def polygon(self, points: tuple[Point, ...], colour: Colour) -> None:
        self.draw.polygon([self.pixel(point) for point in points], fill=colour)

    def line(self, ends: tuple[Point, ...], thickness: float, colour: Colour) -> None:
        width = max(1, round(thickness * self.across))
        self.draw.line([self.pixel(end) for end in ends], fill=colour, width=width)

    def strip(self, points: tuple[Point, ...], width: float, colour: Colour) -> None:
        pixels = [self.pixel(point) for point in points]
        self.draw.line(pixels, fill=colour, width=round(width * self.across), joint="curve")

    def disc(self, at: Point, radius: float, colour: Colour) -> None:
        (x, y), r = self.pixel(at), radius * self.across
        self.draw.ellipse((x - r, y - r, x + r, y + r), fill=colour)

    def patch(self, shape: Disc | Box, colour: Colour) -> None:
        """A pop's disc, or a box."""
        match shape:
            case Disc(at, radius):
                self.disc(at, radius, colour)
            case Box():
                self.box(shape, colour)

    def box(self, box: Box, colour: Colour) -> None:
        """A box square to the table as a rectangle, its edges crisp; turned, a polygon."""
        if not box.is_square_on:
            self.polygon(box.corners(), colour)
            return
        pixels = [self.pixel(corner) for corner in box.corners()]
        xs, ys = [x for x, _ in pixels], [y for _, y in pixels]
        self.draw.rectangle((min(xs), min(ys), max(xs), max(ys)), fill=colour)

    def outline(self, outline: Outline) -> None:
        """The outer wall all round, and the top's corners rounded, ``arch`` their radius."""
        width, height = self.across, 2 * self.across
        radius, edge = outline.arch * width, outline.edge * width
        for left in (0, width - radius) if radius else ():
            self.draw.rectangle((left, 0, left + radius, radius), fill=BLACK)
            centre = left + radius if left == 0 else left
            self.draw.ellipse((centre - radius, 0, centre + radius, 2 * radius), fill=WHITE)
        for box in ((0, 0, width, edge), (0, 0, edge, height), (width - edge, 0, width, height),
                    (0, height - edge, width, height)):
            self.draw.rectangle(box, fill=BLACK)

