"""What specs are given: the ``game`` fixture, and the actions and matchers games use most."""

import subprocess
import sys

import pytest

from tests.helpers import EXAMPLES, basic_machine
from vukery.core.errors import ConfigError
from vukery.pytest_plugin import game_folder
from vukery.testing import GameRig, expect


@pytest.fixture
def game(tmp_path):
    rig = GameRig(basic_machine(tmp_path, example="display"))
    yield rig
    rig.stop()


def _fails(check, message):
    with pytest.raises(AssertionError, match=message):
        check()


def describe_the_game_fixture():
    def it_gives_every_spec_of_a_machine_its_game(tmp_path):
        spec = """
            from vukery.testing import expect

            def it_plays(game):
                game.start_game()
                expect(game.player.ball).to_equal(1)
        """
        files = {
            "tests/test_basic.py": spec,
            "pytest.ini": "[pytest]\npython_functions = it_*\n",
        }
        folder = basic_machine(tmp_path, files=files)

        run = subprocess.run(
            [sys.executable, "-m", "vukery.cli", "you", "--no-cov", "-q"],
            cwd=folder,
            capture_output=True,
            text=True,
            check=False,
        )
        expect(run.stdout).to_contain("1 passed")

    def it_finds_the_machine_from_the_spec(tmp_path):
        folder = basic_machine(tmp_path)

        expect(game_folder(folder / "tests" / "deeper" / "test_x.py")).to_equal(folder)
        with pytest.raises(LookupError, match="isn't in a machine folder"):
            game_folder(tmp_path / "test_x.py")


def describe_actions():
    def it_drains_past_the_ball_saves(tmp_path):
        mode = """
            from vukery import BallSave, Mode

            class Base(Mode):
                start_on = "ball_started"
                save = BallSave(active_time=30)
        """
        game = GameRig(basic_machine(tmp_path, files={"modes/base/mode.py": mode}))
        game.start_game()

        game.drain()
        expect(game.player.ball).to_equal(1)
        game.drain(is_saved=False)
        expect(game.player.ball).to_equal(2)
        game.stop()

    def it_plunges_the_ball_thats_waiting():
        game = GameRig(EXAMPLES / "reference")
        game.start_game()

        game.plunge()
        _fails(game.plunge, "no ball in a plunger lane")
        game.stop()

    def it_says_when_theres_no_ball_to_plunge(game):
        _fails(game.plunge, "no ball in a plunger lane")

    def it_waits_for_something_to_happen(game):
        clock = game.machine.clock
        began = clock.now()
        clock.call_later(3, game.post, "frenzy")

        game.wait_for(lambda: game.times_posted("frenzy") > 0)

        expect(clock.now() - began).to_be_close_to(3, within=0.1)

    def it_says_when_it_never_happens(game):
        _fails(lambda: game.wait_for(lambda: False, most=2), "didn't happen in 2 seconds")

    def it_plays_out_the_rest_of_a_game_signing_a_high_score():
        game = GameRig(EXAMPLES / "reference")
        game.start_game()
        game.player.score = 99_000_000

        game.play_out()

        expect(game.game).to_be_none()
        expect(game.mode("final_scores")).to_be_running()
        expect(game.machine.modes["high_score"].entries()[0].name).to_equal("AAA")
        game.stop()

    def it_sends_a_ball_left_in_a_device_at_power_on_on_its_way():
        game = GameRig(EXAMPLES / "reference")
        game.at_power_on("s_lock1", empty=("s_trough3",))

        game.advance(3)

        expect(game.coils("c_lock")).to_have_pulsed(times=1)
        game.stop()


def describe_matchers():
    def it_tells_a_flashing_light_from_a_steady_one(tmp_path):
        game = GameRig(basic_machine(tmp_path, example="lanes"))
        game.start_game()
        from vukery.shows import flash

        game.mode("base").play_show(flash("l_lane_a"), priority=50)
        game.mode("base").light("l_lane_b", "red")

        expect(game).to_be_flashing("l_lane_a")
        expect(game).not_to_be_flashing("l_lane_b", within=1)
        _fails(lambda: expect(game).to_be_flashing("l_lane_b"), "to be flashing")
        _fails(lambda: expect(game).not_to_be_flashing("l_lane_a"), "not to be flashing")
        game.stop()

    def it_counts_a_coils_pulses(game):
        coil = next(iter(game.machine.coils.values()))
        before = coil.pulses

        _fails(lambda: expect(coil).to_have_pulsed(times=before + 1), "time")
        coil.pulse()
        expect(game.coils(coil.name)).to_have_pulsed()
        expect(game.coils(coil.name)).to_have_pulsed(times=before + 1)
        _fails(lambda: expect(coil).not_to_have_pulsed(), "not to have been pulsed")
        with pytest.raises(ConfigError, match="no coil named 'c_nope'"):
            game.coils("c_nope")
        with pytest.raises(TypeError, match="expected a coil"):
            expect("c_nope").to_have_pulsed()

    def it_knows_which_sounds_are_still_going(game):
        attract = game.mode("attract")

        attract.play_sound("target_hit", loops=-1)
        game.advance(5)
        expect(game).to_be_playing("target_hit")
        _fails(lambda: expect(game).not_to_be_playing("target_hit"), "not to be playing")
        attract.stop_sound("target_hit")
        expect(game).not_to_be_playing("target_hit")
        _fails(lambda: expect(game).to_be_playing("target_hit"), "to be playing")


def describe_helpers_explaining_a_mistake():
    @pytest.mark.parametrize(
        ("check", "says"),
        [
            (lambda: expect("base").to_be_running(), "expected a mode"),
            (lambda: expect("l_frenzy").to_be_on(), "expected a light"),
            (lambda: expect("c_flipper").to_have_pulsed(), "expected a coil"),
            (lambda: expect("s_target").to_be_active(), "expected a switch"),
            (lambda: expect("display1").to_show("1"), "expected a segment display"),
            (lambda: expect("port").to_have_written(b"x"), "expected a serial port"),
            (lambda: expect("game").to_have_posted("ball_started"), "expected the game rig"),
        ],
    )
    def it_says_what_a_matcher_needed(check, says):
        with pytest.raises(TypeError, match=says):
            check()

    def it_explains_a_name_that_isnt_there(game):
        with pytest.raises(ConfigError, match="no light named 'l_nope'"):
            game.lights("l_nope")
        with pytest.raises(ConfigError, match="no segment display named 'nope'"):
            game.segment_displays("nope")

    def it_explains_a_player_before_a_game(game):
        with pytest.raises(AssertionError, match="No game is running"):
            game.player  # noqa: B018

    def it_explains_an_event_never_posted(game):
        with pytest.raises(AssertionError, match="'never' hasn't been posted"):
            game.last_posted("never")

    def it_explains_a_game_without_a_start_button_or_trough(tmp_path):
        def bare(config):
            config["switches"]["s_start"]["tags"] = ""
            del config["ball_devices"]

        rig = GameRig(basic_machine(tmp_path, bare))
        try:
            with pytest.raises(ConfigError, match="No switch is tagged start"):
                rig.start_game()
            with pytest.raises(ConfigError, match="no trough to drain into"):
                rig.drain()
        finally:
            rig.stop()

    def it_knows_no_sounds_played_without_displays(tmp_path):
        rig = GameRig(basic_machine(tmp_path))
        try:
            expect(rig).not_to_have_played("anything")
            expect(rig).not_to_be_playing("anything")
            with pytest.raises(ConfigError, match="This game has no displays"):
                rig.scene()
        finally:
            rig.stop()
