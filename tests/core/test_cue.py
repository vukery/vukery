"""Cues: the steps that get the machine to where a mode starts (vuk me's mode list, game.cue)."""

import pytest

from tests.helpers import basic_machine
from vukery.core.cue import Cue, elevated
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

HELD = """
from vukery import Mode


class Held(Mode):
    start_on = "held_lit"

    def cue(self, cue):
        cue.start_game()
        cue.switch("s_target", state="active")    # and left down
        cue.wait(1)
        cue.start("held")
"""

LANES = """
from vukery import Mode


class Lanes(Mode):
    start_on = "ball_started"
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
    rig = _rig(tmp_path, hurry=HURRY, encore=LAYERED, nowhere=NOWHERE, lanes=LANES, held=HELD)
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

    def it_holds_a_switch_waits_and_starts_a_mode_itself(game):
        game.cue("held")
        expect(game.mode("held")).to_be_running()
        expect(game.switches("s_target")).to_be_active()

    def it_finishes_even_when_the_mode_doesnt_start(game):
        game.cue("nowhere")                             # logged: its cue may need more
        expect(game.mode("nowhere")).to_be_stopped()


def describe_the_default_cue():
    def it_starts_a_game_for_a_mode_that_comes_with_the_ball(game):
        game.cue("lanes")
        expect(game.game).not_to_be_none()
        expect(game.mode("lanes")).to_be_running()

    def it_wont_start_an_elevated_mode_by_itself(game):
        game.cue("hurry")                               # logged: hurry needs a cue
        expect(game.game).to_be_none()
        expect(game.mode("hurry")).to_be_stopped()

    def it_shoots_the_ball_from_a_plunger_lane(tmp_path):
        rig = _rig(tmp_path, example="reference", lanes=LANES)
        try:
            rig.cue("lanes")
            expect(rig.mode("lanes")).to_be_running()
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

    def it_names_a_mode_to_start_that_doesnt_exist(game):
        with pytest.raises(ConfigError, match="no mode named frenz"):
            Cue(game.machine).start("frenz")

    def it_takes_only_active_or_inactive(game):
        with pytest.raises(ValueError, match="state must be 'active' or 'inactive'"):
            Cue(game.machine).switch("s_target", state="down")

    def it_explains_a_machine_without_a_start_button(tmp_path):
        def bare(config):
            config["switches"]["s_start"]["tags"] = ""

        rig = GameRig(basic_machine(tmp_path, bare))
        try:
            with pytest.raises(ConfigError, match="no switch is tagged start"):
                Cue(rig.machine).start_game_now(1)
        finally:
            rig.stop()

    def it_names_a_switch_that_doesnt_exist(game):
        with pytest.raises(ConfigError, match="s_nope"):
            Cue(game.machine).switch("s_nope")


def describe_elevated_modes():
    def it_is_a_mode_that_starts_on_the_games_own_events():
        starts = {"base": ["ball_started"], "frenzy": ["frenzy_lit"]}
        expect(elevated(starts)).to_equal({"frenzy"})

    def it_follows_modes_that_start_with_another():
        starts = {
            "pit": ["ball_starting"],
            "skill_shots": ["mode_pit_started"],
            "grooveline": ["mode_green_flag_started"],
            "green_flag": ["green_flag"],
        }
        expect(elevated(starts)).to_equal({"green_flag", "grooveline"})

    def it_follows_tags():
        starts = {"pit": ["ball_starting"], "radio": ["mode_racing_started"]}
        expect(elevated(starts, {"pit": ["racing"]})).to_equal(set())

    def it_counts_a_mode_started_by_code():
        expect(elevated({"door": []})).to_equal({"door"})

    def it_counts_the_end_of_a_ball_or_a_game():
        expect(elevated({"bonus": ["ball_ending"], "match": ["game_ending"]})).to_equal(
            {"bonus", "match"}
        )

    def it_knows_a_running_machines(game):
        expect(game.machine.modes.is_elevated("frenzy")).to_equal(True)
        expect(game.machine.modes.is_elevated("base")).to_equal(False)
