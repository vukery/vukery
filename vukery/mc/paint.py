"""What's on the displays, kept from one frame to the next.

Making a pyglet text takes milliseconds, most of it getting its shaders ready
and laying it out. A scene with a dozen of them made anew each frame couldn't
keep up, and things slid in jerkily. So each text, rectangle and picture is
made once and changed as it needs to be: usually only where it is.

Each is kept by its display (a window's own can't be drawn in another) and
kind, in the order they're drawn: the second text of a size in this frame is
the second one of the last.
"""

from typing import Any


class Paint:
    def __init__(self) -> None:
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
        x: float,
        y: float,
        width: float,
        height: float,
        color: tuple[int, int, int, int],
        radius: float = 0.0,
        corners: tuple[str, ...] = (),
    ) -> None:
        """``radius``: round ``corners`` (``bottom_left``, ``top_left``, ``top_right``,
        ``bottom_right``) this far in."""
        radius = min(radius, width / 2, height / 2)
        if radius > 0 and corners:
            self._rounded(x, y, width, height, color, radius, corners)
            return

        kept, number = self._next("rectangle")
        if number == len(kept):
            import pyglet

            kept.append(pyglet.shapes.Rectangle(x, y, width, height, color=color))
        rectangle = kept[number]
        rectangle.position = (x, y)
        if (rectangle.width, rectangle.height) != (width, height):
            rectangle.width, rectangle.height = width, height
        if tuple(rectangle.color) != color:
            rectangle.color = color
        rectangle.draw()

    def _rounded(
        self,
        x: float,
        y: float,
        width: float,
        height: float,
        color: tuple[int, int, int, int],
        radius: float,
        corners: tuple[str, ...],
    ) -> None:
        """A rectangle with rounded corners. pyglet's can't change its size or corners: one that
        does is made anew."""
        # pyglet's order, clockwise from the bottom left
        def rounds(corner: str) -> float:
            return radius if corner in corners else 0.0

        radii = (
            rounds("bottom_left"),
            rounds("top_left"),
            rounds("top_right"),
            rounds("bottom_right"),
        )
        # pyglet's own count for a rounded corner, and one for a square one (none divides by 0)
        bottom_left, top_left, top_right, bottom_right = (
            max(14, int(radius / 1.25)) if corner else 1 for corner in radii
        )
        segments = (bottom_left, top_left, top_right, bottom_right)
        kept, number = self._next("rounded")
        shape = (width, height, radii)
        if number == len(kept) or kept[number][0] != shape:
            import pyglet

            made = pyglet.shapes.RoundedRectangle(
                x,
                y,
                width,
                height,
                radii,
                segments,
                color=color,
            )
            if number == len(kept):
                kept.append((shape, made))
            else:
                kept[number][1].delete()
                kept[number] = (shape, made)
        rectangle = kept[number][1]
        rectangle.position = (x, y)
        if tuple(rectangle.color) != color:
            rectangle.color = color
        rectangle.draw()

    def picture(
        self,
        picture: Any,
        x: float,
        y: float,
        width: float,
        height: float,
        opacity: int,
        rotation: float = 0.0,
    ) -> None:
        """An image or a video's texture, its center at ``x``, ``y``."""
        kept, number = self._next("picture", id(picture))
        if number == len(kept):
            import pyglet

            kept.append(pyglet.sprite.Sprite(picture, x, y))
        sprite = kept[number]
        sprite.update(
            x=x,
            y=y,
            rotation=rotation,
            scale_x=width / picture.width,
            scale_y=height / picture.height,
        )
        if sprite.opacity != opacity:
            sprite.opacity = opacity
        sprite.draw()

    def forget(self, picture: Any) -> None:
        """A picture that won't be drawn again (a video that's over)."""
        for key in [key for key in self._kept if key[1:] == ("picture", id(picture))]:
            for sprite in self._kept.pop(key):
                sprite.delete()

    def text(
        self,
        text: str,
        x: int,
        y: int,
        size: int,
        font: str | None,
        anchor: str,
        color: tuple[int, int, int, int],
    ) -> None:
        kept, number = self._next("text", font, size, anchor)
        if number == len(kept):
            import pyglet

            kept.append(
                pyglet.text.Label(
                    text,
                    font_name=font,
                    font_size=size,
                    x=x,
                    y=y,
                    anchor_x=anchor,          # type: ignore[arg-type]  # left, center or right
                    anchor_y="center",
                    color=color,
                )
            )
        label = kept[number]
        if label.text != text:
            label.text = text
        if tuple(label.color) != color:
            label.color = color
        if (label.x, label.y) != (x, y):
            label.position = (x, y, 0)
        label.draw()
