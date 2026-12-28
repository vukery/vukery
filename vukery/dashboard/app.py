"""The ``vuk me`` dashboard: one pyglet window showing the whole machine.

Runs as its own process, started by ``vuk me``, and connects to the engine as
a media controller with ``"dashboard": true``. It opens as a 1280×800 window
(doubled on a Retina display) that you can resize. The panes, left to right:

1. the list: the game and its modes, then every switch, light, segment
   display, coil and device. Scroll it with the wheel or its scrollbar;
2. the backbox, over a pane for each of the game's displays;
3. the playfield.

- **Click a switch** (in the list, the backbox or on the playfield): a quick click taps it, a
  long click holds it. Right-click locks
  it on, or off again. That works on the simulated platforms only.
- **Drag a switch, light or segment display** from the list into the
  backbox or onto the playfield to place it there, or drag a placed one to
  move it. Drag it back to the list to take it off. Positions are fractions
  of the pane, so they move and scale with it. A segment display shows its
  digits there, and blinks when it's flashing.
- **Drag the edge between two panes** to resize them.

Layout changes are saved to ``config/dashboard.yaml``, unless
``is_arrangement_locked: true``. Nothing here can fire a coil: the protocol has
no message for it. Esc closes the dashboard, and ``vuk me`` stops the game
with it.
"""

import asyncio
import math
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from vukery.core.log import get_logger
from vukery.dashboard import layout as lay
from vukery.dashboard.balls import Balls
from vukery.dashboard.full_screen import is_full, make_full
from vukery.dashboard.keys import KeyboardInput, key_name
from vukery.dashboard.state import DashboardState
from vukery.dashboard.table_editing import TableEditing
from vukery.dashboard.table_keys import TableKeys
from vukery.mc.app import (
    FRAME_SECONDS,
    WAITING,
    Boot,
    Brushes,
    FontBook,
    ImageBook,
    Wire,
    connect,
    draw_scene,
    pixel_ratio,
    screenshot,
)
from vukery.mc.paint import Box
from vukery.media import protocol
from vukery.media.arrangement import PLACES, Arrangement, write_config
from vukery.media.table_file import write_table

log = get_logger("dashboard")
ASSETS = Path(__file__).parents[1] / "assets"
ICON = Path(__file__).parent / "icon.png"   # docs/images/favicon.svg, with macOS's margin
WINDOW = (1280, 800)    # in points: pyglet doubles it on a Retina display
FULL_SCREEN_KEY = "f11"   # full screen, or back

Color = tuple[int, int, int, int]
BACKGROUND = (18, 18, 22)
PANE = (30, 30, 36)
TEXT: Color = (225, 225, 230, 255)
DIM: Color = (130, 130, 140, 255)
WHITE: Color = (255, 255, 255, 255)
OFF = (60, 60, 70)
SWITCH_ON = (80, 210, 120)
MODE_ON = (182, 243, 92)      # a running mode: vukery's lime
COIL_ON = (245, 95, 60)
DROP = (255, 205, 60)
SEGMENT_COLOR = "ff6028"      # a segment display's, unless the engine says (default_color)
UNLIT = 0.2             # unlit segments still show, as on the glass: this much of the color
GLASS = 0.04            # and the glass behind them, tinted by it
FLASH = 0.3             # seconds a flashing segment display is on, then off

FONT = 18               # the list's text, in points; it never resizes: the list scrolls instead
SMALL = 14              # the list's hints and place tags
TITLE = 20              # the list's section titles
PANE_TITLE = 13         # the other panes' titles
LABEL = 11              # names shown on the backbox and playfield
LINE = 30               # line height of the game and devices text
SCROLLBAR = 10
SPOT = 14               # radius of a placed switch or light
LIGHT_OPACITY = 128     # a placed light is half see-through, so the artwork shows under it
HOLD = 0.15             # seconds a press waits, to tell a click from a drag
TAP = 0.08              # how long a quick click holds a switch
DRAG_START = 6          # how far (in window units) the pointer moves before a press becomes a drag
RIGHT_BUTTON = 4        # pyglet.window.mouse.RIGHT
FIXED_PANES = ("list", "backbox", "playfield")
# width : height, kept however the panes are sized
SHAPES = {"backbox": (1, 1), "playfield": (1, 2)}
PLACE_TAGS = {"backbox": "bb", "playfield": "pf"}   # beside what's placed there, in the list
MARK = 18               # a list row's mark: a light's disc, or a square
MARKED = ("mode", "switch", "light", "segment_display", "coil")   # the list's rows with a mark
CLICKABLE = ("mode", "switch", "light", "segment_display")


def _rgb(color: str) -> tuple[int, int, int]:
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def _shade(color: tuple[int, int, int], amount: float, floor: int = 0) -> tuple[int, int, int]:
    """``color`` darkened to ``amount`` of itself, over ``floor``."""
    red, green, blue = (floor + int(c * amount) for c in color)
    return red, green, blue


def _light_color(color: str) -> tuple[int, int, int]:
    """Lights that are off still show as a dark disc."""
    rgb = _rgb(color)
    return rgb if any(rgb) else (40, 40, 44)


@dataclass
class _Pending:
    """A left press on a switch or light, until it's clearly a click or a drag."""

    name: str
    kind: str
    x: float
    y: float
    since: float
    pressed: bool = False   # the switch press has gone to the engine


@dataclass
class _Carried:
    """A switch or light being dragged to a new place."""

    name: str
    x: float
    y: float


def _scroll_group(view: _Keeping, order: int) -> Any:
    """A group that clips to the list and moves it by the scroll amount."""
    import pyglet
    from pyglet import gl
    from pyglet.math import Mat4, Vec3

    class ScrollGroup(pyglet.graphics.Group):
        def __init__(self) -> None:
            super().__init__(order=order)
            self.saved: Any = None

        def __eq__(self, other: object) -> bool:  # pyglet merges equal groups; this one is unique
            return self is other

        def __hash__(self) -> int:
            return id(self)

        def set_state(self) -> None:
            area, ratio = view.list_area, pixel_ratio(view.window)
            gl.glEnable(gl.GL_SCISSOR_TEST)
            gl.glScissor(
                int(area.x * ratio),
                int(area.y * ratio),
                int(area.w * ratio),
                int(area.h * ratio),
            )
            self.saved = view.window.view
            view.window.view = self.saved @ Mat4.from_translation(Vec3(0, view.scroll, 0))

        def unset_state(self) -> None:
            gl.glDisable(gl.GL_SCISSOR_TEST)
            view.window.view = self.saved

    return ScrollGroup()


@dataclass(frozen=True)
class _Look:
    """How a label looks: its size in points and color, which of its edges ``y`` is, how wide it
    wraps (None: one line), and the group it's drawn in (None: the text's)."""

    size: int
    color: Color
    anchor_y: Literal["top", "center", "bottom"] = "center"
    width: float | None = None
    is_bold: bool = False
    group: Any = None


@dataclass(frozen=True)
class _RowNotes:
    """What the list's rows say beside their names: where each is placed, each mode's priority,
    the modes a click can't get to, and each section's hint."""

    places: dict[str, str]
    priorities: dict[str, str]
    dimmed: set[str]
    hints: dict[str, str]

    def tag(self, row: lay.ListRow) -> str:
        """A mode's priority, or where it's placed: bb (backbox) or pf (playfield)."""
        return (self.priorities if row.kind == "mode" else self.places).get(row.name, "")


def _shortened(label: Any, room: float) -> Any:
    """A list name, shortened with … if it's wider than its column."""
    short = label.text
    while short and label.content_width > room:
        short = short[:-1]
        label.text = short + "…"
    return label


def _tag_width(tag: str) -> float:
    """Room for a row's tag: about two thirds of its size a character."""
    return SMALL * (0.7 * len(tag) + 1) if tag else 0


def _spot_rect(area: lay.Rect, fx: float, fy: float) -> lay.Rect:
    """What a click finds a placed switch or light by: its square, and a little more."""
    x, y = area.at(fx, fy)
    return lay.Rect(x - SPOT - 3, y - SPOT - 3, SPOT * 2 + 6, SPOT * 2 + 6)


def _load_image(path: str) -> Any:
    import pyglet

    # opened here, so it's closed after: pyglet leaves a file it opens itself open
    with open(path, "rb") as opened:
        return pyglet.image.load(path, file=opened)


class _Keeping:
    """What the view keeps: the layout, what's under the pointer, and the shapes it draws."""

    window: Any
    state: DashboardState
    send: Callable[[dict[str, Any]], None]      # send(message) to the engine
    now: Callable[[], float]
    built_for: tuple[Any, ...] | None = None
    layout_version = 0
    is_full_screen_set = False            # what the config said last: windows open not full
    arrangement: Arrangement
    positions: dict[str, dict[str, list[float]]]
    placed_version: int = 0
    scroll = 0.0
    is_scrolling = False
    list_total = 0.0
    list_area = lay.Rect(0, 0, 0, 0)
    track = lay.Rect(0, 0, 0, 0)
    panes: dict[str, lay.Rect]
    dragging: lay.Edge | None = None
    pending: _Pending | None = None
    carried: _Carried | None = None
    locked: set[str]
    fonts: FontBook | None = None    # made on the first draw: it needs pyglet
    pictures: ImageBook              # scenes' images (images is the artwork)
    waiting = False                  # the machine's still loading them
    releases: list[tuple[float, str]]     # (when, switch) for quick clicks
    list_hits: list[tuple[lay.Rect, str, str]]   # (rect before scrolling, name, kind)
    spot_hits: list[tuple[lay.Rect, str, str]]   # (rect, name, kind) in the backbox and playfield
    # (display, digit, segment letter, shape) of the placed segment displays
    segments: list[tuple[str, int, str, Any]]
    hover: tuple[str, float, float] | None = None
    images: dict[str, Any]
    batch: Any
    groups: tuple[Any, ...]          # panes, backgrounds, marks, text
    list_groups: tuple[Any, Any]     # the list's marks and text, scrolled
    keep: list[Any]
    marks: list[tuple[str, str, Any]]     # (name, kind, shape): recolored every frame
    flippers: list[tuple[str, Any]]       # (coil, its flipper up)
    text_labels: dict[str, list[Any]]     # the game's and the devices' text, a label a column


class _Laying(_Keeping):
    def take_layout(self) -> None:
        """Take the configured sizes and places from the engine's welcome, and lay out the panes."""
        self.layout_version = self.state.layout_version
        layout = self.state.layout
        self.fill_screen(bool(layout.get("is_full_screen", False)))
        panes = layout.get("panes", {})
        displays = [name for name in panes if name not in FIXED_PANES]
        self.arrangement = Arrangement.from_panes(panes, displays)
        self.positions = {
            place: dict(layout.get("positions", {}).get(place, {})) for place in PLACES
        }
        self.layout_panes()

    def fill_screen(self, is_full: bool) -> None:
        """Full screen, or not, as the config says: once it says, so F11 isn't undone by a
        welcome again (the engine restarted)."""
        if is_full != self.is_full_screen_set:
            self.is_full_screen_set = is_full
            make_full(self.window, is_full)

    def layout_panes(self) -> None:
        """Where the panes, the list and its scrollbar are, for the current window size and
        arrangement."""
        self.panes = lay.panes(self.window.width, self.window.height, self.arrangement)
        pane = self.panes["list"]
        self.list_area = lay.Rect(pane.x, pane.y + 4, pane.w - SCROLLBAR - 6, pane.h - 8)
        self.track = lay.Rect(pane.x + pane.w - SCROLLBAR - 3, pane.y + 6, SCROLLBAR, pane.h - 12)
        rows, self.list_total = lay.list_rows(self.state.layout, LINE)
        self.scroll = min(self.scroll, lay.scroll_limit(self.list_total, self.list_area.h))
        self.list_hits = self._list_hits(rows)
        self.spot_hits = [hit for place in PLACES for hit in self._spots(place)]

    def _list_hits(self, rows: list[lay.ListRow]) -> list[tuple[lay.Rect, str, str]]:
        top = self.list_area.y + self.list_area.h
        width = self.column_width()
        return [
            (
                lay.Rect(
                    self.list_area.x + row.column * width,
                    top - row.top - row.height,
                    width,
                    row.height,
                ),
                row.name,
                row.kind,
            )
            for row in rows
            if row.kind in CLICKABLE
        ]

    def _spots(self, place: str) -> Iterator[tuple[lay.Rect, str, str]]:
        area = self.area(place)
        switches = {s["name"] for s in self.state.layout.get("switches", [])}
        sizes = self.segment_display_sizes()
        for name, (fx, fy) in self.positions[place].items():
            if name in sizes:
                rect = lay.segment_display_rect(area, fx, fy, sizes[name])
                yield rect, name, "segment_display"
            else:
                yield _spot_rect(area, fx, fy), name, "switch" if name in switches else "light"

    def column_width(self) -> float:
        return self.list_area.w / lay.COLUMNS

    def segment_display_sizes(self) -> dict[str, int]:
        """Each segment display's digits, by name."""
        return {
            display["name"]: int(display["size"])
            for display in self.state.layout.get("segment_displays", [])
        }

    def segment_color(self, name: str) -> tuple[int, int, int]:
        """What a segment display's digits glow in (its ``default_color``)."""
        displays = self.state.layout.get("segment_displays", [])
        color = next((d.get("color") for d in displays if d["name"] == name), None)
        return _rgb(str(color or SEGMENT_COLOR))

    def area(self, place: str) -> lay.Rect:
        """The backbox (square) or playfield (1:2), as large as fits in its pane below the title.

        Placed switches and lights are fractions of this area, so they stay put
        however the window or the panes are resized.
        """
        width, height = SHAPES[place]
        return lay.fit(lay.content(self.panes[place]), width, height)

    def _key(self) -> tuple[Any, ...]:
        return (
            self.state.layout_version,
            self.window.width,
            self.window.height,
            self.arrangement,
            self.placed_version,
        )


class _Pointing(_Laying):
    """What's under the pointer."""

    def needs_cue(self, mode: str) -> bool:
        """An elevated mode with no cue: clicking it does nothing."""
        return any(
            entry["name"] == mode and entry.get("needs_cue")
            for entry in self.state.layout.get("modes", [])
        )

    def can_change(self) -> bool:
        return self.state.connected and not self.state.layout.get("is_arrangement_locked", False)

    def is_clicking(self) -> bool:
        """Switches and cues are clicked (on the simulated platforms only)."""
        return bool(self.state.layout.get("switch_input"))

    def item_at(self, x: float, y: float) -> tuple[str, str] | None:
        """The switch, light or segment display (name, kind) under the pointer, in a pane or in
        the list."""
        for rect, name, kind in self.spot_hits:
            if rect.contains(x, y):
                return name, kind
        if self.list_area.contains(x, y):
            for rect, name, kind in self.list_hits:
                if rect.contains(x, y - self.scroll):
                    return name, kind
        return None

    def edge_at(self, x: float, y: float) -> lay.Edge | None:
        if not self.can_change():
            return None
        edges = lay.edges(self.window.width, self.window.height, self.arrangement)
        return lay.edge_at(edges, x, y)

    def hover_at(self, x: float, y: float) -> None:
        spot = next(((rect, name) for rect, name, _ in self.spot_hits if rect.contains(x, y)), None)
        # its name goes above it
        self.hover = (spot[1], spot[0].x + spot[0].w / 2, spot[0].y + spot[0].h) if spot else None


class _Moving(_Pointing):
    """Scrolling the list, and placing what's dropped."""

    def scroll_by(self, x: float, y: float, amount: float) -> None:
        if self.list_area.contains(x, y):
            limit = lay.scroll_limit(self.list_total, self.list_area.h)
            self.scroll = min(max(self.scroll - amount * LINE * 2, 0.0), limit)

    def scroll_to(self, y: float) -> None:
        """Put the scrollbar thumb's middle at ``y``."""
        visible, limit = self.list_area.h, lay.scroll_limit(self.list_total, self.list_area.h)
        bar = lay.thumb(self.track, self.list_total, visible, 0)
        free = self.track.h - bar.h
        if free > 0:
            down = (self.track.y + self.track.h - bar.h / 2 - y) / free
            self.scroll = min(max(down * limit, 0.0), limit)

    def drop(self, name: str, x: float, y: float) -> None:
        """Place ``name`` where it was dropped, or take it off if dropped on the list."""
        target = next(
            (place for place in PLACES if lay.content(self.panes[place]).contains(x, y)),
            None,
        )
        if target is None and not self.panes["list"].contains(x, y):
            return  # dropped somewhere else: nothing changes
        for place in PLACES:
            self.positions[place].pop(name, None)
        if target is not None:
            self.positions[target][name] = list(self.area(target).fraction(x, y))
        self.placed_version += 1
        self.layout_panes()
        self.save()

    def save(self, table: dict[str, Any] | None = None) -> None:
        """Write the panes and places to config/dashboard.yaml, or, given the ``table``
        section, that to the development environment's config."""
        path = self.state.layout.get("config_file" if table is None else "table_file")
        if not path:
            return
        try:
            self._write(Path(path), table)
            log.info("Saved the dashboard layout to %s", path)
        except OSError as e:
            log.warning("Couldn't save the dashboard layout to %s: %s", path, e)

    def _write(self, path: Path, table: dict[str, Any] | None) -> None:
        if table is None:
            write_config(path, self.arrangement, self.positions)
        else:
            write_table(path, table)


class _Pressing(_Moving):
    """The mouse's presses, drags and releases."""

    def press(self, x: float, y: float, right: bool = False) -> None:
        if right:
            self._lock(self.item_at(x, y))
        elif edge := self.edge_at(x, y):
            self.dragging = edge
        elif self.track.contains(x, y) and self.list_total > self.list_area.h:
            self.is_scrolling = True
            self.scroll_to(y)
        elif item := self.item_at(x, y):
            self.pending = _Pending(item[0], item[1], x, y, self.now())

    def _lock(self, item: tuple[str, str] | None) -> None:
        """A right-click locks a switch on, or off again."""
        if item is None or item[1] != "switch" or not self.is_clicking():
            return
        self.locked ^= {item[0]}
        self._switch(item[0], int(item[0] in self.locked))

    def _switch(self, name: str, state: int) -> None:
        self.send({"type": "switch", "name": name, "state": state})

    def drag_to(self, x: float, y: float) -> None:
        if self.dragging is not None:
            self._drag_edge(self.dragging, x, y)
        elif self.is_scrolling:
            self.scroll_to(y)
        elif self.carried is not None:
            self.carried.x, self.carried.y = x, y
        elif (pending := self._carried_off(x, y)) is not None:
            self._carry(pending, x, y)

    def _carry(self, pending: _Pending, x: float, y: float) -> None:
        """A press become a drag: what was pressed, carried (a switch held a moment first, let
        go of)."""
        if pending.pressed:
            self._switch(pending.name, 0)
        self.carried, self.pending = _Carried(pending.name, x, y), None

    def _drag_edge(self, edge: lay.Edge, x: float, y: float) -> None:
        percent = lay.edge_percent(edge, (self.window.width, self.window.height), x, y)
        self.arrangement = self.arrangement.drag(edge.name, percent)
        self.layout_panes()

    def _carried_off(self, x: float, y: float) -> _Pending | None:
        """The press, once it's moved far enough to be a drag (modes aren't placed anywhere),
        even after a moment held still."""
        p = self.pending
        if (
            p
            and p.kind != "mode"
            and self.can_change()
            and math.hypot(x - p.x, y - p.y) > DRAG_START
        ):
            return p
        return None

    def release(self, x: float = 0, y: float = 0) -> None:
        if self.dragging is not None:
            self.dragging = None
            self.save()
        elif self.is_scrolling:
            self.is_scrolling = False
        elif self.carried is not None:
            self.drop(self.carried.name, x, y)
            self.carried = None
        elif (pending := self.pending) is not None:
            self._let_go(pending, x, y)

    def _let_go(self, pending: _Pending, x: float, y: float) -> None:
        self.pending = None
        if pending.kind == "mode":
            # let go on the same row: a cue
            if self.item_at(x, y) == (pending.name, "mode") and not self.needs_cue(pending.name):
                self._cue(pending.name)
        elif pending.kind == "switch" and pending.name not in self.locked:
            self._click(pending)

    def _cue(self, mode: str) -> None:
        if self.is_clicking():
            self.send({"type": "cue", "mode": mode})

    def _click(self, pending: _Pending) -> None:
        if not self.is_clicking():
            return
        if pending.pressed:
            self._switch(pending.name, 0)
        else:  # a quick click: tap the switch
            self._switch(pending.name, 1)
            self.releases.append((self.now() + TAP, pending.name))

    def tick(self) -> None:
        """Send presses that waited long enough to be holds, and the ends of quick clicks."""
        now = self.now()
        p = self.pending
        if (
            p
            and not p.pressed
            and p.kind == "switch"
            and now - p.since >= HOLD
            and self.is_clicking()
            and p.name not in self.locked
        ):
            p.pressed = True
            self._switch(p.name, 1)
        for when, name in [r for r in self.releases if r[0] <= now]:
            self.releases.remove((when, name))
            self._switch(name, 0)


class _Shaping(_Pressing):
    """What every shape is made with: the batch and its groups, labels, the panes and pictures."""

    def _new_batch(self) -> None:
        import pyglet

        self.batch = pyglet.graphics.Batch()
        self.marked = pyglet.graphics.Batch()   # the playfield's marks, over its table
        self.into = self.batch
        self.groups = tuple(pyglet.graphics.Group(order=i) for i in range(4))
        scroll = _scroll_group(self, 5)
        self.list_groups = (
            pyglet.graphics.Group(order=0, parent=scroll),
            pyglet.graphics.Group(order=1, parent=scroll),
        )

    def _build_panes(self) -> None:
        import pyglet

        for name, rect in self.panes.items():
            self.keep.append(
                pyglet.shapes.Rectangle(
                    rect.x,
                    rect.y,
                    rect.w,
                    rect.h,
                    color=PANE,
                    batch=self.batch,
                    group=self.groups[0],
                )
            )
            if name != "list":
                title = name.capitalize() if name in PLACES else f"Display: {name}"
                look = _Look(PANE_TITLE, DIM, "top")
                self.keep.append(self._label(title, rect.x + 10, rect.y + rect.h - 8, look))

    def _label(self, text: str, x: float, y: float, look: _Look) -> Any:
        import pyglet

        return pyglet.text.Label(
            text,
            x=int(x),
            y=int(y),
            font_size=look.size,
            color=look.color,
            anchor_y=look.anchor_y,
            width=int(look.width) if look.width else None,
            multiline=look.width is not None,
            weight="bold" if look.is_bold else "normal",
            batch=self.batch,
            group=look.group or self.groups[3],
        )

    def _image(self, name: str) -> Any:
        from pyglet.image.codecs import ImageDecodeException

        artwork = self.state.layout.get("artwork", {}).get(name, {})
        file = str(artwork.get("file") or ASSETS / f"{name}.jpg")
        if file not in self.images:
            try:
                self.images[file] = _load_image(file)
            # a picture it can't read: draw vukery's, and say so
            except OSError, ImageDecodeException:
                log.warning("Can't load %s; drawing vukery's %s instead", file, name)
                self.images[file] = _load_image(str(ASSETS / f"{name}.jpg"))
        return self.images[file]

    def _artwork(self, image: Any, area: lay.Rect) -> Any:
        import pyglet

        sprite = pyglet.sprite.Sprite(
            image,
            x=area.x,
            y=area.y,
            batch=self.batch,
            group=self.groups[1],
        )
        sprite.scale_x, sprite.scale_y = area.w / image.width, area.h / image.height
        return sprite


class _Listing(_Shaping):
    """The list's shapes and labels: a mark and a name for each switch, light, segment display
    and coil, each section's title, and the game's and devices' text."""

    def _build_list(self) -> None:
        rows, _ = lay.list_rows(self.state.layout, LINE)
        self.text_labels = {"game": [], "devices": []}
        notes = self._notes()
        for row in rows:
            self._build_row(row, notes)

    def _notes(self) -> _RowNotes:
        modes = self.state.layout.get("modes", [])
        return _RowNotes(
            places={name: PLACE_TAGS[place] for place in PLACES for name in self.positions[place]},
            priorities={str(mode["name"]): str(mode["priority"]) for mode in modes},
            # an elevated mode with no cue: a click can't get to it
            dimmed={str(mode["name"]) for mode in modes if mode.get("needs_cue")},
            hints=self._hints(),
        )

    def _hints(self) -> dict[str, str]:
        placing = " · drag to place" if self.can_change() else ""
        clicking = "click: tap · long click: hold · right-click: lock"
        working = clicking if self.is_clicking() else "from the hardware"
        return {
            "Modes": "click to cue · dimmed: needs a cue" if self.is_clicking() else "",
            "Switches": working + placing,
            "Lights": placing.removeprefix(" · "),
            "Segment displays": placing.removeprefix(" · "),
        }

    def _build_row(self, row: lay.ListRow, notes: _RowNotes) -> None:
        top = self.list_area.y + self.list_area.h
        x = self.list_area.x + 10 + row.column * self.column_width()
        y = top - row.top - row.height  # the row's bottom, before scrolling
        if row.kind == "title":
            self._build_title(row.name, x, y, notes.hints.get(row.name, ""))
        elif row.kind in MARKED:
            self._build_item(row, (x, y + row.height / 2), notes)
        else:   # the game's or the devices' text, filled in every frame
            look = _Look(FONT, TEXT, "top", self.column_width() - 20, group=self.list_groups[1])
            self.text_labels[row.kind].append(self._label("", x, y + row.height, look))

    def _build_title(self, name: str, x: float, y: float, hint: str) -> None:
        text = self.list_groups[1]
        title = _Look(TITLE, TEXT, "bottom", is_bold=True, group=text)
        self.keep.append(self._label(name, x - 4, y + 10, title))
        if hint:
            hint_look = _Look(SMALL, DIM, "bottom", group=text)
            self.keep.append(self._label(hint, x + TITLE * 6, y + 12, hint_look))

    def _build_item(self, row: lay.ListRow, at: tuple[float, float], notes: _RowNotes) -> None:
        x, y = at
        self.marks.append((row.name, row.kind, self._list_mark(row.kind, x, y)))
        tag = notes.tag(row)
        room = self.column_width() - MARK - 24 - _tag_width(tag)
        color = DIM if row.kind == "mode" and row.name in notes.dimmed else TEXT
        look = _Look(FONT, color, group=self.list_groups[1])
        self.keep.append(_shortened(self._label(row.name, x + MARK + 10, y, look), room))
        if tag:
            self._build_tag(tag, x, y)

    def _build_tag(self, tag: str, x: float, y: float) -> None:
        """At the right of the row."""
        tag_x = x + self.column_width() - _tag_width(tag) - SMALL * 0.2
        look = _Look(SMALL, DIM, group=self.list_groups[1])
        self.keep.append(self._label(tag, tag_x, y, look))

    def _list_mark(self, kind: str, x: float, y: float) -> Any:
        import pyglet

        group = self.list_groups[0]
        if kind == "light":
            return pyglet.shapes.Circle(
                x + MARK / 2,
                y,
                MARK / 2,
                color=OFF,
                batch=self.batch,
                group=group,
            )
        return pyglet.shapes.Rectangle(
            x,
            y - MARK / 2,
            MARK,
            MARK,
            color=OFF,
            batch=self.batch,
            group=group,
        )


class _Placing(_Listing):
    """What's placed in the backbox and on the playfield: switches, lights, segment displays,
    and the flippers, up while they're on."""

    def _draws_flippers(self, place: str) -> bool:
        """vukery's art shows the flippers at rest; they're drawn up while on."""
        own_art = self.state.layout.get("artwork", {}).get(place, {}).get("own", False)
        return place == "playfield" and not own_art

    def _build_place(self, place: str) -> None:
        area = self.area(place)
        self.keep.append(self._artwork(self._image(place), area))
        if self._draws_flippers(place):
            self._build_flippers(area)
        spots = [
            (rect, name, kind)
            for rect, name, kind in self.spot_hits
            if area.contains(rect.x + rect.w / 2, rect.y + rect.h / 2)
            and name in self.positions[place]
        ]
        self.into = self.marked if place == "playfield" else self.batch
        for rect, name, kind in spots:
            if kind == "segment_display":
                self._build_segment_display(name, rect)
            else:
                self._build_spot(name, kind, rect)

    def _build_flippers(self, area: lay.Rect) -> None:
        import pyglet

        length = area.w * lay.FLIPPER_LENGTH
        flippers = self.state.layout.get("flippers", [])
        coils = {flipper["name"]: flipper["coil"] for flipper in flippers}
        for name, (fx, fy, direction) in lay.drawn_flippers(self.state.layout).items():
            x, y = area.at(fx, fy)
            up_x = x + direction * length * math.cos(lay.FLIPPER_UP)
            up_y = y + length * math.sin(lay.FLIPPER_UP)
            up_line = pyglet.shapes.Line(
                x,
                y,
                up_x,
                up_y,
                thickness=8,
                color=COIL_ON,
                batch=self.batch,
                group=self.groups[2],
            )
            self.flippers.append((coils[name], up_line))

    def _build_spot(self, name: str, kind: str, rect: lay.Rect) -> None:
        import pyglet

        x, y = rect.x + rect.w / 2, rect.y + rect.h / 2
        if kind == "switch":
            shape = pyglet.shapes.Rectangle(
                x - SPOT,
                y - SPOT,
                SPOT * 2,
                SPOT * 2,
                color=OFF,
                batch=self.into,
                group=self.groups[2],
            )
        else:
            shape = pyglet.shapes.Circle(
                x,
                y,
                SPOT,
                color=(*OFF, LIGHT_OPACITY),
                batch=self.into,
                group=self.groups[2],
            )
            # a 1 px black ring, over the fill
            ring = pyglet.shapes.Arc(
                x,
                y,
                SPOT,
                closed=True,
                color=(0, 0, 0),
                batch=self.into,
                group=self.groups[3],
            )
            self.keep.append(ring)
        self.marks.append((name, kind, shape))

    def _build_segment_display(self, name: str, rect: lay.Rect) -> None:
        """Its glass, and every digit's seven segments, unlit: ``draw`` lights them."""
        import pyglet

        glass = pyglet.shapes.Rectangle(
            rect.x,
            rect.y,
            rect.w,
            rect.h,
            color=_shade(self.segment_color(name), GLASS, floor=8),
            batch=self.into,
            group=self.groups[2],
        )
        self.keep.append(glass)

        cells = lay.digit_cells(rect, self.segment_display_sizes()[name])
        for digit, cell in enumerate(cells):
            for letter, bar in lay.segments(cell).items():
                shape = pyglet.shapes.Rectangle(
                    bar.x,
                    bar.y,
                    bar.w,
                    bar.h,
                    color=_shade(self.segment_color(name), UNLIT),
                    batch=self.into,
                    group=self.groups[3],
                )
                self.segments.append((name, digit, letter, shape))


class _Drawing(_Placing):
    """Every frame: the shapes recolored, the text filled in, and the displays' scenes drawn."""

    def build(self) -> None:
        if self.layout_version != self.state.layout_version:
            self.take_layout()
        else:
            self.layout_panes()
        self._new_batch()
        self.keep, self.marks, self.segments, self.flippers = [], [], [], []
        self._build_panes()
        self._build_list()
        for place in PLACES:
            self._build_place(place)
        self.built_for = self._key()

    def is_segment_lit(self, name: str, digit: int, letter: str) -> bool:
        """Is this segment lit right now? A flashing display is dark every other ``FLASH``."""
        digits, flashing = self.state.segment_display(name)
        if flashing and int(self.now() / FLASH) % 2:
            return False

        shown = digits[digit] if digit < len(digits) else " "
        return letter in lay.GLYPHS.get(shown, "")

    def draw(self, between: Callable[[], None] | None = None) -> None:
        """Everything; ``between`` draws over the playfield's picture, under its marks (the
        table, with balls on it)."""
        self._ready()
        self.batch.draw()
        if between is not None:
            between()
        self.marked.draw()
        self._draw_displays()
        self._draw_scrollbar()
        self._draw_pointer()

    def _ready(self) -> None:
        """Built for what's there now, recoloured and filled in, on a clear window."""
        if self.built_for != self._key():
            self.build()
        self.tick()
        self._recolor()
        self._fill_in()
        self._clear()

    def _recolor(self) -> None:
        for name, kind, shape in self.marks:
            shape.color = self._mark_color(name, kind)
        for name, digit, letter, shape in self.segments:
            color = self.segment_color(name)
            lit = self.is_segment_lit(name, digit, letter)
            shape.color = color if lit else _shade(color, UNLIT)
        for coil, up_line in self.flippers:
            up_line.visible = self.state.is_coil_on(coil)

    def _mark_color(self, name: str, kind: str) -> tuple[int, int, int]:
        state = self.state
        if kind == "mode":
            return MODE_ON if state.is_mode_running(name) else OFF
        if kind == "switch":
            return SWITCH_ON if state.is_switch_active(name) else OFF
        if kind == "light":
            return _light_color(state.light(name))
        if kind == "segment_display":
            return self.segment_color(name) if state.segment_display(name)[0].strip() else OFF
        return COIL_ON if state.is_coil_on(name) else OFF

    def _fill_in(self) -> None:
        """The game's and devices' text, changed where it has."""
        waiting: tuple[list[str], list[str]] = ([WAITING], [])
        game = self.state.game_columns() if self.state.connected else waiting
        columns = {"game": game, "devices": self.state.device_columns()}
        for kind, labels in self.text_labels.items():
            for label, lines in zip(labels, columns[kind], strict=True):
                text = "\n".join(lines)
                if label.text != text:
                    label.text = text

    def _clear(self) -> None:
        import pyglet

        self.window.switch_to()
        pyglet.gl.glClearColor(BACKGROUND[0] / 255, BACKGROUND[1] / 255, BACKGROUND[2] / 255, 1)
        self.window.clear()

    def _draw_displays(self) -> None:
        self.fonts = self.fonts or FontBook()
        brushes = Brushes(self.fonts, self.pictures, pixel_ratio(self.window), self.waiting)
        for name, size in self.state.displays.items():
            if name in self.panes:
                screen = lay.fit(
                    lay.content(self.panes[name]),
                    int(size.get("width", 800)),
                    int(size.get("height", 480)),
                )
                draw_scene(self.state, name, Box(screen.x, screen.y, screen.w, screen.h), brushes)

    def _draw_scrollbar(self) -> None:
        import pyglet

        if self.list_total > self.list_area.h:
            bar = lay.thumb(self.track, self.list_total, self.list_area.h, self.scroll)
            pyglet.shapes.Rectangle(bar.x, bar.y, bar.w, bar.h, color=(90, 90, 100)).draw()

    def _draw_pointer(self) -> None:
        """What's being dragged, or the name of what's under the pointer."""
        if self.carried:
            _draw_carried(self.carried)
        elif self.hover:
            _draw_hover(*self.hover)


class DashboardView(_Drawing):
    """Builds the window's shapes once per layout, then updates colors and text each frame."""

    def __init__(
        self,
        window: Any,
        state: DashboardState,
        send: Callable[[dict[str, Any]], None],
        now: Callable[[], float] = time.monotonic,
    ):
        self.window, self.state, self.send, self.now = window, state, send, now
        self.arrangement = Arrangement()
        self.positions = {place: {} for place in PLACES}
        self.panes, self.locked, self.images = {}, set(), {}
        self.pictures = ImageBook()
        self.releases, self.list_hits, self.spot_hits, self.segments = [], [], [], []
        self.take_layout()


def _draw_carried(carried: _Carried) -> None:
    import pyglet

    pyglet.shapes.Circle(carried.x, carried.y, SPOT + 2, color=DROP).draw()
    pyglet.text.Label(
        carried.name,
        x=int(carried.x + 14),
        y=int(carried.y),
        font_size=LABEL,
        color=WHITE,
        anchor_y="center",
    ).draw()


def _draw_hover(name: str, x: float, top: float) -> None:
    import pyglet

    label = pyglet.text.Label(
        name,
        x=int(x),
        y=int(top + 3),
        font_size=LABEL,
        color=WHITE,
        anchor_x="center",
        anchor_y="bottom",
    )
    pyglet.shapes.Rectangle(
        label.x - label.content_width / 2 - 4,
        label.y - 2,
        label.content_width + 8,
        label.content_height + 4,
        color=(20, 20, 24),
    ).draw()
    label.draw()


def set_icon(window: Any) -> None:
    """Give the window vukery's icon, in place of Python's: in the Dock on macOS, in the taskbar
    elsewhere."""
    import pyglet

    with ICON.open("rb") as file:   # pyglet leaves a file it opens itself open
        window.set_icon(pyglet.image.load(ICON.name, file=file))


def run(port: int, size: tuple[int, int] = WINDOW, watch: Path | None = None) -> int:
    """Open the dashboard window until it's closed or the engine stops. It plays the machine's
    sounds. ``watch``: it watches a machine (``vuk me --from``), with this copy of its game's
    assets, silently: it shows, and sends nothing."""
    state = DashboardState(audio=watch is None)
    wire = Wire([], is_audio=watch is None, is_dashboard=True, watch=watch)
    dashboard = _Dashboard(_open_window(size, watch), state, wire)
    try:
        asyncio.run(dashboard.main(port))
    except KeyboardInterrupt:
        pass
    return 0


def _open_window(size: tuple[int, int], watch: Path | None) -> Any:
    import pyglet

    caption = "vukery: vuk me" if watch is None else "vukery: vuk me, watching"
    # vsync off: the frames are paced here, evenly (macOS's compositor keeps a window from
    # tearing); waiting for the screen as well made them uneven, and the flippers jump
    window = pyglet.window.Window(*size, caption=caption, resizable=True, vsync=False)
    set_icon(window)
    return window


class _Dashboard:
    """The dashboard's window, its mouse and keys, and its frames, until it closes or the engine
    stops."""

    def __init__(self, window: Any, state: DashboardState, wire: Wire) -> None:
        from vukery.mc.audio import Audio

        self.window, self.state, self.wire, self.cursors = window, state, wire, _cursors(window)
        self.sound = Audio(state, wire.tell)
        wire.on_sound = self.sound.frame
        self.balls = Balls(state, wire.tell)          # on the playfield, with a table
        self.view = DashboardView(window, state, self.balls.tell)
        # the table's handles (F3), and its keys: the plunger, nudges, flips
        self.editing, self.table_keys = TableEditing(self.balls, self.view), TableKeys(self.balls)
        self.keys = KeyboardInput(state, self.balls.tell)   # the machine's keyboard: section
        self.boot = _boot(state, self.view, self.sound, wire.tell)
        window.push_handlers(self)    # its on_ methods

    def on_mouse_press(self, x: int, y: int, button: int, modifiers: int) -> None:
        is_left = button != RIGHT_BUTTON
        if not (is_left and self._pressed_on_table(x, y, modifiers)):
            self.view.press(x, y, right=not is_left)

    def on_mouse_release(self, x: int, y: int, *_: int) -> None:
        if not (self.editing.release() or self.balls.release()):
            self.view.release(x, y)

    def on_mouse_drag(self, x: int, y: int, *_: int) -> None:
        if not (self.editing.drag(x, y) or self.balls.drag(x, y, self.view.area("playfield"))):
            self.view.drag_to(x, y)

    def _pressed_on_table(self, x: int, y: int, modifiers: int) -> bool:
        """A press for the table: a handle, while it's edited; else a ball."""
        area = self.view.area("playfield")
        return self.editing.press(x, y, modifiers) or self.balls.press(x, y, modifiers, area)

    def on_mouse_motion(self, x: int, y: int, *_: int) -> None:
        edge = self.view.edge_at(x, y)
        self.window.set_mouse_cursor(self.cursors[edge.vertical] if edge else None)
        self.view.hover_at(x, y)

    def on_mouse_scroll(self, x: int, y: int, _scroll_x: float, scroll_y: float) -> None:
        self.view.scroll_by(x, y, scroll_y)

    def on_key_press(self, symbol: int, modifiers: int) -> None:
        name = key_name(symbol, modifiers)
        if name == FULL_SCREEN_KEY:
            make_full(self.window, not is_full(self.window))
        elif not (self.editing.key_press(name) or self.table_keys.press(name)):
            self.keys.press(symbol, name)

    def on_key_release(self, symbol: int, modifiers: int) -> None:
        if not self.table_keys.release(key_name(symbol, modifiers)):
            self.keys.release(symbol)

    async def main(self, port: int) -> None:
        connection = asyncio.create_task(connect(self.state, port, self.wire))
        try:
            await self._frames()
        finally:
            connection.cancel()
            self.view.pictures.videos.close()
            self.window.close()

    async def _frames(self) -> None:
        import pyglet

        due = time.perf_counter()
        while not self.state.engine_stopped and not self.window.has_exit:
            pyglet.clock.tick()
            self._frame()
            due = max(due + FRAME_SECONDS, time.perf_counter() - FRAME_SECONDS)   # behind: catch up
            await asyncio.sleep(max(0.0, due - time.perf_counter()))

    def _frame(self) -> None:
        """One frame: sounds, keys, events, and the window drawn."""
        self.sound.frame()
        self.keys.sync()
        self.window.dispatch_events()
        self.view.waiting = self.boot.waiting()
        self._draw()
        self._screenshot()
        self.window.flip()

    def _screenshot(self) -> None:
        """The window, saved as it's drawn, when the engine asks (``vuk with``)."""
        folder, self.state.screenshot_folder = self.state.screenshot_folder, None
        if folder is not None:
            taken = [screenshot(self.window, folder, "dashboard")]
            self.wire.tell({"type": "screenshots", "paths": taken})


    def _draw(self) -> None:
        """The dashboard, the balls on its playfield under its marks, and the table's handles
        while it's edited."""
        self.view.draw(between=self._table)
        self.editing.draw()

    def _table(self) -> None:
        """The table, made again if its switches were dragged, played on and drawn."""
        self.balls.placed(self.view.positions, self.view.placed_version)
        self.balls.frame(self.view.area("playfield"))


def _cursors(window: Any) -> dict[bool, Any]:
    """The mouse over a pane's edge: left and right on an upright one, up and down otherwise."""
    return {
        True: window.get_system_mouse_cursor(window.CURSOR_SIZE_LEFT_RIGHT),
        False: window.get_system_mouse_cursor(window.CURSOR_SIZE_UP_DOWN),
    }


def _boot(
    state: DashboardState,
    view: DashboardView,
    sound: Any,
    tell: Callable[[dict[str, Any]], None],
) -> Boot:
    """No 3 seconds of "brace for vukery…" here: just as long as it takes."""
    boot = Boot(state, view.pictures, sound, tell)
    boot.at_least = 0.0
    return boot


def main(argv: list[str]) -> int:
    """``python -m vukery.dashboard PORT [WIDTHxHEIGHT] [--watch GAME_DIR]``: vuk me starts it
    this way."""
    watch: Path | None = None
    if "--watch" in argv:
        at = argv.index("--watch")
        watch = Path(argv[at + 1])
        argv = argv[:at] + argv[at + 2 :]
    port = int(argv[0]) if argv else protocol.DEFAULT_PORT
    size = tuple(int(n) for n in argv[1].split("x")) if len(argv) > 1 else WINDOW
    return run(port, (size[0], size[1]), watch)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
