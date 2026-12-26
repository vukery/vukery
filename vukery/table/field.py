"""A level's walls, from its black and white map: white rolls, black is a wall.

The map is turned, once, into how far each pixel is from the nearest wall (negative inside one):
a distance field. A ball asks it how far it is from a wall, and which way the wall faces. Turning
a map takes a few seconds, so ``from_map`` keeps the field in a cache folder, by the map's hash.
Outside the map is wall.
"""

import hashlib
import math
import os
from array import array
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from vukery.table.gate import as_rgb, colour, rgb_pixels
from vukery.table.painted import WALLS, paint

ACROSS = 400                  # pixels a map is worked at, across: about 1.3 mm each
THRESHOLD = 128               # darker is wall
OUTSIDE = -10.0               # pixels: off the map is deep in a wall
DIAGONAL = math.sqrt(2)
VERSION = b"field 6"          # part of the cache's key: change it when the field's sums do
WORKED_OUT: dict[str, Field] = {}   # each map's field, by its cache key: once a process
FEELS = 3                     # pixels either side a wall's way is felt: a ball rides over a
                              # dent in a painted edge smaller than itself
# each pixel looks at the neighbours already passed: (across, down, how far)
FORWARD = ((-1, 0, 1.0), (-1, -1, DIAGONAL), (0, -1, 1.0), (1, -1, DIAGONAL))
BACKWARD = ((1, 0, 1.0), (1, 1, DIAGONAL), (0, 1, 1.0), (-1, 1, DIAGONAL))

Step = tuple[int, int, float]


class Field:
    """Distances to the nearest wall, a pixel each, signed: from the map's top left, a row at a
    time; ``width`` pixels to a playfield width."""

    def __init__(self, width: int, height: int, distances: array[float]):
        self.width, self.height, self.distances = width, height, distances
        self.length = height / width          # the table's length, in widths

    @classmethod
    def from_image(cls, image: Image.Image) -> Field:
        rgb = as_rgb(image)
        # walls told from floor at the map's own size: shrunk, a gate's green and red blend dark
        floor = bytes(0 if _is_wall(pixel) else 255 for pixel in rgb_pixels(rgb))
        mask = sized(Image.frombytes("L", rgb.size, floor))
        walls = [value < THRESHOLD for value in mask.tobytes()]
        return cls(mask.width, mask.height, signed_distances(walls, mask.width))

    @classmethod
    def from_map(cls, path: Path, cache: Path | None = None) -> Field:
        """The field of the map at ``path``, kept in ``cache`` (a folder) for next time."""
        key = hashlib.sha1(VERSION + path.read_bytes()).hexdigest()
        if key not in WORKED_OUT:
            WORKED_OUT[key] = cls._kept(path, cache / f"{key}.field" if cache else None)
        return WORKED_OUT[key]

    @classmethod
    def _kept(cls, path: Path, kept: Path | None) -> Field:
        """The field in ``kept`` if it's there, else worked out from ``path`` and kept there."""
        if kept and kept.exists():
            return _read(kept)
        with Image.open(path) as image:
            field = cls.from_image(image)
        if kept:
            _write(field, kept)
        return field

    def distance(self, x: float, y: float) -> float:
        """How far (x, y) is from the nearest wall, in widths: negative inside one."""
        px, py = x * self.width - 0.5, (self.length - y) * self.width - 0.5
        left, top = math.floor(px), math.floor(py)
        across, down = px - left, py - top

        upper = _between(self._at(left, top), self._at(left + 1, top), across)
        lower = _between(self._at(left, top + 1), self._at(left + 1, top + 1), across)
        return _between(upper, lower, down) / self.width

    def normal(self, x: float, y: float) -> tuple[float, float]:
        """Which way is away from the nearest wall, at (x, y): a unit vector."""
        step = FEELS / self.width
        dx = self.distance(x + step, y) - self.distance(x - step, y)
        dy = self.distance(x, y + step) - self.distance(x, y - step)
        size = math.hypot(dx, dy)
        return (dx / size, dy / size) if size else (0.0, 1.0)

    def _at(self, column: int, row: int) -> float:
        if 0 <= column < self.width and 0 <= row < self.height:
            return self.distances[row * self.width + column]
        return OUTSIDE


def signed_distances(walls: list[bool], width: int) -> array[float]:
    """For each pixel, how far it is from the edge between wall and open, in pixels: positive
    in the open, negative in a wall."""
    to_wall = _distances(walls, width)
    to_open = _distances([not wall for wall in walls], width)
    return array(
        "f",
        (-(inside - 0.5) if wall else outside - 0.5
         for wall, outside, inside in zip(walls, to_wall, to_open, strict=True)),
    )


def _distances(seeds: list[bool], width: int) -> list[float]:
    """How far each pixel is from the nearest seed: a chamfer distance, two passes."""
    far = float(len(seeds))
    grid = _Grid([0.0 if seed else far for seed in seeds], width, len(seeds) // width)
    grid.sweep(FORWARD)
    grid.sweep(BACKWARD, backwards=True)
    return grid.done


@dataclass
class _Grid:
    done: list[float]
    width: int
    height: int

    def sweep(self, steps: tuple[Step, ...], backwards: bool = False) -> None:
        """One pass over the pixels: each takes the nearest of its neighbours already passed,
        plus the step to it."""
        rows = range(self.height - 1, -1, -1) if backwards else range(self.height)
        columns = range(self.width - 1, -1, -1) if backwards else range(self.width)
        for row in rows:
            for column in columns:
                self.done[row * self.width + column] = self.nearest(column, row, steps)

    def nearest(self, column: int, row: int, steps: tuple[Step, ...]) -> float:
        done, width, height = self.done, self.width, self.height
        best = done[row * width + column]
        for dx, dy, cost in steps:
            x, y = column + dx, row + dy
            if 0 <= x < width and 0 <= y < height and done[y * width + x] + cost < best:
                best = done[y * width + x] + cost
        return best


def _between(a: float, b: float, share: float) -> float:
    return a + (b - a) * share


def _is_wall(pixel: tuple[int, int, int]) -> bool:
    """Dark, and not a gate's green or red (which roll); or a painted switch, blue or yellow (a
    drop target's magenta is floor, the table putting its wall up and taking it down, and a
    rollover's cyan is floor)."""
    red, green, blue = pixel
    if painted := paint(*pixel):
        return painted in WALLS
    is_dark = (red * 299 + green * 587 + blue * 114) // 1000 < THRESHOLD
    return is_dark and not colour(*pixel)


def sized(image: Image.Image,
          resampling: Image.Resampling = Image.Resampling.BILINEAR) -> Image.Image:
    """``image``, a field's size: ``ACROSS`` pixels wide."""
    if image.width == ACROSS:
        return image
    height = round(image.height * ACROSS / image.width)
    return image.resize((ACROSS, height), resampling)  # pyright: ignore[reportUnknownMemberType]


def _write(field: Field, path: Path) -> None:
    """Written whole, then put in place: another vuk me never reads half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    writing = path.with_suffix(f".{os.getpid()}.writing")
    with writing.open("wb") as out:
        array("i", (field.width, field.height)).tofile(out)
        field.distances.tofile(out)
    os.replace(writing, path)


def _read(path: Path) -> Field:
    with path.open("rb") as kept:
        size = array("i")
        size.fromfile(kept, 2)
        distances = array("f")
        distances.fromfile(kept, size[0] * size[1])
    return Field(size[0], size[1], distances)
