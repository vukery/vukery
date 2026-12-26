"""A portal: where a ball goes from one level to another, as onto a ramp, off its end, or back
down its entrance."""

import math
from dataclasses import dataclass

from vukery.table.ball import Ball

ROUND = 90.0                  # degrees either side of a portal's heading a ball may be going


@dataclass(frozen=True)
class Portal:
    """A ball that comes into it on level ``level`` (going within 90 degrees of ``heading``, if
    it has one) carries on from ``out`` on level ``to``, going as it was."""

    name: str
    level: str
    x: float
    y: float
    to: str
    out: tuple[float, float]
    radius: float = 0.03
    heading: float | None = None

    def has(self, ball: Ball) -> bool:
        near = math.hypot(ball.x - self.x, ball.y - self.y) < self.radius
        return near and ball.level == self.level and self._is_heading(ball)

    def send(self, ball: Ball) -> None:
        ball.level, (ball.x, ball.y) = self.to, self.out

    def _is_heading(self, ball: Ball) -> bool:
        if self.heading is None:
            return True
        going = math.degrees(math.atan2(ball.vy, ball.vx))
        return abs((going - self.heading + 180) % 360 - 180) < ROUND
