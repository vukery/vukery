"""A ball on the table, and how it bounces off what it meets."""

import math
from dataclasses import dataclass

from vukery.table.config import PLAYFIELD

RADIUS = 0.022                # widths: a little under a 1 1/16 inch ball on a 45 inch long
                              # playfield, the table's two widths (0.0236), which looks too big
FASTEST = 10.0                # widths a second: no ball goes faster, whatever hits it
STILL = 0.02                  # widths a second into a wall: slower, and it stops bouncing


@dataclass
class Ball:
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0
    level: str = PLAYFIELD
    held_at: tuple[float, float] | None = None   # where the mouse has it, while it does
    against: tuple[float, float] | None = None   # the way off the wall it's touching, if it is
    touching: str | None = None   # the switch of the painted wall it's against, if it is
    over: str | None = None       # and of the painted rollover it's over

    @property
    def is_held(self) -> bool:
        return self.held_at is not None

    def speed(self) -> float:
        return math.hypot(self.vx, self.vy)

    def move(self, seconds: float) -> None:
        """On, at its speed, never faster than ``FASTEST``; a held ball stays where it's held."""
        if self.held_at is not None:
            self.x, self.y = self.held_at
            return

        if (speed := self.speed()) > FASTEST:
            self.vx, self.vy = self.vx * FASTEST / speed, self.vy * FASTEST / speed
        self.x += self.vx * seconds
        self.y += self.vy * seconds

    def drag(self, x: float, y: float, seconds: float) -> None:
        """Held, and moved to (x, y) over ``seconds``: its speed is the mouse's, evened out, for
        when it's let go."""
        last = self.held_at or (self.x, self.y)
        self.held_at = (x, y)
        if seconds > 0:
            self.vx = (self.vx + (x - last[0]) / seconds) / 2
            self.vy = (self.vy + (y - last[1]) / seconds) / 2

    def let_go(self) -> None:
        """Off, at the speed it was dragged."""
        self.held_at = None

    def push(self, normal: tuple[float, float], depth: float) -> None:
        """Out of what it went into, by ``depth``, along ``normal``."""
        self.x += normal[0] * depth
        self.y += normal[1] * depth


def off_line(ball: Ball, a: tuple[float, float], b: tuple[float, float],
             face: tuple[float, float]) -> tuple[tuple[float, float], float]:
    """The way from the nearest point of the line from ``a`` to ``b`` to the ball, and how far
    that is; ``face`` the way, for a ball right on it."""
    ex, ey = b[0] - a[0], b[1] - a[1]
    share = max(0.0, min(1.0, ((ball.x - a[0]) * ex + (ball.y - a[1]) * ey) / (ex * ex + ey * ey
                                                                             or 1.0)))
    dx, dy = ball.x - (a[0] + share * ex), ball.y - (a[1] + share * ey)
    apart = math.hypot(dx, dy)
    return ((dx / apart, dy / apart), apart) if apart else (face, 0.0)


def bounce(ball: Ball, normal: tuple[float, float], bounciness: float,
           moving: tuple[float, float] = (0.0, 0.0)) -> None:
    """Off a surface facing ``normal``, going at ``moving`` itself (a flipper's): what it had
    into the surface comes back out, times ``bounciness``, plus the surface's speed."""
    nx, ny = normal
    rx, ry = ball.vx - moving[0], ball.vy - moving[1]
    into = rx * nx + ry * ny
    if into >= 0:
        return

    back = (1 + (bounciness if -into > STILL else 0.0)) * into
    ball.vx, ball.vy = rx - back * nx + moving[0], ry - back * ny + moving[1]


def collide(a: Ball, b: Ball, bounciness: float) -> None:
    """Two balls that touch: pushed apart, and what each had toward the other traded."""
    dx, dy = b.x - a.x, b.y - a.y
    apart = math.hypot(dx, dy)
    if apart >= 2 * RADIUS or apart == 0 or a.level != b.level:
        return

    normal = (dx / apart, dy / apart)
    _part(a, b, normal, (2 * RADIUS - apart) / 2)
    closing = (a.vx - b.vx) * normal[0] + (a.vy - b.vy) * normal[1]
    if closing > 0:
        _trade(a, b, normal, closing * (1 + bounciness) / 2)


def _part(a: Ball, b: Ball, normal: tuple[float, float], overlap: float) -> None:
    a.push((-normal[0], -normal[1]), overlap)
    b.push(normal, overlap)


def _trade(a: Ball, b: Ball, normal: tuple[float, float], share: float) -> None:
    a.vx -= share * normal[0]
    a.vy -= share * normal[1]
    b.vx += share * normal[0]
    b.vy += share * normal[1]
