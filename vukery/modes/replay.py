"""Replay: a player whose score passes the replay score earns a replay, once a game for each level.

An optional built-in mode (MPF has none; a game writes its own): list
``replay`` in ``modes:`` to use it. It runs during games.

- **The replay score** starts at ``replay_score``. With ``levels`` above 1,
  level 2 is at twice the replay score, level 3 at three times, and so on.
  Each level is earned once per player per game.
- **The award:** on free play (the ``free_play`` setting), an extra ball. In
  credit play, a credit, which is the credits mode's to add (planned): the
  replay mode posts the event.
- **Auto-adjusting** (the ``replay_auto`` operator setting the mode adds:
  Off, 5, 10 (the default), 15, 20 or 25%): every ``adjust_games`` player
  games, the replay score goes up a tenth when more than that share of
  players earned a replay, and down a tenth when fewer did. It's rounded to
  two significant figures, and kept in the ``replay_score`` machine variable,
  so it survives a restart. With it off, the replay score is always
  ``replay_score``.
- **Events:** ``replay_awarded`` (``player_num``, ``level``, ``score``: the
  score that earned it, ``award``: ``extra_ball`` or ``credit``) and
  ``replay_score_adjusted`` (``score``, ``prev_score``).
- **The look:** a scene for ``award_seconds`` as it's earned, and a sound if
  ``look`` names one (the knocker's knock, say).

A game customizes it with a subclass (``modes/replay/mode.py``):
``replay_score``, ``levels``, ``adjust_games``, ``award_seconds`` and
``look``.

**Scenes** read ``{replay.score}`` (the next replay score, any time: attract
can show "REPLAY AT …") and, as one is earned, ``{replay.player}`` and
``{replay.level}``.
"""

from dataclasses import dataclass
from math import floor, log10
from typing import Any, ClassVar

from vukery.core.errors import ConfigError
from vukery.core.modes import on
from vukery.core.variables import Setting
from vukery.media.scenes import Scene, SceneFunction, Text, scene
from vukery.modes.built_in import BuiltInMode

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


class Replay(BuiltInMode, built_in=True):
    optional = True
    customizable = frozenset({"replay_score", "levels", "adjust_games", "award_seconds", "look"})
    priority = 900                     # its scene goes over the game's
    start_on = "game_started"
    stop_on_ball_end = False

    @dataclass(frozen=True)
    class Look:
        scene: SceneFunction | None = replay
        sound: str | None = None       # played as one is earned

    replay_score: ClassVar[int] = 1_000_000
    levels: ClassVar[int] = 1
    adjust_games: ClassVar[int] = 50
    award_seconds: ClassVar[float] = 2.0
    look: ClassVar[Look] = Look()

    def __init__(self, machine: Any):
        super().__init__(machine)
        name = type(self).__name__
        if self.replay_score <= 0:
            raise ConfigError(f"{name}: replay_score must be above 0, not {self.replay_score!r}")
        if self.levels < 1:
            raise ConfigError(f"{name}: levels is 1 or more, not {self.levels!r}")
        if self.adjust_games < 1:
            raise ConfigError(f"{name}: adjust_games is 1 or more, not {self.adjust_games!r}")
        machine.settings.add(REPLAY_AUTO)
        self._earned: dict[int, int] = {}   # player number → levels earned this game
        self.publish(score=self.replay_at)

    @property
    def auto(self) -> int:
        """The share of players (percent) auto-adjusting aims for; 0 is off."""
        return int(self.machine.settings.get(REPLAY_AUTO.name))

    @property
    def replay_at(self) -> int:
        """Level 1's replay score now."""
        if not self.auto:
            return self.replay_score
        return int(self.machine.variables.get(SCORE) or self.replay_score)

    def mode_start(self, **_: Any) -> None:
        self._earned = {}

    @on.event("player_score")
    def _scored(self, value: int = 0, player_num: int = 0, **_: Any) -> None:
        earned = self._earned.get(player_num, 0)
        while earned < self.levels and value >= self.replay_at * (earned + 1):
            earned += 1
            self._earned[player_num] = earned
            self._award(player_num, earned)

    def _award(self, player_num: int, level: int) -> None:
        settings = self.machine.settings
        free_play = "free_play" not in settings or bool(settings.get("free_play"))
        award = "extra_ball" if free_play else "credit"
        game = self.machine.game
        if free_play and game is not None:
            game.players[player_num - 1].extra_balls += 1
        self.post(
            "replay_awarded",
            player_num=player_num,
            level=level,
            score=self.replay_at * level,
            award=award,
        )
        self.publish(player=player_num, level=level)
        if self.look.sound:
            self.play_sound(self.look.sound)
        if (shown := self.look.scene) is not None:
            self.show_scene(shown)
            self.delay("award", self.award_seconds, lambda: self.remove_scene(shown))

    def scene_functions(self) -> tuple[SceneFunction, ...]:
        return (self.look.scene,) if self.look.scene is not None else ()

    # --- adjusting

    @on.event("game_will_end")
    def _adjust(self, **_: Any) -> None:
        game = self.machine.game
        if not self.auto or game is None:
            return
        variables = self.machine.variables
        games = int(variables.get(GAMES) or 0) + len(game.players)
        earned = int(variables.get(EARNED) or 0) + len(self._earned)
        if games >= self.adjust_games:
            share, before = 100 * earned / games, self.replay_at
            after = before
            if share > self.auto:
                after = two_figures(before * 1.1)
            elif share < self.auto:
                after = two_figures(before * 0.9)
            games = earned = 0
            if after != before:
                variables.set(SCORE, after, persist=True)
                self.post("replay_score_adjusted", score=after, prev_score=before)
                self.publish(score=after)
        variables.set(GAMES, games, persist=True)
        variables.set(EARNED, earned, persist=True)
