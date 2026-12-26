"""Levels and the portals between them: a ball up a ramp, back down it, and off its end."""

import pytest

from tests.table.drawn import field
from vukery.core.errors import ConfigError
from vukery.table import config
from vukery.table.parts import parts
from vukery.table.portal import Portal
from vukery.table.table import Level, Table
from vukery.testing import expect

# the ramp: a lane up the middle, from y 0.8 to 1.8, walled off everywhere else
RAMP = field((0.0, 0.0, 0.42, 2.0), (0.58, 0.0, 1.0, 2.0), (0.42, 0.0, 0.58, 0.75),
             (0.42, 1.85, 0.58, 2.0))
UP = Portal("ramp_up", "playfield", 0.5, 0.85, to="ramp", out=(0.5, 0.85), heading=90)
DOWN = Portal("ramp_down", "ramp", 0.5, 0.82, to="playfield", out=(0.5, 0.8), heading=270)
OFF = Portal("ramp_off", "ramp", 0.5, 1.75, to="playfield", out=(0.2, 1.0))


def _table():
    levels = {"playfield": Level(field()), "ramp": Level(RAMP)}
    return Table(levels, portals=[UP, DOWN, OFF])


def describe_portals():
    def it_takes_a_ball_going_its_way_up_onto_the_ramp():
        played = _table()
        ball = played.add(0.5, 0.6)
        ball.vy = 3.0
        played.step(0.15)
        expect(ball.level).to_equal("ramp")

    def it_lets_a_ball_going_the_other_way_by():
        played = _table()
        ball = played.add(0.5, 1.0)
        ball.vy = -1.0
        played.step(0.3)
        expect(ball.level).to_equal("playfield")
        expect(ball.y).to_be_less_than(0.8)

    def it_brings_a_ball_that_doesnt_make_it_back_down():
        played = _table()
        ball = played.add(0.5, 0.6)
        ball.vy = 2.0
        played.step(3.0)
        expect(ball.level).to_equal("playfield")
        expect(ball.y).to_be_less_than(0.8)

    def it_sends_a_ball_off_the_ramps_end_where_it_says():
        played = _table()
        ball = played.add(0.5, 0.6)
        ball.vy = 5.0
        played.step(0.35)
        expect((ball.level, round(ball.x, 1))).to_equal(("playfield", 0.2))


def describe_a_portals_settings():
    def it_reads_a_portal_from_the_section():
        section = {"portals": {"ramp_up": {"at": [0.5, 0.4], "to": "ramp", "heading": 90}}}
        portal = parts(section, {}, {}, 2.0).portals[0]
        expect((portal.level, portal.y, portal.out, portal.heading)).to_equal(
            ("playfield", 0.8, (0.5, 0.8), 90.0),
        )

    def it_needs_a_level_there_is():
        section = {"levels": {"playfield": {}}, "portals": {"up": {"at": [0.5, 0.4], "to": "ramp"}}}
        with pytest.raises(ConfigError, match="no level 'ramp'"):
            config.check(section)

    def it_needs_where_it_is():
        section = {"levels": {"playfield": {}, "ramp": {}}, "portals": {"up": {"to": "ramp"}}}
        with pytest.raises(ConfigError, match="needs at"):
            config.check(section)
