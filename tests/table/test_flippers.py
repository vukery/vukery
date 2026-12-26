"""Flippers: swinging up and back, hitting the ball, and holding it."""

import math

from vukery.table.flipper import FALLS_IN, SWINGS_IN, Flipper, FlipperShape
from vukery.testing import expect

from .drawn import table

PIVOT = (0.3, 0.4)
LEFT = FlipperShape(PIVOT)
# the inlane guide, ending over the flipper just past its pivot: too low for a ball under it
INLANE = ((0.0, 0.47), (0.31, 0.47), (0.31, 0.8), (0.0, 0.8))


def _flipper(name="left", switch="s_flipper1", shape=LEFT):
    return Flipper(name, shape, switch)


def _on(flipper, along):
    """A point just above a flipper at rest, ``along`` its length (0 the pivot, 1 the tip)."""
    angle, (px, py) = math.radians(flipper.shape.rest), flipper.shape.pivot
    x, y = px + along * 0.15 * math.cos(angle), py + along * 0.15 * math.sin(angle)
    return x, y + 0.05


def _hit(along):
    flipper = _flipper()
    played = table(flippers=[flipper])
    ball = played.add(*_on(flipper, along))
    played.step(0.03)
    played.flip("s_flipper1", True)
    played.step(0.08)
    return ball


def describe_a_flipper():
    def it_swings_up_in_a_flippers_stroke():
        flipper = _flipper()
        played = table(flippers=[flipper])
        played.flip("s_flipper1", True)
        played.step(SWINGS_IN + 0.002)
        expect(math.degrees(flipper.angle)).to_be_close_to(30, 0.1)

    def it_swings_the_short_way_round_whatever_its_angles_say():
        # a right flipper, as F3 saves one: rest past -180, up not
        flipper = _flipper(shape=FlipperShape(PIVOT, rest=-150.4, up=139.0))
        passed = []
        for is_up in (True, False):
            flipper.is_up = is_up
            for _ in range(100):
                flipper.swing(0.001)
                rest = math.radians(flipper.shape.rest)
                passed.append(math.degrees(math.remainder(flipper.angle - rest, math.tau)))
        expect(round(min(passed), 1)).to_equal(-70.6)        # up: 70.6 degrees clockwise
        expect(round(max(passed), 1)).to_equal(0.0)          # and back: never the long way

    def it_falls_back_when_its_let_go():
        flipper = _flipper()
        played = table(flippers=[flipper])
        played.flip("s_flipper1", True)
        played.step(SWINGS_IN)
        played.flip("s_flipper1", False)
        played.step(FALLS_IN + 0.002)
        expect(math.degrees(flipper.angle)).to_be_close_to(-30, 0.1)

    def it_flips_every_flipper_on_its_switch():
        upper = _flipper("upper", shape=FlipperShape((0.7, 1.2), rest=210, up=150))
        flippers = [_flipper(), upper, _flipper("right", "s_flipper2")]
        played = table(flippers=flippers)
        played.flip("s_flipper1", True)
        played.step(0.05)
        expect([f.is_up for f in flippers]).to_equal([True, True, False])

    def it_sends_the_ball_up_the_table():
        expect(_hit(0.7).vy).to_be_greater_than(2.0)

    def it_hits_harder_with_its_tip_than_its_base():
        expect(_hit(0.85).speed()).to_be_greater_than(_hit(0.35).speed())

    def it_holds_the_ball_in_its_cradle_while_its_up():
        flipper = _flipper()
        played = table(INLANE, flippers=[flipper])
        played.flip("s_flipper1", True)
        played.step(0.1)
        ball = played.add(0.4, 0.6)
        played.step(3)

        expect(ball.speed()).to_be_less_than(0.02)
        expect(ball.x).to_be_less_than(PIVOT[0] + 0.06)
        expect(ball.x).to_be_greater_than(PIVOT[0])
        expect(ball.y).to_be_greater_than(PIVOT[1])

    def it_lets_the_ball_go_when_it_drops():
        flipper = _flipper()
        played = table(INLANE, flippers=[flipper])
        played.flip("s_flipper1", True)
        played.step(0.1)
        ball = played.add(0.4, 0.6)
        played.step(2)
        played.flip("s_flipper1", False)
        played.step(1)
        expect(ball.y).to_be_less_than(PIVOT[1])
