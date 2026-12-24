"""Segment displays (MPF: ``segment_displays:``): a row of digits, and what's on it.

Each display keeps a **stack** of texts, as lights keep colors and as MPF's
segment displays do: every ``add_text`` has a priority and a key. The highest
priority shows (the latest, on a tie). Adding a key that's there replaces it;
removing a key shows what's below. A mode's texts are given back when it stops
(``Mode.segment_display``).

vukery drives no segment display board itself. When what shows changes, the
display posts ``segment_display_changed`` (``display``, ``number``, ``text``,
``flashing``), and the game's own mode tells the board, on one of its
``serial_ports:``. ``vuk me`` draws them in the backbox.
"""

from collections.abc import Callable
from dataclasses import dataclass
from itertools import count
from typing import Any

from vukery.core.errors import ConfigError
from vukery.core.log import Logs
from vukery.devices.light import Color, parse_color

SETTINGS = frozenset({"number", "size", "default_color"})
DEFAULT_SIZE = 7
DEFAULT_COLOR: Color = (255, 96, 40)   # orange-red, as old LED displays glow
CHANGED = "segment_display_changed"


@dataclass(frozen=True)
class SegmentDisplayConfig:
    """One entry of the ``segment_displays:`` section. Keys match MPF."""

    name: str
    number: str | None = None     # what its board calls it
    size: int = DEFAULT_SIZE      # how many digits
    default_color: Color = DEFAULT_COLOR   # what its digits glow in vuk me

    @classmethod
    def from_yaml(cls, name: str, data: dict[str, Any]) -> SegmentDisplayConfig:
        if unknown := sorted(set(data) - SETTINGS):
            raise ConfigError(f"segment_displays: {name}: not supported: {', '.join(unknown)}")
        number = data.get("number")
        return cls(
            name=name,
            number=None if number is None else str(number),
            size=_size(name, data.get("size", DEFAULT_SIZE)),
            default_color=_default_color(name, data.get("default_color", DEFAULT_COLOR)),
        )


def _size(name: str, size: Any) -> int:
    if isinstance(size, bool) or not isinstance(size, int) or size < 1:
        raise ConfigError(f"segment_displays: {name}: size: a number of digits, got {size!r}")
    return size


def _default_color(name: str, color: Any) -> Color:
    try:
        return parse_color(color)
    except ConfigError as e:
        raise ConfigError(f"segment_displays: {name}: default_color: {e}") from None


@dataclass(frozen=True)
class TextEntry:
    """One text on a display's stack (MPF: TextStackEntry)."""

    priority: int
    key: str | None
    text: str
    flashing: bool
    order: int    # breaks ties: the latest wins


class SegmentDisplay(Logs):
    """A segment display. Logged (debug) as ``devices.segment_display.<name>``: every change in
    what it shows."""

    def __init__(self, config: SegmentDisplayConfig, post: Callable[..., None]):
        self.config = config
        self.name = config.name
        self.configure_logging(f"devices.segment_display.{config.name}")
        self.post = post
        self.stack: list[TextEntry] = []   # highest priority first; the first one shows
        self._order = count()

    def __repr__(self) -> str:
        flashing = " flashing" if self.is_flashing else ""
        return f"<SegmentDisplay {self.name} {self.text!r}{flashing}>"

    @property
    def text(self) -> str:
        """What it shows, as it was given: blank (``""``) with nothing on it."""
        return self.stack[0].text if self.stack else ""

    @property
    def is_flashing(self) -> bool:
        return bool(self.stack) and self.stack[0].flashing

    @property
    def digits(self) -> str:
        """What it shows, digit by digit: against the right, cut to its size from the left."""
        return self.text.rjust(self.config.size)[-self.config.size :]

    def add_text(
        self,
        text: str,
        priority: int = 0,
        key: str | None = None,
        is_flashing: bool = False,
    ) -> None:
        """Put text on the stack. It shows if nothing higher is there."""
        was = self.text, self.is_flashing
        entry = TextEntry(priority, key, str(text), is_flashing, next(self._order))
        self.stack = [e for e in self.stack if e.key != key]
        self.stack.append(entry)
        self.stack.sort(key=lambda e: (e.priority, e.order), reverse=True)
        self._changed(was)

    def remove_text(self, key: str | None) -> None:
        """Take ``key``'s text off the stack, showing what's under it."""
        was = self.text, self.is_flashing
        self.stack = [e for e in self.stack if e.key != key]
        self._changed(was)

    def _changed(self, was: tuple[str, bool]) -> None:
        if (self.text, self.is_flashing) == was:
            return

        self.debug_log("now %r%s", self.text, " flashing" if self.is_flashing else "")
        self.post(
            CHANGED,
            display=self.name,
            number=self.config.number,
            text=self.text,
            flashing=self.is_flashing,
        )


def segment_displays(
    section: dict[str, Any],
    post: Callable[..., None],
) -> dict[str, SegmentDisplay]:
    """The ``segment_displays:`` section's displays, by name."""
    return {
        name: SegmentDisplay(SegmentDisplayConfig.from_yaml(name, entry or {}), post)
        for name, entry in section.items()
    }
