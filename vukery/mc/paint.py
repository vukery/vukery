"""What's on the displays, kept from one frame to the next.

Making a pyglet text takes milliseconds, most of it getting its shaders ready
and laying it out. A scene with a dozen of them made anew each frame couldn't
keep up, and things slid in jerkily. So each text, rectangle and picture is
made once and changed as it needs to be: usually only where it is.

Each is kept by its display (a window's own can't be drawn in another) and
kind, in the order they're drawn: the second text of a size in this frame is
the second one of the last.
"""

from dataclasses import dataclass
from typing import Any

Color = tuple[int, int, int, int]
Part = tuple[float, float, float, float]       # left, bottom, width, height: fractions of a picture
WHOLE: Part = (0.0, 0.0, 1.0, 1.0)
Corners = tuple[float, float, float, float]     # a value for each corner, in pyglet's order
# pyglet's order for a rounded rectangle's corners, clockwise from the bottom left
CORNERS = ("bottom_left", "top_left", "top_right", "bottom_right")


@dataclass(frozen=True)
class Box:
    """A rect in window units: its bottom left corner (a picture's center) and its size."""

    x: float
    y: float
    width: float
    height: float

    def fitted(self, width: float, height: float) -> Box:
        """The biggest box of ``width`` by ``height``'s shape in this one, centered: a display
        that ``is_letterboxed`` keeps its shape on a monitor of another (black bars, not
        stretched)."""
        scale = min(self.width / width, self.height / height) if width and height else 0.0
        fitted_width, fitted_height = width * scale, height * scale
        return Box(
            self.x + (self.width - fitted_width) / 2,
            self.y + (self.height - fitted_height) / 2,
            fitted_width,
            fitted_height,
        )


@dataclass(frozen=True)
class Face:
    """A font as pyglet draws it: its family (None: pyglet's default), its weight (pyglet's name,
    ``"bold"``) and whether it's italic."""

    family: str | None = None
    weight: str = "normal"
    is_italic: bool = False


@dataclass(frozen=True)
class Lettering:
    """How a text looks: its size in pixels, its font, what its position is (``left``,
    ``center`` or ``right``) and its color."""

    size: int
    face: Face
    anchor: str
    color: Color


@dataclass(frozen=True)
class Look:
    """How a picture is drawn: how solid (0 to 255), how far it's turned (degrees clockwise, as
    pyglet turns), the part of it that's shown, and the color it's multiplied by."""

    opacity: int = 255
    rotation: float = 0.0
    part: Part = WHOLE
    tint: tuple[int, int, int] = (255, 255, 255)


class Paint:
    def __init__(self) -> None:
        self._parts: dict[tuple[int, tuple[int, ...]], Any] = {}
        self._kept: dict[tuple[Any, ...], list[Any]] = {}
        self._used: dict[tuple[Any, ...], int] = {}
        self._display = ""

    def start(self, display: str) -> None:
        """A new frame on ``display``."""
        self._display = display
        self._used.clear()

    def _next(self, *kind: Any) -> tuple[list[Any], int]:
        """Where the next one of this kind is kept, and which it is."""
        key = (self._display, *kind)
        number = self._used.get(key, 0)
        self._used[key] = number + 1
        return self._kept.setdefault(key, []), number

    def rectangle(
        self,
        box: Box,
        color: Color,
        radius: float = 0.0,
        corners: tuple[str, ...] = (),
    ) -> None:
        """``radius``: round ``corners`` (``bottom_left``, ``top_left``, ``top_right``,
        ``bottom_right``) this far in."""
        radius = min(radius, box.width / 2, box.height / 2)
        if radius > 0 and corners:
            self._rounded(box, color, _radii(radius, corners))
            return

        kept, number = self._next("rectangle")
        if number == len(kept):
            import pyglet

            kept.append(pyglet.shapes.Rectangle(box.x, box.y, box.width, box.height, color=color))
        _changed(kept[number], box, color)

    def _rounded(self, box: Box, color: Color, radii: Corners) -> None:
        """A rectangle with rounded corners. pyglet's can't change its size or corners: one that
        does is made anew."""
        kept, number = self._next("rounded")
        shape = (box.width, box.height, radii)
        if number == len(kept):
            kept.append((shape, _rounded(box, color, radii)))
        elif kept[number][0] != shape:
            kept[number][1].delete()
            kept[number] = (shape, _rounded(box, color, radii))
        _changed(kept[number][1], box, color)

    def picture(self, picture: Any, box: Box, look: Look = Look()) -> None:
        """An image or a video's texture (the part of it ``look`` shows), its center at the box's
        ``x``, ``y``."""
        kept, number = self._next("picture", id(picture))
        shown = self._part(picture, look.part)
        if number == len(kept):
            import pyglet

            kept.append(pyglet.sprite.Sprite(shown, box.x, box.y))
        _sprite(kept[number], shown, box, look)

    def _part(self, picture: Any, part: Part) -> Any:
        """The part of a picture shown, placed by its center: kept, by the pixels it covers."""
        if part == WHOLE:
            return picture
        width, height = picture.width, picture.height
        left, bottom = round(part[0] * width), round(part[1] * height)
        pixels = (left, bottom, max(1, round(part[2] * width)), max(1, round(part[3] * height)))
        if (key := (id(picture), pixels)) not in self._parts:
            region = picture.get_texture().get_region(*pixels)
            region.anchor_x, region.anchor_y = pixels[2] // 2, pixels[3] // 2
            self._parts[key] = region
        return self._parts[key]

    def forget(self, picture: Any) -> None:
        """A picture that won't be drawn again (a video that's over)."""
        for key in [key for key in self._kept if key[1:] == ("picture", id(picture))]:
            for sprite in self._kept.pop(key):
                sprite.delete()
        for key in [key for key in self._parts if key[0] == id(picture)]:
            del self._parts[key]

    def text(self, text: str, x: int, y: int, lettering: Lettering) -> None:
        kept, number = self._next("text", lettering.face, lettering.size, lettering.anchor)
        if number == len(kept):
            kept.append(_label(text, x, y, lettering))
        _relabeled(kept[number], text, (x, y), lettering.color)


def _sprite(sprite: Any, shown: Any, box: Box, look: Look) -> None:
    """A kept sprite, showing ``shown``, moved, sized, turned and colored, then drawn."""
    if sprite.image is not shown:
        sprite.image = shown
    sprite.update(
        x=box.x,
        y=box.y,
        rotation=look.rotation,
        scale_x=box.width / shown.width,
        scale_y=box.height / shown.height,
    )
    # pyglet's color holds its opacity: one set without it is solid
    if tuple(sprite.color) != (color := (*look.tint, look.opacity)):
        sprite.color = color
    sprite.draw()


def _relabeled(label: Any, text: str, at: tuple[int, int], color: Color) -> None:
    """A kept text, its words, color and place changed if they have, then drawn."""
    if label.text != text:
        label.text = text
    if tuple(label.color) != color:
        label.color = color
    if (label.x, label.y) != at:
        label.position = (*at, 0)
    label.draw()


def _changed(rectangle: Any, box: Box, color: Color) -> None:
    """A kept rectangle, moved, sized and colored, then drawn."""
    rectangle.position = (box.x, box.y)
    if (rectangle.width, rectangle.height) != (box.width, box.height):
        rectangle.width, rectangle.height = box.width, box.height
    if tuple(rectangle.color) != color:
        rectangle.color = color
    rectangle.draw()


def _radii(radius: float, corners: tuple[str, ...]) -> Corners:
    bottom_left, top_left, top_right, bottom_right = (
        radius if corner in corners else 0.0 for corner in CORNERS
    )
    return bottom_left, top_left, top_right, bottom_right


def _rounded(box: Box, color: Color, radii: Corners) -> Any:
    import pyglet

    # pyglet's own count for a rounded corner, and one for a square one (none divides by 0)
    bottom_left, top_left, top_right, bottom_right = (
        max(14, int(max(radii) / 1.25)) if radius else 1 for radius in radii
    )
    segments = (bottom_left, top_left, top_right, bottom_right)
    return pyglet.shapes.RoundedRectangle(
        box.x,
        box.y,
        box.width,
        box.height,
        radii,
        segments,
        color=color,
    )


def _label(text: str, x: int, y: int, lettering: Lettering) -> Any:
    import pyglet

    return pyglet.text.Label(
        text,
        font_name=lettering.face.family,
        font_size=lettering.size,
        weight=lettering.face.weight,
        italic=lettering.face.is_italic,
        x=x,
        y=y,
        anchor_x=lettering.anchor,          # type: ignore[arg-type]  # left, center or right
        anchor_y="center",
        color=lettering.color,
    )
