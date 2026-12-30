"""The playfield's events, as MPF's: ``playfield_active`` once a switch shows a ball is loose on
it, and ``unexpected_ball_on_playfield`` if none was on its way."""

import pytest

from tests.helpers import basic_machine
from vukery.testing import GameRig, expect


@pytest.fixture
def machine(tmp_path):
    def target(config):
        config["switches"]["s_target"] = {"number": 70, "tags": "playfield_active"}

    rig = GameRig(basic_machine(tmp_path, edit=target))
    yield rig
    rig.stop()


def describe_playfield_active():
    def it_is_posted_when_a_switch_shows_the_served_ball_arrived(machine):
        machine.start_game()
        machine.switch("s_target")
        machine.switch("s_target")

        expect(machine.times_posted("playfield_active")).to_equal(1)
        expect(machine.times_posted("unexpected_ball_on_playfield")).to_equal(0)

    def it_says_a_ball_nobody_served_is_unexpected(machine):
        machine.switch("s_target")

        expect(machine.times_posted("playfield_active")).to_equal(1)
        expect(machine.times_posted("unexpected_ball_on_playfield")).to_equal(1)
