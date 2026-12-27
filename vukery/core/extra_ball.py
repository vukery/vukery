"""Extra balls (MPF's ``extra_balls:``): lit, then collected, so many a game.

Declared on a mode, like its banks::

    from vukery import ExtraBall, Mode, on

    class Lanes(Mode):
        start_on = "ball_started"

        extra_ball = ExtraBall("s_scoop", lit_on="lanes_complete", show=extra_ball_lit)

**Lit:** ``light()``, or one of ``lit_on``'s events. It stays lit for the player, ball to ball,
until it's collected (MPF's ``lit_memory``), and ``show`` plays while it is. **Collected:**
``collect()``, or one of ``hit_by``'s switches or events, while it's lit: the player has an
extra ball. ``award()`` gives one whether it's lit or not (MPF's ``award_events``).

**So many a game:** ``max_per_game`` (1, as MPF's; 0: any number). Once the player has had them,
it doesn't light again, and ``award()`` gives nothing. Each player's own, kept in
``<name>_lit`` and ``<name>_awarded``.

Events (MPF's): ``extra_ball_<name>_lit``, ``extra_ball_<name>_awarded``, ``extra_ball_awarded``,
and ``extra_ball_<name>_award_disabled`` (and ``extra_ball_award_disabled``) for one it couldn't
give.

It's a [shot](shot.py), kept for the player, whose hit is an extra ball.
"""

from dataclasses import KW_ONLY, dataclass
from typing import TYPE_CHECKING, cast

from vukery.core.groups import Names
from vukery.core.shot import RunningShot, Shot

if TYPE_CHECKING:
    from vukery.core.modes import Mode
    from vukery.core.player import Player


@dataclass(eq=False)
class ExtraBall(Shot["RunningExtraBall"]):
    """``hit_by``: switches or events that collect it while it's lit. ``lit_on``: events that
    light it. ``show``: plays while it's lit. ``max_per_game``: 0 for any number. ``name``: its
    events and player variables (default: the attribute's name)."""

    _: KW_ONLY
    is_persistent: bool = True
    max_per_game: int = 1
    collected_by: Names = ()         # 0.3.1's name, which 0.4 drops: hit_by

    def __post_init__(self) -> None:
        if self.collected_by:
            self.hit_by = self.collected_by

    def bind(self, mode: Mode) -> RunningExtraBall:
        return RunningExtraBall(self, mode)

    def lit(self, shot: RunningExtraBall) -> None:
        shot.mode.post(f"extra_ball_{shot.name}_lit")

    def hit(self, shot: RunningExtraBall) -> None:
        shot.award()


class RunningExtraBall(RunningShot):
    """What an ``ExtraBall`` is as its mode runs: ``self.<name>`` on the mode, each player's own."""

    def __repr__(self) -> str:
        return f"<ExtraBall {self.name}: {'lit' if self.is_lit else 'out'}, {self.awarded} had>"

    def _load(self) -> None:
        super()._load()
        player = self._player()
        if player is not None and player.get(self._awarded_name) is None:
            player.put(self._awarded_name, 0)

    @property
    def awarded(self) -> int:
        """The player's, this game."""
        player = self._player()
        return player.get(self._awarded_name, 0) if player is not None else 0

    def can_award(self) -> bool:
        """The player hasn't had ``max_per_game`` yet."""
        most = cast(ExtraBall, self.shot).max_per_game
        return self._player() is not None and (most <= 0 or self.awarded < most)

    def can_light(self) -> bool:
        """As a shot, and only while the player can still have one."""
        return super().can_light() and self.can_award()

    def collect(self) -> bool:
        """The lit one: whether there was one to collect."""
        if not self.is_lit:
            return False

        self.unlight()
        return self.award()

    def award(self) -> bool:
        """An extra ball, lit or not, unless the player has had them all: whether they got it."""
        player = self._player()
        if player is None or not self.can_award():
            self.mode.post(f"extra_ball_{self.name}_award_disabled")
            self.mode.post("extra_ball_award_disabled")
            return False

        self._give(player)
        self.mode.post(f"extra_ball_{self.name}_awarded")
        self.mode.post("extra_ball_awarded")
        return True

    def _give(self, player: Player) -> None:
        self.unlight()
        player.put(self._awarded_name, self.awarded + 1)
        player.extra_balls += 1

    @property
    def _awarded_name(self) -> str:
        return f"{self.name}_awarded"
