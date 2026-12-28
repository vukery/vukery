"""Shapes on the displays: a scene's lines, polygons, circles and arcs, drawn with pyglet's shapes.

Each is kept from one frame to the next by its display and kind, in the order they're drawn, as
texts and pictures are (see ``vukery.mc.paint``). One whose points or sizes change is made anew
(pyglet's can't change how many points they have); one that only changes color is recolored.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from vukery.mc.paint import Box
    from vukery.mc.state import DrawShape

Color = tuple[int, int, int, int]
# what a kept shape was made from: its points and sizes, in window units
Geometry = tuple[Any, ...]


class ShapeBook:
    """The shapes drawn on each display, kept in the order they're drawn."""

    def __init__(self) -> None:
        self._kept: dict[tuple[str, str], list[tuple[Geometry, Any]]] = {}
        self._used: dict[tuple[str, str], int] = {}
        self._display = ""

    def start(self, display: str) -> None:
        """A new frame on ``display``."""
        self._display = display
        for key in [key for key in self._used if key[0] == display]:
            del self._used[key]

    def draw(self, item: DrawShape, box: Box) -> None:
        """The shape, its points (fractions of ``box``) placed in ``box`` (window units)."""
        color = _rgba(item.color, item.opacity)
        shape = self._kept_for(item.shape, _geometry(item, box), color)
        if tuple(shape.color) != color:
            shape.color = color
        shape.draw()


    def _kept_for(self, kind: str, geometry: Geometry, color: Color) -> Any:
        """The kept shape for the next of this kind on the display: made anew if it's new, or its
        geometry has changed."""
        key = (self._display, kind)
        kept = self._kept.setdefault(key, [])
        number = self._used.get(key, 0)
        self._used[key] = number + 1
        if number == len(kept):
            kept.append((geometry, _made(kind, geometry, color)))
        elif kept[number][0] != geometry:
            kept[number][1].delete()
            kept[number] = (geometry, _made(kind, geometry, color))
        return kept[number][1]


def _geometry(item: DrawShape, box: Box) -> Geometry:
    """Its points in window units, and its sizes: in units of the box's height."""
    points = tuple((box.x + x * box.width, box.y + y * box.height) for x, y in item.points)
    return (points, item.width * box.height, item.radius * box.height, item.start, item.end)


def _made(shape: str, geometry: Geometry, color: Color) -> Any:
    """A pyglet shape, made from its geometry."""
    makers = {"line": _line, "polygon": _polygon, "circle": _circle, "arc": _arc}
    return makers[shape](geometry, color)


def _line(geometry: Geometry, color: Color) -> Any:
    from pyglet import shapes

    points, width, *_ = geometry
    return shapes.MultiLine(*points, thickness=width, color=color)


def _polygon(geometry: Geometry, color: Color) -> Any:
    from pyglet import shapes

    return shapes.Polygon(*geometry[0], color=color)


def _circle(geometry: Geometry, color: Color) -> Any:
    from pyglet import shapes

    ((x, y), *_), _, radius, *_ = geometry
    return shapes.Circle(x, y, radius, color=color)


def _arc(geometry: Geometry, color: Color) -> Any:
    from pyglet import shapes

    ((x, y), *_), width, radius, start, end = geometry
    turned = {"angle": end - start, "start_angle": start, "thickness": width}
    return shapes.Arc(x, y, radius, color=color, **turned)


def _rgba(color: str, opacity: float) -> Color:
    red, green, blue = (int(color[i : i + 2], 16) for i in (0, 2, 4))
    return red, green, blue, round(max(0.0, min(1.0, opacity)) * 255)
