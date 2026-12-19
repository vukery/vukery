"""A mode's sounds table: what a switch or an event sounds like, the highest running mode's."""

import shutil

import pytest

from tests.helpers import basic_machine
from vukery.testing import GameRig, expect

BASE = """
from vukery import Mode


class Base(Mode):
    priority = 100
    start_on = "ball_started"

    sounds = {
        "s_target": "target_hit",
        "sw_pops": "pop",
        "ramp_made": "ramp",
        "s_lane_a": lambda mode: "boing" if mode.player.ball == 1 else None,
        "lanes": "swoop",
    }
"""

CHASE = """
from vukery import Mode


class Chase(Mode):
    priority = 200
    start_on = "chase_on"
    stop_on = "chase_off"

    sounds = {
        "lanes": None,                 # quiet: a lane is any of them, whatever key's under it
        "s_target": "siren",
        "ramp_made": "siren",
    }
"""

SOUNDS = ("pop", "ramp", "boing", "swoop", "siren")


def edit(config):
    config["switches"].update({
        "s_pop": {"number": "20", "tags": "pops"},
        "s_lane_a": {"number": "21"},
        "s_lane_b": {"number": "22"},
    })
    config["switch_groups"] = {"lanes": ["s_lane_a", "s_lane_b", "s_pop"]}


@pytest.fixture
def game(tmp_path):
    files = {"modes/base/mode.py": BASE, "modes/chase/mode.py": CHASE}
    folder = basic_machine(tmp_path, edit, files=files, example="display")
    sounds = folder / "assets" / "sounds"
    for name in SOUNDS:
        shutil.copy(sounds / "target_hit.wav", sounds / f"{name}.wav")

    rig = GameRig(folder)
    rig.start_game()
    yield rig
    rig.stop()


def _played(game):
    return [message["sound"] for message in game.display.played]


def describe_a_sounds_table():
    def it_plays_a_switchs_sound(game):
        game.switch("s_target")
        expect(_played(game)).to_equal(["target_hit"])

    def it_plays_a_tags_sound(game):
        game.switch("s_pop")
        expect(_played(game)).to_equal(["pop"])           # its tag's, before its group's

    def it_plays_a_groups_sound(game):
        game.switch("s_lane_b")
        expect(_played(game)).to_equal(["swoop"])

    def it_plays_an_events_sound(game):
        game.post("ramp_made")
        expect(_played(game)).to_equal(["ramp"])

    def it_asks_a_function_which(game):
        game.switch("s_lane_a")
        game.drain()

        game.switch("s_lane_a")

        expect(_played(game)).to_equal(["boing"])         # nothing on ball 2

    def it_plays_nothing_once_the_mode_stops(game):
        game.machine.modes["base"].stop()
        game.advance(0.1)

        game.switch("s_target")
        game.post("ramp_made")

        expect(_played(game)).to_equal([])

    def describe_under_a_higher_mode():
        def it_plays_the_higher_ones_instead(game):
            game.post("chase_on")
            game.advance(0.1)

            game.switch("s_target")
            game.post("ramp_made")

            expect(_played(game)).to_equal(["siren", "siren"])

        def it_keeps_quiet_with_none_whatever_key_its_under(game):
            game.post("chase_on")
            game.advance(0.1)

            game.switch("s_lane_a")
            game.switch("s_pop")         # base has it by tag, chase by group

            expect(_played(game)).to_equal([])

        def it_plays_the_lower_ones_again_once_its_stopped(game):
            game.post("chase_on")
            game.advance(0.1)
            game.post("chase_off")
            game.advance(0.1)

            game.switch("s_target")

            expect(_played(game)).to_equal(["target_hit"])
