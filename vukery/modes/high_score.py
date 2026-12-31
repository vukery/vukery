"""High score: when a game ends, players who beat a table enter their initials, and the tables are
saved.

An optional built-in mode, as MPF's ``high_score``: list ``high_score`` in
``modes:`` to use it. It holds ``game_ending`` until it's done, so the game
ends after it. For each player who beat an entry in any category, in turn,
they enter initials (flippers choose a letter, start takes it), then each
award is shown. After the letters come BACK, which takes the last one off, and END, as in
MPF-MC's ``text_input``: once the third is taken, only those two are left, on END, so a wrong
letter can still be undone.

A game changes it with a subclass (``modes/high_score/mode.py``): its steps (``ask_initials``,
``record``, ``show_award``…) and these settings:

- ``categories``: player variable → its labels, best first (one entry per label);
- ``defaults``: player variable → the starting table, ``[(name, value), …]``;
- ``reverse_sort``: the categories where the lowest wins (a lap time), as MPF's;
- ``formats``: category → how its value reads (``lambda ms: f"{ms / 1000:.1f} s"``),
  published as ``{high_score.formatted}`` (default: with thousands commas);
- ``enter_initials_seconds``, ``award_seconds``;
- ``look``: ``HighScore.Look(enter_initials=..., award=..., music=...)``.

Or replaces it (a game's own ``high_score`` mode that isn't a subclass).

**Scenes** read what it publishes: ``{high_score.player}``,
``{high_score.award}``, ``{high_score.initials}``, ``{high_score.letter}``
(the one being chosen, or BACK or END), ``{high_score.seconds_left}`` (to enter them, counting
down), ``{high_score.name}``, ``{high_score.value}``,
``{high_score.formatted}``, and the tables as MPF's machine variables do:
``{high_score.score1_name}``, ``{high_score.score1_value}``,
``{high_score.score1_label}``, ``{high_score.score1_formatted}``.

**Events** (MPF's): ``high_score_enter_initials`` (player_num, award),
``high_score_award_display`` (player_name, award, value),
``high_score_complete``. The tables are saved in ``data/high_scores.yaml``.

**Mid-game,** ``machine.modes["high_score"].entries("score")`` is a table's places, best
first: each an ``Entry`` with its ``label``, ``name`` and ``value`` (passing a high score, a lap
record to beat). **Passing one:** a player whose score (or any category's variable) gets past a
place, on the table as it stood when the game started, posts ``high_score_passed`` (vukery's):
``category``, ``place`` (1 is the best), ``label``, ``name``, ``value`` and ``player_num``. Once
for each place a player passes; several at once post the best of them. A tie doesn't pass.
"""

import functools
from collections.abc import Callable, Collection
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

from vukery.core.errors import ConfigError
from vukery.core.modes import on
from vukery.core.variables import read_yaml, write_yaml
from vukery.media.scenes import Scene, SceneFunction, Text, scene
from vukery.modes.built_in import BuiltIn

if TYPE_CHECKING:
    from vukery.core.player import Player

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ "
BACK = "BACK"      # after the letters, as in MPF-MC: the last letter taken off
END = "END"        # and done, with what's taken
INITIALS = 3
NO_NAME = "???"   # when the time runs out before any letter is taken


@scene
def high_score_enter_initials() -> Scene:
    letter = Text("{high_score.letter}", x=0.9, y=0.35, size=0.2, color="ff0000")

    return Scene(
        Text("PLAYER {high_score.player}", y=0.8, size=0.12),
        Text("{high_score.award}", y=0.6, size=0.12, color="ffcc00"),
        Text("{high_score.initials}{high_score.letter}", y=0.35, size=0.2),
        letter.blinks(every=0.3),
    )


@scene
def high_score_award() -> Scene:
    return Scene(
        Text("{high_score.name}", y=0.7, size=0.2, color="00ff00"),
        Text("{high_score.award}", y=0.45, size=0.12, color="ffcc00"),
        Text("{high_score.value:,}", y=0.2, size=0.15),
    )


class Initials:
    """Choosing initials one letter at a time: left and right change the choice, select takes it.
    The choices are the letters, then BACK and END; with every letter taken, BACK and END."""

    def __init__(self) -> None:
        self.taken = ""
        self.index = 0
        self.is_done = False

    @property
    def choices(self) -> list[str]:
        if len(self.taken) >= INITIALS:
            return [BACK, END]
        return [*LETTERS, BACK, END]

    @property
    def letter(self) -> str:
        """The choice: a letter, BACK or END."""
        return self.choices[self.index]

    def left(self) -> None:
        self.index = (self.index - 1) % len(self.choices)

    def right(self) -> None:
        self.index = (self.index + 1) % len(self.choices)

    def select(self) -> None:
        if self.is_done:
            return
        if self.letter == END:
            self.is_done = True
        elif self.letter == BACK:
            self._take_back()
        else:
            self._take(self.letter)

    def _take(self, letter: str) -> None:
        self.taken += letter
        if len(self.taken) >= INITIALS:
            self.index = self.choices.index(END)

    # the last letter off, and chosen again (MPF-MC's text_input jumps to it)
    def _take_back(self) -> None:
        if not self.taken:
            return
        last, self.taken = self.taken[-1], self.taken[:-1]
        self.index = LETTERS.index(last)

    def name(self) -> str:
        return self.taken.strip() or NO_NAME


@dataclass(frozen=True)
class Award:
    player: int
    category: str
    label: str
    value: int


class _Tables(BuiltIn, built_in=True):
    """The high score tables: kept, reset, published for scenes, and who beat them."""

    @dataclass(frozen=True)
    class Entry:
        """A place on a table: its label (GRAND CHAMPION), who holds it, and their value."""

        label: str
        name: str
        value: int

    categories: ClassVar[dict[str, list[str]]]
    defaults: ClassVar[dict[str, list[tuple[str, int]]]]
    reverse_sort: ClassVar[Collection[str]]
    formats: ClassVar[dict[str, Callable[[int], str]]]
    tables: dict[str, list[tuple[str, int]]]

    def _check(self) -> None:
        where = type(self).__name__
        for category, labels in self.categories.items():
            if not labels:
                raise ConfigError(f"{where}: categories: {category} needs at least one label")
        for category, table in self.defaults.items():
            self._check_default(category, table)
        for setting, named in (("reverse_sort", self.reverse_sort), ("formats", self.formats)):
            for category in (c for c in named if c not in self.categories):
                raise ConfigError(f"{where}: {setting}: {category} isn't one of the categories")

    def _check_default(self, category: str, table: list[tuple[str, int]]) -> None:
        where = type(self).__name__
        if category not in self.categories:
            raise ConfigError(f"{where}: defaults: {category} isn't one of the categories")
        if len(table) > len(self.categories[category]):
            raise ConfigError(f"{where}: defaults: {category} has more entries than labels")

    @property
    def file(self) -> Path:
        """Where the tables are saved: ``high_scores.yaml`` in the machine's data folder."""
        return self.machine.data_dir / "high_scores.yaml"

    def _load(self) -> dict[str, list[tuple[str, int]]]:
        # a file a power cut left unreadable counts as none: the defaults (logged)
        saved = read_yaml(self.file)
        tables: dict[str, list[tuple[str, int]]] = {}
        for category, labels in self.categories.items():
            rows = saved.get(category) or self.defaults.get(category, [])
            tables[category] = [(str(name), int(value)) for name, value in rows][: len(labels)]
        return tables

    def _save(self) -> None:
        data = {
            category: [[name, value] for name, value in rows]
            for category, rows in self.tables.items()
        }

        # whole, so a power cut leaves the old tables or the new ones
        write_yaml(
            self.file,
            "vukery's high scores (the high_score mode keeps this file up to date)",
            data,
        )

    def reset(self) -> None:
        """The tables back to their ``defaults`` (the maintenance mode's RESET HIGH SCORES)."""
        self.tables = {
            category: list(self.defaults.get(category, []))[: len(labels)]
            for category, labels in self.categories.items()
        }
        self._save()
        self._publish_tables()
        self.info_log("High scores reset")

    def _publish_tables(self) -> None:
        values: dict[str, Any] = {}
        for category, rows in self.tables.items():
            for i, label in enumerate(self.categories[category], start=1):
                name, value = rows[i - 1] if i <= len(rows) else ("", 0)
                values |= {
                    f"{category}{i}_name": name,
                    f"{category}{i}_value": value,
                    f"{category}{i}_label": label,
                    f"{category}{i}_formatted": self.formatted(category, value) if name else "",
                }
        self.publish(**values)

    def formatted(self, category: str, value: int) -> str:
        """How ``category``'s ``value`` reads: its ``formats``, or with thousands commas."""
        match self.formats.get(category):
            case None:
                return f"{value:,}"
            case format_value:
                return format_value(value)

    def entries(self, category: str = "score") -> list[Entry]:
        """A table's places, best first: what a game shows mid-game (the score to beat, a
        record), as the table stood when the game started or as it's saved since."""
        rows = zip(self.categories[category], self.tables[category], strict=False)
        return [self.Entry(label, name, value) for label, (name, value) in rows]

    def better(self, category: str, value: int) -> int:
        """A sort key that puts the best first: the highest, or the lowest in ``reverse_sort``."""
        return value if category in self.reverse_sort else -value

    def awards(self) -> list[Award]:
        """Who beat which entry, best first in each category. A tie doesn't beat an entry."""
        game = self.machine.game
        if game is None:
            return []
        return [
            award
            for category, labels in self.categories.items()
            for award in self._beaten(category, labels, game.players)
        ]

    def _beaten(self, category: str, labels: list[str], players: list[Player]) -> list[Award]:
        rows: list[tuple[int | None, int]] = [(None, value) for _, value in self.tables[category]]
        for player in players:
            if (value := int(player.get(category, 0) or 0)) > 0:
                rows.append((player.number, value))
        # on a tie, the table's entry stays ahead
        rows.sort(key=lambda row: (self.better(category, row[1]), row[0] is not None))
        return [
            Award(player, category, labels[rank], value)
            for rank, (player, value) in enumerate(rows[: len(labels)])
            if player is not None
        ]


class _Passing:
    """Mid-game: a player's value past a place on a table, as it stood when the game started."""

    def __init__(self, tables: _Tables):
        self.tables, self.events = tables, tables.machine.events
        self._standing: dict[str, list[_Tables.Entry]] = {}
        self._passed: dict[tuple[str, int], int] = {}     # (category, player): places passed
        self.events.add_handler("game_started", self._started)
        for category in tables.categories:
            changed = functools.partial(self._changed, category)
            self.events.add_handler(f"player_{category}", changed)

    def _started(self, **_: Any) -> None:
        tables = self.tables
        self._standing = {category: tables.entries(category) for category in tables.categories}
        self._passed = {}

    def _changed(self, category: str, value: int = 0, player_num: int = 0, **_: Any) -> None:
        standing = self._standing.get(category, [])
        better = functools.partial(self.tables.better, category)
        beaten = [entry for entry in standing if value and better(value) < better(entry.value)]
        if len(beaten) <= self._passed.get((category, player_num), 0):
            return
        self._passed[category, player_num] = len(beaten)
        best = beaten[0]
        self.events.post(
            "high_score_passed",
            category=category,
            place=standing.index(best) + 1,
            label=best.label,
            name=best.name,
            value=best.value,
            player_num=player_num,
        )


class _Recording(_Tables, built_in=True):
    """The awards put in the tables, saved, and each one shown."""

    award_seconds: ClassVar[float]
    look: ClassVar[Any]
    _awards: list[Award]
    _names: dict[int, str]

    def record(self) -> None:
        """Step: the awards go in the tables, which are saved, then each one is shown."""
        for category in self.categories:
            rows: list[tuple[str, int]] = list(self.tables[category])
            for award in (a for a in self._awards if a.category == category):
                rows.append((self._names[award.player], award.value))
            # a stable sort: older entries stay ahead on a tie
            rows.sort(key=lambda row: self.better(category, row[1]))
            self.tables[category] = rows[: len(self.categories[category])]
        if self._awards:
            self._save()
        self._publish_tables()
        self._show_awards(list(self._awards))

    def _show_awards(self, left: list[Award]) -> None:
        if not left:
            self.post("high_score_complete")
            self.stop()
            return
        award, rest = left[0], left[1:]
        self.show_award(award, self._names[award.player])
        self.delay("award", self.award_seconds, lambda: self._show_awards(rest))

    def show_award(self, award: Award, name: str) -> None:
        """Step: an award shown, with the name it went to, for ``award_seconds``."""
        self.post(
            "high_score_award_display",
            player_name=name,
            award=award.label,
            value=award.value,
        )
        self.publish(
            name=name,
            award=award.label,
            value=award.value,
            formatted=self.formatted(award.category, award.value),
        )
        self.show_scene(self.look.award)


class HighScore(_Recording, built_in=True):
    """High scores: players who beat a table enter their initials as the game ends (see the module's
    docstring)."""
    is_optional = True
    priority = 500                     # over everything, as in MPF
    start_on = "game_ending"
    will_use_wait_queue = True              # the game ends after it, as in MPF
    is_game = False                  # it runs as the game ends

    @dataclass(frozen=True)
    class Look:
        """How it looks: its scenes for entering initials and for an award, and a sound to play
        while it runs."""

        enter_initials: SceneFunction = high_score_enter_initials
        award: SceneFunction = high_score_award
        music: str | None = None       # a sound to play while it runs

    categories: ClassVar[dict[str, list[str]]] = {
        "score": ["GRAND CHAMPION", "HIGH SCORE 1", "HIGH SCORE 2", "HIGH SCORE 3", "HIGH SCORE 4"],
    }
    """Each player variable on a table, and its places' labels, best first."""
    defaults: ClassVar[dict[str, list[tuple[str, int]]]] = {
        "score": [
            ("VUK", 50_000),
            ("ERY", 40_000),
            ("PIN", 30_000),
            ("BAL", 20_000),
            ("LZZ", 10_000),
        ],
    }
    """Each table as it starts, and after a reset: initials and a value for each place."""
    reverse_sort: ClassVar[Collection[str]] = ()
    """The categories the lowest wins in."""
    formats: ClassVar[dict[str, Callable[[int], str]]] = {}
    """How a category's values read: a function of the value (by default, with thousands commas)."""
    enter_initials_seconds: ClassVar[float] = 20
    """Seconds a player has to enter their initials."""
    award_seconds: ClassVar[float] = 4
    """Seconds each award shows."""
    look: ClassVar[Look] = Look()
    """Its scenes, for entering initials and an award, and its music."""

    def __init__(self, machine: Any):
        super().__init__(machine)
        self._check()
        self.tables = self._load()
        self._entering: list[int] = []
        self._names: dict[int, str] = {}
        self._awards: list[Award] = []
        self._initials: Initials | None = None
        self._publish_tables()   # for scenes any time, as MPF's machine variables are
        self._passing = _Passing(self)

    def scene_functions(self) -> tuple[SceneFunction, ...]:
        return (self.look.enter_initials, self.look.award)

    # --- running

    def mode_start(self, **_: Any) -> None:
        self._awards = self.awards()
        self._entering = sorted({award.player for award in self._awards})
        self._names = {}
        if self.look.music:
            self.play_sound(self.look.music)
        self._next_player()

    def _next_player(self) -> None:
        if not self._entering:
            self.record()
            return
        player = self._entering[0]
        self._initials = Initials()
        first = next(a for a in self._awards if a.player == player)
        self.ask_initials(player, first)
        seconds = self.enter_initials_seconds
        # {high_score.seconds_left}: the time they have, counting down
        self.count_from("seconds_left", round(seconds), to=0, seconds=seconds, every=1, step=1)
        self.delay("initials", seconds, self.finish_initials)

    def ask_initials(self, player: int, award: Award) -> None:
        """Step: a player is asked for their initials, for ``award`` (their best)."""
        letter = self._initials.letter if self._initials is not None else ""
        self.post("high_score_enter_initials", player_num=player, award=award.label)
        self.publish(player=player, award=award.label, initials="", letter=letter)
        self.show_scene(self.look.enter_initials)

    @on.event("sw_left_flipper")
    def letter_left(self, **_: Any) -> None:
        """Step: the letter before (the left flipper)."""
        if self._initials is not None:
            self._initials.left()
            self.publish(letter=self._initials.letter)

    @on.event("sw_right_flipper")
    def letter_right(self, **_: Any) -> None:
        """Step: the next letter (the right flipper)."""
        if self._initials is not None:
            self._initials.right()
            self.publish(letter=self._initials.letter)

    @on.event("sw_start")
    def take_letter(self, **_: Any) -> None:
        """Step: the choice taken (start): a letter, BACK (the last one off) or END (done)."""
        if self._initials is None:
            return
        self._initials.select()
        self.publish(
            initials=self._initials.taken,
            letter="" if self._initials.is_done else self._initials.letter,
        )
        if self._initials.is_done:
            self.finish_initials()

    def finish_initials(self) -> None:
        """Step: a player's initials are in (or their time ran out)."""
        if self._initials is None:
            return
        self.cancel_delay("initials")
        self._names[self._entering.pop(0)] = self._initials.name()
        self._initials = None
        self.remove_scene(self.look.enter_initials)
        self._next_player()

