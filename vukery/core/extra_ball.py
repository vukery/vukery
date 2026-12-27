"""Extra balls (MPF's ``extra_balls:``): lit, then collected, so many a game.

Declared on a mode, like its banks::

    from vukery import ExtraBall, Mode, on

    class Lanes(Mode):
        start_on = "ball_started"

        extra_ball = ExtraBall(lit_on="lanes_complete", collected_by="s_scoop")

**Lit:** ``light()``, or one of ``lit_on``'s events. It stays lit for the player, ball to ball,
until it's collected (MPF's ``lit_memory``). **Collected:** ``collect()``, or one of
``collected_by``'s switches or events, while it's lit: the player has an extra ball.
``award()`` gives one whether it's lit or not (MPF's ``award_events``).

**So many a game:** ``max_per_game`` (1, as MPF's; 0: any number). Once the player has had them,
it doesn't light again, and ``award()`` gives nothing. Each player's own, kept in
``<name>_lit`` and ``<name>_awarded``.

Events (MPF's): ``extra_ball_<name>_lit``, ``extra_ball_<name>_awarded``, ``extra_ball_awarded``,
and ``extra_ball_<name>_award_disabled`` (and ``extra_ball_award_disabled``) for one it couldn't
give.
"""

from dataclasses import KW_ONLY, dataclass
from typing import TYPE_CHECKING, Any

from vukery.core.groups import Names, Part, Running, events_named

if TYPE_CHECKING:
    from vukery.core.modes import Mode
    from vukery.core.player import Player
    from vukery.devices.light import Light


@dataclass(eq=False)
class ExtraBall(Part["RunningExtraBall"]):
    """``lit_on``: events that light it. ``collected_by``: switches or events that collect it
    while it's lit. ``max_per_game``: 0 for any number. ``name``: its events and player variables
    (default: the attribute's name)."""

    _: KW_ONLY
    lit_on: Names = ()
    collected_by: Names = ()
    max_per_game: int = 1
    name: str = ""

    def bind(self, mode: Mode) -> RunningExtraBall:
        return RunningExtraBall(self, mode)


class RunningExtraBall(Running):
    """What an ``ExtraBall`` is as its mode runs: ``self.<name>`` on the mode, each player's own."""
    def __init__(self, extra_ball: ExtraBall, mode: Mode):
        super().__init__(mode, extra_ball.name)
        self.part = extra_ball

    def __repr__(self) -> str:
        return f"<ExtraBall {self.name}: {'lit' if self.is_lit else 'out'}, {self.awarded} had>"

    def start(self) -> None:
        super().start()
        for event in events_named(self.mode, self.part.lit_on):
            self._on(event, self._lit_on)
        for event in events_named(self.mode, self.part.collected_by):
            self._on(event, self._collected_by)

    def _lit_on(self, **_: Any) -> None:
        self.light()

    def _collected_by(self, **_: Any) -> None:
        self.collect()

    def _load(self) -> None:
        player = self._player()
        if player is not None:
            for name in (self._lit_name, self._awarded_name):
                if player.get(name) is None:
                    player.put(name, 0)

    def _lights(self) -> list[Light]:
        return []

    @property
    def is_lit(self) -> bool:
        """Lit for the current player, to collect at its shot."""
        player = self._player()
        return bool(player and player.get(self._lit_name))

    @property
    def awarded(self) -> int:
        """The player's, this game."""
        player = self._player()
        return player.get(self._awarded_name, 0) if player is not None else 0

    def can_award(self) -> bool:
        """The player hasn't had ``max_per_game`` yet."""
        most = self.part.max_per_game
        return self._player() is not None and (most <= 0 or self.awarded < most)

    def light(self) -> bool:
        """Light it, if the player can still have one: whether it's lit now."""
        player = self._player()
        if player is None or self.is_lit or not self.can_award():
            return self.is_lit
        player.put(self._lit_name, 1)
        self.mode.post(f"extra_ball_{self.name}_lit")
        return True

    def unlight(self) -> None:
        """Put it out for the current player, without collecting it."""
        player = self._player()
        if player is not None:
            player.put(self._lit_name, 0)

    def collect(self) -> bool:
        """The lit one: whether there was one to collect."""
        return self.is_lit and self.award()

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

    def _player(self) -> Player | None:
        game = self.mode.machine.game
        return game.player if game is not None else None

    @property
    def _lit_name(self) -> str:
        return f"{self.name}_lit"

    @property
    def _awarded_name(self) -> str:
        return f"{self.name}_awarded"
