"""Cues: the steps that get the machine to where a mode starts (vuk me's mode list, game.cue)."""

import pytest

from tests.helpers import basic_machine
from vukery.core.cue import Cue
from vukery.core.errors import ConfigError
from vukery.testing import GameRig, expect

HURRY = """
from vukery import Mode


class Hurry(Mode):
    start_on = "hurry_lit"
"""

LAYERED = """
from vukery import Mode


class Encore(Mode):
    start_on = "encore_lit"
    player_vars = {"encores": 0}

    def cue(self, cue):
        cue.mode("frenzy")              # Frenzy's cue first
        cue.player(encores=2)
        cue.post("encore_lit")
"""

NOWHERE = """
from vukery import Mode


class Nowhere(Mode):
    start_on = "never"

    def cue(self, cue):
        cue.start_game()
"""


def _rig(tmp_path, example="basic", **files):
    machine = basic_machine(
        tmp_path,
        example=example,
        files={f"modes/{name}/mode.py": text for name, text in files.items()},
    )
    return GameRig(machine)


@pytest.fixture
def game(tmp_path):
    rig = _rig(tmp_path, hurry=HURRY, encore=LAYERED, nowhere=NOWHERE)
    yield rig
    rig.stop()


def describe_a_modes_own_cue():
    def it_gets_there_the_way_a_player_would(game):
        game.cue("frenzy")
        expect(game.mode("frenzy")).to_be_running()
        expect(game.player.score).to_equal(3000)

    def it_can_start_from_another_modes_cue(game):
        game.cue("encore")
        expect(game.mode("frenzy")).to_be_running()
        expect(game.mode("encore")).to_be_running()
        expect(game.player.encores).to_equal(2)

    def it_skips_a_mode_thats_already_running(game):
        game.cue("frenzy")
        game.cue("encore")
        expect(game.player.score).to_equal(3000)        # Frenzy's three targets, once

    def it_keeps_the_game_thats_on(game):
        game.start_game()
        game.switch("s_left_sling")
        game.cue("frenzy")
        expect(game.player.score).to_equal(10 + 3000)

    def it_finishes_even_when_the_mode_doesnt_start(game):
        game.cue("nowhere")                             # logged: its cue may need more
        expect(game.mode("nowhere")).to_be_stopped()


def describe_the_default_cue():
    def it_starts_a_game_and_then_the_mode(game):
        game.cue("hurry")
        expect(game.game).not_to_be_none()
        expect(game.mode("hurry")).to_be_running()

    def it_shoots_the_ball_from_a_plunger_lane(tmp_path):
        rig = _rig(tmp_path, example="reference", hurry=HURRY)
        try:
            rig.cue("hurry")
            expect(rig.mode("hurry")).to_be_running()
            expect(rig.switches("s_plunger")).to_be_inactive()
        finally:
            rig.stop()

    def it_starts_a_mode_outside_games_without_one(game):
        game.cue("maintenance")
        expect(game.game).to_be_none()
        expect(game.mode("maintenance")).to_be_running()


def describe_what_it_refuses():
    def it_names_a_mode_that_doesnt_exist(game):
        with pytest.raises(ConfigError, match="no mode named frenz"):
            Cue(game.machine).mode("frenz")

    def it_names_a_switch_that_doesnt_exist(game):
        with pytest.raises(ConfigError, match="s_nope"):
            Cue(game.machine).switch("s_nope")
