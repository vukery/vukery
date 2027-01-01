"""The table: its levels, balls, flippers, drop targets, the switches a ball hits and the
devices that take one.

``step(seconds)`` plays it on, a thousandth of a second at a time, and says what happened: the
switches that went active and inactive, the drop targets it knocked down and the ball devices
that took one. What does something about it (``vuk me``, a spec) tells the game; and ``kick``
kicks a ball off a rubber (a slingshot's, a pop bumper's), as the game's coil would.
"""

import dataclasses
import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import NamedTuple

from vukery.table.ball import RADIUS, Ball, bounce, collide
from vukery.table.config import PLAYFIELD
from vukery.table.field import Field
from vukery.table.flipper import Flipper
from vukery.table.gate import Gate, Pixel
from vukery.table.painted import Painted, behind, over, touched
from vukery.table.portal import Portal
from vukery.table.target import DropTarget

STEP = 0.001                  # seconds: a thousand steps a second
SLOPE = 6.5                   # degrees: a playfield's usual pitch
G = 9.81 / 0.514              # gravity, in widths a second per second
ROLLING = 5 / 7               # a rolling ball takes this share of the slope's pull
DRAG = 0.05                   # of its speed lost each second, rolling
WALLS = 0.45                  # how bouncy the walls are
RUBBERS = 0.8                 # and the rubbers (navy or blue in the map)
BALLS = 0.9                   # and the balls, off each other
REACH = 2 * RADIUS            # how near the mouse needs to be to grab a ball
TOUCH = 0.002                 # widths: this near a wall, a ball's touching it


@dataclass(frozen=True)
class Level:
    field: Field
    slope: float = SLOPE
    gates: tuple[Gate, ...] = ()    # painted in its map
    painted: Painted = dataclasses.field(default_factory=dict[Pixel, str])   # and its switches
    opened: set[str] = dataclasses.field(default_factory=set[str])   # coils on: their gates open
    rolled: Painted = dataclasses.field(default_factory=dict[Pixel, str])   # its rollovers
    rubber: frozenset[Pixel] = frozenset()   # its rubbers' pixels: navy or blue

    @property
    def size(self) -> tuple[int, int]:
        """Its map's, in pixels."""
        return self.field.width, self.field.height

    def touch(self, ball: Ball) -> None:
        """A ball off a wall: against the switch painted there, if one is; and turned back by a
        gate, coming through it the wrong way."""
        distance = self.field.distance(ball.x, ball.y)
        ball.touching = touched(self.painted, ball, distance, self.size)
        ball.over = over(self.rolled, ball, self.size)
        for gate in self.gates:
            if gate.coil not in self.opened:
                gate.stop(ball)

    def bounciness(self, ball: Ball, against: tuple[float, float], distance: float) -> float:
        """How bouncy the wall ``ball`` is against is: a rubber, or bare."""
        near = behind(ball, against, distance, self.size)
        return RUBBERS if any(pixel in self.rubber for pixel in near) else WALLS

    def pull(self) -> float:
        """How hard a ball's pulled down the table, in widths a second per second."""
        return ROLLING * G * math.sin(math.radians(self.slope))


@dataclass(frozen=True)
class Spot:
    """A round place on a level: a switch a ball over it hits, or a device's mouth. A rubber's
    switch (a slingshot's, a pop bumper's) is hit only by a ball against its wall."""

    name: str
    x: float
    y: float
    radius: float = 0.02
    level: str = PLAYFIELD
    is_rubber: bool = False
    is_painted: bool = False     # painted in the map: hit by a ball against its paint

    def has(self, ball: Ball) -> bool:
        if self.is_painted:
            return self.name in (ball.touching, ball.over) and ball.level == self.level
        near = math.hypot(ball.x - self.x, ball.y - self.y) < self.radius
        touching = ball.against is not None or not self.is_rubber
        return near and touching and ball.level == self.level


class Change(NamedTuple):
    kind: str                 # "switch" (a switch active or inactive) or "taken" (by a device)
    name: str
    state: int = 1
    ball: Ball | None = None  # the ball that did it


class Table:
    def __init__(  # smells fine: what a table's made of, each by name
        self,
        levels: dict[str, Level],
        flippers: Iterable[Flipper] = (),
        switches: Iterable[Spot] = (),
        mouths: Iterable[Spot] = (),
        targets: Iterable[DropTarget] = (),
        portals: Iterable[Portal] = (),
    ):
        self.levels, self.flippers = levels, list(flippers)
        self.switches = _Switches(list(switches))
        self.mouths, self.targets, self.portals = list(mouths), list(targets), list(portals)
        self.balls: list[Ball] = []
        self.inside: set[tuple[str, int]] = set()     # (portal, ball): in it, not through yet
        self.leaving: set[int] = set()    # balls put down, not yet out of any mouth they're in

    def add(self, x: float, y: float, level: str = PLAYFIELD) -> Ball:
        """A ball at (x, y), still."""
        ball = Ball(x, y, level=level)
        self.balls.append(ball)
        self.leaving.add(id(ball))
        return ball

    def flip(self, switch: str, is_up: bool) -> None:
        """Every flipper on ``switch`` up, or down."""
        for flipper in self.flippers:
            if flipper.switch == switch:
                flipper.is_up = is_up

    def grab(self, x: float, y: float) -> Ball | None:
        """The ball nearest (x, y), held still where it is; None if none is near enough."""
        near = [ball for ball in self.balls if math.hypot(ball.x - x, ball.y - y) < REACH]
        if not near:
            return None
        ball = min(near, key=lambda ball: math.hypot(ball.x - x, ball.y - y))
        ball.held_at, ball.vx, ball.vy = (ball.x, ball.y), 0.0, 0.0
        return ball

    def kick(self, switch: str, speed: float) -> None:
        """Balls against the rubber whose switch is ``switch``: off it, at ``speed`` at least."""
        for spot in self.switches.spots:
            for ball in self.balls:
                if spot.name == switch and spot.has(ball) and ball.against:
                    _kicked(ball, ball.against, speed)

    def step(self, seconds: float) -> list[Change]:
        """On by ``seconds``: what happened, in order."""
        changes: list[Change] = []
        for _ in range(max(1, round(seconds / STEP))):
            self._move()
            self._through_portals()
            changes += self._knocked()
            changes += self.switches.over(self.balls)
            changes += self._taken()
        return changes

    def _through_portals(self) -> None:
        """A ball that's come into a portal: on its other level. It must leave the portal it
        comes out at before that one takes it."""
        for ball in self.balls:
            new = (p for p in self.portals if p.has(ball) and (p.name, id(ball)) not in self.inside)
            if portal := next(new, None):
                portal.send(ball)
        self.inside = {(p.name, id(b)) for p in self.portals for b in self.balls if p.has(b)}

    def _knocked(self) -> list[Change]:
        """Drop targets balls hit: down, their switches active."""
        return [
            Change("switch", target.name, 1, ball)
            for target in self.targets
            for ball in self.balls
            if target.hit(ball)
        ]

    def _move(self) -> None:
        for flipper in self.flippers:
            flipper.swing(STEP)
        for ball in self.balls:
            self._roll(ball)
        for flipper in self.flippers:
            for ball in self.balls:
                flipper.touch(ball)
        for index, ball in enumerate(self.balls):
            for other in self.balls[index + 1:]:
                collide(ball, other, BALLS)

    def _roll(self, ball: Ball) -> None:
        """Down the slope, a little slower for rolling, and off the walls."""
        if not ball.is_held:
            level = self.levels[ball.level]
            ball.vy -= level.pull() * STEP
            ball.vx, ball.vy = ball.vx * (1 - DRAG * STEP), ball.vy * (1 - DRAG * STEP)
        ball.move(STEP)
        level = self.levels[ball.level]
        _off_walls(ball, level)
        level.touch(ball)

    def _taken(self) -> list[Change]:
        """Balls in a device's mouth leave the table, for it: but one put down in a mouth (a
        kicker's ball, kicked out) must leave it first."""
        changes: list[Change] = []
        for ball in list(self.balls):
            mouth = next((m for m in self.mouths if m.has(ball)), None)
            if mouth is None:
                self.leaving.discard(id(ball))
            elif id(ball) not in self.leaving and not ball.is_held:
                self.balls.remove(ball)
                changes.append(Change("taken", mouth.name))
        return changes


class _Switches:
    """The switches balls hit: active while a ball's over one."""

    def __init__(self, spots: list[Spot]):
        self.spots = spots
        self.active: set[str] = set()

    def over(self, balls: list[Ball]) -> list[Change]:
        now = {spot.name: ball for spot in self.spots for ball in balls if spot.has(ball)}
        changes = [Change("switch", name, 1, now[name]) for name in sorted(set(now) - self.active)]
        changes += [Change("switch", name, 0) for name in sorted(self.active - set(now))]
        self.active = set(now)
        return changes


def _off_walls(ball: Ball, level: Level) -> None:
    distance = level.field.distance(ball.x, ball.y)
    ball.against = level.field.normal(ball.x, ball.y) if distance < RADIUS + TOUCH else None
    if ball.against and distance < RADIUS:
        bounciness = level.bounciness(ball, ball.against, distance)
        ball.push(ball.against, RADIUS - distance)
        bounce(ball, ball.against, bounciness)


def _kicked(ball: Ball, normal: tuple[float, float], speed: float) -> None:
    """``ball`` going off a wall (``normal``, the way off it) at ``speed`` at least."""
    off = ball.vx * normal[0] + ball.vy * normal[1]
    if off < speed:
        ball.vx += (speed - off) * normal[0]
        ball.vy += (speed - off) * normal[1]
