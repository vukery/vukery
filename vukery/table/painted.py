"""Switches painted in a level's map: a ball against one (or, a rollover, over one) hits the
switch placed nearest that patch of paint.

- **Blue** (0, 0, 255): a rubber, the face of a slingshot or a pop bumper that kicks. Its patch
  belongs to the nearest autofire coil's switch, and a ball against it is kicked off it while
  the game has the coil on. A ball against a slingshot's black sides hits nothing.
- **Yellow** (255, 255, 0): a target, a stand-up target as wide and at whatever angle it's
  painted. Its patch belongs to the nearest other switch; a ball bounces off it as off any wall.
- **Magenta** (255, 0, 255): a drop target, as wide and at whatever angle it's painted: a wall
  while it's up, floor once it's down. Its patch belongs to the drop target whose switch is
  placed nearest, which a ball knocks down and its coils raise and drop.
- **Cyan** (0, 255, 255): a rollover, floor that a ball rolling over hits the nearest other
  switch: a lane's, an inlane's, a star rollover's.
- **Green alone** (0, 255, 0), with no red beside it (green beside red is a one-way gate): a
  spinner, painted as its blade lies across the lane. A ball going through spins the nearest
  other switch's, as fast as it crosses the blade, its switch going active once a spin as it
  slows to a stop.

**Navy** (0, 0, 128) is a rubber that doesn't kick: a wall or a post with a rubber on it. It's a wall, but a ball comes off it, and off blue, livelier than off black.

A rubber switch with no blue painted for it is hit, as before, by a ball against any wall
within its ``radius``.
"""

import math
from collections.abc import Iterable

from PIL import Image

from vukery.table.ball import Ball
from vukery.table.gate import BRIGHT, DIM, Pixel, as_rgb, colour, long_way, patches, rgb_pixels

PAINTS = {                    # which channels are bright (the rest dark): the paint
    (False, False, True): "blue", (True, True, False): "yellow", (True, False, True): "magenta",
    (False, True, True): "cyan",
}
SPINNER = "spinner"           # green alone: a spinner's blade
WALLS = frozenset({"blue", "yellow"})   # the paints that are walls: the rest roll
FEEL = 1.5                    # pixels into the wall a ball's touch is looked for

Painted = dict[Pixel, str]    # each painted pixel, and the switch a ball on it hits
Patches = dict[str, list[list[Pixel]]]   # each paint's name: each patch of that paint


def paint(red: int, green: int, blue: int) -> str:
    """The paint of a painted switch's pixel (``"blue"``, ``"yellow"``…), else ``""``."""
    channels = (red, green, blue)
    if any(DIM <= channel < BRIGHT for channel in channels):
        return ""                     # in between: a soft edge, or another colour
    return PAINTS.get((red >= BRIGHT, green >= BRIGHT, blue >= BRIGHT), "")


def is_rubber(red: int, green: int, blue: int) -> bool:
    """Is it a rubber's pixel: navy, or blue (one that kicks)?"""
    return red < DIM and green < DIM and blue >= DIM


def rubbers(image: Image.Image) -> frozenset[Pixel]:
    """Each rubber pixel in a map, navy or blue."""
    rgb = as_rgb(image)
    width = rgb.width
    return frozenset(
        (index % width, index // width)
        for index, pixel in enumerate(rgb_pixels(rgb)) if is_rubber(*pixel)
    )


def found(image: Image.Image) -> Patches:
    """Each patch of each paint in a map, a pixel to ``1 / image.width`` widths."""
    rgb = as_rgb(image)
    width = rgb.width
    pixels = {
        (index % width, index // width): name
        for index, pixel in enumerate(rgb_pixels(rgb))
        if (name := paint(*pixel))
    }
    painted = {
        name: list(patches({p: n for p, n in pixels.items() if n == name}))
        for name in PAINTS.values()
    }
    return {**painted, SPINNER: _spinners(rgb)}


def _spinners(rgb: Image.Image) -> list[list[Pixel]]:
    """Each patch of green with no red beside it (with, it's a gate)."""
    width = rgb.width
    coloured = {
        (index % width, index // width): name
        for index, pixel in enumerate(rgb_pixels(rgb))
        if (name := colour(*pixel))
    }
    return [patch for patch in patches(coloured) if all(coloured[p] == "green" for p in patch)]


def owners(found: Iterable[list[Pixel]], spots: dict[str, tuple[float, float]],
           size: tuple[int, int]) -> Painted:
    """Each patch, the switch placed nearest it (``spots``: where each one is, in widths);
    ``size``: the map's, in pixels."""
    width, height = size
    owned: Painted = {}
    for patch in found:
        if not spots:
            break
        cx = sum(c for c, _ in patch) / len(patch) / width
        cy = (height - sum(r for _, r in patch) / len(patch)) / width
        nearest = min(spots, key=lambda name: math.dist(spots[name], (cx, cy)))
        owned.update(dict.fromkeys(patch, nearest))
    return owned


def touched(owned: Painted, ball: Ball, distance: float, size: tuple[int, int]) -> str | None:
    """The switch of the painted wall ``ball`` is against, if it is: ``distance`` from it."""
    if not owned or ball.against is None:
        return None
    near = behind(ball, ball.against, distance, size)
    return next((owned[pixel] for pixel in near if pixel in owned), None)


def behind(ball: Ball, against: tuple[float, float], distance: float,
           size: tuple[int, int]) -> list[Pixel]:
    """The pixels just inside the wall ``ball`` is against, ``distance`` from it, facing
    ``against``."""
    width, height = size
    into = distance + FEEL / width
    x, y = ball.x - against[0] * into, ball.y - against[1] * into
    column, row = math.floor(x * width), math.floor(height - y * width)
    return [(column + dc, row + dr) for dc in (-1, 0, 1) for dr in (-1, 0, 1)]


def over(owned: Painted, ball: Ball, size: tuple[int, int]) -> str | None:
    """The switch of the rollover ``ball`` is over, if it is."""
    if not owned:
        return None
    width, height = size
    column, row = math.floor(ball.x * width), math.floor(height - ball.y * width)
    near = ((column + dc, row + dr) for dc in (-1, 0, 1) for dr in (-1, 0, 1))
    return next((owned[pixel] for pixel in near if pixel in owned), None)


def shape(patch: list[Pixel], size: tuple[int, int]) -> tuple[float, float, float, float]:
    """A painted drop target's middle (x, y), the way its face looks (degrees) and how wide it
    is, in widths: across the patch's long way."""
    width, height = size
    points = [((c + 0.5) / width, (height - r - 0.5) / width) for c, r in patch]
    mx, my = (sum(p[i] for p in points) / len(points) for i in (0, 1))
    along = long_way(points, (mx, my))
    reach = [(x - mx) * math.cos(along) + (y - my) * math.sin(along) for x, y in points]
    return mx, my, math.degrees(along) + 90, max(reach) - min(reach) + 1 / width


def front(patch: list[Pixel], size: tuple[int, int], middle: tuple[float, float],
          angle: float) -> float:
    """How far a patch's front reaches from its ``middle``, the way ``angle`` (degrees) looks,
    in widths."""
    width, height = size
    nx, ny = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    return max(((c + 0.5) / width - middle[0]) * nx + ((height - r - 0.5) / width - middle[1]) * ny
               for c, r in patch)
