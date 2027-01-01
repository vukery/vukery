"""Carousels: scenes in turn, each up for a while, that a player can turn by hand.

Declared on a mode, like its banks::

    from vukery import Carousel, Mode, on

    class Tips(Mode):
        start_on = "mode_attract_started"
        is_game = False

        carousel = Carousel(
            Carousel.Item(splash, seconds=15),
            *(Carousel.Item(tip, value=words) for words in TIPS),
            seconds=10,
            next_on="sw_right_flipper",
            back_on="sw_left_flipper",
            sound="whoosh",
        )

        @on.event("carousel_tips_showing")
        def showing(self, value):
            ...                       # publish what the scene says

**Turning:** it shows its first item as its mode starts (``will_start_with_mode=False``: when
the mode calls ``show()``), then each in turn, for its ``seconds``, and goes round again.
``next_on`` and ``back_on`` (switches or events) turn it by hand, and ``next()`` and ``back()``
from code. Each scene slides in from the side it's turned from, the right going on and the left
going back, pushing out the one before, with ``show`` (``sound("whoosh")``, say). Its scenes,
shows and delays end with its mode.

**An item** is a scene, or ``Carousel.Item(scene, seconds=..., value=...)``: several can share a
scene, each with a ``value`` the mode publishes as it shows (a tip's words). ``will_show``, a
function of the mode, leaves it out while it says no (MPF's conditional items): the last game's
scores, once there's been a game. If none will, it stays as it is.

**A menu** (MPF's carousel mode): ``seconds=None`` keeps each item up until it's turned, and
``select_on`` (switches or events: both flippers' ``flipper_cancel``, a start button) chooses the
one showing, posting ``carousel_<name>_selected``; ``select()`` from code.

Events (vukery's): ``carousel_<name>_showing`` (``index``, ``value``), as each one shows, and
``carousel_<name>_selected`` (``index``, ``value``). Its name is the mode's, unless it's given
one.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from vukery import shows
from vukery.core.groups import Names, Part, Running, events_named

if TYPE_CHECKING:
    from vukery.core.modes import Mode
    from vukery.devices.light import Light

ON, BACK = "right", "left"           # the side a scene comes in from, turning each way


@dataclass(frozen=True)
class Item:
    """A scene in a carousel: how long it's up (the carousel's ``seconds`` by default), and a
    ``value`` for its mode to publish as it shows."""

    scene: Any
    seconds: float | None = None
    value: Any = None
    will_show: Callable[[Any], bool] | None = None    # a function of the mode; None: always


class Carousel(Part["RunningCarousel"]):
    """``items``: scenes, or ``Carousel.Item``s. ``seconds``: how long each is up (``None``:
    until it's turned, a menu). ``next_on``, ``back_on``: switches or events that turn it;
    ``select_on``: that choose the one showing. ``show``: plays as it turns. ``name``: its events
    (default: its mode's)."""

    Item = Item

    def __init__(  # smells fine: a game's words for a carousel, each by name
        self,
        *items: Any,
        seconds: float | None = 10,
        next_on: Names = (),
        back_on: Names = (),
        select_on: Names = (),
        show: Any = None,
        will_start_with_mode: bool = True,
        name: str = "",
        sound: str | None = None,              # 0.3.1's name, which 0.4 drops: show=sound(...)
    ) -> None:
        if not items:
            raise ValueError("Carousel: give it a scene or more to turn through")
        if seconds is not None and seconds <= 0:
            raise ValueError(f"Carousel: seconds is above 0 (or None, a menu), not {seconds}")
        self.items = tuple(item if isinstance(item, Item) else Item(item) for item in items)
        show = shows.sound(sound) if sound else show
        turns = _Turns(next_on, back_on, select_on)
        self.settings = _Settings(seconds, turns, show, will_start_with_mode)
        self.given_name = name

    def scenes(self) -> tuple[Any, ...]:
        """Its scene functions, for its mode to define."""
        return tuple(dict.fromkeys(item.scene for item in self.items if callable(item.scene)))

    def __set_name__(self, owner: type, name: str) -> None:
        self.attribute = name

    def bind(self, mode: Mode) -> RunningCarousel:
        return RunningCarousel(self, mode)


@dataclass(frozen=True)
class _Turns:
    """What turns it on and back, and chooses the one showing."""

    next_on: Names
    back_on: Names
    select_on: Names


@dataclass(frozen=True)
class _Settings:
    seconds: float | None
    turns: _Turns
    show: Any
    will_start_with_mode: bool


class RunningCarousel(Running):
    """What a ``Carousel`` is as its mode runs: ``self.<name>`` on the mode."""
    def __init__(self, carousel: Carousel, mode: Mode):
        super().__init__(mode, carousel.given_name or mode.name)
        self.items, self.settings = carousel.items, carousel.settings
        self.index: int | None = None          # the one showing: none yet

    def __repr__(self) -> str:
        return f"<Carousel {self.name}: {self.index} of {len(self.items)}>"

    def start(self) -> None:
        self.index = None
        turns = self.settings.turns
        for names, handler in (
            (turns.next_on, self._turned_on),
            (turns.back_on, self._turned_back),
            (turns.select_on, self._selected),
        ):
            for event in events_named(self.mode, names):
                self._on(event, handler)
        if self.settings.will_start_with_mode:
            self.show()

    def _turned_on(self, **_: Any) -> None:
        self.next()

    def _turned_back(self, **_: Any) -> None:
        self.back()

    def _selected(self, **_: Any) -> None:
        self.select()

    def select(self) -> None:
        """Choose the item showing (a menu's): posts ``carousel_<name>_selected``."""
        if self.index is None:
            return
        item = self.items[self.index]
        self.mode.post(f"carousel_{self.name}_selected", index=self.index, value=item.value)

    def _load(self) -> None:
        return None

    def _lights(self) -> list[Light]:
        return []

    @property
    def showing(self) -> Item | None:
        """The item showing: ``None`` before the first is shown."""
        return self.items[self.index] if self.index is not None else None

    def show(self, index: int = 0) -> None:
        """Show this one (the first, by default), as it's shown: it doesn't slide in. One that won't
        show now gives way to the next that will."""
        shown = _next_shown(self.items, self.mode, index, 1)
        if shown is not None:
            self._show(shown, enters=None)

    def next(self) -> None:
        """Turn on to the next item, round again after the last: it slides in from the right."""
        self._go(1, ON)

    def back(self) -> None:
        """Turn back to the one before, round to the last from the first: it slides in from the
        left."""
        self._go(-1, BACK)

    def _go(self, by: int, enters: str) -> None:
        """By one, on or back: from before the first, if none is showing yet."""
        start = self.index if self.index is not None else (-1 if by > 0 else 0)
        shown = _next_shown(self.items, self.mode, start + by, by)
        if shown is None:
            return
        if self.settings.show is not None:
            self.mode.play_show(self.settings.show, key=self._delay)
        self._show(shown, enters)

    def _show(self, index: int, enters: str | None) -> None:
        leaving, self.index = self.showing, index
        item = self.items[index]
        self.mode.show_scene(item.scene, enters=enters)
        if leaving is not None and leaving.scene is not item.scene:
            self.mode.remove_scene(leaving.scene)
        self.mode.post(f"carousel_{self.name}_showing", index=index, value=item.value)
        if seconds := item.seconds or self.settings.seconds:
            self.mode.delay(self._delay, seconds, self._next)
        else:
            self.mode.cancel_delay(self._delay)

    def _next(self) -> None:
        self.next()

    @property
    def _delay(self) -> str:
        return f"carousel {self.name}"


def _next_shown(items: tuple[Item, ...], mode: Mode, index: int, by: int) -> int | None:
    """The first item from ``index`` on (or back, ``by=-1``) that will show now: None if none."""
    for step in range(len(items)):
        each = (index + step * by) % len(items)
        will_show = items[each].will_show
        if will_show is None or will_show(mode):
            return each
    return None
