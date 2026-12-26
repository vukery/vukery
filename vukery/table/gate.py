"""Gates, painted in a level's map. A stripe of green beside red is a one-way gate: a ball
crosses it from the green side to the red side, and is turned back going the other way. A stripe
of red alone is shut both ways.

The stripe rolls, as white does; each patch of it is a gate along it. A gate the game opens with
a coil (``wired``) lets balls through both ways while the coil's on.
"""

import math
from collections.abc import Iterator
from dataclasses import dataclass, replace

from PIL import Image

from vukery.table.ball import RADIUS, Ball, bounce, off_line

THICK = 0.004                 # widths: half a gate's thickness
GATES = 0.4                   # how bouncy a gate is, turning a ball back
LEAST = 4                     # pixels of each colour a patch needs: fewer are a stray dab
BRIGHT, DIM = 150, 100        # a gate's colour: one channel at least this, the others under

Pixel = tuple[int, int]       # column, row


@dataclass(frozen=True)
class Gate:
    """Lets a ball through going within 90 degrees of ``heading``; a wall to one coming back.
    ``ends`` are in widths, from the bottom left."""

    ends: tuple[tuple[float, float], tuple[float, float]]
    heading: float | None         # None: red alone, shut both ways
    coil: str = ""                # the coil that opens it, if the game opens it

    @property
    def middle(self) -> tuple[float, float]:
        (x1, y1), (x2, y2) = self.ends
        return (x1 + x2) / 2, (y1 + y2) / 2

    def stop(self, ball: Ball) -> None:
        """A ball against it from its far side, coming back (either side, if it's shut both
        ways): off it."""
        heading = math.radians(self.heading or 0.0)
        way = (math.cos(heading), math.sin(heading))
        (nx, ny), apart = off_line(ball, *self.ends, way)
        is_beyond = self.heading is None or nx * way[0] + ny * way[1] > 0
        if apart >= RADIUS + THICK or not is_beyond or ball.vx * nx + ball.vy * ny >= 0:
            return
        ball.push((nx, ny), RADIUS + THICK - apart)
        bounce(ball, (nx, ny), GATES)


def colour(red: int, green: int, blue: int) -> str:
    """``"green"`` or ``"red"`` for a gate's pixel, else ``""``."""
    if green >= BRIGHT and red < DIM and blue < DIM:
        return "green"
    return "red" if red >= BRIGHT and green < DIM and blue < DIM else ""


def as_rgb(image: Image.Image) -> Image.Image:
    """A map in RGB (through RGBA: a palette's see-through colour, too)."""
    return image if image.mode == "RGB" else image.convert("RGBA").convert("RGB")


def rgb_pixels(image: Image.Image) -> Iterator[tuple[int, int, int]]:
    """An RGB image's pixels, a row at a time from its top left."""
    data = image.tobytes()
    return zip(data[0::3], data[1::3], data[2::3], strict=True)


def gates(image: Image.Image) -> list[Gate]:
    """The gates painted in a map, sized a pixel to ``1 / image.width`` widths."""
    rgb = as_rgb(image)
    width, height = rgb.size
    painted = {
        (index % width, index // width): name
        for index, pixel in enumerate(rgb_pixels(rgb))
        if (name := colour(*pixel))
    }
    return [gate for patch in patches(painted) if (gate := _gate(patch, painted, width, height))]


def patches(painted: dict[Pixel, str]) -> Iterator[list[Pixel]]:
    """Each touching run of painted pixels."""
    left = set(painted)
    while left:
        patch: list[Pixel] = []
        edge = [left.pop()]
        while edge:
            patch.append(edge.pop())
            near = _around(patch[-1]) & left
            edge += list(near)
            left -= near
        yield patch


def _around(pixel: Pixel) -> set[Pixel]:
    column, row = pixel
    return {(column + dc, row + dr) for dc in (-1, 0, 1) for dr in (-1, 0, 1)}


def _gate(patch: list[Pixel], painted: dict[Pixel, str], width: int, height: int) -> Gate | None:
    """A patch's gate, from its green half to its red: across the way between them."""
    def at(pixel: Pixel) -> tuple[float, float]:
        return (pixel[0] + 0.5) / width, (height - pixel[1] - 0.5) / width

    halves = {name: [at(p) for p in patch if painted[p] == name] for name in ("green", "red")}
    points = [at(p) for p in patch]
    if len(halves["red"]) >= LEAST and not halves["green"]:      # red alone: shut both ways
        return _shut(points)
    if min(len(half) for half in halves.values()) < LEAST:
        return None
    (gx, gy), (rx, ry) = (_middle(halves[name]) for name in ("green", "red"))
    heading = math.atan2(ry - gy, rx - gx)
    return Gate(_ends(((gx + rx) / 2, (gy + ry) / 2), heading, points), math.degrees(heading))


def _shut(points: list[tuple[float, float]]) -> Gate:
    """A gate of red alone: across the way its patch is longest."""
    middle = _middle(points)
    return Gate(_ends(middle, long_way(points, middle) + math.pi / 2, points), None)


def long_way(points: list[tuple[float, float]], middle: tuple[float, float]) -> float:
    """The way (radians) a patch of ``points`` is longest, through its ``middle``."""
    mx, my = middle
    sxx = sum((x - mx) ** 2 for x, _ in points)
    syy = sum((y - my) ** 2 for _, y in points)
    sxy = sum((x - mx) * (y - my) for x, y in points)
    return 0.5 * math.atan2(2 * sxy, sxx - syy)


def wired(gates: tuple[Gate, ...], spots: dict[str, tuple[float, float]]) -> tuple[Gate, ...]:
    """``gates``, each coil's the one nearest its spot (``spots``: where each is, in widths);
    the rest opened by none."""
    nearest = {coil: min(gates, key=lambda g: math.dist(g.middle, at))
               for coil, at in spots.items() if gates}
    coils = {id(gate): coil for coil, gate in nearest.items()}
    return tuple(replace(gate, coil=coils.get(id(gate), "")) for gate in gates)


def _ends(middle: tuple[float, float], heading: float,
          points: list[tuple[float, float]]) -> tuple[tuple[float, float], tuple[float, float]]:
    """A gate's ends: through ``middle``, across ``heading``, as far as its patch reaches."""
    across = (-math.sin(heading), math.cos(heading))
    reach = [(x - middle[0]) * across[0] + (y - middle[1]) * across[1] for x, y in points]
    low, high = min(reach), max(reach)
    return ((middle[0] + low * across[0], middle[1] + low * across[1]),
            (middle[0] + high * across[0], middle[1] + high * across[1]))


def _middle(points: list[tuple[float, float]]) -> tuple[float, float]:
    return sum(x for x, _ in points) / len(points), sum(y for _, y in points) / len(points)
