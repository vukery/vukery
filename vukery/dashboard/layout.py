"""Where everything goes on the ``vuk me`` dashboard. Pure math, no pyglet.

Window units, with the origin at the bottom left (pyglet's). The panes'
sizes come from an ``Arrangement`` (``config/dashboard.yaml``):

1. ``list``: the game, switches, lights, segment displays, coils and devices,
   each in two columns, scrolling;
2. the ``backbox`` over a pane per display, taking whatever width is left;
3. the ``playfield``, as wide as its 1:2 shape needs, up to a third of the
   window.

Text has a fixed size; the list scrolls instead of shrinking.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from vukery.media.arrangement import MAX_PLAYFIELD_PERCENT, Arrangement

MARGIN = 8
GRAB = 6          # how close to an edge (in window units) the pointer has to be to drag it
TITLE_BAR = 30    # a pane's title strip
ROW = 36          # one list row (1.5x the panes' text)
SECTION_TITLE = 50
SECTION_GAP = 18
COLUMNS = 2       # each list section flows into two columns
DEFAULT = Arrangement()


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    w: float
    h: float

    def contains(self, px: float, py: float) -> bool:
        return self.x <= px < self.x + self.w and self.y <= py < self.y + self.h

    def inset(self, n: float) -> Rect:
        return Rect(self.x + n, self.y + n, max(self.w - 2 * n, 0), max(self.h - 2 * n, 0))

    def at(self, fx: float, fy: float) -> tuple[float, float]:
        """The point at fractions ``fx``, ``fy`` of the rect, from its bottom left."""
        return self.x + fx * self.w, self.y + fy * self.h

    def fraction(self, px: float, py: float) -> tuple[float, float]:
        """Where a point is in the rect, as fractions from its bottom left, kept inside it."""
        fx = (px - self.x) / self.w if self.w else 0.0
        fy = (py - self.y) / self.h if self.h else 0.0
        return round(min(max(fx, 0.0), 1.0), 3), round(min(max(fy, 0.0), 1.0), 3)


def playfield_width(width: float, height: float) -> float:
    """The playfield pane: as wide as a 1:2 playfield at full height needs, up to a third of the
    window."""
    needed = (height - MARGIN - TITLE_BAR - 8) / 2 + MARGIN + 8
    return min(needed, width * MAX_PLAYFIELD_PERCENT / 100)


def panes(width: float, height: float, arrangement: Arrangement = DEFAULT) -> dict[str, Rect]:
    """Every pane's rect: ``list``, the middle column's panes, ``playfield``."""
    x1 = width * arrangement.x1 / 100
    x2 = width - playfield_width(width, height)
    rects = {"list": Rect(0, 0, x1, height)}
    top = height
    for name, percent in arrangement.stack:
        tall = height * percent / 100
        rects[name] = Rect(x1, top - tall, max(x2 - x1, 0), tall)
        top -= tall
    rects["playfield"] = Rect(x2, 0, width - x2, height)
    return {name: rect.inset(MARGIN / 2) for name, rect in rects.items()}


def content(pane: Rect) -> Rect:
    """A pane without its title strip."""
    return Rect(pane.x + 4, pane.y + 4, pane.w - 8, max(pane.h - TITLE_BAR - 4, 0))


def fit(area: Rect, width: float, height: float) -> Rect:
    """The largest rect of ``width`` × ``height``'s shape that fits in ``area``, centered."""
    scale = min(area.w / width, area.h / height) if width and height else 0
    w, h = width * scale, height * scale
    return Rect(area.x + (area.w - w) / 2, area.y + (area.h - h) / 2, w, h)


@dataclass(frozen=True)
class Edge:
    """A pane edge you can drag: its name in ``Arrangement`` and where to grab it."""

    name: str
    vertical: bool
    grab: Rect


def edges(width: float, height: float, arrangement: Arrangement = DEFAULT) -> list[Edge]:
    """The draggable edges: between the middle column's panes, and the list's."""
    x1 = width * arrangement.x1 / 100
    x2 = width - playfield_width(width, height)
    return [
        *_between_stacked(arrangement, (x1, x2), height),
        Edge("x1", True, Rect(x1 - GRAB, 0, 2 * GRAB, height)),
    ]


def _between_stacked(
    arrangement: Arrangement,
    column: tuple[float, float],
    height: float,
) -> Iterator[Edge]:
    """The edges between the middle column's panes, ``column`` its left and right."""
    left, right = column
    top = 0.0
    for i, (_, percent) in enumerate(arrangement.stack[:-1], start=1):
        top += percent
        y = height * (1 - top / 100)
        yield Edge(f"y{i}", False, Rect(left + GRAB, y - GRAB, right - left - 2 * GRAB, 2 * GRAB))


def edge_at(edges: list[Edge], px: float, py: float) -> Edge | None:
    """Which of the ``edges`` the pointer can grab."""
    return next((e for e in edges if e.grab.contains(px, py)), None)


def edge_percent(edge: Edge, size: tuple[float, float], px: float, py: float) -> float:
    """Where the pointer puts ``edge``, in a window of ``size``: % from the left, or % from the
    top."""
    width, height = size
    return px / width * 100 if edge.vertical else (height - py) / height * 100


# --- the list pane


@dataclass(frozen=True)
class ListRow:
    """One cell of the list: a section title, a switch, light or coil, or a block of text.

    ``top`` is measured down from the top of the list's content, before
    scrolling; ``column`` is 0 or 1 (a title spans both).
    """

    # "title", "mode", "switch", "light", "segment_display", "coil", "game" or "devices"
    kind: str
    name: str
    top: float
    height: float
    column: int = 0


def halves(count: int) -> int:
    """How many rows a two-column section needs: the left column fills first."""
    return -(-count // COLUMNS)


def game_lines_needed(layout: dict[str, Any]) -> int:
    """Room for the game section: whose turn, and each player."""
    return 1 + int(layout.get("max_players", 4))


def device_lines_needed(layout: dict[str, Any]) -> int:
    count = (
        len(layout.get("ball_devices", []))
        + len(layout.get("flippers", []))
        + len(layout.get("autofire_coils", []))
    )
    return max(halves(count), 1)


SECTIONS = (    # the list's sections of switches and such: title, kind, and the layout's key
    ("Modes", "mode", "modes"),
    ("Switches", "switch", "switches"),
    ("Lights", "light", "lights"),
    ("Segment displays", "segment_display", "segment_displays"),
    ("Coils", "coil", "coils"),
)


def list_rows(layout: dict[str, Any], line_height: float = 30) -> tuple[list[ListRow], float]:
    """The list's cells in order, and its total height. Every section's height is fixed."""
    rows = _Rows(line_height)
    rows.title("Game")
    rows.text("game", game_lines_needed(layout))
    for name, kind, key in SECTIONS:
        rows.section(name, kind, [item["name"] for item in layout.get(key, [])])
    rows.title("Devices")
    rows.text("devices", device_lines_needed(layout))
    return rows.rows, rows.top


@dataclass
class _Rows:
    """The list's cells so far, and where the next goes, down from the top."""

    line_height: float
    top: float = 0.0
    rows: list[ListRow] = field(default_factory=list[ListRow])

    def title(self, name: str) -> None:
        self.rows.append(ListRow("title", name, self.top, SECTION_TITLE))
        self.top += SECTION_TITLE

    def text(self, kind: str, lines: int) -> None:
        """A block of text a column, ``lines`` tall."""
        tall = lines * self.line_height
        self.rows.extend(ListRow(kind, kind, self.top, tall, column) for column in range(COLUMNS))
        self.top += tall + SECTION_GAP

    def section(self, title: str, kind: str, names: list[str]) -> None:
        if kind != "segment_display" or names:    # most games have no segment displays
            self.title(title)
            self.items(kind, names)

    def items(self, kind: str, names: list[str]) -> None:
        """A row for each, down the left column, then the right."""
        per_column = halves(len(names))
        for i, name in enumerate(names):
            top = self.top + (i % per_column) * ROW
            self.rows.append(ListRow(kind, name, top, ROW, i // per_column))
        self.top += per_column * ROW + SECTION_GAP


def scroll_limit(total: float, visible: float) -> float:
    """How far the list can scroll."""
    return max(total - visible, 0.0)


def thumb(track: Rect, total: float, visible: float, scroll: float) -> Rect:
    """The scrollbar thumb: its size shows how much is visible, its place how far down."""
    if total <= visible:
        return track
    h = max(track.h * visible / total, 24)
    y = track.y + track.h - h - (track.h - h) * scroll / scroll_limit(total, visible)
    return Rect(track.x, y, track.w, h)


FLIPPER_LENGTH = 0.17   # of the playfield's width
FLIPPER_REST = 0.6      # radians below level, as the background art's flippers rest
FLIPPER_UP = 0.35       # radians above level, while the coil is on


def has_balls(layout: dict[str, Any]) -> bool:
    """Whether balls roll on the playfield: it has a table, and its switches can be pressed
    (it's not a real machine, watched)."""
    return bool(layout.get("table")) and bool(layout.get("switch_input"))


def drawn_flippers(layout: dict[str, Any]) -> dict[str, tuple[float, float, float]]:
    """The flippers the dashboard draws raised while their coils are on: none with balls on the
    playfield, whose table draws its own."""
    return {} if has_balls(layout) else flipper_spots(layout)


def flipper_spots(layout: dict[str, Any]) -> dict[str, tuple[float, float, float]]:
    """Each flipper's pivot (fractions of the playfield) and which way it points (+1 right, -1
    left).

    The pivots match the flippers drawn in ``vukery/assets/playfield.jpg``.
    """
    result: dict[str, tuple[float, float, float]] = {}
    for i, flipper in enumerate(layout.get("flippers", [])):
        name = flipper["name"]
        left = "left" in name or ("right" not in name and i % 2 == 0)
        result[name] = (0.24 if left else 0.72, 0.215, 1.0 if left else -1.0)
    return result


# --- segment displays, drawn digit by digit

DIGIT_WIDTH = 0.021     # of the backbox's width: seven digits fill a fifth of it
DIGIT_SHAPE = 1.8       # a digit's height : width
DIGIT_GAP = 0.3         # between digits, and around them: of a digit's width
SEGMENT = 0.18          # a segment's thickness: of a digit's width
# which segments light for each character: a (top), b, c clockwise, d (bottom), e, f, g (middle)
GLYPHS = {
    "0": "abcdef",
    "1": "bc",
    "2": "abdeg",
    "3": "abcdg",
    "4": "bcfg",
    "5": "acdfg",
    "6": "acdefg",
    "7": "abc",
    "8": "abcdefg",
    "9": "abcdfg",
    "-": "g",
}


def segment_display_rect(area: Rect, fx: float, fy: float, size: int) -> Rect:
    """A segment display of ``size`` digits, centered at fractions ``fx``, ``fy`` of ``area``."""
    digit = area.w * DIGIT_WIDTH
    gap = digit * DIGIT_GAP
    width = size * digit + (size + 1) * gap
    height = digit * DIGIT_SHAPE + 2 * gap
    x, y = area.at(fx, fy)
    return Rect(x - width / 2, y - height / 2, width, height)


def digit_cells(display: Rect, size: int) -> list[Rect]:
    """Where each digit goes in a display's rect, left to right."""
    gap = display.h / (DIGIT_SHAPE / DIGIT_GAP + 2)
    digit = gap / DIGIT_GAP
    return [
        Rect(display.x + gap + i * (digit + gap), display.y + gap, digit, digit * DIGIT_SHAPE)
        for i in range(size)
    ]


def segments(cell: Rect) -> dict[str, Rect]:
    """A digit's seven segments, by letter (see ``GLYPHS``)."""
    x, y, w, h = cell.x, cell.y, cell.w, cell.h
    t = w * SEGMENT
    half = h / 2 - 1.5 * t      # a side segment's length
    return {
        "a": Rect(x + t, y + h - t, w - 2 * t, t),
        "b": Rect(x + w - t, y + h / 2 + t / 2, t, half),
        "c": Rect(x + w - t, y + t, t, half),
        "d": Rect(x + t, y, w - 2 * t, t),
        "e": Rect(x, y + t, t, half),
        "f": Rect(x, y + h / 2 + t / 2, t, half),
        "g": Rect(x + t, y + h / 2 - t / 2, w - 2 * t, t),
    }
