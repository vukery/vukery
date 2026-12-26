"""Base: what a ball scores wherever it goes, and the top lanes.

Roll through all three top lanes for 10,000; the flipper buttons move the lit ones. The scope
scores 2,500 each time it catches the ball, and the star target 2,500 a hit.
"""

from vukery import Bank, Mode


class Base(Mode):
    start_on = "ball_started"

    scoring = {
        "slings": 10,
        "pops": 100,
        "s_spinner": 100,      # each spin
        "inlanes": 500,
        "outlanes": 1000,
        "s_saucer": 2500,
        "s_star": 2500,
        "lanes_hit": 1000,
        "lanes_complete": 10_000,
    }

    lanes = Bank(
        "lanes",
        "l_lanes",
        rotate_left_on="s_left_flipper",
        rotate_right_on="s_right_flipper",
    )
