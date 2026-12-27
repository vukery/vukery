"""Replay: a player whose score passes the replay score earns a replay, once a game for each level.

An optional built-in mode (MPF has none; a game writes its own): list
``replay`` in ``modes:`` to use it. It runs during games.

- **The replay score** starts at ``starting_score``. With ``levels`` above 1,
  level 2 is at twice the replay score, level 3 at three times, and so on.
  Each level is earned once per player per game.
- **The award:** on free play (the ``free_play`` setting), an extra ball. In
  credit play, a credit, which the credits mode adds on the event the replay
  mode posts.
- **Adjusting** (``adjust``), kept in the ``replay_score`` machine variable,
  so it survives a restart:

  - ``Replay.Percentage(every=50)``, the default: the ``replay_auto``
    operator setting the mode adds (Off, 5, 10 (the default), 15, 20 or
    25%). Every ``every`` player games, the replay score goes up a tenth when
    more than that share of players earned a replay, and down a tenth when
    fewer did. Off, it's always ``starting_score``.
  - ``Replay.Growth(by=1.5, halved_after=50)``: a game with a replay sets it
    to ``by`` times the best score that earned one, and ``halved_after``
    games in a row without one halve it.
  - ``None``: always ``starting_score``.

  It's rounded to ``rounded_to`` (two significant figures when None) and
  never goes below ``never_below``.
- **Events:** ``replay_awarded`` (``player_num``, ``level``, ``score``: the
  score that earned it, ``award``: ``extra_ball`` or ``credit``) and
  ``replay_score_adjusted`` (``score``, ``prev_score``).
- **The look:** a scene for ``award_seconds`` as it's earned, and a sound and
  a show (played once) if ``look`` names them (the knocker's knock, say).

A game changes it with a subclass (``modes/replay/mode.py``): its settings
(``starting_score``, ``levels``, ``adjust``, ``never_below``, ``rounded_to``,
``award_seconds``, ``look``) and its steps (``scored``, ``award``,
``readjust``, ``rounded``).

**Scenes** read ``{replay.score}`` (the next replay score, any time: attract
can show "REPLAY AT …") and, as one is earned, ``{replay.player}``,
``{replay.level}`` and ``{replay.award}`` (the look's ``extra_ball`` or
``credit`` words).
"""

from collections.abc import Callable
from dataclasses import dataclass
from math import floor, log10
from typing import Any, ClassVar

from vukery.core.errors import ConfigError
from vukery.core.modes import on
from vukery.core.shows import Show
from vukery.core.variables import Setting
from vukery.media.scenes import Scene, SceneFunction, Text, scene
from vukery.modes.built_in import BuiltIn

REPLAY_AUTO = Setting(
    "replay_auto",
    "Replay auto percentage",
    510,
    {0: "Off", 5: "5%", 10: "10%", 15: "15%", 20: "20%", 25: "25%"},
    10,
    "replay_auto",
)
# its machine variables
SCORE, GAMES, EARNED = "replay_score", "replay_games", "replay_games_earned"
WITHOUT = "replay_games_without"   # Growth's: games in a row without a replay


@scene
def replay() -> Scene:
    earned = Text("REPLAY", y=0.6, size=0.25, color="ffcc00")

    return Scene(
        earned.blinks(every=0.2),
        Text("PLAYER {replay.player}", y=0.3, size=0.1),
    )


def two_figures(value: float) -> int:
    """Rounded to two significant figures: 1,234,567 → 1,200,000."""
    if value <= 0:
        return 0
    step = 10 ** max(floor(log10(value)) - 1, 0)
    return int(round(value / step) * step)


def _adjust_problem(adjust: Any) -> str | None:
    """What's wrong with a Replay's ``adjust``, if anything."""
    if adjust is None:
        return None
    if isinstance(adjust, Replay.Percentage):
        every = adjust.every
        return f"Percentage(every=) is 1 or more, not {every!r}" if every < 1 else None
    if isinstance(adjust, Replay.Growth):
        return _growth_problem(adjust)
    return f"adjust is Replay.Percentage(), Replay.Growth() or None, not {adjust!r}"


def _rounding_problem(rounded_to: int | None) -> str | None:
    if rounded_to is not None and rounded_to <= 0:
        return f"rounded_to is above 0, not {rounded_to!r}"
    return None


def _growth_problem(growth: Replay.Growth) -> str | None:
    if growth.by <= 0:
        return f"Growth(by=) is above 0, not {growth.by!r}"
    if growth.halved_after < 1:
        return f"Growth(halved_after=) is 1 or more, not {growth.halved_after!r}"
    return None


class _Adjusting(BuiltIn, built_in=True):
    """The replay score, adjusted as each game ends: by the share of players who earned one, or
    by the scores that did."""

    adjust: ClassVar[Any]
    never_below: ClassVar[int]
    rounded_to: ClassVar[int | None]
    look: ClassVar[Any]
    _earned: dict[int, int]

    @property
    def auto(self) -> int:
        raise NotImplementedError     # Replay's

    @property
    def current_score(self) -> int:
        raise NotImplementedError     # Replay's

    @on.event("game_will_end")
    def readjust(self, **_: Any) -> None:
        """Step: the game's over: its scene goes, and the replay score adjusts."""
        if (shown := self.look.scene) is not None:
            self.cancel_delay("award")
            self.remove_scene(shown)          # the high scores are next
        if (game := self.machine.game) is not None:
            self._adjust(game)

    def _adjust(self, game: Any) -> None:
        match self.adjust:
            case Replay.Percentage(every=every) if self.auto:
                self._by_share(game, every)
            case Replay.Growth() as growth:
                self._by_growth(game, growth)
            case _:
                pass

    def _by_share(self, game: Any, every: int) -> None:
        variables = self.machine.variables
        games = int(variables.get(GAMES) or 0) + len(game.players)
        earned = int(variables.get(EARNED) or 0) + len(self._earned)

        if games >= every:
            before = self.current_score
            self._save(before, self._by_how_many(before, 100 * earned / games))
            games = earned = 0
        variables.set(GAMES, games, is_persistent=True)
        variables.set(EARNED, earned, is_persistent=True)

    def _by_how_many(self, before: int, share: float) -> int:
        """Up a tenth when more than the operator's share of players earned one, down a tenth
        when fewer did."""
        if share > self.auto:
            return self.rounded(before * 1.1)
        if share < self.auto:
            return self.rounded(before * 0.9)
        return before

    def _by_growth(self, game: Any, growth: Replay.Growth) -> None:
        variables = self.machine.variables
        replayed = [game.players[number - 1].score for number in self._earned]
        without = 0 if replayed else int(variables.get(WITHOUT) or 0) + 1
        before = self.current_score

        if replayed:
            self._save(before, self.rounded(max(replayed) * growth.by))
        elif without >= growth.halved_after:
            self._save(before, self.rounded(before / 2))
            without = 0
        variables.set(WITHOUT, without, is_persistent=True)

    def rounded(self, score: float) -> int:
        """Decision: a new replay score, rounded, and never below ``never_below``."""
        if self.rounded_to is None:
            rounded = two_figures(score)
        else:
            rounded = round(score / self.rounded_to) * self.rounded_to
        return max(self.never_below, int(rounded))

    def _save(self, before: int, after: int) -> None:
        if after == before:
            return
        self.machine.variables.set(SCORE, after, is_persistent=True)
        self.post("replay_score_adjusted", score=after, prev_score=before)
        self.publish(score=after)


class Replay(_Adjusting, built_in=True):
    """A replay for each player whose score passes a level, once a game (see the module's
    docstring)."""
    is_optional = True
    priority = 900                     # its scene goes over the game's
    start_on = "game_started"
    will_stop_on_ball_end = False

    @dataclass(frozen=True)
    class Percentage:
        """Every ``every`` player games, up a tenth when more than the operator's share of players
        earned one (the ``replay_auto`` setting), down a tenth when fewer did."""

        every: int = 50

    @dataclass(frozen=True)
    class Growth:
        """A game with a replay sets it to ``by`` times the best score that earned one;
        ``halved_after`` games in a row without one halve it."""

        by: float = 1.5
        halved_after: int = 50

    @dataclass(frozen=True)
    class Look:
        """How it looks: its scene, the show of a replay earned, and what the award reads."""

        scene: SceneFunction | None = replay
        show: str | Show | Callable[..., Show] | None = None   # played once, as one is earned
        extra_ball: str = "EXTRA BALL"  # {replay.award}, on free play
        credit: str = "CREDIT"          # and in credit play
        sound: str | None = None        # 0.3.1's name, which 0.4 drops: a show with sounds=

    starting_score: ClassVar[int] = 1_000_000
    """The replay score, before any game adjusts it."""
    levels: ClassVar[int] = 1
    """How many replays a game has: level 2 is at twice the replay score, level 3 three times,
    and so on."""
    adjust: ClassVar[Percentage | Growth | None] = Percentage()
    """How the replay score is adjusted as each game ends: a ``Percentage``, a ``Growth``, or
    ``None`` to keep it at ``starting_score``."""
    never_below: ClassVar[int] = 0
    """The replay score never goes below this."""
    rounded_to: ClassVar[int | None] = None
    """The replay score, rounded to a multiple of this: ``None`` for two significant figures."""
    award_seconds: ClassVar[float] = 2.0
    """Seconds its scene shows."""
    look: ClassVar[Look] = Look()
    """Its scene, sound and show, and what the award is called."""

    def __init__(self, machine: Any):
        super().__init__(machine)
        self._check()
        if isinstance(self.adjust, Replay.Percentage):
            machine.settings.add(REPLAY_AUTO)
        self._earned: dict[int, int] = {}   # player number → levels earned this game
        self.publish(score=self.current_score)

    def _check(self) -> None:
        name = type(self).__name__
        if self.starting_score <= 0:
            raise ConfigError(
                f"{name}: starting_score must be above 0, not {self.starting_score!r}",
            )
        if self.levels < 1:
            raise ConfigError(f"{name}: levels is 1 or more, not {self.levels!r}")
        if self.never_below < 0:
            raise ConfigError(f"{name}: never_below is 0 or more, not {self.never_below!r}")
        # adjust: a game's subclass sets it: anything, until checked
        problem = _rounding_problem(self.rounded_to) or _adjust_problem(self.adjust)
        if problem is not None:
            raise ConfigError(f"{name}: {problem}")

    @property
    def auto(self) -> int:
        """The share of players (percent) Percentage aims for; 0 is off, as for other adjusts."""
        if not isinstance(self.adjust, Replay.Percentage):
            return 0
        return int(self.machine.settings.get(REPLAY_AUTO.name))

    @property
    def current_score(self) -> int:
        """Level 1's replay score now."""
        match self.adjust:
            case Replay.Growth():
                pass
            case Replay.Percentage() if self.auto:
                pass
            case _:
                return self.starting_score
        return int(self.machine.variables.get(SCORE) or self.starting_score)

    def mode_start(self, **_: Any) -> None:
        self._earned = {}

    @on.event("player_score")
    def scored(self, value: int = 0, player_num: int = 0, **_: Any) -> None:
        """Step: a player's score changed: a level passed earns a replay."""
        earned = self._earned.get(player_num, 0)
        while earned < self.levels and value >= self.current_score * (earned + 1):
            earned += 1
            self._earned[player_num] = earned
            self.award(player_num, earned)

    def award(self, player_num: int, level: int) -> None:
        """Step: a replay earned: an extra ball or a credit, and its look."""
        settings = self.machine.settings
        free_play = "free_play" not in settings or bool(settings.get("free_play"))
        game = self.machine.game
        if free_play and game is not None:
            game.players[player_num - 1].extra_balls += 1
        self.post(
            "replay_awarded",
            player_num=player_num,
            level=level,
            score=self.current_score * level,
            award="extra_ball" if free_play else "credit",
        )
        self._show_award(player_num, level, free_play)

    def _show_award(self, player_num: int, level: int, free_play: bool) -> None:
        words = self.look.extra_ball if free_play else self.look.credit
        self.publish(player=player_num, level=level, award=words)
        if self.look.show is not None:
            self.play_show(self.look.show, loops=0)
        if self.look.sound:
            self.play_sound(self.look.sound)
        if (shown := self.look.scene) is not None:
            self.show_scene(shown)
            self.delay("award", self.award_seconds, lambda: self.remove_scene(shown))

    def scene_functions(self) -> tuple[SceneFunction, ...]:
        return (self.look.scene,) if self.look.scene is not None else ()

