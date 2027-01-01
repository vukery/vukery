"""What a media controller knows, built only from protocol messages, and what to draw from it.

Rendering code (pyglet) reads ``MediaState``; it never talks to the engine.
``draws(display)`` flattens the scene on a display (and the actors still
exiting the one before it) into rectangles and texts, placed in fractions of
the display, with entrances, exits, moves and blinks applied. That keeps all
of it testable without a screen.
"""

import math
import string
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, replace
from types import SimpleNamespace
from typing import Any, cast

from vukery.core.yaml_values import mapping
from vukery.media.scenes import LINE_HEIGHT

# where an actor comes from or goes to, in display fractions: one display away
OFFSTAGE = {
    "left": (-1.0, 0.0),
    "right": (1.0, 0.0),
    "top": (0.0, 1.0),
    "bottom": (0.0, -1.0),
    "fade": (0.0, 0.0),     # it stays put, and fades in or out instead
}
# seconds: an image drawn longer ago than this is on a scene that has come up again: no crossfade
FRESH = 0.25
# an actor's numbers that can be live values, read as it's drawn
# an actor's numbers that can be live values, read as it's drawn
LIVE = (
    "x",
    "y",
    "width",
    "height",
    "size",
    "opacity",
    "rotation",
    "shown",
    "frame",
    "radius",
    "start",
    "end",
)
KEPT_AS = "kept_as"     # an actor with its live numbers read: the one it was read from


class _Formatter(string.Formatter):
    """Formats ``{player.score}`` text; anything missing shows as empty instead of failing."""

    def get_field(self, field_name: str, args: Any, kwargs: Any) -> Any:
        try:
            return super().get_field(field_name, args, kwargs)
        except (AttributeError, KeyError, IndexError):
            return "", field_name

    def format_field(self, value: Any, format_spec: str) -> str:
        try:
            return super().format_field(value, format_spec)
        except (TypeError, ValueError):
            return str(value)


_FORMATTER = _Formatter()


@dataclass(frozen=True)
class DrawText:
    """A text, resolved and placed: its anchor point and height in fractions of the display."""

    text: str
    x: float
    y: float
    size: float
    color: str
    anchor: str
    opacity: float = 1.0
    font: str | None = None   # the name it was given (or its scene's, its mode's, media: font:)
    outline: float = 0.0              # its outline's width, in fractions of the display's height
    outline_color: str = "000000"
    shadow: float = 0.0               # how far down and right its shadow is, the same way
    shadow_color: str = "000000"


@dataclass(frozen=True)
class DrawRect:
    """A nested scene's background: its bottom-left corner and size, in fractions of the display."""

    x: float
    y: float
    width: float
    height: float
    color: str
    opacity: float = 1.0
    radius: float = 0.0               # its rounded corners', in fractions of the display's height
    corners: tuple[str, ...] = ()     # which: bottom_left, top_left, top_right, bottom_right


# all of a picture: its left, bottom, width and height, as fractions of it
WHOLE = (0.0, 0.0, 1.0, 1.0)


@dataclass(frozen=True)
class DrawImage:
    """An image, placed: its center and size in fractions of the display, how far it's turned
    around its center, in degrees counterclockwise, the part of its picture shown (left, bottom,
    width, height, as fractions of it: a frame of a sheet, a meter's fill), and the color its own
    are multiplied by."""

    image: str
    x: float
    y: float
    width: float
    height: float
    opacity: float = 1.0
    angle: float = 0.0
    part: tuple[float, float, float, float] = WHOLE
    tint: str = "ffffff"


@dataclass(frozen=True)
class DrawVideo:
    """A video, placed: its center and size in fractions of the display, and how many seconds into
    it we are."""

    video: str
    x: float
    y: float
    width: float
    height: float
    seconds: float
    opacity: float = 1.0
    will_repeat: bool = False


@dataclass(frozen=True)
class DrawShader:
    """A shader, placed: its center and size in fractions of the display, how many seconds it's
    been shown (its ``iTime``), the picture it reads (``iChannel0``), and its own uniforms, by
    name, with their values filled in."""

    shader: str
    x: float
    y: float
    width: float
    height: float
    seconds: float
    picture: str | None = None
    values: tuple[tuple[str, float | tuple[float, ...]], ...] = ()
    opacity: float = 1.0


@dataclass(frozen=True)
class DrawShape:
    """A shape, placed: what it is (``line``, ``polygon``, ``circle`` or ``arc``), its points (a
    circle's or an arc's center) in fractions of the display, its color and how visible it is,
    and its sizes as fractions of the display's height: a line's or an arc's width, a circle's or
    an arc's radius. An arc runs from ``start`` to ``end``, in degrees."""

    shape: str
    points: tuple[tuple[float, float], ...]
    color: str
    opacity: float = 1.0
    width: float = 0.0
    radius: float = 0.0
    start: float = 0.0
    end: float = 360.0


Draw = DrawText | DrawRect | DrawImage | DrawVideo | DrawShader | DrawShape


@dataclass(frozen=True)
class Page:
    """A whole scene as it's drawn now, and how far it's moved from its place, in displays. There's
    one on a display, or more while one pushes another out."""

    background: str | None            # none: drawn over what's there (the overlays)
    draws: tuple[Draw, ...]
    dx: float = 0.0
    dy: float = 0.0

    def moved(self, dx: float, dy: float) -> Page:
        return replace(self, dx=self.dx + dx, dy=self.dy + dy)

    @property
    def is_in_view(self) -> bool:
        return abs(self.dx) < 1 and abs(self.dy) < 1


@dataclass(frozen=True)
class _Push:
    """A scene sliding in from a side, and the pages it's pushing out, as they were."""

    enter: dict[str, Any]
    at: float
    pages: tuple[Page, ...]


def image_box(actor: dict[str, Any], region: tuple[float, float], pixels: tuple[float, float],
              aspect: float) -> tuple[float, float]:
    """An image's width and height in display fractions, inside a region (``width``, ``height`` of
    the display), given the image's size in pixels and the display's aspect (its width / height).

    Neither size given: as big as fits, in proportion. One: the other follows. Both: stretched."""
    ratio = pixels[0] / pixels[1] if pixels[1] else 1.0   # the image's width / height
    match _given(actor, "width", region[0]), _given(actor, "height", region[1]):
        case None, None:
            return _fit(region, ratio, aspect)
        case float() as width, None:
            return width, width * aspect / ratio
        case None, float() as height:
            return height * ratio / aspect, height
        case width, height:
            return width or 0.0, height or 0.0


def _given(actor: dict[str, Any], side: str, size: float) -> float | None:
    """An image's own width or height, in display fractions, if it says."""
    given: Any = actor.get(side)
    return None if given is None else float(given) * size


def _fit(region: tuple[float, float], ratio: float, aspect: float) -> tuple[float, float]:
    """As big as fits in the region, in proportion."""
    width, height = region
    if width * aspect / height > ratio:            # the region is wider than the image
        return height * ratio / aspect, height
    return width, width * aspect / ratio


def _ease_out(p: float) -> float:
    return 1 - (1 - p) ** 2


def _ease_in(p: float) -> float:
    return p * p


def _progress(elapsed: float, move: dict[str, Any]) -> float:
    return min(max(elapsed / float(move["seconds"]), 0.0), 1.0)


def _leg(motion: dict[str, Any], t: float) -> tuple[float, bool]:
    """How far along its move an actor is after ``t`` seconds (0 to 1), and whether it's on the
    way back."""
    legs = max(t, 0.0) / float(motion["seconds"])   # how many moves' worth of time has passed
    if motion.get("will_repeat"):
        legs %= 2 if motion.get("will_return") else 1
    elif legs >= (2 if motion.get("will_return") else 1):
        legs = 0.0 if motion.get("will_return") else 1.0
    returning = legs > 1
    return (2 - legs if returning else legs), returning


def _moved(actor: dict[str, Any], t: float) -> tuple[float, float]:
    """Where an actor is ``t`` seconds into its move (from where it's placed)."""
    x0, y0 = float(actor.get("x", 0.5)), float(actor.get("y", 0.5))
    motion = actor.get("motion")
    if not motion:
        return x0, y0
    p, _ = _leg(motion, t)
    over = 4 * float(motion.get("arch", 0.0)) * p * (1 - p)    # a parabola: all of it halfway
    x1, y1 = _to(actor, "x"), _to(actor, "y")
    return x0 + (x1 - x0) * p, y0 + (y1 - y0) * p + over


def _to(actor: dict[str, Any], side: str) -> float:
    """Where an actor's move goes across (or up): where it's placed, if the move says none (it's
    placed by a live value)."""
    end = actor["motion"].get(side)
    return float(actor.get(side, 0.5)) if end is None else float(end)


def _heading(actor: dict[str, Any], t: float, shape: float) -> float:
    """The way an actor that turns is going, in degrees counterclockwise from the right. ``shape``:
    its scene's width / height, as it looks on the display."""
    motion = actor.get("motion")
    if not motion or not motion.get("will_turn"):
        return 0.0
    p, returning = _leg(motion, t)
    dx = (_to(actor, "x") - float(actor.get("x", 0.5))) * shape
    climb = 4 * float(motion.get("arch", 0.0)) * (1 - 2 * p)
    dy = _to(actor, "y") - float(actor.get("y", 0.5)) + climb
    if returning:
        dx, dy = -dx, -dy
    return math.degrees(math.atan2(dy, dx))


def _opacity(actor: dict[str, Any], t: float) -> float:
    """How visible a blinking actor is ``t`` seconds into its blinking: on first, then off."""
    blink = actor.get("blink")
    if not blink or t < 0:
        return 1.0
    every = float(blink["every"])
    if blink.get("times") is not None and t >= 2 * every * int(blink["times"]):
        return 1.0                           # done blinking
    phase = t % (2 * every)
    if blink.get("will_fade"):                    # out, then back in
        return 1 - phase / every if phase < every else phase / every - 1
    return 1.0 if phase < every else 0.0


Part = tuple[float, float, float, float]   # left, bottom, width, height, as fractions of a picture


def _cell(sheet: Any, t: float, held: Any = None) -> Part:
    """The frame of a sheet shown ``t`` seconds into it, or the one it ``held``: all of the
    picture, for an image with none."""
    if not sheet:
        return WHOLE
    columns, rows = int(sheet["columns"]), int(sheet.get("rows") or 1)
    frames = int(sheet.get("frames") or columns * rows)
    if held is None:
        number = _frame_number(sheet, frames, t)
    else:
        number = min(max(int(float(held)), 0), frames - 1)
    column, row = number % columns, number // columns      # rows are counted from the top
    return column / columns, 1 - (row + 1) / rows, 1 / columns, 1 / rows


def _frame_number(sheet: dict[str, Any], frames: int, t: float) -> int:
    """Which of a sheet's frames is shown ``t`` seconds in: once through, then the last, unless it
    repeats; there and back, with ``will_return``."""
    played = int(max(t, 0.0) * float(sheet.get("rate") or 24.0))
    is_repeating = bool(sheet.get("will_repeat"))
    if not sheet.get("will_return"):
        return played % frames if is_repeating else min(played, frames - 1)

    there_and_back = max(2 * frames - 2, 1)
    played = played % there_and_back if is_repeating else min(played, there_and_back)
    return played if played < frames else there_and_back - played


def _shown(actor: dict[str, Any]) -> Part:
    """The part of a picture (a frame of it) a meter shows: ``shown`` of it, from its side."""
    shown = min(max(float(actor.get("shown", 1.0)), 0.0), 1.0)
    match actor.get("shown_from", "left"):
        case "right":
            return 1 - shown, 0.0, shown, 1.0
        case "top":
            return 0.0, 1 - shown, 1.0, shown
        case "bottom":
            return 0.0, 0.0, 1.0, shown
        case _:
            return 0.0, 0.0, shown, 1.0


def _within(cell: Part, crop: Part) -> Part:
    """A part of a frame, as a part of the whole picture."""
    left, bottom, width, height = cell
    return left + crop[0] * width, bottom + crop[1] * height, crop[2] * width, crop[3] * height


def _middle(crop: Part, box: tuple[float, float]) -> tuple[float, float]:
    """The middle of what a meter shows, from the image's middle, in the display's fractions."""
    return (crop[0] + crop[2] / 2 - 0.5) * box[0], (crop[1] + crop[3] / 2 - 0.5) * box[1]


def _pivot(actor: dict[str, Any], box: tuple[float, float]) -> tuple[float, float]:
    """What an image turns about, from its middle, in the display's fractions."""
    px, py = actor.get("pivot") or (0.5, 0.5)
    return (float(px) - 0.5) * box[0], (float(py) - 0.5) * box[1]


def _turned(
    at: tuple[float, float],
    pivot: tuple[float, float],
    angle: float,
    aspect: float,
) -> tuple[float, float]:
    """Where a point of an image (from its middle) is once it's turned ``angle`` degrees
    counterclockwise about its pivot. ``aspect``: the display's width / height, so it turns as it
    looks, not in fractions."""
    if not angle:
        return at
    turn = math.radians(angle)
    x, y = (at[0] - pivot[0]) * aspect, at[1] - pivot[1]
    turned_x = x * math.cos(turn) - y * math.sin(turn)
    turned_y = x * math.sin(turn) + y * math.cos(turn)
    return pivot[0] + turned_x / aspect, pivot[1] + turned_y


Placed = tuple[float, float, "_Clock", float]   # how far from its place, its clock, how visible


def _later(placed: Placed, after: float) -> Placed:
    """A placement whose clock, for what's inside it, starts ``after`` seconds later."""
    dx, dy, clock, seen = placed
    return dx, dy, replace(clock, since_shown=clock.since_shown - after), seen


def _seen(move: dict[str, Any], p: float) -> float:
    """How visible an actor is ``p`` of the way through fading in (or anything else: all)."""
    return p if move["side"] == "fade" else 1.0


def _shifted(item: Draw, dx: float, dy: float) -> Draw:
    """An item moved by a page that's sliding."""
    if isinstance(item, DrawShape):
        return replace(item, points=tuple((x + dx, y + dy) for x, y in item.points))
    return replace(item, x=item.x + dx, y=item.y + dy)


def _appearing(actor: dict[str, Any], t: float) -> float:
    """How visible an actor is ``t`` seconds after it appeared: not at all before or once its
    seconds are up, fading over the last of them."""
    appear = actor.get("appear")
    if not appear:
        return 1.0
    if t < 0:
        return 0.0
    if appear.get("seconds") is None:
        return 1.0

    left = float(appear["seconds"]) - t
    fade = float(appear.get("fade") or 0.0)
    return max(0.0, min(1.0, left / fade)) if fade else float(left > 0)


def longest_exit(data: dict[str, Any]) -> float:
    """How long a scene's exits take: its own, its actors', and those inside nested scenes."""
    own = float(mapping(data.get("exit")).get("seconds", 0.0))
    return max([own, *(longest_exit(actor) for actor in data.get("actors", []))])


def _volume(value: Any) -> float:
    """A volume from the engine, from 0.0 to 1.0 (anything else: full)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return 1.0
    return min(max(float(value), 0.0), 1.0)


def _names(value: Any) -> list[str]:
    """A list of scene names from a message (anything else: none)."""
    if not isinstance(value, list):
        return []
    return [str(name) for name in cast(list[Any], value)]


class _Keeping:
    """What a media controller keeps of what the engine says, and all of it, from the start, as
    it connects."""

    volume = 1.0                              # how loud everything plays: the setting
    font: str | None = None                   # media: font:
    current: int | None = None
    connected = False
    # the machine's under way: not still waiting for its displays to load
    started = False
    engine_stopped = False
    screenshot_folder: str | None = None      # where to save the windows, as they're next drawn

    def __init__(self, now: Callable[[], float] = time.monotonic, audio: bool = False) -> None:
        self.now = now
        # this media controller plays sound: keep its sound messages for the mixer
        self.audio = audio
        self._new_scenes()
        self._new_showing()
        self._new_sounds()
        self.players: dict[int, dict[str, Any]] = {}
        self.values: dict[str, dict[str, Any]] = {}   # what modes published: {high_score.initials}

    def _new_scenes(self) -> None:
        self.displays: dict[str, dict[str, Any]] = {}
        self.scenes: dict[str, dict[str, Any]] = {}
        self.fonts: dict[str, dict[str, Any]] = {}     # assets/fonts/: name -> file and family
        # assets/images/: name -> file, width and height
        self.images: dict[str, dict[str, Any]] = {}
        self.videos: dict[str, dict[str, Any]] = {}    # assets/videos/: the same
        self.shaders: dict[str, dict[str, Any]] = {}   # assets/shaders/: name -> file
        self._crossfades: dict[int, _Crossfade] = {}   # by the image actor's data

    def _new_showing(self) -> None:
        self.showing: dict[str, str | None] = {}
        self.shown_at: dict[str, float] = {}
        # displays whose scene was already up when we connected: no entrances
        self.settled: set[str] = set()
        # display -> (scene, left, shown, settled)
        self.leaving: dict[str, tuple[str, float, float, bool]] = {}
        self.pushes: dict[str, _Push] = {}             # displays with a scene sliding in
        self.overlays: dict[str, list[str]] = {}       # display -> its overlays, lowest first
        # (display, overlay) -> when it was shown; and the ones already up when we connected
        self.overlaid_at: dict[tuple[str, str], float] = {}
        self.settled_overlays: set[tuple[str, str]] = set()

    def _new_sounds(self) -> None:
        self.tracks: dict[str, dict[str, Any]] = {}
        self.sound_files: dict[str, dict[str, Any]] = {}
        # the sounds the engine played, latest last
        self.played: deque[dict[str, Any]] = deque(maxlen=1000)
        # for the mixer, until it takes them
        self.sound_messages: deque[dict[str, Any]] = deque()

    def _welcome(self, message: dict[str, Any]) -> None:
        """Everything, from the start: connected, or connected again."""
        self._welcome_scenes(message)
        self._welcome_showing(message)
        players = mapping(message.get("players"))
        self.players = {int(k): mapping(v) for k, v in players.items()}
        self.current = message.get("player")
        self.values = {
            str(k): dict(mapping(v)) for k, v in mapping(message.get("values")).items()
        }
        self._welcome_sounds(message)
        self.started = message.get("started") is not False
        self.connected = True

    def _welcome_scenes(self, message: dict[str, Any]) -> None:
        self.displays = mapping(message.get("displays"))
        self.scenes = mapping(message.get("scenes"))
        self._crossfades.clear()             # they were the old scenes' images
        font = message.get("font")
        self.font = font if isinstance(font, str) else None
        self.fonts = mapping(message.get("fonts"))
        self.images = mapping(message.get("images"))
        self.videos = mapping(message.get("videos"))
        self.shaders = mapping(message.get("shaders"))

    def _welcome_showing(self, message: dict[str, Any]) -> None:
        self.showing = {str(k): v for k, v in mapping(message.get("showing")).items()}
        self.shown_at = dict.fromkeys(self.showing, self.now())
        self.settled = set(self.showing)  # already in place: no entrances
        self.overlays = {
            str(display): _names(names)
            for display, names in mapping(message.get("overlays")).items()
        }
        self.overlaid_at = {
            (display, name): self.now()
            for display, names in self.overlays.items()
            for name in names
        }
        self.settled_overlays = set(self.overlaid_at)
        self.pushes.clear()

    def _welcome_sounds(self, message: dict[str, Any]) -> None:
        self.tracks = mapping(message.get("tracks"))
        self.sound_files = mapping(message.get("sounds"))
        self.volume = _volume(message.get("volume", 1.0))
        # start over with what's playing now (connected late, or the engine restarted)
        if self.audio:
            self.sound_messages.clear()
            self.sound_messages.extend(message.get("playing") or [])


class _Receiving(_Keeping):
    """What the engine has said, kept as it says it."""

    def apply(self, message: dict[str, Any]) -> None:
        match message:
            case {"type": "welcome"}:
                self._welcome(message)
            case {"type": "show", "display": str() as display, "scene": scene}:
                self._show(display, scene, mapping(message.get("enter")))
            case {"type": "overlays", "display": str() as display, "scenes": names}:
                self._overlay(display, _names(names))
            case _:
                self._apply_players(message)

    def _apply_players(self, message: dict[str, Any]) -> None:
        match message:
            case {"type": "player", "number": int() as number, "vars": dict()}:
                self._player_changed(number, mapping(message["vars"]))
            case {"type": "turn", "number": number}:
                self._turn(number)
            case {"type": "values", "mode": str() as mode, "values": dict()}:
                self.values.setdefault(mode, {}).update(mapping(message["values"]))
            case _:
                self._apply_sounds(message)

    def _player_changed(self, number: int, variables: dict[str, Any]) -> None:
        if number == 1 and self.current is None:      # a new game: the last one's go
            self.players = {}
        self.players.setdefault(number, {}).update(variables)

    def _turn(self, number: Any) -> None:
        """A player's turn: none, once the game's over. Its players stay, for attract to show the
        last game's scores, until the next game's first player."""
        self.current = number

    def _apply_sounds(self, message: dict[str, Any]) -> None:
        match message:
            case {"type": "sound", "action": str() as action}:
                if action == "play":
                    self.played.append(message)
                if self.audio:
                    self.sound_messages.append(message)
            case {"type": "volume", "volume": int() | float() as volume}:
                self.volume = _volume(volume)
            case _:
                self._apply_machine(message)

    def _apply_machine(self, message: dict[str, Any]) -> None:
        match message:
            case {"type": "started"}:
                self.started = True
            case {"type": "bye"}:
                self.engine_stopped = True
            case {"type": "screenshot", "folder": str() as folder}:
                self.screenshot_folder = folder       # taken as the windows are next drawn
            case _:
                pass  # unknown messages are ignored, so the protocol can grow

    def _show(self, display: str, scene: Any, enter: dict[str, Any]) -> None:
        """A display's scene changed: ``enter`` says how the new one comes in, if it slides in."""
        previous = self.showing.get(display)
        if enter:
            self._push(display, enter)
        else:
            self.pushes.pop(display, None)
        if previous and previous != scene and not enter and self._exits(previous):
            self._leave(display, previous)
        self.showing[display] = scene
        self.shown_at[display] = self.now()
        self.settled.discard(display)

    def _exits(self, scene: str) -> bool:
        return longest_exit(self.scenes.get(scene, {})) > 0

    def _push(self, display: str, enter: dict[str, Any]) -> None:
        """Everything there goes with it, so nothing exits on its own, but the overlays, which
        stay."""
        pages = tuple(
            page
            for page in self.pages(display)
            if page.is_in_view and page.background is not None
        )
        self.pushes[display] = _Push(enter, self.now(), pages)
        self.leaving.pop(display, None)

    def _leave(self, display: str, previous: str) -> None:
        """The scene before goes, its actors with exits moving off."""
        self.leaving[display] = (
            previous,
            self.now(),
            self.shown_at.get(display, self.now()),
            display in self.settled,
        )

    def _overlay(self, display: str, overlays: list[str]) -> None:
        for name in overlays:
            self.overlaid_at.setdefault((display, name), self.now())
        for name in set(self.overlays.get(display, [])) - set(overlays):
            self.overlaid_at.pop((display, name), None)
            self.settled_overlays.discard((display, name))
        self.overlays[display] = overlays

    def pages(self, display: str, now: float | None = None) -> list[Page]:
        raise NotImplementedError     # MediaState's


class _Filling(_Receiving):
    """Texts and colors with what modes and players say filled in."""

    def _fill(self, text: str) -> str:
        """Text with its live values filled in: ``{player.score:,}``, ``{high_score.initials}``."""
        return _FORMATTER.format(
            text,
            **self._modes(),
            player=self._player(),
            players=self._players(),
        )

    def _color(self, value: Any, default: str) -> tuple[str, float]:
        """A color as drawn, and how solid it is (0 to 1): 6 or 8 hex digits, or a published value
        (``{maintenance.background}``) that holds them. A value that isn't a color (yet) gives
        ``default``."""
        text = "" if value is None else str(value)
        if text.startswith("{"):
            text = self._fill(text)
        text = text.lstrip("#").lower()
        if len(text) not in (6, 8) or any(c not in "0123456789abcdef" for c in text):
            return default, 1.0
        return text[:6], int(text[6:] or "ff", 16) / 255

    def _modes(self) -> dict[str, SimpleNamespace]:
        """What each mode published, by mode name: ``{high_score.initials}``."""
        return {mode: SimpleNamespace(**values) for mode, values in self.values.items()}

    def _players(self) -> dict[int, SimpleNamespace]:
        """Every player's variables, by number: ``{players[2].score}``."""
        return {
            number: SimpleNamespace(**variables, number=number)
            for number, variables in self.players.items()
        }

    def _player(self) -> SimpleNamespace:
        return SimpleNamespace(**self.players.get(self.current or 0, {}), number=self.current or "")


class _Picturing(_Filling):
    """Images and videos placed, and images crossfading from one picture to the next."""

    _aspect = 800 / 480                       # the display being drawn: its width / height
    _pixels_high = 480.0                      # and its height, in pixels

    def _images(self, actor: dict[str, Any], spot: _Spot, frame: _Frame) -> list[Draw]:
        """An image, over the one it's crossfading from, if it is."""
        name = self._image_name(actor)
        if name is None or not all(_shown(actor)[2:]):
            return []
        before, done = self._fading(actor, name)
        shown = self._picture(actor, name, spot, frame)
        if before is None:
            return [shown]
        return [self._picture(actor, before, spot, frame), replace(shown, opacity=spot.seen * done)]

    def _picture(self, actor: dict[str, Any], name: str, spot: _Spot, frame: _Frame) -> DrawImage:
        """An image's picture placed: one frame of its sheet, as much of it as it shows, turned
        about its pivot and tinted."""
        _, _, width, height = frame.region
        cell, crop = _cell(actor.get("sheet"), spot.t, actor.get("frame")), _shown(actor)
        box = self._image_box(actor, name, (width, height), cell)
        heading = _heading(actor, spot.t, width * self._aspect / height)
        angle = heading + float(actor.get("rotation") or 0.0)
        dx, dy = _turned(_middle(crop, box), _pivot(actor, box), angle, self._aspect)
        tint, _ = self._color(actor.get("tint"), "ffffff")

        x, y = spot.x + dx, spot.y + dy
        size = box[0] * crop[2], box[1] * crop[3]
        return DrawImage(name, x, y, *size, spot.seen, angle, _within(cell, crop), tint)

    def _image_name(self, actor: dict[str, Any]) -> str | None:
        """The picture an image shows: none for a value that names no picture (yet)."""
        name = str(actor["image"])
        if "{" not in name:
            return name
        name = self._fill(name)
        return name if name in self.images else None

    def _video(self, actor: dict[str, Any], spot: _Spot, frame: _Frame) -> list[Draw]:
        name = str(actor["video"])
        known = mapping(self.videos.get(name))
        if not known:
            return []
        pixels = (float(known.get("width", 1)), float(known.get("height", 1)))
        w, h = image_box(actor, frame.region[2:], pixels, self._aspect)
        seconds = max(spot.t, 0.0)
        will_repeat = bool(actor.get("will_repeat"))
        return [DrawVideo(name, spot.x, spot.y, w, h, seconds, spot.seen, will_repeat)]

    def _image_box(
        self,
        actor: dict[str, Any],
        name: str,
        region: tuple[float, float],
        cell: Part,
    ) -> tuple[float, float]:
        """An image's size, all of it (one frame of a sheet), in the display's fractions."""
        known = mapping(self.images.get(name))
        pixels = (float(known.get("width", 1)) * cell[2], float(known.get("height", 1)) * cell[3])
        return image_box(actor, region, pixels, self._aspect)

    def _fading(self, actor: dict[str, Any], name: str) -> tuple[str | None, float]:
        """The picture it's fading from (none: no picture by that name), and how far."""
        if not (seconds := float(actor.get("crossfade") or 0)):
            return None, 1.0
        before, done = self._crossfade(actor, name, seconds)
        return (before, done) if before in self.images else (None, 1.0)

    def _crossfade(
        self,
        actor: dict[str, Any],
        name: str,
        seconds: float,
    ) -> tuple[str | None, float]:
        """The picture an image is fading from (none) and how far it has faded in (0 to 1). One
        that wasn't drawn a moment ago (its scene just came up) starts as it is, with no fade."""
        now = self.now()
        kept = self._kept(actor, name, now)
        if kept.name != name:
            kept.before, kept.name, kept.at = kept.name, name, now
        kept.drawn_at = now

        done = min((now - kept.at) / seconds, 1.0)
        if done >= 1:
            kept.before = None
        return kept.before, done

    def _kept(self, actor: dict[str, Any], name: str, now: float) -> _Crossfade:
        key = int(actor.get(KEPT_AS) or id(actor))
        kept = self._crossfades.get(key)
        if kept is None or now - kept.drawn_at > FRESH:
            kept = self._crossfades[key] = _Crossfade(name, None, now, now)
        return kept


class _Shading(_Picturing):
    """Shaders placed, with the picture each reads and its uniforms filled in."""

    def _shader(self, actor: dict[str, Any], spot: _Spot, frame: _Frame) -> list[Draw]:
        name = str(actor["shader"])
        picture = self._shown_picture(actor.get("picture"))
        # one that reads a picture isn't drawn while its name names none, as an image isn't
        if name not in self.shaders or (picture is None and actor.get("picture") is not None):
            return []

        _, _, width, height = frame.region
        values = mapping(actor.get("values"))
        filled = ((uniform, self._uniform(raw)) for uniform, raw in values.items())
        return [
            DrawShader(
                name,
                spot.x,
                spot.y,
                float(actor.get("width", 1.0)) * width,
                float(actor.get("height", 1.0)) * height,
                max(spot.t, 0.0),
                picture,
                tuple((uniform, value) for uniform, value in filled if value is not None),
                spot.seen,
            )
        ]

    def _shown_picture(self, name: Any) -> str | None:
        """The picture a shader reads: none for a value that names no picture (yet)."""
        if name is None:
            return None
        text = str(name)
        if "{" in text:
            text = self._fill(text)
        return text if text in self.images else None

    def _uniform(self, raw: Any) -> float | tuple[float, ...] | None:
        """A uniform's value: a number, numbers (a vector), or a live value that holds a number.
        None for one that doesn't (yet): the shader's own default stays."""
        match raw:
            case bool() | int() | float():
                return float(raw)
            case list() | tuple() if all(isinstance(v, int | float) for v in cast(list[Any], raw)):
                return tuple(float(v) for v in cast(list[Any], raw))
            case str():
                return _number(self._fill(raw))
            case _:
                return None


def _number(text: str) -> float | None:
    """A live value's number; None for one that isn't a number (yet)."""
    try:
        return float(text)
    except ValueError:
        return None


class _Shaping(_Shading):
    """Shapes placed: their points moved with them, in the display's fractions."""

    def _shape(self, actor: dict[str, Any], spot: _Spot, frame: _Frame) -> list[Draw]:
        cx, cy, width, height = frame.region
        # how far it has moved (entering, exiting, moves) from where it's placed
        dx = spot.x - (cx + (float(actor.get("x", 0.5)) - 0.5) * width)
        dy = spot.y - (cy + (float(actor.get("y", 0.5)) - 0.5) * height)
        corners = actor.get("points") or [[actor.get("x", 0.5), actor.get("y", 0.5)]]
        points = tuple(
            (cx + (float(x) - 0.5) * width + dx, cy + (float(y) - 0.5) * height + dy)
            for x, y in corners
        )
        color, solid = self._color(actor.get("color"), "ffffff")
        sizes = {key: float(actor[key]) * height for key in ("width", "radius") if key in actor}
        turns = {key: float(actor[key]) for key in ("start", "end") if key in actor}
        return [DrawShape(str(actor["type"]), points, color, spot.seen * solid, **sizes, **turns)]


class _Flattening(_Shaping):
    """A scene flattened into what to draw, where it is now: each actor placed, moved, blinked,
    entering and exiting."""

    def _flatten(self, scene: dict[str, Any], clock: _Clock, frame: _Frame) -> list[Draw]:
        """Place a scene's actors in its frame.

        For a scene that's going away (``clock.since_left`` set), only actors with an
        exit (or inside one that has) are drawn, moving off.
        """
        frame = replace(frame, font=scene.get("font") or frame.font)
        out = self._backdrop(scene, frame)
        for actor in scene.get("actors", []):
            out += self._actor(actor, clock, frame)
        return out

    def _backdrop(self, scene: dict[str, Any], frame: _Frame) -> list[Draw]:
        """A nested scene's background (the display's own scene's is the display's)."""
        background, solid = self._color(scene.get("background"), "")
        if not background or frame.is_top:
            return []
        cx, cy, width, height = frame.region
        seen = frame.opacity * solid
        rect = DrawRect(cx - width / 2, cy - height / 2, width, height, background, seen)
        if radius := float(scene.get("corner_radius") or 0):
            corners = tuple(str(corner) for corner in scene.get("corners") or ())
            rect = replace(rect, radius=radius * height, corners=corners)
        return [rect]

    def _actor(self, given: dict[str, Any], clock: _Clock, frame: _Frame) -> list[Draw]:
        """An actor, with its live numbers read, placed and drawn."""
        actor = self._resolved(given)
        return [] if actor is None else self._placed_actor(actor, clock, frame)

    def _placed_actor(self, actor: dict[str, Any], clock: _Clock, frame: _Frame) -> list[Draw]:
        entrance = float(actor["enter"]["seconds"]) if "enter" in actor and clock.entering else 0.0
        placed = _placement(actor, clock, entrance)
        if placed is None:
            return []
        # moves and blinks start once it has appeared and entered, as does what's inside it
        after = float(mapping(actor.get("appear")).get("after") or 0.0)
        spot = _spot(actor, clock.since_shown - entrance - after, frame, _later(placed, after))
        if spot is None:
            return []
        draw = {
            "text": self._text,
            "image": self._images,
            "video": self._video,
            "shader": self._shader,
            "line": self._shape,
            "polygon": self._shape,
            "circle": self._shape,
            "arc": self._shape,
            "scene": self._scene,
        }.get(str(actor.get("type")))
        return [] if draw is None else draw(actor, spot, frame)

    def _resolved(self, actor: dict[str, Any]) -> dict[str, Any] | None:
        """An actor with its live numbers (``x="{battle.x}"``) read. None while one of them isn't
        a number yet: it isn't drawn, as an image whose name names no picture isn't."""
        live = {key: actor[key] for key in LIVE if isinstance(actor.get(key), str)}
        if not live:
            return actor
        numbers = {key: _number(self._fill(str(value))) for key, value in live.items()}
        if None in numbers.values():
            return None
        return actor | numbers | {KEPT_AS: id(actor)}

    def _text(self, actor: dict[str, Any], spot: _Spot, frame: _Frame) -> list[Draw]:
        color, solid = self._color(actor.get("color"), "ffffff")
        outline_color, _ = self._color(actor.get("outline_color"), "000000")
        shadow_color, _ = self._color(actor.get("shadow_color"), "000000")
        lines = self._fill(str(actor["text"])).split("\n")
        size = float(actor.get("size", 0.1)) * frame.region[3]
        gap = size * float(actor.get("line_height", LINE_HEIGHT))
        top = spot.y + gap * (len(lines) - 1) / 2     # y is the middle of them all

        return [
            DrawText(
                line,
                spot.x,
                top - gap * number,
                size,
                color,
                str(actor.get("anchor", "center")),
                spot.seen * solid,
                actor.get("font") or frame.font,
                float(actor.get("outline_width") or 0) / self._pixels_high,
                outline_color,
                float(actor.get("shadow_offset") or 0) / self._pixels_high,
                shadow_color,
            )
            for number, line in enumerate(lines)
        ]

    def _scene(self, actor: dict[str, Any], spot: _Spot, frame: _Frame) -> list[Draw]:
        """A scene inside the scene: everything in it is placed in its region."""
        _, _, width, height = frame.region
        region = (
            spot.x,
            spot.y,
            float(actor.get("width", 1.0)) * width,
            float(actor.get("height", 1.0)) * height,
        )
        return self._flatten(actor, spot.clock, _Frame(region, spot.seen, frame.font))

class MediaState(_Flattening):
    def background(self, display: str) -> str:
        """The color behind the display's scene. A see-through one shows the black under it."""
        scene = self.scenes.get(self.showing.get(display) or "")
        color, solid = self._color(scene.get("background") if scene else None, "000000")
        rgb = bytes.fromhex(color)
        return bytes(round(part * solid) for part in rgb).hex()

    def pages(self, display: str, now: float | None = None) -> list[Page]:
        """What to draw on ``display`` now: its scene, over any it's still pushing out, then its
        overlays, over everything."""
        now = self.now() if now is None else now
        page = Page(self.background(display), tuple(self._scene_draws(display, now)))
        overlays = self._overlay_pages(display, now)
        push = self._push_on(display, now)
        if push is None:
            return [page, *overlays]
        return [*_pushing(push, now, page), *overlays]

    def _push_on(self, display: str, now: float) -> _Push | None:
        """The display's scene sliding in, unless there's none, or it's in (then it's over)."""
        push = self.pushes.get(display)
        if push is not None and _progress(now - push.at, push.enter) >= 1:
            del self.pushes[display]
            return None
        return push

    def _overlay_pages(self, display: str, now: float) -> list[Page]:
        """The overlays on ``display``, lowest first: no background of their own but where they
        say, and they stay put while scenes push one another out under them."""
        pages: list[Page] = []
        for name in self.overlays.get(display, []):
            scene = self.scenes.get(name)
            if not scene:
                continue
            shown = self.overlaid_at.get((display, name), now)
            entering = (display, name) not in self.settled_overlays
            clock = _Clock(now - shown, None, entering)
            pages.append(Page(None, tuple(self._flatten(scene, clock, _Frame(font=self.font)))))
        return pages

    def draws(self, display: str, now: float | None = None) -> list[Draw]:
        """Everything to draw on ``display`` now, in order, where it is now."""
        pages = self.pages(display, now)
        return [_shifted(item, page.dx, page.dy) for page in pages for item in page.draws]

    def _scene_draws(self, display: str, now: float) -> list[Draw]:
        """The scene, then any actors still exiting the one before it."""
        size = mapping(self.displays.get(display))
        self._pixels_high = float(size.get("height", 480) or 480)
        self._aspect = float(size.get("width", 800)) / self._pixels_high
        scene = self.scenes.get(self.showing.get(display) or "")
        settled = display in self.settled
        clock = _Clock(now - self.shown_at.get(display, now), None, not settled)
        drawn = self._flatten(scene, clock, _Frame(font=self.font, is_top=True)) if scene else []
        return drawn + self._leaving_draws(display, now)

    def _leaving_draws(self, display: str, now: float) -> list[Draw]:
        """The actors still exiting the scene before."""
        if display not in self.leaving:
            return []
        name, left_at, shown_at, settled = self.leaving[display]
        gone = self.scenes.get(name, {})
        if now - left_at >= longest_exit(gone):
            del self.leaving[display]
            return []
        clock = _Clock(now - shown_at, now - left_at, not settled)
        return self._flatten(gone, clock, _Frame(font=self.font, is_top=True))

    def texts(self, display: str) -> list[DrawText]:
        """The texts you could see on ``display`` now (what ``GameRig.screen()`` reads)."""
        return [
            item for item in self.draws(display) if isinstance(item, DrawText) and item.opacity > 0
        ]

    def pictures(self, display: str) -> list[DrawImage]:
        """The images you could see on ``display`` now (what ``GameRig.images()`` reads)."""
        return [
            item for item in self.draws(display) if isinstance(item, DrawImage) and item.opacity > 0
        ]

    def shapes_on(self, display: str) -> list[DrawShape]:
        """The shapes you could see on ``display`` now (what ``GameRig.shapes()`` reads)."""
        drawn = self.draws(display)
        return [item for item in drawn if isinstance(item, DrawShape) and item.opacity > 0]

    def shaders_on(self, display: str) -> list[DrawShader]:
        """The shaders you could see on ``display`` now (what ``GameRig.shaders()`` reads)."""
        drawn = self.draws(display)
        return [item for item in drawn if isinstance(item, DrawShader) and item.opacity > 0]


def _pushing(push: _Push, now: float, page: Page) -> list[Page]:
    """A scene sliding in, and the pages it pushes out, where they are now."""
    x, y = OFFSTAGE[push.enter["side"]]
    done = _ease_out(_progress(now - push.at, push.enter))
    left = 1 - done
    leaving = [gone.moved(-x * done, -y * done) for gone in push.pages]
    return [*leaving, page.moved(x * left, y * left)]


def _placement(
    actor: dict[str, Any],
    clock: _Clock,
    entrance: float,
) -> Placed | None:
    """How far an actor is from its place, entering or exiting, the clock for what's inside it, and
    how visible it is (fading). None: it's not drawn (it has exited, or it has no exit in a scene
    going away)."""
    if clock.since_left is not None:
        return _exiting(actor, clock, clock.since_left)
    if entrance:
        p = _progress(clock.since_shown, actor["enter"])
        far = OFFSTAGE[actor["enter"]["side"]]
        left = 1 - _ease_out(p)
        return far[0] * left, far[1] * left, clock, _seen(actor["enter"], p)
    return 0.0, 0.0, clock, 1.0


def _exiting(
    actor: dict[str, Any],
    clock: _Clock,
    since_left: float,
) -> Placed | None:
    if "exit" not in actor:
        # a scene without an exit of its own: what's inside it with exits still goes
        return (0.0, 0.0, clock, 1.0) if actor.get("type") == "scene" else None
    p = _progress(since_left, actor["exit"])
    if p >= 1:
        return None
    far = OFFSTAGE[actor["exit"]["side"]]
    inside = _Clock(clock.since_shown, None, clock.entering)   # everything inside moves with it
    return far[0] * _ease_in(p), far[1] * _ease_in(p), inside, _seen(actor["exit"], 1 - p)


def _spot(
    actor: dict[str, Any],
    t: float,
    frame: _Frame,
    placed: Placed,
) -> _Spot | None:
    """Where an actor is ``t`` seconds after it entered, and how visible. None: blinked off
    (nothing inside it shows either)."""
    dx, dy, clock, faded = placed
    own = min(max(float(actor.get("opacity", 1.0)), 0.0), 1.0)
    seen = frame.opacity * own * faded * _opacity(actor, t) * _appearing(actor, t)
    if seen <= 0:
        return None
    ax, ay = _moved(actor, t)
    cx, cy, width, height = frame.region
    return _Spot(cx + (ax - 0.5) * width + dx, cy + (ay - 0.5) * height + dy, t, seen, clock)


@dataclass(frozen=True)
class _Frame:
    """Where a scene is drawn: its region (center x, center y, width, height of the display), how
    visible it is, the font around it (the scene it's in, or media: font:) for texts that name
    none, and whether it's the display's own scene (its background is the display's)."""

    region: tuple[float, float, float, float] = (0.5, 0.5, 1.0, 1.0)
    opacity: float = 1.0
    font: str | None = None
    is_top: bool = False


@dataclass(frozen=True)
class _Spot:
    """An actor, placed: where it is, how long since it entered, how visible it is, and the clock
    for what's inside it."""

    x: float
    y: float
    t: float
    seen: float
    clock: _Clock


@dataclass
class _Crossfade:
    """An image that crossfades: the picture it shows, the one it's fading from, since when, and
    when it was last drawn."""

    name: str
    before: str | None
    at: float
    drawn_at: float


@dataclass(frozen=True)
class _Clock:
    """Time for one scene: since it appeared, since it started going away (if it is), and
    whether its actors still make their entrances (not if it was up before we connected)."""

    since_shown: float
    since_left: float | None
    entering: bool
