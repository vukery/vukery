"""Scenes and actors: what a display shows, defined in Python and sent to media controllers as data.

A **scene** is a container: a background and the **actors** in it. An actor is
a ``Text``, an ``Image``, a ``Video``, or another scene placed inside this one (MPF's slides
and widgets, as one idea). Scenes are made by functions in a mode's ``scenes.py``::

    from vukery.media.scenes import Scene, Text, scene

    @scene
    def ball_info():
        return Scene(
            Text("PLAYER {player.number}", y=0.65, size=0.2),
            Text("BALL {player.ball}", y=0.3, size=0.2, color="ffcc00"),
            background="202060",
        )

    @scene
    def score():
        return Scene(
            Text("{player.score:,}", y=0.6, size=0.3).enters("left"),
            ball_info().placed(x=0.75, y=0.15, width=0.4, height=0.25),   # a scene inside a scene
        )

- **Placement:** an actor's ``x`` and ``y`` are where its center goes, as
  fractions of its parent scene (``0.5, 0.5`` is the middle); a text's
  ``size`` is its height, as a fraction of the parent's. A placed scene's
  ``width`` and ``height`` are fractions of its parent too, so everything
  scales with the display.
- **Images:** ``Image("attract")`` is ``assets/images/attract.png`` (or
  ``.jpg``), by file name. With no size it fills its scene as far as it can
  without being cut off or stretched; give ``width`` or ``height`` (fractions
  of the scene) and the other follows its proportions; give both to stretch
  it. Actors are drawn in order, so an image listed first is a backdrop.
  Its name can follow a live value: ``Image("fuel-{player.level_fuel}")``.
- **Videos:** ``Video("intro")`` plays ``assets/videos/intro.mp4`` (or
  ``.mov``) once, from when its scene is shown. It's sized as an image is.
- **Entrances and exits:** ``.enters("left", seconds=0.3)`` slides an actor in
  from that side when the scene appears; ``.exits("right")`` slides it out
  when the scene goes away. Sides: left, right, top, bottom.
- **Animations:** ``.moves(x=-0.5, seconds=4, will_repeat=True)`` moves an actor
  from where it's placed to another point; ``arch=0.6`` curves it up on the
  way, and ``will_turn=True`` points an image the way it's going.
  ``.blinks(every=0.25)`` turns an actor off and on (``will_fade=True`` fades it
  instead). Both start once it has entered.
- **Live values:** ``{player.score:,}`` is filled in by the media controller,
  with Python formatting, from the current player's variables.
- **Fonts:** ``Text("TILT", font="stencil")`` or ``Scene(..., font="DejaVu Sans")``
  (for every text in it): a font in ``assets/fonts/`` by file name, or a font
  installed on the computer (``vuk what fonts`` lists them). Without one, a
  text uses its scene's, its mode's ``font``, then ``media: font:`` (see
  ``vukery.media.fonts``).
"""

import copy
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any, Self, cast

from vukery.core.errors import ConfigError
from vukery.devices.color_names import NAMED_RGB_COLORS

__all__ = [
    "Arc",
    "Circle",
    "Image",
    "Line",
    "Polygon",
    "Scene",
    "Shader",
    "Text",
    "Video",
    "scene",
]

SIDES = ("left", "right", "top", "bottom")


# a color from a published value: "{maintenance.background}"
VALUE = re.compile(r"\{[A-Za-z_][\w.]*\}")


def _color(value: str) -> str:
    """6 hex digits (``ffcc00``), 8 with how solid it is (``000000cc``: MPF's alpha), one of MPF's
    color names, as lights take them (``white``, ``orange``), or a value a mode publishes
    (``{tilt.color}``), read as it's drawn."""
    if VALUE.fullmatch(value):
        return value
    if (named := NAMED_RGB_COLORS.get(value.lower())) is not None:
        return bytes(named).hex()
    text = value.lstrip("#")
    if len(text) not in (6, 8) or any(c not in "0123456789abcdefABCDEF" for c in text):
        raise ConfigError(
            f"Not a color: {value!r} (use 6 hex digits, e.g. 'ffcc00', 8 to see through it, e.g. "
            "'000000cc', a color name as lights take, e.g. 'orange', or a value: '{mode.name}')"
        )
    return text.lower()


def _font(value: str | None) -> str | None:
    if value is not None and (not isinstance(cast(object, value), str) or not value.strip()):
        raise ConfigError(
            f"A font is a name (a font in assets/fonts/, or a system font), not {value!r}"
        )
    return value


def _with[T](actor: T, **changes: Any) -> T:
    """A copy of a (frozen) actor with some fields changed."""
    changed = copy.copy(actor)
    for name, value in changes.items():
        object.__setattr__(changed, name, value)
    return changed


@dataclass(frozen=True)
class Move:
    """How an actor enters or exits: from or to a side, over some seconds."""

    side: str
    seconds: float = 0.3

    def __post_init__(self) -> None:
        if self.side not in SIDES:
            raise ConfigError(f"An actor enters and exits {', '.join(SIDES)}, not {self.side!r}")
        if self.seconds <= 0:
            raise ConfigError(f"An entrance or exit takes some time, not {self.seconds}")


@dataclass(frozen=True)
class Motion:
    """Where an actor moves to from where it's placed, how long it takes, and whether it repeats."""

    x: float
    y: float
    seconds: float
    will_repeat: bool = False
    will_return: bool = False   # there and back again, instead of jumping back to the start
    arch: float = 0.0    # how far over the straight line it is halfway (below 0: under it)
    will_turn: bool = False  # an image points the way it's going

    def __post_init__(self) -> None:
        if self.seconds <= 0:
            raise ConfigError(f"A move takes some time, not {self.seconds}")


@dataclass(frozen=True)
class Blink:
    """Off and on (or fading out and in) every so many seconds, a number of times or forever."""

    every: float
    times: int | None = None
    will_fade: bool = False

    def __post_init__(self) -> None:
        if self.every <= 0:
            raise ConfigError(f"A blink takes some time, not {self.every}")
        if self.times is not None and self.times < 1:
            raise ConfigError(f"Blink times must be 1 or more (or None: forever), not {self.times}")


@dataclass(frozen=True)
class Appear:
    """When an actor is in its scene: ``after`` seconds in, for ``seconds`` (None: from then on),
    fading out over the last ``fade`` of them."""

    after: float = 0.0
    seconds: float | None = None
    fade: float = 0.0

    def __post_init__(self) -> None:
        if self.after < 0:
            raise ConfigError(f"An actor appears after 0 seconds or more, not {self.after}")
        if self.seconds is not None and self.seconds <= 0:
            raise ConfigError(f"An actor appears for some time, not {self.seconds}")
        if self.fade < 0 or (self.fade and (self.seconds is None or self.fade > self.seconds)):
            raise ConfigError(
                f"An actor fades out over the end of its seconds, so fade={self.fade} needs "
                "seconds= at least as long"
            )


@dataclass(frozen=True)
class Actor:
    """Anything in a scene. Every actor is placed and moves the same way."""

    x: float = 0.5
    y: float = 0.5
    enter: Move | None = field(default=None, kw_only=True)
    exit: Move | None = field(default=None, kw_only=True)
    motion: Motion | None = field(default=None, kw_only=True)
    blink: Blink | None = field(default=None, kw_only=True)
    appear: Appear | None = field(default=None, kw_only=True)

    def enters(self, side: str, seconds: float = 0.3) -> Self:
        """Slide in from ``side`` when the scene appears."""
        return _with(self, enter=Move(side, seconds))

    def exits(self, side: str, seconds: float = 0.3) -> Self:
        """Slide out to ``side`` when the scene goes away."""
        return _with(self, exit=Move(side, seconds))

    def moves(  # smells fine: a game's words for a move, each by name
        self,
        x: float | None = None,
        y: float | None = None,
        seconds: float = 1.0,
        will_repeat: bool = False,
        will_return: bool = False,
        arch: float = 0.0,
        will_turn: bool = False,
    ) -> Self:
        """Move from where it's placed to ``x``, ``y`` (fractions of its scene; either one may stay
        put).

        ``will_repeat``: keep moving (MPF's ``repeat: true``), jumping back to the start each time,
        or with ``will_return``, going there and back again. Without ``will_repeat`` it stays at the
        end (or, with ``will_return``, back where it started).

        ``arch``: curve up on the way, as something thrown does, to this far over the straight line
        halfway (a fraction of its scene's height; below 0, under it). ``will_turn``: an image
        points the way it's going, its right side first."""
        if x is None and y is None:
            raise ConfigError("moves() needs an x or a y to move to")
        return _with(
            self,
            motion=Motion(
                self.x if x is None else x,
                self.y if y is None else y,
                seconds,
                will_repeat,
                will_return,
                arch,
                will_turn,
            ),
        )

    def blinks(self, every: float = 0.5, times: int | None = None, will_fade: bool = False) -> Self:
        """On for ``every`` seconds, then off for ``every`` seconds, ``times`` times or forever.

        ``will_fade``: fade out and back in instead (MPF's ``pulsate`` animations, on opacity).
        """
        return _with(self, blink=Blink(every, times, will_fade))

    def appears(self, after: float = 0.0, seconds: float | None = None, fade: float = 0.0) -> Self:
        """Show up ``after`` seconds into its scene, for ``seconds`` (None: from then on), fading
        out over the last ``fade`` of them. Its moves and blinks, and the actors in a scene that
        appears, count from then: a bolt of lightning strikes, flickers and fades."""
        return _with(self, appear=Appear(after, seconds, fade))

    def to_data(self) -> dict[str, Any]:
        raise NotImplementedError


@dataclass(frozen=True)
class Text(Actor):
    """A line of text. ``size`` is its height, as a fraction of its scene's.

    ``outline_width``: a border this many of the display's pixels wide around each letter, in
    ``outline_color`` (MPF's names), so it reads over a busy picture."""

    text: str = ""
    size: float = 0.1
    color: str = "ffffff"
    anchor: str = "center"  # left, center or right: which part of the text is at x
    # a font in assets/fonts/ by file name, or a system font; none: its scene's
    font: str | None = None
    outline_width: float = 0.0
    outline_color: str = "000000"

    def __init__(  # smells fine: a game's words for a text, each by name
        self,
        text: str,
        x: float = 0.5,
        y: float = 0.5,
        size: float = 0.1,
        color: str = "ffffff",
        anchor: str = "center",
        *,
        font: str | None = None,
        outline_width: float = 0.0,
        outline_color: str = "000000",
        enter: Move | None = None,
        exit: Move | None = None,
        motion: Motion | None = None,
        blink: Blink | None = None,
    ):
        if anchor not in ("left", "center", "right"):
            raise ConfigError(f"Text anchor must be left, center or right, got {anchor!r}")
        if outline_width < 0:
            raise ConfigError(f"A text's outline_width is pixels, 0 or more, not {outline_width}")
        for name, value in (
            ("outline_width", outline_width),
            ("outline_color", _color(outline_color)),
            ("text", text),
            ("x", x),
            ("y", y),
            ("size", size),
            ("color", _color(color)),
            ("anchor", anchor),
            ("font", _font(font)),
            ("enter", enter),
            ("exit", exit),
            ("motion", motion),
            ("blink", blink),
        ):
            object.__setattr__(self, name, value)

    def to_data(self) -> dict[str, Any]:
        data = {"type": "text", **asdict(self)}
        if not self.outline_width:
            del data["outline_width"], data["outline_color"]
        return {k: v for k, v in data.items() if v is not None}


@dataclass(frozen=True)
class Image(Actor):
    """A picture from ``assets/images/``, by file name, its center at ``x``, ``y``.

    ``width`` and ``height`` are fractions of its scene. Neither: as big as fits, in proportion.
    One: the other keeps its proportions. Both: stretched to that. The name can hold live values,
    as a text can: ``fuel-{player.level_fuel}``.

    ``crossfade``: when its name changes, the new picture fades in over the old one for this many
    seconds, instead of taking its place at once.
    """

    image: str = ""
    width: float | None = None
    height: float | None = None
    crossfade: float | None = None

    def __init__(  # smells fine: a game's words for an image, each by name
        self,
        image: str,
        x: float = 0.5,
        y: float = 0.5,
        width: float | None = None,
        height: float | None = None,
        *,
        crossfade: float | None = None,
        enter: Move | None = None,
        exit: Move | None = None,
        motion: Motion | None = None,
        blink: Blink | None = None,
    ):
        if not isinstance(cast(object, image), str) or not image.strip():
            raise ConfigError(
                "An image is a name (a file in assets/images/, without its extension), "
                f"not {image!r}"
            )
        for name, value in (("width", width), ("height", height)):
            if value is not None and value <= 0:
                raise ConfigError(f"Image {image!r}: {name} must be above 0, not {value}")
        if crossfade is not None and crossfade <= 0:
            raise ConfigError(f"Image {image!r}: crossfade is seconds above 0, not {crossfade}")
        for name, value in (
            ("image", image),
            ("x", x),
            ("y", y),
            ("width", width),
            ("height", height),
            ("crossfade", crossfade),
            ("enter", enter),
            ("exit", exit),
            ("motion", motion),
            ("blink", blink),
        ):
            object.__setattr__(self, name, value)

    def to_data(self) -> dict[str, Any]:
        data = {"type": "image", **asdict(self)}
        return {k: v for k, v in data.items() if v is not None}


@dataclass(frozen=True)
class Video(Actor):
    """A video from ``assets/videos/``, by file name, its center at ``x``, ``y``.

    It plays once, from the beginning, each time its scene is shown, and stays on its last picture.
    Its own sound isn't played: play a sound with it. ``width`` and ``height`` are an image's:
    neither, as big as fits; one, in proportion; both, stretched.
    """

    video: str = ""
    width: float | None = None
    height: float | None = None

    def __init__(  # smells fine: a game's words for a video, each by name
        self,
        video: str,
        x: float = 0.5,
        y: float = 0.5,
        width: float | None = None,
        height: float | None = None,
        *,
        enter: Move | None = None,
        exit: Move | None = None,
        motion: Motion | None = None,
        blink: Blink | None = None,
    ):
        if not isinstance(cast(object, video), str) or not video.strip():
            raise ConfigError(
                "A video is a name (a file in assets/videos/, without its extension), "
                f"not {video!r}"
            )
        for name, value in (("width", width), ("height", height)):
            if value is not None and value <= 0:
                raise ConfigError(f"Video {video!r}: {name} must be above 0, not {value}")
        for name, value in (
            ("video", video),
            ("x", x),
            ("y", y),
            ("width", width),
            ("height", height),
            ("enter", enter),
            ("exit", exit),
            ("motion", motion),
            ("blink", blink),
        ):
            object.__setattr__(self, name, value)

    def to_data(self) -> dict[str, Any]:
        data = {"type": "video", **asdict(self)}
        return {k: v for k, v in data.items() if v is not None}


Point = tuple[float, float]


@dataclass(frozen=True)
class Shape(Actor):
    """A shape drawn in its scene, named after Godot's drawing calls. Its points are fractions of
    its scene, from the bottom left; sizes (a line's ``width``, a circle's ``radius``) are
    fractions of its height. Its color is 6 hex digits, or 8 to see through it (``96ff3c40``).
    It moves by as much as ``moves()`` takes it from where it's placed, as any actor does."""

    color: str = "ffffff"

    def to_data(self) -> dict[str, Any]:
        data = {"type": type(self).__name__.lower(), **asdict(self)}
        if "points" in data:
            data["points"] = [list(point) for point in data["points"]]
        return {k: v for k, v in data.items() if v is not None}


@dataclass(frozen=True)
class Line(Shape):
    """A line through two points or more: Godot's ``draw_line`` and ``draw_polyline``. Its
    corners are mitred, so a thick zigzag stays whole. Drawn wide and faint, then thin and
    bright, it glows."""

    points: tuple[Point, ...] = ()
    width: float = 0.005

    def __init__(
        self,
        *points: Point,
        color: str = "ffffff",
        width: float = 0.005,
    ):
        _check_points("A line", points, 2)
        _check_size("A line's width", width)
        _shaped(self, points=_points(points), color=_color(color), width=width)


@dataclass(frozen=True)
class Polygon(Shape):
    """A filled shape through three points or more: Godot's ``draw_colored_polygon``. It can
    be concave."""

    points: tuple[Point, ...] = ()

    def __init__(self, *points: Point, color: str = "ffffff"):
        _check_points("A polygon", points, 3)
        _shaped(self, points=_points(points), color=_color(color))


@dataclass(frozen=True)
class Circle(Shape):
    """A filled circle, its center at ``x``, ``y``: Godot's ``draw_circle``."""

    radius: float = 0.1

    def __init__(
        self,
        x: float = 0.5,
        y: float = 0.5,
        radius: float = 0.1,
        *,
        color: str = "ffffff",
    ):
        _check_size("A circle's radius", radius)
        _shaped(self, x=x, y=y, radius=radius, color=_color(color))


@dataclass(frozen=True)
class Arc(Shape):
    """Part of a circle's edge, its center at ``x``, ``y``: Godot's ``draw_arc``. It runs from
    ``start`` to ``end``, in degrees counterclockwise from the right; 0 to 360 is a ring."""

    radius: float = 0.1
    start: float = 0.0
    end: float = 360.0
    width: float = 0.005

    def __init__(  # smells fine: a game's words for an arc, each by name
        self,
        x: float = 0.5,
        y: float = 0.5,
        radius: float = 0.1,
        *,
        start: float = 0.0,
        end: float = 360.0,
        color: str = "ffffff",
        width: float = 0.005,
    ):
        _check_size("An arc's radius", radius)
        _check_size("An arc's width", width)
        if end == start:
            raise ConfigError(f"An arc runs from start to a different end, not {start} to {end}")
        sized = {"radius": radius, "start": start, "end": end, "width": width}
        _shaped(self, x=x, y=y, color=_color(color), **sized)


def _shaped(shape: Shape, **values: Any) -> None:
    """Set a shape's own values. How it moves is set as any actor's is: ``.moves()``…"""
    for name, value in values.items():
        object.__setattr__(shape, name, value)


def _points(points: tuple[Point, ...]) -> tuple[Point, ...]:
    return tuple((float(x), float(y)) for x, y in points)


def _check_points(what: str, points: tuple[Any, ...], least: int) -> None:
    if len(points) < least:
        raise ConfigError(f"{what} goes through {least} points or more, not {len(points)}")
    for point in points:
        match point:
            case (int() | float(), int() | float()):
                pass
            case _:
                raise ConfigError(
                    f"{what}'s points are (x, y) fractions of its scene, not {point!r}",
                )


def _check_size(what: str, size: float) -> None:
    if size <= 0:
        raise ConfigError(f"{what} must be above 0, not {size}")


UNIFORM = re.compile(r"[A-Za-z_]\w*")
Uniform = float | int | str | tuple[float, ...] | list[float]


@dataclass(frozen=True)
class Shader(Actor):
    """A shader from ``assets/shaders/``, by file name: GLSL written as Shadertoy's are, a
    ``mainImage`` that colors each pixel of its box, with ``iTime`` counting from when its scene
    is shown (see ``vukery.mc.shading``). Its center is at ``x``, ``y``; ``width`` and ``height``
    are fractions of its scene, all of it unless given.

    ``picture``: an image from ``assets/images/`` the shader reads as ``iChannel0``; its name can
    hold live values, as an image's can. ``values``: the shader's own uniforms, by name: a number,
    numbers for a vector (``[0.5, 1.0, 0.1]``), or a live value that holds a number
    (``"{radstorm.flash}"``). One that doesn't hold a number yet leaves the shader's default.
    """

    shader: str = ""
    width: float = 1.0
    height: float = 1.0
    picture: str | None = None
    values: dict[str, Uniform] | None = None

    def __init__(  # smells fine: a game's words for a shader, each by name
        self,
        shader: str,
        x: float = 0.5,
        y: float = 0.5,
        width: float = 1.0,
        height: float = 1.0,
        *,
        picture: str | None = None,
        values: dict[str, Uniform] | None = None,
        enter: Move | None = None,
        exit: Move | None = None,
        motion: Motion | None = None,
        blink: Blink | None = None,
    ):
        _check_shader(shader, (width, height), picture, values)
        for name, value in (
            ("shader", shader),
            ("x", x),
            ("y", y),
            ("width", width),
            ("height", height),
            ("picture", picture),
            ("values", None if values is None else dict(values)),
            ("enter", enter),
            ("exit", exit),
            ("motion", motion),
            ("blink", blink),
        ):
            object.__setattr__(self, name, value)

    def to_data(self) -> dict[str, Any]:
        data = {"type": "shader", **asdict(self)}
        return {k: v for k, v in data.items() if v is not None}


def _check_shader(
    shader: str,
    size: tuple[float, float],
    picture: str | None,
    values: dict[str, Uniform] | None,
) -> None:
    if not isinstance(cast(object, shader), str) or not shader.strip():
        raise ConfigError(
            "A shader is a name (a file in assets/shaders/, without its extension), "
            f"not {shader!r}"
        )
    for name, value in zip(("width", "height"), size, strict=True):
        if value <= 0:
            raise ConfigError(f"Shader {shader!r}: {name} must be above 0, not {value}")
    if picture is not None and (not isinstance(cast(object, picture), str) or not picture.strip()):
        raise ConfigError(f"Shader {shader!r}: picture is an image's name, not {picture!r}")
    for uniform, value in (values or {}).items():
        _check_uniform(shader, uniform, value)


def _check_uniform(shader: str, uniform: object, value: object) -> None:
    if not isinstance(uniform, str) or not UNIFORM.fullmatch(uniform):
        raise ConfigError(f"Shader {shader!r}: {uniform!r} isn't a uniform's name")
    if _is_uniform(value):
        return

    raise ConfigError(
        f"Shader {shader!r}: {uniform} is a number, 2 to 4 numbers (a vector), or a live value "
        f"(\"{{mode.key}}\"), not {value!r}"
    )


def _is_uniform(value: object) -> bool:
    """A number, a live value, or 2 to 4 numbers (a vector): not a yes or no."""
    match value:
        case bool():
            return False
        case int() | float() | str():
            return True
        case list() | tuple():
            return _is_vector(cast(list[Any], value))
        case _:
            return False


def _is_vector(numbers: list[Any]) -> bool:
    is_numbers = all(isinstance(v, int | float) and not isinstance(v, bool) for v in numbers)
    return is_numbers and 2 <= len(numbers) <= 4


CORNERS = ("bottom_left", "top_left", "top_right", "bottom_right")


# where a scene is, and how it moves, until it's placed
_PLACE = {
    "x": 0.5,
    "y": 0.5,
    "width": 1.0,
    "height": 1.0,
    "enter": None,
    "exit": None,
    "motion": None,
    "blink": None,
}


def _check_corners(corner_radius: float, corners: tuple[str, ...]) -> None:
    if not 0 <= corner_radius <= 0.5:
        raise ConfigError(
            "A scene's corner_radius is a fraction of its height, 0 to 0.5, "
            f"not {corner_radius}"
        )
    if unknown := [corner for corner in corners if corner not in CORNERS]:
        raise ConfigError(f"Not a corner: {unknown[0]!r} (corners are {', '.join(CORNERS)})")


@dataclass(frozen=True)
class Scene(Actor):
    """A container: a background and its actors, drawn in order. Placed inside another scene,
    ``width`` and ``height`` are fractions of that scene.

    ``corner_radius``: round its background's ``corners`` (all four, or some of ``CORNERS``), this
    far in, as a fraction of its height."""

    actors: tuple[Actor, ...] = ()
    background: str | None = None
    width: float = 1.0
    height: float = 1.0
    # for the texts in it (and in scenes inside it) that don't name their own
    font: str | None = None
    corner_radius: float = 0.0
    corners: tuple[str, ...] = CORNERS

    def __init__(
        self,
        *actors: Actor,
        background: str | None = None,
        font: str | None = None,
        corner_radius: float = 0.0,
        corners: tuple[str, ...] = CORNERS,
    ):
        _check_corners(corner_radius, corners)
        for actor in actors:
            if not isinstance(cast(object, actor), Actor):  # a mistake in a scene function
                raise ConfigError(
                    "A scene holds actors (Text, Image, Video, Shader, Line, Polygon, Circle, "
                    f"Arc, or another scene), not {actor!r}"
                )
        object.__setattr__(self, "actors", tuple(actors))
        object.__setattr__(self, "background", None if background is None else _color(background))
        object.__setattr__(self, "font", _font(font))
        rounded = {"corner_radius": corner_radius, "corners": tuple(corners)}
        for name, value in (_PLACE | rounded).items():
            object.__setattr__(self, name, value)

    def placed(
        self,
        x: float = 0.5,
        y: float = 0.5,
        width: float = 1.0,
        height: float = 1.0,
    ) -> Scene:
        """Put this scene inside another: its center at ``x``, ``y``, this wide and tall
        (fractions)."""
        if width <= 0 or height <= 0:
            raise ConfigError("A placed scene needs a width and height above 0")
        return _with(self, x=x, y=y, width=width, height=height)

    def to_data(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "type": "scene",
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "actors": [actor.to_data() for actor in self.actors],
        }
        if self.corner_radius:
            data["corner_radius"] = self.corner_radius
            data["corners"] = list(self.corners)
        for key, value in (
            ("background", self.background),
            ("font", self.font),
            ("enter", self.enter),
            ("exit", self.exit),
            ("motion", self.motion),
            ("blink", self.blink),
            ("appear", self.appear),
        ):
            if value is not None:
                data[key] = value if isinstance(value, str) else asdict(value)
        return data


SceneFunction = Callable[[], Scene]


def scene(function: SceneFunction) -> SceneFunction:
    """Mark a function as a scene, named after the function. List it in the mode's ``scenes``."""
    setattr(function, "scene_name", function.__name__)  # noqa: B010
    return function


def scene_name(value: Any) -> str:
    """The name of a scene, given its function or its name."""
    match value:
        case str():
            return value
        case _ if callable(value) and hasattr(value, "scene_name"):
            return str(getattr(value, "scene_name"))  # noqa: B009
        case _:
            raise ConfigError(f"Not a scene: {value!r} (use a function marked @scene, or its name)")


def build(function: SceneFunction) -> Scene:
    """Run a scene function and check that it made a scene."""
    made = cast(object, function())  # a scene function might return anything
    if not isinstance(made, Scene):
        raise ConfigError(f"Scene {scene_name(function)} returned {made!r}, not a Scene")
    return made


def images_in(data: dict[str, Any]) -> set[str]:
    """The images a scene (as data) shows, in it and in the scenes inside it: its shaders'
    pictures too."""
    return _named_in(data, "image", "image") | _named_in(data, "shader", "picture")


def videos_in(data: dict[str, Any]) -> set[str]:
    """The videos a scene (as data) shows, in it and in the scenes inside it."""
    return _named_in(data, "video", "video")


def shaders_in(data: dict[str, Any]) -> set[str]:
    """The shaders a scene (as data) shows, in it and in the scenes inside it."""
    return _named_in(data, "shader", "shader")


def _named_in(data: dict[str, Any], kind: str, key: str) -> set[str]:
    """The names under ``key`` of every actor of a ``kind``, in the scene and those inside it."""
    found: set[str] = set()
    for actor in data.get("actors", []):
        match actor.get("type"):
            case "scene":
                found |= _named_in(actor, kind, key)
            case str() as own if own == kind and actor.get(key) is not None:
                found.add(str(actor[key]))
            case _:
                pass
    return found
