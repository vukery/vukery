"""A drop target: a wall while it's up, that a ball knocks down."""

import math
from dataclasses import dataclass

from vukery.table.ball import RADIUS, Ball, bounce, off_line
from vukery.table.config import PLAYFIELD

THICK = 0.006                 # widths: half a target's thickness
TARGETS = 0.3                 # how bouncy a target is: it gives as it drops


@dataclass
class DropTarget:
    """``name`` is its switch's, active while it's down. ``angle`` is the way its face looks,
    in degrees (270: down the table); ``width`` is across its face, in widths."""

    name: str
    x: float
    y: float
    angle: float = 270.0
    width: float = 0.05
    level: str = PLAYFIELD
    is_up: bool = True

    def hit(self, ball: Ball) -> bool:
        """A ball against it while it's up: off it, and it's down. Whether it was."""
        if not self.is_up or ball.level != self.level:
            return False
        (nx, ny), apart = self._off(ball)
        if apart >= RADIUS + THICK or ball.vx * nx + ball.vy * ny >= 0:
            return False

        ball.push((nx, ny), RADIUS + THICK - apart)
        bounce(ball, (nx, ny), TARGETS)
        self.is_up = False
        return True

    def ends(self) -> tuple[tuple[float, float], tuple[float, float]]:
        """The two ends of its face."""
        along = math.radians(self.angle + 90)
        dx, dy = math.cos(along) * self.width / 2, math.sin(along) * self.width / 2
        return (self.x - dx, self.y - dy), (self.x + dx, self.y + dy)

    def _off(self, ball: Ball) -> tuple[tuple[float, float], float]:
        """The way from its face's nearest point to the ball, and how far that is."""
        face = math.radians(self.angle)
        return off_line(ball, *self.ends(), (math.cos(face), math.sin(face)))
