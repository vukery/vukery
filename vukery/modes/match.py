"""Match: when a game ends, a number is drawn, and each player whose score ends in it matches.

An optional built-in mode, as MPF's ``match``: list ``match`` in ``modes:``
to use it. It starts on ``game_ending`` and holds it, so the game ends after
it. With the high score mode too, the high scores come first, then the match
(MPF's order).

- **Each player's number** is the last two digits of their score.
- **The match number:** each different player number has a
  ``match_percentage`` chance of coming up (an operator setting the mode adds,
  as MPF's: 0 Never, 2, 5, 10 (the default), 15, 30 or 50%). Otherwise it's a
  number nobody has, a multiple of ``non_match_step`` (10: scores end
  in 0).
- **Events** (MPF's), queue events a show or a sound can hold:
  ``match_has_match`` or ``match_no_match``, with ``winner_number``,
  ``winners`` (how many players matched) and ``match_number0`` …
  ``match_number<max_players - 1>`` (each player's number, or ``""``). The
  ``match_number`` machine variable holds the drawn number.
- **The look:** a scene for ``seconds`` (the mode stops once that has
  passed and the event is released), and a sound if ``look`` names one.
- A slam tilted game ends with no match.

The credits mode gives each player who matched a credit. On free play, a match
is for show.

A game changes it with a subclass (``modes/match/mode.py``):
``non_match_step``, ``seconds``, ``look``, and its steps
(``show_match``, ``numbers``, ``winner_number``).

**Scenes** read ``{match.number}`` (two digits), ``{match.numbers}`` (every
player's, two digits each) and ``{match.winners}``.

Reference: MPF's match mode,
https://github.com/missionpinball/mpf/blob/9ef886f4f263db44704f09a87bfd11229036ab5c/mpf/modes/match/code/match.py
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar

from vukery.core.errors import ConfigError
from vukery.core.variables import Setting
from vukery.media.scenes import Scene, SceneFunction, Text, scene
from vukery.modes.built_in import BuiltIn

if TYPE_CHECKING:
    from vukery.modes.game import Game

MATCH_PERCENTAGE = Setting(
    "match_percentage",
    "Match percentage",
    500,
    {0: "Never", 2: "2%", 5: "5%", 10: "10%", 15: "15%", 30: "30%", 50: "50%"},
    10,
    "match_percentage",
)


@scene
def match() -> Scene:
    return Scene(
        Text("MATCH", y=0.75, size=0.15, color="ffcc00"),
        Text("{match.number}", y=0.45, size=0.25),
        Text("{match.numbers}", y=0.15, size=0.1),
    )


class Match(BuiltIn, built_in=True):
    """A number drawn as the game ends: a player whose score ends in it matches (see the module's
    docstring)."""
    is_optional = True
    # below high score: it starts on game_ending once the high scores are done
    priority = 400
    start_on = "game_ending"
    will_use_wait_queue = True              # the game ends after it, as in MPF
    is_game = False                  # it runs as the game ends

    @dataclass(frozen=True)
    class Look:
        """How it looks: its scene, and the show of the number drawn."""

        scene: SceneFunction | None = match
        show: Any = None               # played as the number is drawn: sound("gun"), say
        sound: str | None = None       # 0.3.1's name, which 0.4 drops: show=sound(...)

    non_match_step: ClassVar[int] = 10
    """A number drawn is a multiple of this (MPF's ``non_match_number_step``): scores usually end
    in 0."""
    seconds: ClassVar[float] = 3.0
    """Seconds the number drawn shows."""
    look: ClassVar[Look] = Look()
    """Its scene, and the show of the number drawn."""

    def __init__(self, machine: Any):
        super().__init__(machine)
        if not 1 <= self.non_match_step <= 100:
            raise ConfigError(
                f"{type(self).__name__}: non_match_step is 1 to 100, "
                f"not {self.non_match_step!r}"
            )
        machine.settings.add(MATCH_PERCENTAGE)
        self._waiting: set[str] = set()

    def scene_functions(self) -> tuple[SceneFunction, ...]:
        return (self.look.scene,) if self.look.scene is not None else ()

    # --- drawing the number

    def numbers(self) -> list[int]:
        """Decision: each player's number, their score's last two digits."""
        game = self.machine.game
        return [int(player.score) % 100 for player in game.players] if game is not None else []

    def winner_number(self, numbers: list[int]) -> int:
        """Decision: the match number, one of ``numbers`` (each different one has
        ``match_percentage`` chance), or a multiple of ``non_match_step`` that none of them
        is."""
        theirs = sorted(set(numbers))
        percent = self.machine.settings.get(MATCH_PERCENTAGE.name)
        if self.machine.random.chance(100 * (1 - (1 - percent / 100) ** len(theirs))):
            return self.machine.random.choice(theirs)
        others = sorted(set(range(0, 100, self.non_match_step)) - set(theirs)) or sorted(
            set(range(100)) - set(theirs)
        )
        return self.machine.random.choice(others)

    # --- running

    def mode_start(self, **_: Any) -> None:
        game = self.machine.game
        if game is None or not game.players or game.is_slam_tilted:
            self.stop()
            return
        numbers = self.numbers()
        self._draw(game, self.winner_number(numbers), numbers)

    def _draw(self, game: Game, number: int, numbers: list[int]) -> None:
        """Show the match, post it, and wait for what it held and for its ``seconds``."""
        winners = numbers.count(number)
        self.machine.variables.set("match_number", number)
        self.show_match(number, numbers, winners)
        self._waiting = {"event", "time"}
        self.events.post_queue(
            "match_has_match" if winners else "match_no_match",
            callback=self._event_released,
            **_match_args(number, numbers, winners, game.max_players),
        )
        self.delay("match", self.seconds, lambda: self._done("time"))

    def show_match(self, number: int, numbers: list[int], winners: int) -> None:
        """Step: the match number drawn, against each player's ``numbers``, with how many
        ``winners``."""
        self.publish(
            number=f"{number:02}",
            numbers="  ".join(f"{n:02}" for n in numbers),
            winners=winners,
        )
        if self.look.scene is not None:
            self.show_scene(self.look.scene)
        if self.look.show is not None:
            self.play_show(self.look.show, key="look")
        if self.look.sound:
            self.play_sound(self.look.sound)

    def _event_released(self, **_: Any) -> None:
        self._done("event")

    def _done(self, what: str) -> None:
        self._waiting.discard(what)
        if not self._waiting and self.is_active:
            self.stop()


def _match_args(number: int, numbers: list[int], winners: int, players: int) -> dict[str, Any]:
    """MPF's: the number, the winners, and each player's number (blank for one not playing)."""
    args: dict[str, Any] = {"winner_number": number, "winners": winners}
    for i in range(max(players, len(numbers))):
        args[f"match_number{i}"] = numbers[i] if i < len(numbers) else ""
    return args
