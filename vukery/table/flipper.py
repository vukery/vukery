"""A flipper: a tapered bat on a pivot, swinging up while it's up and back when it's not.

It meets a ball as a moving surface: where it touches, it's going at its angular speed times
how far that is from the pivot, so the tip hits harder than the base. Held up, it's a ramp the
ball rolls down into the cradle. Any number of them, on any switches: the table says which are
up (:meth:`vukery.table.table.Table.flip`).
"""

import math
from dataclasses import dataclass

from vukery.table.ball import RADIUS, Ball, bounce
from vukery.table.config import PLAYFIELD

SWINGS_IN = 0.035             # seconds from rest to up: a real flipper's stroke
FALLS_IN = 0.07               # and back
BOUNCINESS = 0.55             # its rubber


@dataclass(frozen=True)
class FlipperShape:
    """Where a flipper is and how it moves: its pivot, its length and the radii at its two ends
    (in widths), and its angle at rest and up (in degrees, counterclockwise from pointing
    right: a left flipper rests at about -30 and goes up to 30, a right one 210 and 150)."""

    pivot: tuple[float, float]
    length: float = 0.15
    base: float = 0.028
    tip: float = 0.014
    rest: float = -30.0
    up: float = 30.0
    level: str = PLAYFIELD


class Flipper:
    def __init__(self, name: str, shape: FlipperShape, switch: str = ""):
        self.name, self.shape, self.switch = name, shape, switch
        self.angle = math.radians(shape.rest)
        self.spin = 0.0           # radians a second, counterclockwise
        self.is_up = False

    def __repr__(self) -> str:
        return f"<Flipper {self.name} {'up' if self.is_up else 'down'}>"

    def swing(self, seconds: float) -> None:
        """Toward up while it's up, or rest while it's not, at its stroke's speed: the short way
        round, whatever its angles say (-150 to 139 is 71 degrees, not 289)."""
        rest = math.radians(self.shape.rest)
        up = rest + math.remainder(math.radians(self.shape.up) - rest, math.tau)
        goal = up if self.is_up else rest
        self.angle = rest + math.remainder(self.angle - rest, math.tau)   # near rest, as up is
        speed = abs(up - rest) / (SWINGS_IN if self.is_up else FALLS_IN)
        turn = max(-speed * seconds, min(speed * seconds, goal - self.angle))
        self.angle += turn
        self.spin = turn / seconds

    def tip(self) -> tuple[float, float]:
        (x, y), length = self.shape.pivot, self.shape.length
        return x + length * math.cos(self.angle), y + length * math.sin(self.angle)

    def touch(self, ball: Ball) -> None:
        """If the ball's touching it: out of it, and off it, with the speed of where it met."""
        if ball.level != self.shape.level:
            return
        point, radius = self._nearest(ball)
        dx, dy = ball.x - point[0], ball.y - point[1]
        apart = math.hypot(dx, dy)
        if apart >= radius + RADIUS or apart == 0:
            return

        normal = (dx / apart, dy / apart)
        ball.push(normal, radius + RADIUS - apart)
        bounce(ball, normal, BOUNCINESS, self._moving(point, normal, radius))

    def _nearest(self, ball: Ball) -> tuple[tuple[float, float], float]:
        """The point on its middle line nearest the ball, and its radius there."""
        (px, py), (tx, ty) = self.shape.pivot, self.tip()
        lx, ly = tx - px, ty - py
        along = ((ball.x - px) * lx + (ball.y - py) * ly) / (lx * lx + ly * ly)
        along = max(0.0, min(1.0, along))
        radius = self.shape.base + (self.shape.tip - self.shape.base) * along
        return (px + along * lx, py + along * ly), radius

    def _moving(
        self,
        point: tuple[float, float],
        normal: tuple[float, float],
        radius: float,
    ) -> tuple[float, float]:
        """How fast its surface is going where the ball touches it."""
        px, py = self.shape.pivot
        x, y = point[0] + normal[0] * radius - px, point[1] + normal[1] * radius - py
        return -self.spin * y, self.spin * x
