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
  it is: a ball against that wall, within the switch's ``radius``, closes it, and while the game
  has the coil on, the ball's kicked off the wall at ``kick`` widths a second, as a hardware rule
  fires the coil, without waiting for the game.
- **A spinner** spins as a ball goes through it, its switch closing once a spin, more spins the
  faster the ball.
- **A drop target** is a wall while it's up. A ball knocks it down and closes its switch; its
  reset coils (its own, its bank's) raise it, and its knockdown coil drops it.
"""

from dataclasses import dataclass, field
from typing import Any

from vukery.core.yaml_values import mapping
from vukery.table.config import PLAYFIELD
from vukery.table.portal import Portal
from vukery.table.table import Change, Table
from vukery.table.target import DropTarget

KICKS = 3.0                   # widths a second: a sling's or a pop's kick
RUBBER = 0.07                 # widths: a rubber switch's reach, from where it's placed
SPINS = 6                     # spins for each width a second the ball's going
SPIN = 0.02                   # seconds the first spin takes; each after, a little longer

Message = dict[str, Any]
Timed = list[tuple[float, Message]]     # messages, each with when it's due


def switch(name: str, state: int) -> Message:
    return {"type": "switch", "name": name, "state": state}


@dataclass
class Parts:
    kicks: dict[str, tuple[str, float]] = field(default_factory=dict[str, tuple[str, float]])
    spinners: frozenset[str] = frozenset()
    targets: list[DropTarget] = field(default_factory=list[DropTarget])
    resets: dict[str, tuple[str, ...]] = field(default_factory=dict[str, tuple[str, ...]])
    knockdowns: dict[str, str] = field(default_factory=dict[str, str])
    portals: list[Portal] = field(default_factory=list[Portal])


def parts(section: dict[str, Any], layout: dict[str, Any],
          placed: dict[str, tuple[float, float]], length: float) -> Parts:
    """The parts: from the section, the machine's ``layout``, where switches are placed and the
    playfield's length."""
    switches = {
        str(name): mapping(s) for name, s in mapping(section.get("switches")).items() if s
    }   # false: not on the table
    targets = [mapping(t) for t in layout.get("drop_targets", [])]
    return Parts(
        kicks=_kicks(layout, switches),
        spinners=frozenset(name for name, s in switches.items() if s.get("is_spinner")),
        targets=_targets(targets, mapping(section.get("drop_targets")), placed),
        resets=_resets(targets),
        knockdowns={str(t["knockdown_coil"]): str(t["switch"]) for t in targets
                    if t.get("knockdown_coil")},
        portals=[_portal(str(name), mapping(p), length)
                 for name, p in mapping(section.get("portals")).items()],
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


def _resets(targets: list[dict[str, Any]]) -> dict[str, tuple[str, ...]]:
    """Each reset coil, and the switches of the targets it raises."""
    resets: dict[str, list[str]] = {}
    for target in targets:
        for coil in target.get("reset_coils", ()):
            resets.setdefault(str(coil), []).append(str(target["switch"]))
    return {coil: tuple(switches) for coil, switches in resets.items()}


class Moving:
    """The parts, played: told what the table did and what the game's coils did."""

    def __init__(self, parts: Parts, table: Table):
        self.parts, self.table = parts, table
        self.pulses: dict[str, int] = {}
        self.closed: dict[str, int] | None = None    # the game's switches, once it's said

    def switched(self, change: Change, rules: dict[str, bool], now: float) -> Timed | None:
        """A switch the table closed or opened: what's said of it, if not just that."""
        if change.name in self.parts.spinners:
            return _spins(change, now) if change.state else []
        rule, speed = self.parts.kicks.get(change.name, ("", 0.0))
        if change.state and rules.get(rule):
            self.table.kick(change.name, speed)
        return None

    def update(self, state: dict[str, Any], now: float) -> Timed:
        """The game's state: its coils that fired move the targets, and so does a target's
        switch it's told of (pressed in vuk me)."""
        closed = {k: int(v) for k, v in dict(state.get("switches", {})).items()}
        was = closed if self.closed is None else self.closed
        for target in self.parts.targets:
            if closed.get(target.name, 0) != was.get(target.name, 0):
                target.is_up = not closed.get(target.name)
        self.closed = closed
        return [(now, message) for message in self._fired(dict(state.get("coils", {})))]

    def _fired(self, coils: dict[str, Any]) -> list[Message]:
        messages: list[Message] = []
        for name, coil in coils.items():
            pulses = int(mapping(coil).get("pulses", 0))
            if pulses > self.pulses.get(name, pulses):
                messages += self._raised(name) + self._dropped(name)
            self.pulses[name] = pulses
        return messages

    def _raised(self, coil: str) -> list[Message]:
        raised = [t for t in self.parts.targets if t.name in self.parts.resets.get(coil, ())]
        for target in raised:
            target.is_up = True
        return [switch(target.name, 0) for target in raised]

    def _dropped(self, coil: str) -> list[Message]:
        name = self.parts.knockdowns.get(coil)
        for target in self.parts.targets:
            target.is_up = target.is_up and target.name != name
        return [switch(name, 1)] if name else []


def _spins(change: Change, now: float) -> Timed:
    """A spinner a ball went through: its switch closing once a spin, each spin slower."""
    count = max(1, round((change.ball.speed() if change.ball else 0.0) * SPINS))
    timed: Timed = []
    for spin in range(count):
        lasts = SPIN / (1 - spin / (count + 1))
        timed += [(now, switch(change.name, 1)), (now + lasts / 2, switch(change.name, 0))]
        now += lasts
    return timed
