"""Bonus: the end-of-ball bonus, counted up entry by entry, as MPF's ``bonus`` mode.

An optional built-in mode: list ``bonus`` in ``modes:`` and give it its
entries in a subclass (``modes/bonus/mode.py``)::

    from vukery.modes import Bonus, Entry

    class FuturamaBonus(Bonus):
        entries = (
            Entry("bonus_ramps", 1000, player_variable="ramps", label="RAMPS", will_reset=True),
            Entry("bonus_caps", lambda mode: mode.player.slurm_caps_total * 25, label="SLURM CAPS"),
        )

As each ball ends (``ball_ending``, which it holds until it's done), once the
ball's modes have stopped, unless the ball was tilted:

1. ``bonus_start``;
2. each entry, ``display_seconds`` apart: its score (points, or a function of
   the mode) times its player variable (or once, without one), posting its
   event (``score``, ``bonus_score``: the running total, ``hits``). An entry
   worth 0 is skipped (``is_skipped_if_zero``), and so is a negative one with
   ``is_skipped_if_negative``. ``will_reset`` sets the player variable back to 0;
3. with a ``bonus_multiplier`` player variable other than 1:
   ``bonus_subtotal``, then ``bonus_multiplier`` (``multiplier``);
4. ``bonus_total``: the total goes to the player's score (no scoring rules or
   adjusters, as MPF's), and ``bonus_multiplier`` goes back to 1 unless
   ``will_keep_multiplier``.

``hurry_up_event`` (``flipper_cancel``) speeds it up to ``hurry_up_seconds``
an entry. With an ``end_event``, it waits for that event to end instead
of ``display_seconds``.

**Scenes** read ``{bonus.label}``, ``{bonus.score}``, ``{bonus.hits}`` and
``{bonus.total}`` (the running total). Change the look with ``look``.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar

from vukery.core.errors import ConfigError
from vukery.core.player import Player
from vukery.media.scenes import Scene, SceneFunction, Text, scene
from vukery.modes.built_in import BuiltIn

if TYPE_CHECKING:
    from vukery.modes.game import Game

Points = int | Callable[[Any], int]


@dataclass(frozen=True)
class Entry:
    """One line of the bonus (MPF: one of ``bonus_entries``)."""

    event: str
    # points per hit, or a function of the mode that returns the points
    score: Points
    player_variable: str | None = None  # MPF: player_score_entry; none: counted once
    label: str = ""                     # what the scene shows (default: the event)
    will_reset: bool = False            # MPF: reset_player_score_entry
    is_skipped_if_zero: bool = True
    is_skipped_if_negative: bool = False


def _is_counted(entry: Entry, score: int) -> bool:
    """Whether an entry's shown: not when it's worth nothing, or less, and says to skip it."""
    is_zero = score == 0 and entry.is_skipped_if_zero
    return not (is_zero or (score < 0 and entry.is_skipped_if_negative))


@scene
def bonus() -> Scene:
    return Scene(
        Text("BONUS", y=0.8, size=0.15, color="ffcc00"),
        Text("{bonus.label}", y=0.5, size=0.12),
        Text("{bonus.score:,}", y=0.25, size=0.15),
    )


class _Counting(BuiltIn, built_in=True):
    """The bonus counted out, entry by entry, multiplied, and added to the score."""

    entries: ClassVar[tuple[Entry, ...]]
    end_event: ClassVar[str | None]
    will_keep_multiplier: ClassVar[bool | Callable[[Any], bool]]
    rounding_value: ClassVar[int | None]
    rounding_direction: ClassVar[str]
    _next: Callable[[], None] | None
    _seconds: float
    _total: int
    _left: list[Entry]

    @property
    def _player(self) -> Player:
        player = self.player
        assert player is not None, "the bonus runs during a game"
        return player

    def _then(self, step: Callable[[], None]) -> None:
        self._next = step
        self.delay("bonus", self._seconds, self._step)

    def _step(self) -> None:
        step, self._next = self._next, None
        if step is not None:
            step()

    def _next_entry(self) -> None:
        while self._left:
            entry = self._left.pop(0)
            score, hits = self.worth(entry)
            if _is_counted(entry, score):
                self.count(entry, score, hits)
                self._then(self._next_entry)
                return
        (self.total if self.multiplier() == 1 else self.subtotal)()

    def count(self, entry: Entry, score: int, hits: int) -> None:
        """Step: an entry counted out, worth ``score`` (``hits`` times over)."""
        self._total += score
        self.post(entry.event, score=score, bonus_score=self._total, hits=hits)
        self.publish(
            label=entry.label or entry.event,
            score=score,
            hits=hits,
            total=self._total,
        )
        if entry.will_reset and entry.player_variable:
            self._player.put(entry.player_variable, 0)

    @property
    def running_total(self) -> int:
        """The bonus so far."""
        return self._total

    def worth(self, entry: Entry) -> tuple[int, int]:
        """Decision: what an entry pays now, and how many times over."""
        hits = int(self._player.get(entry.player_variable, 0) or 0) if entry.player_variable else 1
        points = entry.score(self) if callable(entry.score) else entry.score
        return self.rounded(points * hits), hits

    def rounded(self, score: int) -> int:
        """Decision: a score rounded by ``rounding_value`` and ``rounding_direction``."""
        if not self.rounding_value or not (remainder := score % self.rounding_value):
            return score
        return (
            score - remainder
            if self.rounding_direction == "down"
            else score + self.rounding_value - remainder
        )

    def multiplier(self) -> int:
        """Decision: what the bonus is multiplied by (the ``bonus_multiplier`` player
        variable)."""
        return int(self._player.get("bonus_multiplier", 1) or 1)

    def subtotal(self) -> None:
        """Step: the entries' total, before the multiplier (only with a multiplier other than 1)."""
        self.post("bonus_subtotal", score=self._total)
        self.publish(label="SUBTOTAL", score=self._total)
        self._then(self.multiply)

    def multiply(self) -> None:
        """Step: the bonus multiplied."""
        multiplier = self.multiplier()
        self.post("bonus_multiplier", multiplier=multiplier)
        self.publish(label=f"x {multiplier}", score=self._total * multiplier)
        self._total *= multiplier
        self._then(self.total)

    def total(self) -> None:
        """Step: the total goes to the player's score."""
        self._player.score += self._total   # as MPF's: straight to the score, no scoring rules
        self.post("bonus_total", score=self._total)
        self.publish(label="TOTAL", score=self._total, total=self._total)
        if not self.end_event:
            self._then(self.finish)

    def finish(self, **_: Any) -> None:
        """Step: the multiplier goes back to 1 (unless ``will_keep_multiplier``), and the ball goes
        on to end."""
        # from the class: a function given here isn't a method
        keep: Any = type(self).will_keep_multiplier
        if not (keep(self) if callable(keep) else keep):
            self._player.put("bonus_multiplier", 1)
        self.stop()

    def _reset_variables(self) -> None:
        for entry in self.entries:
            if entry.will_reset and entry.player_variable:
                self._player.put(entry.player_variable, 0)


class Bonus(_Counting, built_in=True):
    """The end-of-ball bonus: its entries counted up one by one (see the module's docstring)."""
    is_optional = True
    priority = 500                     # as MPF's
    start_on = "ball_ending"
    start_priority = -502              # once the ball's modes have stopped (0), so at -1
    will_use_wait_queue = True              # the ball ends once the bonus is done
    will_stop_on_ball_end = False

    @dataclass(frozen=True)
    class Look:
        """How it looks: its scene, and a sound to play while it runs."""

        scene: SceneFunction | None = bonus
        music: str | None = None       # a sound to play while it runs

    player_vars: ClassVar[dict[str, Any]] = {"bonus_multiplier": 1}

    entries: ClassVar[tuple[Entry, ...]] = ()
    """What it counts, in order: an ``Entry`` each (required)."""
    display_seconds: ClassVar[float] = 2.0
    """Seconds between its steps."""
    hurry_up_seconds: ClassVar[float] = 0.5
    """…and between the rest of them, once ``hurry_up_event`` is posted."""
    hurry_up_event: ClassVar[str | None] = "flipper_cancel"
    """The event that speeds the rest up (both flippers pressed together, in a game)."""
    end_event: ClassVar[str | None] = None
    """An event to wait for to end, instead of ``display_seconds`` after the total."""
    will_keep_multiplier: ClassVar[bool | Callable[[Any], bool]] = False
    """The bonus multiplier lasts to the next ball: yes or no, or a function of the mode."""
    is_skipped_if_zero: ClassVar[bool] = False
    """No bonus at all when every entry is worth nothing."""
    rounding_value: ClassVar[int | None] = None
    """Each entry, rounded to a multiple of this…"""
    rounding_direction: ClassVar[str] = "up"
    """…``up`` or ``down``."""
    look: ClassVar[Look] = Look()
    """Its scene, and its music."""

    def __init__(self, machine: Any):
        super().__init__(machine)
        if not self.entries:
            raise ConfigError(
                f"{type(self).__name__}: the bonus needs its entries: a subclass of "
                "vukery.modes.Bonus in modes/bonus/mode.py, with entries = (Entry(...), ...)"
            )
        if self.rounding_direction not in ("up", "down"):
            raise ConfigError(
                f"{type(self).__name__}: rounding_direction is up or down, "
                f"not {self.rounding_direction!r}"
            )
        self._next: Callable[[], None] | None = None
        self._seconds = self.display_seconds
        self._total = 0
        self._left: list[Entry] = []
        self._handlers: list[Any] = []

    def scene_functions(self) -> tuple[SceneFunction, ...]:
        return (self.look.scene,) if self.look.scene is not None else ()

    # --- running

    def mode_start(self, **_: Any) -> None:
        game = self.machine.game
        if game is None or self._skips(game):
            self.stop()
            return
        self._total, self._left, self._seconds = 0, list(self.entries), self.display_seconds
        self._listen()
        self.begin()
        self._then(self._next_entry)

    def _skips(self, game: Game) -> bool:
        """Tilted, or nothing earned (with ``is_skipped_if_zero``): no bonus, but its entries
        still reset."""
        if game.is_tilted:
            self.debug_log("Tilted: no bonus")
        elif self.is_skipped_if_zero and not any(self.worth(entry)[0] for entry in self.entries):
            self.debug_log("Nothing earned: no bonus")
        else:
            return False
        self._reset_variables()
        return True

    def _listen(self) -> None:
        events = self.machine.events
        self._handlers = [
            events.add_handler(event, handler)
            for event, handler in (
                (self.hurry_up_event, self.hurry_up),
                (self.end_event, self.finish),
            )
            if event
        ]

    def begin(self) -> None:
        """Step: the bonus begins (it's running: not tilted, and something's earned)."""
        self.post("bonus_start")
        self.publish(label="", score=0, hits=0, total=0)
        if self.look.scene is not None:
            self.show_scene(self.look.scene)
        if self.look.music:
            self.play_sound(self.look.music)

    def mode_stop(self, **_: Any) -> None:
        self.machine.events.remove_handlers(self._handlers)
        self._handlers = []
        self._next = None

    def hurry_up(self, **_: Any) -> None:
        """MPF's flipper_cancel: the rest goes by faster, starting now."""
        self._seconds = self.hurry_up_seconds
        if self._next is not None:
            self.cancel_delay("bonus")
            self._step()

