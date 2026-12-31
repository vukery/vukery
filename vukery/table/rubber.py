"""A slingshot's rubber, wrapped round its posts: the outline a ball hits, and its kicking
face. A slingshot that gives ``posts`` (their radius, in playfield widths) has its points at
the posts' middles, and its rubber goes round each post and straight between them; one that
doesn't is the outline its points make, corners and all.

The table is two widths long, so the work is done in widths, where a post stays round.
"""

import math

from vukery.table.design import Point, Polygon

STEP = math.radians(15)       # the rubber's outline turns this much a point, round a post

Spot = tuple[float, float]    # a place in widths


def outline(sling: Polygon) -> tuple[Point, ...]:
    """The rubber's outline: round each post, from the side before it to the side after."""
    if not sling.posts:
        return sling.points
    spots, way = _spots(sling.points)
    arcs = [_round(spots, index, sling.posts, way) for index in range(len(spots))]
    return tuple(_place(spot) for arc in arcs for spot in arc)


def face(sling: Polygon) -> tuple[Point, Point]:
    """The kicking face: from the first post to the last, on the rubber's outside."""
    if not sling.posts:
        return sling.points[0], sling.points[-1]
    spots, way = _spots(sling.points)
    nx, ny = _outward(spots[-1], spots[0], way)
    first, last = spots[0], spots[-1]
    out = sling.posts
    return _place((first[0] + nx * out, first[1] + ny * out)), _place(
        (last[0] + nx * out, last[1] + ny * out)
    )


def _round(spots: list[Spot], index: int, radius: float, way: int) -> list[Spot]:
    """Round the post at ``index``: from the side before it to the side after, outside."""
    before, post, after = spots[index - 1], spots[index], spots[(index + 1) % len(spots)]
    start = math.atan2(*reversed(_outward(before, post, way)))
    end = math.atan2(*reversed(_outward(post, after, way)))
    sweep = (end - start) % math.tau if way > 0 else -((start - end) % math.tau)
    steps = max(1, math.ceil(abs(sweep) / STEP))
    turns = (start + sweep * step / steps for step in range(steps + 1))
    return [(post[0] + radius * math.cos(a), post[1] + radius * math.sin(a)) for a in turns]


def _spots(points: tuple[Point, ...]) -> tuple[list[Spot], int]:
    """The points in widths, and which way round they go: 1 anticlockwise, -1 clockwise."""
    spots = [(x, y * 2) for x, y in points]
    twice = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(spots, spots[1:] + spots[:1]))
    return spots, 1 if twice > 0 else -1


def _outward(a: Spot, b: Spot, way: int) -> Spot:
    """The unit normal to the side from ``a`` to ``b``, pointing out of the shape."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy) or 1.0
    return dy / length * way, -dx / length * way


def _place(spot: Spot) -> Point:
    return spot[0], spot[1] / 2
