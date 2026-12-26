"""Maps drawn for the table's specs: open, with a wall around the edge, and the walls asked for."""

from functools import cache

from PIL import Image, ImageDraw

from vukery.table.field import ACROSS, Field
from vukery.table.table import Level, Table

EDGE = 8                      # pixels of wall around the edge


@cache
def field(*walls, length=2.0):
    """A map, ``length`` widths long: ``walls`` are rectangles ``(x1, y1, x2, y2)`` or polygons
    (tuples of points), in widths from the bottom left. Each is drawn once."""
    image = Image.new("L", (ACROSS, round(ACROSS * length)), 255)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, image.width - 1, image.height - 1), outline=0, width=EDGE)
    for wall in walls:
        draw.polygon([_pixel(point, length) for point in _corners(wall)], fill=0)
    return Field.from_image(image)


def table(*walls, **parts):
    """A table of one level, ``playfield``, with ``walls``, and ``flippers``, ``switches`` and
    ``mouths`` as a Table takes them."""
    return Table({"playfield": Level(field(*walls))}, **parts)


def _corners(wall):
    if isinstance(wall[0], tuple):
        return list(wall)
    x1, y1, x2, y2 = wall
    return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]


def _pixel(point, length):
    x, y = point
    return x * ACROSS, (length - y) * ACROSS
