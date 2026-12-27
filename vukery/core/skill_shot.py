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

It's a [shot](shot.py): a skill shot is one lit by the ball's launch, missed by the playfield.
"""

from dataclasses import KW_ONLY, dataclass
from typing import TYPE_CHECKING, Any

from vukery.core.groups import events_named
from vukery.core.shot import RunningShot, Shot

if TYPE_CHECKING:
    from vukery.core.modes import Mode

LAUNCH = "ball_plunged"


@dataclass(eq=False)
class SkillShot(Shot["RunningSkillShot"]):
    """``hit_by``: switches or events. ``lasts``: seconds it's lit. ``lit_on``: events that light
    it before the launch, instead of the launch. ``hits_before``: other playfield switches the ball
    can hit first and still make it. ``name``: its events (default: the attribute's
    name)."""

    _: KW_ONLY
    lasts: float | None = 10.0
    hits_before: int = 0

    def bind(self, mode: Mode) -> RunningSkillShot:
        return RunningSkillShot(self, mode)


class RunningSkillShot(RunningShot):
    """What a ``SkillShot`` is as its mode runs: ``self.<name>`` on the mode."""

    def __init__(self, shot: SkillShot, mode: Mode):
        super().__init__(shot, mode)
        self.skill_shot = shot
        self.is_launched = False
        self.hits = 0                  # other playfield switches, since it lit

    def start(self) -> None:
        self.is_launched = False
        super().start()
        self._on(LAUNCH, self._plunged)
        self._on("ball_rolled_back", self._rolled_back)
        self._on("ball_started", self._rolled_back)
        for switch in self._others():
            self._on(f"{switch}_active", self._other)

    def _others(self) -> list[str]:
        """The playfield's switches, but its own."""
        own = set(events_named(self.mode, self.shot.hit_by))
        switches = self.mode.machine.switches.switches.values()
        playfield = [s.name for s in switches if "playfield_active" in s.config.tags]
        return [name for name in playfield if f"{name}_active" not in own]

    def can_light(self) -> bool:
        """Only before the launch, if ``lit_on`` lights it."""
        is_late = bool(self.shot.lit_on) and self.is_launched
        return super().can_light() and not is_late

    def light(self) -> bool:
        """Lit for its time, from now."""
        self.hits = 0
        return super().light()

    def _plunged(self, **_: Any) -> None:
        if self.is_launched:              # not the launch
            self.unlight()
            return

        self.is_launched = True
        if not self.shot.lit_on:
            self.light()

    def _rolled_back(self, **_: Any) -> None:
        """Back in the lane, or a new ball: its next plunge is the launch."""
        self.is_launched = False
        self.unlight()

    def _other(self, **_: Any) -> None:
        if self.is_lit:
            self.hits += 1
            if self.hits > self.skill_shot.hits_before:
                self._miss()
