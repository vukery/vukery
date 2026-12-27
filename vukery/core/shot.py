"""Shots (MPF's ``shots:``): lit, then hit while they're lit, for a while or until they are.

Declared on a mode, like its banks::

    from vukery import Mode, Score, Shot

    class Hurry(Mode):
        start_on = "ball_started"
        scoring = {"jackpot_hit": Score(50_000)}

        jackpot = Shot("s_ramp", lit_on="lanes_complete", lasts=20, show=jackpot_lit)

**Lit:** ``light()``, or one of ``lit_on``'s events: ``<name>_lit``. ``show`` plays while it's
lit, and ``lasts`` (seconds; ``None``, the default: until it's hit) is how long it stays lit.
**Hit:** one of ``hit_by``, switches or events, while it's lit: ``<name>_hit``, and it's out.
``will_block``: the switch scores nothing else. **Missed:** its time ran out, or one of
``unlit_on``'s events came first: ``<name>_missed``. ``unlight()`` puts it out with neither.

``is_persistent``: whether it's lit is the player's, ball to ball, in ``<name>_lit``. ``disable()``
keeps it out until ``enable()``.

What a hit gives, and the events it posts, are a subclass's to change (``lit``, ``hit``,
``missed``): ``SkillShot`` and ``ExtraBall`` are shots.
"""

from dataclasses import KW_ONLY, dataclass
from typing import TYPE_CHECKING, Any

from vukery.core.events import BLOCK
from vukery.core.groups import Names, Part, Running, events_named

if TYPE_CHECKING:
    from vukery.core.modes import Mode
    from vukery.core.player import Player
    from vukery.devices.light import Light


@dataclass(eq=False)
class Shot[R: RunningShot = RunningShot](Part[R]):
    """``hit_by``: switches or events that hit it while it's lit. ``lit_on``: events that light
    it. ``unlit_on``: events that put it out, missed. ``lasts``: seconds it stays lit (``None``:
    until it's hit). ``show``: plays while it's lit. ``is_persistent``: lit or not is the player's,
    ball to ball. ``will_block``: a hit scores nothing else. ``name``: its events (default: the
    attribute's name)."""

    hit_by: Names = ()
    _: KW_ONLY
    lit_on: Names = ()
    unlit_on: Names = ()
    lasts: float | None = None
    show: Any = None
    is_persistent: bool = False
    will_block: bool = False
    name: str = ""

    def bind(self, mode: Mode) -> R:
        return RunningShot(self, mode)  # type: ignore[return-value]  # a subclass binds its own

    def lit(self, shot: R) -> None:
        """As it's lit: ``<name>_lit``. A subclass can say otherwise."""
        shot.mode.post(f"{shot.name}_lit")

    def hit(self, shot: R) -> None:
        """As it's hit while lit: ``<name>_hit``. A subclass can give more."""
        shot.mode.post(f"{shot.name}_hit")

    def missed(self, shot: R) -> None:
        """As its time runs out, or ``unlit_on`` puts it out: ``<name>_missed``."""
        shot.mode.post(f"{shot.name}_missed")


class RunningShot(Running):
    """What a ``Shot`` is as its mode runs: ``self.<name>`` on the mode."""

    def __init__(self, shot: Shot[Any], mode: Mode):
        super().__init__(mode, shot.name)
        self.shot = shot
        self.is_enabled = True
        self._is_lit = False

    def __repr__(self) -> str:
        return f"<{type(self.shot).__name__} {self.name}: {'lit' if self.is_lit else 'out'}>"

    def start(self) -> None:
        super().start()
        for event in events_named(self.mode, self.shot.lit_on):
            self._on(event, self._lit_on)
        for event in events_named(self.mode, self.shot.unlit_on):
            self._on(event, self._unlit_on)
        for event in events_named(self.mode, self.shot.hit_by):    # before its own mode scores it
            hit = self.mode.events.add_handler(event, self._hit, priority=self.mode.priority + 1)
            self._handlers.append(hit)

    @property
    def is_lit(self) -> bool:
        """Lit, to hit: for the current player, if it's persistent."""
        player = self._player()
        if self.shot.is_persistent:
            return bool(player and player.get(self._lit_name))
        return self._is_lit

    def can_light(self) -> bool:
        """It's enabled (and there's a player, if it's persistent): a subclass can add to it."""
        return self.is_enabled and (not self.shot.is_persistent or self._player() is not None)

    def light(self) -> bool:
        """Light it, if it can be, for its time from now: whether it's lit now."""
        if self.is_lit or not self.can_light():
            return self.is_lit

        self._set_lit(True)
        if self.shot.lasts is not None:
            self.mode.delay(self.key, self.shot.lasts, self._miss)
        self._shown()
        self.shot.lit(self)
        return True

    def unlight(self) -> None:
        """Put it out, as a hit or a miss does, without either's event."""
        self._set_lit(False)
        self.mode.cancel_delay(self.key)
        self._shown()

    def enable(self) -> None:
        """It can be lit again."""
        self.is_enabled = True

    def disable(self) -> None:
        """Put it out, and keep it out until ``enable()``."""
        self.is_enabled = False
        self.unlight()

    def _lit_on(self, **_: Any) -> None:
        self.light()

    def _unlit_on(self, **_: Any) -> None:
        self._miss()

    def _hit(self, **_: Any) -> Any:
        if not self.is_lit:
            return None

        self.unlight()
        self.shot.hit(self)
        return BLOCK if self.shot.will_block else None

    def _miss(self) -> None:
        if self.is_lit:
            self.unlight()
            self.shot.missed(self)

    def _set_lit(self, is_lit: bool) -> None:
        self._is_lit = is_lit
        player = self._player()
        if self.shot.is_persistent and player is not None:
            player.put(self._lit_name, int(is_lit))

    def _shown(self) -> None:
        """Its show, playing while it's lit."""
        if self.shot.show is not None and self.is_lit:
            self.mode.play_show(self.shot.show, key=self.name)
        elif self.shot.show is not None:
            self.mode.stop_show(self.name)

    def _load(self) -> None:
        """A new player's turn: theirs, if it's persistent; out, if it isn't."""
        player = self._player()
        if self.shot.is_persistent and player is not None and player.get(self._lit_name) is None:
            player.put(self._lit_name, 0)
        self._is_lit = False
        self._shown()

    def _player(self) -> Player | None:
        game = self.mode.machine.game
        return game.player if game is not None else None

    @property
    def _lit_name(self) -> str:
        return f"{self.name}_lit"

    def _lights(self) -> list[Light]:
        return []
