"""Lightning: forked bolts striking from the top, one after another, each flickering and fading.

Each bolt is a Line through a zigzag, drawn three times: wide and faint, then thinner, then a
thin white core, so it glows. A bolt is a scene of its lines, so it appears, flickers and fades
as one. The zigzags are made when the machine starts (a scene function runs once).
"""

import math
import random
from itertools import pairwise

from vukery.media.scenes import Line, Polygon, Scene, scene

GREEN = "96ff3c"
ASPECT = 800 / 480               # the display's width over its height, so the zigzag isn't squashed
STRIKES = (0.0, 0.12, 0.22)      # when each bolt strikes, in seconds


@scene
def lightning():
    picks = random.Random()
    bolts = [_bolt(picks, at) for at in STRIKES]

    return Scene(*bolts)


def _bolt(picks, strikes_at):
    """A bolt, its two branches, and the flash as it strikes."""
    top = (picks.uniform(0.15, 0.85) * ASPECT, 1.02)
    bottom = (top[0] + picks.uniform(-0.3, 0.3), picks.uniform(0.0, 0.35))
    main = _zigzag(picks, top, bottom, depth=7, spread=0.13)
    branches = [_branch(picks, main) for _ in range(2)]
    flash = Polygon((0, 0), (1, 0), (1, 1), (0, 1), color="d5ffb138")
    lines = [
        Line(*_on_screen(main), color=f"{GREEN}40", width=0.024),     # a quarter: the glow
        Line(*_on_screen(main), color=f"{GREEN}cc", width=0.009),
        Line(*_on_screen(main), color="ffffff", width=0.0032),        # the white-hot core
        *(Line(*_on_screen(branch), color=f"{GREEN}99", width=0.0055) for branch in branches),
        *(Line(*_on_screen(branch), color="ffffffcc", width=0.0018) for branch in branches),
    ]

    # on hard, a flicker, back on, then a fade: all of it, as one
    bolt = Scene(flash.appears(seconds=0.06), *lines)
    return bolt.appears(after=strikes_at, seconds=0.64, fade=0.55).blinks(every=0.04, times=1)


def _branch(picks, main):
    start = main[picks.randint(3, len(main) - 4)]
    end = (start[0] + picks.uniform(-0.28, 0.28), start[1] - picks.uniform(0.14, 0.3))
    return _zigzag(picks, start, end, depth=5, spread=0.055)


def _zigzag(picks, start, end, depth, spread):
    """A line from start to end, its middles pushed aside, less at each depth."""
    points = [start, end]
    for level in range(depth):
        pushed = [points[0]]
        for (x1, y1), (x2, y2) in pairwise(points):
            length = math.hypot(x2 - x1, y2 - y1) or 1.0
            aside = picks.uniform(-spread, spread) / 1.8**level
            # the middle, pushed square to the line
            middle_x = (x1 + x2) / 2 - (y2 - y1) / length * aside
            middle_y = (y1 + y2) / 2 + (x2 - x1) / length * aside
            pushed += [(middle_x, middle_y), (x2, y2)]
        points = pushed
    return points


def _on_screen(points):
    """Fractions of the scene: x back from the display's proportions."""
    return [(x / ASPECT, y) for x, y in points]
