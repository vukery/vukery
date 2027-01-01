"""A table played against the game, as vuk me plays it.

It's told every switch change the dashboard sends (``heard``): the flippers follow their buttons
at once, up while the game has them on. It's told the game's state (``update``): which flippers
are on, and how many balls each device has, so a device that ejects puts a ball out and a shooter
lane that's given one shows it. ``step`` plays the table on and gives back the switch changes for
the game: switches that went active and inactive, and the switches of the devices they rolled into.
"""

import dataclasses
import math
from pathlib import Path
from typing import Any

from PIL import Image

from vukery.core.yaml_values import mapping
from vukery.table.ball import RADIUS, Ball
from vukery.table.bank import Bank, cut
from vukery.table.config import PLAYFIELD, SLOPE, gate_place
from vukery.table.field import Field, sized
from vukery.table.gate import Gate, Pixel, gates, wired
from vukery.table.painted import SPINNER, Patches, found, front, owners, rubbers, shape
from vukery.table.parts import Message, Moving, switch
from vukery.table.setup import Device, Setup, setup, vukerys_own
from vukery.table.table import Level, Spot, Table
from vukery.table.target import THICK, DropTarget

NUDGE = 0.25                  # widths a second a nudge gives every ball
NUDGES_WITHIN = 1.0           # seconds: two nudges this close, and the tilt bob swings
LANE = 0.2                    # widths under a shooter lane's switch the plunger reaches
FACING = 0.06                 # widths in front of a painted drop target, looked at for floor
TAP = 0.05                    # seconds an entrance switch is active for, a ball going by

def from_layout(layout: dict[str, Any]) -> Play:
    """The table the dashboard's ``layout`` describes (its ``table``: maps, slopes, section),
    ready to play."""
    levels, paint = _levels(mapping(layout.get("table")))
    section = table_section(layout)
    made = setup(section, layout, levels[PLAYFIELD].field.length)
    levels = {name: _with_painted(level, paint[name], made.switches, name)
              for name, level in wire(levels, gate_spots(section, made.length)).items()}
    switches = [_painted(spot, levels) for spot in made.switches]
    targets = shaped(made.parts.targets, paint, levels, made.parts.banks)
    devices = made.devices.values()
    rests = [d.rests for d in devices if d.rests]
    table = Table(levels, made.flippers, [*switches, *rests], [d.mouth for d in devices if d.mouth],
                  targets, made.parts.portals)
    return Play(table, spinning(made, paint, levels), gate_spots(section, made.length))


def gate_spots(section: dict[str, Any], length: float) -> dict[str, tuple[str, float, float]]:
    """Where each coil's gate is said to be: its level, and (x, y) in widths."""
    levels = set(mapping(section.get("levels"))) | {PLAYFIELD}
    spots: dict[str, tuple[str, float, float]] = {}
    for coil, settings in mapping(section.get("gates")).items():
        level, x, y = gate_place(str(coil), settings, levels)
        spots[str(coil)] = (level, x, y * length)
    return spots


def wire(levels: dict[str, Level],
         spots: dict[str, tuple[str, float, float]]) -> dict[str, Level]:
    """The levels, each coil's gate the painted one on its level nearest its spot."""
    return {
        name: dataclasses.replace(level, gates=wired(level.gates, {
            coil: (x, y) for coil, (on, x, y) in spots.items() if on == name
        }))
        for name, level in levels.items()
    }


def _with_painted(level: Level, paint: Patches, spots: list[Spot], name: str) -> Level:
    """The level, each patch of blue the rubber of the rubber switch on it placed nearest, and
    each of yellow (a target), cyan (a rollover) and green alone (a spinner) the nearest other
    switch's."""
    on = [s for s in spots if s.level == name]
    rubbers = {s.name: (s.x, s.y) for s in on if s.is_rubber}
    targets = {s.name: (s.x, s.y) for s in on if not s.is_rubber}
    owned = {**owners(paint["blue"], rubbers, level.size),
             **owners(paint["yellow"], targets, level.size)}
    rolled = {**owners(paint["cyan"], targets, level.size),
              **owners(paint[SPINNER], targets, level.size)}
    return dataclasses.replace(level, painted=owned, rolled=rolled)


def spinning(made: Setup, paint: dict[str, Patches], levels: dict[str, Level]) -> Setup:
    """``made``, each switch with green alone painted for it a spinner, its blade the way it's
    painted across the lane."""
    blades = {
        levels[name].rolled[patch[0]]: shape(patch, levels[name].size)[2]
        for name in levels for patch in paint[name][SPINNER] if patch[0] in levels[name].rolled
    }
    parts = dataclasses.replace(made.parts, spinners=made.parts.spinners | blades.keys(),
                                blades=blades)
    return dataclasses.replace(made, parts=parts)


def shaped(targets: list[DropTarget], paint: dict[str, Patches], levels: dict[str, Level],
           banks: dict[str, Bank] | None = None) -> list[DropTarget]:
    """The drop targets, each shaped as the magenta on its level painted nearest its switch, if
    there's some (its biggest patch); a bank's, as its targets (``_shapes_of``)."""
    owned: dict[tuple[str, Pixel], str] = {}
    for name, level in levels.items():
        spots = {t.name: (t.x, t.y) for t in targets if t.level == name}
        found_here = owners(paint[name]["magenta"], spots, level.size)
        owned.update({(name, pixel): owner for pixel, owner in found_here.items()})
    return [made for t in targets
            for made in _shapes_of(t, _mine(t, paint[t.level]["magenta"], owned),
                                   levels[t.level], (banks or {}).get(t.name))]


def _mine(target: DropTarget, patches: list[list[Pixel]],
          owned: dict[tuple[str, Pixel], str]) -> list[list[Pixel]]:
    """``target``'s patches of magenta, the biggest first."""
    return sorted((p for p in patches if owned.get((target.level, p[0])) == target.name),
                  key=len, reverse=True)


def _shapes_of(target: DropTarget, mine: list[list[Pixel]], level: Level,
               bank: Bank | None) -> list[DropTarget]:
    """``target``, shaped as its biggest patch of magenta (``mine``), if it has one; a bank, as
    each of its patches, or its one cut into its targets."""
    if bank and len(mine) > 1:
        return [_shape_of(target, patch, level) for patch in mine]
    one = _shape_of(target, mine[0], level) if mine else target
    return cut(one, bank.targets) if bank else [one]


def _shape_of(target: DropTarget, patch: list[Pixel], level: Level) -> DropTarget:
    """``target``, shaped as ``patch``, facing the open side, its face at the patch's front."""
    x, y, angle, width = shape(patch, level.size)
    angle = _facing(level, x, y, angle)
    ahead = front(patch, level.size, (x, y), angle) - THICK
    face = math.radians(angle)
    return dataclasses.replace(target, x=x + math.cos(face) * ahead,
                               y=y + math.sin(face) * ahead, angle=angle, width=width)


def _facing(level: Level, x: float, y: float, angle: float) -> float:
    """``angle`` (degrees), or the other way, whichever looks out on more floor."""
    def room(way: float) -> float:
        return level.field.distance(x + math.cos(way) * FACING, y + math.sin(way) * FACING)

    face = math.radians(angle)
    return angle if room(face) >= room(face + math.pi) else (angle + 180) % 360


def _painted(spot: Spot, levels: dict[str, Level]) -> Spot:
    """A switch with paint for it: hit by a ball against that, not one near it."""
    level = levels.get(spot.level)
    is_painted = level is not None and spot.name in {*level.painted.values(),
                                                      *level.rolled.values()}
    return dataclasses.replace(spot, is_painted=True) if is_painted else spot


def table_section(layout: dict[str, Any]) -> dict[str, Any]:
    """The ``table:`` section a table's played from: vukery's own, on vukery's picture; and a
    section that places no flippers gets vukery's two, to be dragged into place (F3)."""
    described = mapping(layout.get("table"))
    if described.get("is_vukerys"):
        return vukerys_own(layout)
    section = dict(mapping(described.get("section")))
    if "flippers" not in section:
        section["flippers"] = vukerys_own(layout)["flippers"]
    return section


def _levels(described: dict[str, Any]) -> tuple[dict[str, Level], dict[str, Patches]]:
    """Each level's field (from its map, kept in the cache folder), slope and gates; and the
    switches painted in its map."""
    cache = Path(str(described["cache"])) if described.get("cache") else None
    levels: dict[str, Level] = {}
    paint: dict[str, Patches] = {}
    for name, settings in mapping(described.get("levels")).items():
        settings = mapping(settings)
        path = Path(str(settings["map"]))
        gated, paint[str(name)], rubber = _painted_in(path)
        slope = float(settings.get("slope", SLOPE))
        levels[str(name)] = Level(Field.from_map(path, cache), slope, gated, rubber=rubber)
    return levels, paint


def _painted_in(path: Path) -> tuple[tuple[Gate, ...], Patches, frozenset[Pixel]]:
    """A map's gates, its painted switches and its rubbers."""
    with Image.open(path) as image:
        small = sized(image, Image.Resampling.NEAREST)
        return tuple(gates(small)), found(small), rubbers(small)


class Play:
    def __init__(self, table: Table, setup: Setup,
                 gates: dict[str, tuple[str, float, float]] | None = None):
        self.table, self.setup = table, setup
        self.gates = gates or {}      # where each coil's gate is said to be: level, x, y
        self.held: set[str] = set()
        self.rules: dict[str, bool] = {}
        self.balls_in: dict[str, int] = {}
        self.active: dict[str, int] = {}          # the game's switches, as it last said
        self.later: list[tuple[float, Message]] = []
        self.clock = self.nudged = 0.0
        self.moving = Moving(setup.parts, table)

    def heard(self, message: Message) -> None:
        """A switch change the dashboard sent: a flipper button, maybe."""
        if message.get("type") == "switch":
            name = str(message.get("name"))
            self.held = self.held | {name} if message.get("state") else self.held - {name}
            self._flip()

    def update(self, state: dict[str, Any]) -> None:
        """The game's state: its flippers' rules, its switches, its devices' balls."""
        self.rules = {k: bool(v) for k, v in dict(state.get("rules", {})).items()}
        self._open(dict(state.get("coils", {})))
        self.active = {k: int(v) for k, v in dict(state.get("switches", {})).items()}
        self._devices(dict(state.get("ball_devices", {})))
        self.later += self.moving.update(state, self.clock)
        self._flip()

    def place_gate(self, coil: str, x: float, y: float) -> None:
        """A coil's gate said to be near (x, y) now: the painted one nearest it, its."""
        level = self.gates[coil][0]
        self.gates[coil] = (level, x, y)
        self.table.levels = wire(self.table.levels, self.gates)

    def _devices(self, devices: dict[str, Any]) -> None:
        """Each device's balls, counted again."""
        for name, counted in devices.items():
            balls = int(counted[0])
            if device := self.setup.devices.get(name):
                # first seen: a shooter lane's ball is put on the table; others are where they are
                was = self.balls_in.get(name, 0 if device.rests else balls)
                self._counted(device, was, balls)
            self.balls_in[name] = balls

    def _open(self, coils: dict[str, Any]) -> None:
        """The gates whose coils are on, open."""
        on = {name for name, coil in coils.items() if mapping(coil).get("on")}
        for level in self.table.levels.values():
            level.opened.clear()
            level.opened.update(on)

    def step(self, seconds: float) -> list[Message]:
        """The table played on: the switch changes for the game."""
        self.clock += seconds
        messages: list[Message] = []
        for change in self.table.step(seconds):
            if change.kind == "taken":
                messages += self._taken(self.setup.devices[change.name])
            elif (timed := self.moving.switched(change, self.rules, self.clock)) is not None:
                self.later += timed
            else:
                messages.append(switch(change.name, change.state))
        return messages + self._due()

    def plunge(self, pull: float) -> None:
        """The plunger let go, pulled back ``pull`` of the way (0 to 1): a ball in a shooter
        lane goes."""
        for device in self.setup.devices.values():
            if device.rests:
                for ball in self._in_lane(device.rests):
                    ball.vy = self.setup.plunges * max(0.0, min(1.0, pull))

    def nudge(self, dx: float, dy: float) -> list[Message]:
        """The table shoved: every ball moves; twice quickly, and the tilt bob swings."""
        for ball in self.table.balls:
            ball.vx, ball.vy = ball.vx + dx * NUDGE, ball.vy + dy * NUDGE
        quick, self.nudged = self.clock - self.nudged < NUDGES_WITHIN, self.clock
        return self._tap(self.setup.tilt_bob) if quick and self.setup.tilt_bob else []

    def _flip(self) -> None:
        for flipper in self.table.flippers:
            follows = self.setup.follows.get(flipper.name, flipper.name)
            flipper.is_up = flipper.switch in self.held and self.rules.get(follows, False)

    def _counted(self, device: Device, was: int, now: int) -> None:
        """A device's balls, counted again: one that went out goes on the table."""
        if now > was and device.rests and not self._in_lane(device.rests):
            self.table.add(device.rests.x, device.rests.y)
        for _ in range(max(0, was - now)):
            self._ejected(device)

    def _ejected(self, device: Device) -> None:
        if device.rests and device.is_auto_launch and (balls := self._in_lane(device.rests)):
            balls[0].vy = self.setup.plunges
        elif device.eject:
            ball = self.table.add(*device.eject.at)
            angle, speed = math.radians(device.eject.angle), device.eject.speed
            ball.vx, ball.vy = speed * math.cos(angle), speed * math.sin(angle)

    def _taken(self, device: Device) -> list[Message]:
        """A ball rolled into ``device``: its next inactive switch goes active, or its entrance
        taps."""
        empty = next((s for s in device.switches if not self.active.get(s)), None)
        if empty is not None:
            self.active[empty] = 1
            return [switch(empty, 1)]
        return self._tap(device.entrance) if device.entrance else []

    def _tap(self, name: str) -> list[Message]:
        self.later.append((self.clock + TAP, switch(name, 0)))
        return [switch(name, 1)]

    def _due(self) -> list[Message]:
        due = [message for when, message in self.later if when <= self.clock]
        self.later = [(when, message) for when, message in self.later if when > self.clock]
        return due

    def _in_lane(self, rests: Spot) -> list[Ball]:
        """Balls in a shooter lane: at its switch, or anywhere under it, down to the plunger."""
        return [
            b for b in self.table.balls
            if abs(b.x - rests.x) < 2 * RADIUS and rests.y - LANE < b.y < rests.y + 2 * RADIUS
        ]
