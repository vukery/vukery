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
MOVES = (*SIDES, "fade")    # an actor enters from a side, or fades in (and exits the same ways)
LINE_HEIGHT = 1.2   # a text's lines apart, in its sizes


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


# a number, or a value a mode publishes that holds one, read as it's drawn: "{battle.x}"
Number = float | str


def _is_live(value: object) -> bool:
    return isinstance(value, str) and VALUE.fullmatch(value) is not None


def _check_numbers(what: str, **numbers: object) -> None:
    """Each is a number or a live value (``"{mode.key}"``)."""
    for name, value in numbers.items():
        if _is_live(value) or (isinstance(value, int | float) and not isinstance(value, bool)):
            continue
        raise ConfigError(
            f"{what}: {name} is a number, or a live value that holds one (\"{{mode.key}}\"), "
            f"not {value!r}"
        )


def _check_sizes(what: str, **sizes: object) -> None:
    """Each is above 0, a live value, or not given."""
    given = {name: value for name, value in sizes.items() if value is not None}
    _check_numbers(what, **given)
    for name, value in given.items():
        if not _is_live(value) and cast(float, value) <= 0:
            raise ConfigError(f"{what}: {name} must be above 0, not {value}")


# what an actor's data leaves out when it's what the media controller takes anyway
_UNSAID: dict[str, Any] = {
    "opacity": 1.0,
    "rotation": 0.0,
    "pivot": (0.5, 0.5),
    "tint": "ffffff",
    "shown": 1.0,
    "shown_from": "left",
    "will_repeat": False,
}


def _said(data: dict[str, Any]) -> dict[str, Any]:
    """An actor's data without what's unset, or set to what's taken anyway."""
    return {
        key: value
        for key, value in data.items()
        if value is not None and (key not in _UNSAID or value != _UNSAID[key])
    }


@dataclass(frozen=True)
class Move:
    """How an actor enters or exits: from or to a side, over some seconds."""

    side: str
    seconds: float = 0.3

    def __post_init__(self) -> None:
        if self.side not in MOVES:
            raise ConfigError(f"An actor enters and exits {', '.join(MOVES)}, not {self.side!r}")
        if self.seconds <= 0:
            raise ConfigError(f"An entrance or exit takes some time, not {self.seconds}")


@dataclass(frozen=True)
class Motion:
    """Where an actor moves to from where it's placed, how long it takes, and whether it repeats."""

    x: float | None             # None: it stays where its live x is
    y: float | None
    seconds: float
    will_repeat: bool = False
    will_return: bool = False   # there and back again, instead of jumping back to the start
    arch: float = 0.0    # how far over the straight line it is halfway (below 0: under it)
    will_turn: bool = False  # an image points the way it's going

    def __post_init__(self) -> None:
        if self.seconds <= 0:
            raise ConfigError(f"A move takes some time, not {self.seconds}")


def _start(value: Number) -> float | None:
    """Where a move starts across (or up): where it's placed, or None while that's a live value."""
    return None if isinstance(value, str) else value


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
    """Anything in a scene. Every actor is placed and moves the same way.

    ``x``, ``y`` and its sizes can be live values that hold numbers (``x="{battle.knight_x}"``),
    read as it's drawn, so a mode moves it by publishing them. ``opacity``: how visible it is, from
    0 to 1 (a live value too), with everything inside it."""

    x: Number = 0.5
    y: Number = 0.5
    opacity: Number = field(default=1.0, kw_only=True)
    enter: Move | None = field(default=None, kw_only=True)
    exit: Move | None = field(default=None, kw_only=True)
    motion: Motion | None = field(default=None, kw_only=True)
    blink: Blink | None = field(default=None, kw_only=True)
    appear: Appear | None = field(default=None, kw_only=True)

    def enters(self, side: str, seconds: float = 0.3) -> Self:
        """Slide in from ``side`` when the scene appears, or fade in (``"fade"``)."""
        return _with(self, enter=Move(side, seconds))

    def exits(self, side: str, seconds: float = 0.3) -> Self:
        """Slide out to ``side`` when the scene goes away, or fade out (``"fade"``)."""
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
                _start(self.x) if x is None else x,
                _start(self.y) if y is None else y,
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
    """A text. ``size`` is its height, as a fraction of its scene's: a scene 468 pixels high
    draws ``size=0.1`` letters 46.8 pixels from the top of the tallest to the bottom of the lowest
    (the font's em), at 35 points.

    A ``\n`` starts a new line, ``line_height`` sizes below the last (MPF's name); ``y`` is the
    middle of them all.

    ``outline_width``: a border this many of the display's pixels wide around each letter, in
    ``outline_color`` (MPF's names), so it reads over a busy picture.

    ``shadow_offset``: a copy of it under it (and its outline), this many of the display's pixels
    down and to the right, in ``shadow_color``, so it stands out over a picture of many colors."""

    text: str = ""
    size: Number = 0.1
    color: str = "ffffff"
    anchor: str = "center"  # left, center or right: which part of the text is at x
    # a font in assets/fonts/ by file name, or a system font; none: its scene's
    font: str | None = None
    outline_width: float = 0.0
    outline_color: str = "000000"
    shadow_offset: float = 0.0
    shadow_color: str = "000000"
    line_height: float = LINE_HEIGHT

    def __init__(  # smells fine: a game's words for a text, each by name
        self,
        text: str,
        x: Number = 0.5,
        y: Number = 0.5,
        size: Number = 0.1,
        color: str = "ffffff",
        anchor: str = "center",
        *,
        font: str | None = None,
        outline_width: float = 0.0,
        outline_color: str = "000000",
        shadow_offset: float = 0.0,
        shadow_color: str = "000000",
        line_height: float = LINE_HEIGHT,
        opacity: Number = 1.0,
        enter: Move | None = None,
        exit: Move | None = None,
        motion: Motion | None = None,
        blink: Blink | None = None,
    ):
        if line_height <= 0:
            raise ConfigError(f"A text's line_height is more than 0 sizes, not {line_height}")
        if anchor not in ("left", "center", "right"):
            raise ConfigError(f"Text anchor must be left, center or right, got {anchor!r}")
        for name, pixels in (("outline_width", outline_width), ("shadow_offset", shadow_offset)):
            if pixels < 0:
                raise ConfigError(f"A text's {name} is pixels, 0 or more, not {pixels}")
        _check_numbers(f"Text {text!r}", x=x, y=y, opacity=opacity)
        _check_sizes(f"Text {text!r}", size=size)
        for name, value in (
            ("opacity", opacity),
            ("outline_width", outline_width),
            ("outline_color", _color(outline_color)),
            ("shadow_offset", shadow_offset),
            ("shadow_color", _color(shadow_color)),
            ("line_height", line_height),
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
        if not self.shadow_offset:
            del data["shadow_offset"], data["shadow_color"]
        if self.line_height == LINE_HEIGHT:
            del data["line_height"]
        return _said(data)


@dataclass(frozen=True)
class Sheet:
    """An image's pictures side by side in one file (a sprite sheet), played one after another:
    ``columns`` across and ``rows`` down, read left to right, then top to bottom; ``frames`` of
    them (all, unless fewer), ``rate`` a second. It plays once and stays on its last picture, unless
    ``will_repeat``; ``will_return`` plays it there and back again."""

    columns: int
    rows: int = 1
    frames: int | None = None
    rate: float = 24.0
    will_repeat: bool = False
    will_return: bool = False

    def __post_init__(self) -> None:
        if self.columns < 1 or self.rows < 1:
            raise ConfigError(
                f"A sheet has 1 or more columns and rows, not {self.columns} by {self.rows}"
            )
        if self.frames is not None and not 1 <= self.frames <= self.columns * self.rows:
            raise ConfigError(
                f"A sheet of {self.columns} by {self.rows} has 1 to {self.columns * self.rows} "
                f"frames, not {self.frames}"
            )
        if self.rate <= 0:
            raise ConfigError(f"A sheet plays some pictures a second, not {self.rate}")


SHOWN_FROM = SIDES


@dataclass(frozen=True)
class Image(Actor):
    """A picture from ``assets/images/``, by file name, its center at ``x``, ``y``.

    ``width`` and ``height`` are fractions of its scene. Neither: as big as fits, in proportion.
    One: the other keeps its proportions. Both: stretched to that. The name can hold live values,
    as a text can: ``fuel-{player.level_fuel}``.

    ``crossfade``: when its name changes, the new picture fades in over the old one for this many
    seconds, instead of taking its place at once.

    ``rotation``: turned this many degrees counterclockwise, about its ``pivot`` (a point in it, as
    fractions of it from its bottom left: its middle, unless given). ``tint``: a color its own are
    multiplied by (white leaves them be). ``shown``: how much of it is shown, from 0 to 1, from its
    ``shown_from`` side: a meter. Each number can be a live value.
    """

    image: str = ""
    width: Number | None = None
    height: Number | None = None
    crossfade: float | None = None
    rotation: Number = 0.0
    pivot: tuple[float, float] = (0.5, 0.5)
    tint: str = "ffffff"
    shown: Number = 1.0
    shown_from: str = "left"
    sheet: Sheet | None = None
    frame: Number | None = None   # the sheet's frame it holds, from 0, instead of playing them

    def __init__(  # smells fine: a game's words for an image, each by name
        self,
        image: str,
        x: Number = 0.5,
        y: Number = 0.5,
        width: Number | None = None,
        height: Number | None = None,
        *,
        crossfade: float | None = None,
        opacity: Number = 1.0,
        rotation: Number = 0.0,
        pivot: tuple[float, float] = (0.5, 0.5),
        tint: str = "ffffff",
        shown: Number = 1.0,
        shown_from: str = "left",
        enter: Move | None = None,
        exit: Move | None = None,
        motion: Motion | None = None,
        blink: Blink | None = None,
    ):
        _check_image(image, crossfade)
        what = f"Image {image!r}"
        _check_numbers(what, x=x, y=y, opacity=opacity, rotation=rotation, shown=shown)
        _check_sizes(what, width=width, height=height)
        _check_look(what, pivot, shown_from)
        for name, value in (
            ("image", image),
            ("x", x),
            ("y", y),
            ("width", width),
            ("height", height),
            ("crossfade", crossfade),
            ("opacity", opacity),
            ("rotation", rotation),
            ("pivot", (float(pivot[0]), float(pivot[1]))),
            ("tint", _color(tint)),
            ("shown", shown),
            ("shown_from", shown_from),
            ("sheet", None),
            ("frame", None),
            ("enter", enter),
            ("exit", exit),
            ("motion", motion),
            ("blink", blink),
        ):
            object.__setattr__(self, name, value)

    def plays(  # smells fine: a game's words for a sprite sheet, each by name
        self,
        columns: int,
        rows: int = 1,
        frames: int | None = None,
        rate: float = 24.0,
        will_repeat: bool = False,
        will_return: bool = False,
        *,
        frame: Number | None = None,
    ) -> Self:
        """Show the pictures side by side in its file one after another (a sprite sheet): see
        ``Sheet``. It starts once it has appeared and entered, as a move does, and its
        ``width`` and ``height`` are one picture's.

        ``frame``: hold that picture instead, counted from 0, usually a live value: a meter of
        21 pictures follows ``frame="{pit.fuel}"``."""
        if frame is not None:
            _check_numbers(f"Image {self.image!r}'s sheet", frame=frame)
        sheet = Sheet(columns, rows, frames, rate, will_repeat, will_return)
        return _with(self, sheet=sheet, frame=frame)

    def to_data(self) -> dict[str, Any]:
        data = {"type": "image", **asdict(self)}
        return _said(data)


def _check_image(image: str, crossfade: float | None) -> None:
    if not isinstance(cast(object, image), str) or not image.strip():
        raise ConfigError(
            "An image is a name (a file in assets/images/, without its extension), "
            f"not {image!r}"
        )
    if crossfade is not None and crossfade <= 0:
        raise ConfigError(f"Image {image!r}: crossfade is seconds above 0, not {crossfade}")


def _check_look(what: str, pivot: tuple[float, float], shown_from: str) -> None:
    point = cast(object, pivot)
    is_point = isinstance(point, tuple | list) and len(cast(tuple[Any, ...], point)) == 2
    if not is_point or not all(isinstance(v, int | float) for v in cast(tuple[Any, ...], point)):
        raise ConfigError(f"{what}: pivot is a point in it, (x, y) from 0 to 1, not {pivot!r}")
    if shown_from not in SHOWN_FROM:
        raise ConfigError(
            f"{what}: shown_from is a side ({', '.join(SHOWN_FROM)}), not {shown_from!r}"
        )


@dataclass(frozen=True)
class Video(Actor):
    """A video from ``assets/videos/``, by file name, its center at ``x``, ``y``.

    It plays once, from the beginning, each time its scene is shown, and stays on its last picture;
    ``will_repeat`` plays it again and again. Its own sound isn't played: play a sound with it.
    ``width`` and ``height`` are an image's: neither, as big as fits; one, in proportion; both,
    stretched.
    """

    video: str = ""
    width: Number | None = None
    height: Number | None = None
    will_repeat: bool = False

    def __init__(  # smells fine: a game's words for a video, each by name
        self,
        video: str,
        x: Number = 0.5,
        y: Number = 0.5,
        width: Number | None = None,
        height: Number | None = None,
        *,
        will_repeat: bool = False,
        opacity: Number = 1.0,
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
        _check_numbers(f"Video {video!r}", x=x, y=y, opacity=opacity)
        _check_sizes(f"Video {video!r}", width=width, height=height)
        for name, value in (
            ("video", video),
            ("x", x),
            ("y", y),
            ("width", width),
            ("height", height),
            ("will_repeat", bool(will_repeat)),
            ("opacity", opacity),
            ("enter", enter),
            ("exit", exit),
            ("motion", motion),
            ("blink", blink),
        ):
            object.__setattr__(self, name, value)

    def to_data(self) -> dict[str, Any]:
        data = {"type": "video", **asdict(self)}
        return _said(data)


Point = tuple[float, float]


@dataclass(frozen=True)
class Shape(Actor):
    """A shape drawn in its scene, named after Godot's drawing calls. Its points are fractions of
    its scene, from the bottom left; sizes (a line's ``width``, a circle's ``radius``) are
    fractions of its height. Its color is 6 hex digits, or 8 to see through it (``96ff3c40``).
    It moves by as much as ``moves()`` takes it from where it's placed, as any actor does. Its
    sizes, an arc's ``start`` and ``end``, and a circle's or arc's ``x`` and ``y`` can be live
    values (``"{mode.key}"``): a ring that runs down with a timer."""

    color: str = "ffffff"

    def to_data(self) -> dict[str, Any]:
        data = {"type": type(self).__name__.lower(), **asdict(self)}
        if "points" in data:
            data["points"] = [list(point) for point in data["points"]]
        return _said(data)


@dataclass(frozen=True)
class Line(Shape):
    """A line through two points or more: Godot's ``draw_line`` and ``draw_polyline``. Its
    corners are mitred, so a thick zigzag stays whole. Drawn wide and faint, then thin and
    bright, it glows."""

    points: tuple[Point, ...] = ()
    width: Number = 0.005

    def __init__(
        self,
        *points: Point,
        color: str = "ffffff",
        width: Number = 0.005,
    ):
        _check_points("A line", points, 2)
        _check_sizes("A line", width=width)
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

    radius: Number = 0.1

    def __init__(
        self,
        x: Number = 0.5,
        y: Number = 0.5,
        radius: Number = 0.1,
        *,
        color: str = "ffffff",
    ):
        _check_numbers("A circle", x=x, y=y)
        _check_sizes("A circle", radius=radius)
        _shaped(self, x=x, y=y, radius=radius, color=_color(color))


@dataclass(frozen=True)
class Arc(Shape):
    """Part of a circle's edge, its center at ``x``, ``y``: Godot's ``draw_arc``. It runs from
    ``start`` to ``end``, in degrees counterclockwise from the right; 0 to 360 is a ring."""

    radius: Number = 0.1
    start: Number = 0.0
    end: Number = 360.0
    width: Number = 0.005

    def __init__(  # smells fine: a game's words for an arc, each by name
        self,
        x: Number = 0.5,
        y: Number = 0.5,
        radius: Number = 0.1,
        *,
        start: Number = 0.0,
        end: Number = 360.0,
        color: str = "ffffff",
        width: Number = 0.005,
    ):
        _check_numbers("An arc", x=x, y=y, start=start, end=end)
        _check_sizes("An arc", radius=radius, width=width)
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
    width: Number = 1.0
    height: Number = 1.0
    picture: str | None = None
    values: dict[str, Uniform] | None = None

    def __init__(  # smells fine: a game's words for a shader, each by name
        self,
        shader: str,
        x: Number = 0.5,
        y: Number = 0.5,
        width: Number = 1.0,
        height: Number = 1.0,
        *,
        picture: str | None = None,
        values: dict[str, Uniform] | None = None,
        opacity: Number = 1.0,
        enter: Move | None = None,
        exit: Move | None = None,
        motion: Motion | None = None,
        blink: Blink | None = None,
    ):
        _check_shader(shader, (width, height), picture, values)
        _check_numbers(f"Shader {shader!r}", x=x, y=y, opacity=opacity)
        for name, value in (
            ("opacity", opacity),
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
        return _said(data)


def _check_shader(
    shader: str,
    size: tuple[Number, Number],
    picture: str | None,
    values: dict[str, Uniform] | None,
) -> None:
    if not isinstance(cast(object, shader), str) or not shader.strip():
        raise ConfigError(
            "A shader is a name (a file in assets/shaders/, without its extension), "
            f"not {shader!r}"
        )
    _check_sizes(f"Shader {shader!r}", width=size[0], height=size[1])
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
    "opacity": 1.0,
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
    width: Number = 1.0
    height: Number = 1.0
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

    def placed(  # smells fine: a game's words for where a scene goes, each by name
        self,
        x: Number = 0.5,
        y: Number = 0.5,
        width: Number = 1.0,
        height: Number = 1.0,
        opacity: Number = 1.0,
    ) -> Scene:
        """Put this scene inside another: its center at ``x``, ``y``, this wide and tall
        (fractions), this visible (0 to 1), with everything in it. Each can be a live value: a
        scene placed at ``x="{quake.x}"`` shakes with all it holds."""
        _check_numbers("A placed scene", x=x, y=y, opacity=opacity)
        _check_sizes("A placed scene", width=width, height=height)
        return _with(self, x=x, y=y, width=width, height=height, opacity=opacity)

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
        if self.opacity != 1.0:
            data["opacity"] = self.opacity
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
