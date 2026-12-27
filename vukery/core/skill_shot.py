"""Skill shots: a shot that pays only off the ball's launch, for a few seconds.

Declared on a mode, like its banks::

    from vukery import Mode, SkillShot

    class Skill(Mode):
        start_on = "ball_started"
        scoring = {"skill_shot_hit": 25000}

        skill_shot = SkillShot("s_top_lane", lasts=5, show=top_lane_flashing)

**Lit on the ball's launch:** the ball's first plunge out of a plunger lane (``ball_plunged``)
lights it, for ``lasts`` seconds. Only that one: a later plunge on the same ball (a ball save's, a
multiball's) doesn't, and puts it out. A ball that rolls back into the lane hasn't been launched:
its next plunge lights it again, with the whole time.

**Or lit on an event,** ``lit_on``, before the launch: a window to plunge in (``hit_by`` the
plunge itself: ``"ball_plunged"``).

**Hit:** one of ``hit_by``, switches or events, while it's lit: ``<name>_hit``, and it's out.
``will_block``: the switch scores nothing else. **Missed:** its time ran out, or the ball hit
another playfield switch (tagged ``playfield_active``) first, more than ``hits_before`` of them:
``<name>_missed``.
``show`` plays while it's lit. ``disable()`` puts it out and keeps it out until ``enable()``.
"""

from dataclasses import KW_ONLY, dataclass
from typing import TYPE_CHECKING, Any

from vukery.core.events import BLOCK
from vukery.core.groups import Names, Part, Running, events_named

if TYPE_CHECKING:
    from vukery.core.modes import Mode
    from vukery.devices.light import Light

LAUNCH = "ball_plunged"


@dataclass(eq=False)
class SkillShot(Part["RunningSkillShot"]):
    """``hit_by``: switches or events. ``lasts``: seconds it's lit. ``lit_on``: events that light
    it before the launch, instead of the launch. ``hits_before``: other playfield switches the ball
    can hit first and still make it. ``name``: its events (default: the attribute's
    name)."""

    hit_by: Names
    _: KW_ONLY
    lasts: float = 10.0
    lit_on: Names = ()
    hits_before: int = 0
    show: Any = None
    will_block: bool = False
    name: str = ""

    def bind(self, mode: Mode) -> RunningSkillShot:
        return RunningSkillShot(self, mode)


class RunningSkillShot(Running):
    """What a ``SkillShot`` is as its mode runs: ``self.<name>`` on the mode."""
    def __init__(self, shot: SkillShot, mode: Mode):
        super().__init__(mode, shot.name)
        self.shot = shot
        self.is_lit = self.is_launched = False
        self.is_enabled = True
        self.hits = 0                  # other playfield switches, since it lit

    def __repr__(self) -> str:
        return f"<SkillShot {self.name}: {'lit' if self.is_lit else 'out'}>"

    def start(self) -> None:
        self.is_lit = self.is_launched = False
        self._handlers = []
        self._on(LAUNCH, self._plunged)
        self._on("ball_rolled_back", self._rolled_back)
        self._on("ball_started", self._new_ball)
        for event in events_named(self.mode, self.shot.lit_on):
            self._on(event, self._window)
        self._listen_for_hits()

    def _listen_for_hits(self) -> None:
        for event in events_named(self.mode, self.shot.hit_by):    # before its own mode scores it
            self._handlers.append(
                self.mode.events.add_handler(event, self._hit, priority=self.mode.priority + 1)
            )
        for switch in self._others():
            self._on(f"{switch}_active", self._other)

    def _others(self) -> list[str]:
        """The playfield's switches, but its own."""
        own = set(events_named(self.mode, self.shot.hit_by))
        switches = self.mode.machine.switches.switches.values()
        playfield = [s.name for s in switches if "playfield_active" in s.config.tags]
        return [name for name in playfield if f"{name}_active" not in own]

    def _load(self) -> None:
        pass

    def _new_ball(self, **_: Any) -> None:
        self.is_launched = False
        self.unlight()

    # --- lighting

    def _plunged(self, **_: Any) -> None:
        if self.is_launched:              # not the launch
            self.unlight()
            return
        self.is_launched = True
        if not self.shot.lit_on:
            self.light()

    def _window(self, **_: Any) -> None:
        if not self.is_launched:
            self.light()

    def _rolled_back(self, **_: Any) -> None:
        self.is_launched = False
        self.unlight()

    def light(self) -> None:
        """Lit for its time, from now."""
        if not self.is_enabled:
            return
        self.is_lit = True
        self.hits = 0
        self.mode.delay(self.key, self.shot.lasts, self._missed)
        if self.shot.show is not None:
            self.mode.play_show(self.shot.show)

    def unlight(self) -> None:
        """Put it out, as a hit or a miss does, without either's event."""
        if not self.is_lit:
            return
        self.is_lit = False
        self.mode.cancel_delay(self.key)
        if self.shot.show is not None:
            self.mode.stop_show(self.shot.show)

    def enable(self) -> None:
        """It can be lit again (by the launch, or ``lit_on``)."""
        self.is_enabled = True

    def disable(self) -> None:
        """Put it out, and keep it out until ``enable()``."""
        self.is_enabled = False
        self.unlight()

    # --- hit or missed

    def _hit(self, **_: Any) -> Any:
        if not self.is_lit:
            return None
        self.unlight()
        self.mode.post(f"{self.name}_hit")
        return BLOCK if self.shot.will_block else None

    def _other(self, **_: Any) -> None:
        if self.is_lit:
            self.hits += 1
            if self.hits > self.shot.hits_before:
                self._missed()

    def _missed(self) -> None:
        self.unlight()
        self.mode.post(f"{self.name}_missed")

    def _lights(self) -> list[Light]:
        return []
