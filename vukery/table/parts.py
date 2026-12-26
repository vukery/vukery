"""The table's parts that the game's coils move, or that answer a ball by themselves: slingshots
and pop bumpers, spinners and drop targets.

::

    table:
      switches:
        s_left_sling: {radius: 0.07, kick: 3.0}   # an autofire coil's switch: a rubber
        s_spinner: {is_spinner: true}
      drop_targets:
        dt_left: {angle: 270, width: 0.05}        # where its switch is placed

- **A slingshot or pop bumper** is a wall in the map and an autofire coil's switch, placed where
  it is: a ball against that wall, within the switch's ``radius``, hits it, and while the game
  has the coil on, the ball's kicked off the wall at ``kick`` widths a second, as a hardware rule
  fires the coil, without waiting for the game.
- **A spinner** spins as a ball goes through it, as fast as the ball crosses its blade (painted
  green alone, in the map; else its whole speed), and slows to a stop, its switch going active
  once a spin: a hard shot spins it many times, a soft one once or twice.
- **A drop target** is a wall while it's up. A ball knocks it down, and its switch goes active; its
  reset coils (its own, its bank's) raise it, and its knockdown coil drops it. A bank with one
  switch for all its targets is :mod:`vukery.table.bank`'s.
"""

import math
from dataclasses import dataclass, field
from typing import Any

from vukery.core.yaml_values import mapping
from vukery.table.bank import Bank, banks, whole
from vukery.table.config import PLAYFIELD
from vukery.table.portal import Portal
from vukery.table.table import Change, Table
from vukery.table.target import DropTarget

KICKS = 3.0                   # widths a second: a sling's or a pop's kick
RUBBER = 0.07                 # widths: a rubber switch's reach, from where it's placed
SPINS = 5.0                   # spins a second a spinner starts at, for each width a second
SPIN_DOWN = 12.5              # spins a second it slows by, each second: as many spins as the
                              # square of the ball's speed
TURNS = 0.25                  # widths a second a ball must cross a blade at to turn it
RISES = 0.15                  # seconds after its last target's down that a bank's rule raises it
KNOCKED = 0.05                # seconds a bank's switch is active for, as each target drops
SPUN = 0.01                 # seconds its switch is active for, at the least, each spin

Message = dict[str, Any]
Timed = list[tuple[float, Message]]     # messages, each with when it's due


def switch(name: str, state: int) -> Message:
    return {"type": "switch", "name": name, "state": state}


@dataclass
class Parts:
    kicks: dict[str, tuple[str, float]] = field(default_factory=dict[str, tuple[str, float]])
    spinners: frozenset[str] = frozenset()
    blades: dict[str, float] = field(default_factory=dict[str, float])   # each painted one's
    targets: list[DropTarget] = field(default_factory=list[DropTarget])
    resets: dict[str, tuple[str, ...]] = field(default_factory=dict[str, tuple[str, ...]])
    knockdowns: dict[str, str] = field(default_factory=dict[str, str])
    banks: dict[str, Bank] = field(default_factory=dict[str, Bank])
    portals: list[Portal] = field(default_factory=list[Portal])


def parts(section: dict[str, Any], layout: dict[str, Any],
          placed: dict[str, tuple[float, float]], length: float) -> Parts:
    """The parts: from the section, the machine's ``layout``, where switches are placed and the
    playfield's length."""
    switches = {
        str(name): mapping(s) for name, s in mapping(section.get("switches")).items() if s
    }   # false: not on the table
    targets = [mapping(t) for t in layout.get("drop_targets", [])]
    banked = banks(section)
    return Parts(
        kicks=_kicks(layout, switches),
        spinners=frozenset(name for name, s in switches.items() if s.get("is_spinner")),
        targets=_targets(targets, mapping(section.get("drop_targets")), placed)
        + [whole(bank, section, placed[name]) for name, bank in banked.items() if name in placed],
        resets=_resets(targets, banked),
        knockdowns={str(t["knockdown_coil"]): str(t["switch"]) for t in targets
                    if t.get("knockdown_coil")},
        portals=[_portal(str(name), mapping(p), length)
                 for name, p in mapping(section.get("portals")).items()],
        banks=banked,
    )


def _portal(name: str, settings: dict[str, Any], length: float) -> Portal:
    """A portal, as the section says (``vukery.table.config`` has checked it)."""
    at = (float(settings["at"][0]), float(settings["at"][1]) * length)
    out = settings.get("out")
    heading = settings.get("heading")
    return Portal(
        name, str(settings.get("from", PLAYFIELD)), *at, to=str(settings["to"]),
        out=(float(out[0]), float(out[1]) * length) if out else at,
        radius=float(settings.get("radius", 0.03)),
        heading=float(heading) if heading is not None else None,
    )


def _kicks(layout: dict[str, Any],
           switches: dict[str, dict[str, Any]]) -> dict[str, tuple[str, float]]:
    """Each autofire coil's switch: its rule, and how hard its rubber kicks."""
    kicks: dict[str, tuple[str, float]] = {}
    for autofire in map(mapping, layout.get("autofire_coils", [])):
        name = str(autofire["switch"])
        kicks[name] = (str(autofire["name"]), float(switches.get(name, {}).get("kick", KICKS)))
    return kicks


def _targets(targets: list[dict[str, Any]], section: dict[str, Any],
             placed: dict[str, tuple[float, float]]) -> list[DropTarget]:
    made: list[DropTarget] = []
    for target in targets:
        settings, name = mapping(section.get(target["name"])), str(target["switch"])
        if name in placed:
            usual = DropTarget(name, *placed[name])
            made.append(DropTarget(name, usual.x, usual.y,
                                   float(settings.get("angle", usual.angle)),
                                   float(settings.get("width", usual.width)),
                                   str(settings.get("level", PLAYFIELD))))
    return made


def _resets(targets: list[dict[str, Any]], banked: dict[str, Bank]) -> dict[str, tuple[str, ...]]:
    """Each reset coil, and the switches of the targets it raises (a bank's, its one)."""
    resets: dict[str, list[str]] = {}
    for target in targets:
        for coil in target.get("reset_coils", ()):
            resets.setdefault(str(coil), []).append(str(target["switch"]))
    for name, bank in ((n, b) for n, b in banked.items() if b.reset_coil):
        resets.setdefault(bank.reset_coil, []).append(name)
    return {coil: tuple(switches) for coil, switches in resets.items()}


class Moving:
    """The parts, played: told what the table did and what the game's coils did."""

    def __init__(self, parts: Parts, table: Table):
        self.parts, self.table = parts, table
        self.pulses: dict[str, int] = {}
        self.active: dict[str, int] | None = None    # the game's switches, once it's said
        self.rising: dict[str, float] = {}  # a reset coil a hardware rule fires, and when

    def switched(self, change: Change, rules: dict[str, bool], now: float) -> Timed | None:
        """A switch the table made active or inactive: what's said of it, if not just that."""
        if change.name in self.parts.spinners:
            return _spins(change, now, self.parts.blades.get(change.name)) if change.state else []
        if change.name in self.parts.banks:
            return self._knocked(self.parts.banks[change.name], rules, now)
        rule, speed = self.parts.kicks.get(change.name, ("", 0.0))
        if change.state and rules.get(rule):
            self.table.kick(change.name, speed)
        return None

    def update(self, state: dict[str, Any], now: float) -> Timed:
        """The game's state: its coils that fired move the targets, and so does a target's
        switch it's told of (tapped in vuk me)."""
        active = {k: int(v) for k, v in dict(state.get("switches", {})).items()}
        was = active if self.active is None else self.active
        for target in (t for t in self.table.targets if t.name not in self.parts.banks):
            if active.get(target.name, 0) != was.get(target.name, 0):
                target.is_up = not active.get(target.name)
        self.active = active
        fired = self._fired(dict(state.get("coils", {}))) + self._risen(now)
        return [(now, message) for message in fired]

    def _fired(self, coils: dict[str, Any]) -> list[Message]:
        messages: list[Message] = []
        for name, coil in coils.items():
            pulses = int(mapping(coil).get("pulses", 0))
            if pulses > self.pulses.get(name, pulses):
                messages += self._raised(name) + self._dropped(name)
            self.pulses[name] = pulses
        return messages

    def _knocked(self, bank: Bank, rules: dict[str, bool], now: float) -> Timed:
        """A bank's target down: its switch active a moment, and the bank's all down switch, if
        that was the last; its reset coil fired soon after, if a hardware rule does that (an
        autofire coil's, on the all down switch), as the machine's board would."""
        timed = [(now, switch(bank.switch, 1)), (now + KNOCKED, switch(bank.switch, 0))]
        if any(t.is_up for t in self.table.targets if t.name == bank.switch) or not bank.all_down:
            return timed
        if rules.get(self.parts.kicks.get(bank.all_down, ("", 0.0))[0]) and bank.reset_coil:
            self.rising[bank.reset_coil] = now + RISES
        return [*timed, (now, switch(bank.all_down, 1))]

    def _risen(self, now: float) -> list[Message]:
        """The banks their hardware rules have raised by ``now``."""
        due = [coil for coil, at in self.rising.items() if at <= now]
        for coil in due:
            del self.rising[coil]
        return [message for coil in due for message in self._raised(coil)]

    def _raised(self, coil: str) -> list[Message]:
        names = self.parts.resets.get(coil, ())
        for target in (t for t in self.table.targets if t.name in names):
            target.is_up = True
        downs = [self.parts.banks[n].all_down for n in names if n in self.parts.banks]
        return [switch(name, 0) for name in [*names, *filter(None, downs)]]

    def _dropped(self, coil: str) -> list[Message]:
        name = self.parts.knockdowns.get(coil)
        for target in self.table.targets:
            target.is_up = target.is_up and target.name != name
        return [switch(name, 1)] if name else []


def _spins(change: Change, now: float, face: float | None) -> Timed:
    """A spinner a ball went through, its blade facing ``face`` (degrees, None: any way): its
    switch going active once a spin, as it slows from as fast as the ball crossed it to a stop."""
    across = _across(change, face)
    if across < TURNS:
        return []
    rate = across * SPINS
    count = max(1, math.floor(rate * rate / (2 * SPIN_DOWN)))
    return [said for spin in range(count) for said in _spin(change.name, now, rate, spin)]


def _spin(name: str, now: float, rate: float, spin: int) -> Timed:
    """A spinner's switch going active for its ``spin``-th spin, and inactive halfway round."""
    start, end = _spun(rate, spin), _spun(rate, spin + 1)
    active = max(SPUN, (end - start) / 2)
    return [(now + start, switch(name, 1)), (now + start + active, switch(name, 0))]


def _across(change: Change, face: float | None) -> float:
    """Widths a second the ball crossed a blade facing ``face`` at (None: its whole speed)."""
    ball = change.ball
    if ball is None:
        return 0.0
    if face is None:
        return ball.speed()
    return abs(ball.vx * math.cos(math.radians(face)) + ball.vy * math.sin(math.radians(face)))


def _spun(rate: float, spins: int) -> float:
    """Seconds a spinner started at ``rate`` spins a second takes to spin ``spins`` times."""
    return (rate - math.sqrt(max(0.0, rate * rate - 2 * SPIN_DOWN * spins))) / SPIN_DOWN
