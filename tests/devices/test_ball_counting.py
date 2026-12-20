"""A machine never plays with more balls than it has, whatever its modes add up to."""

import pytest

from tests.helpers import basic_machine
from vukery.testing import GameRig, expect

MODE = """
    from vukery import BallHold, Mode, Multiball


    class Locks(Mode):
        start_on = "ball_starting"

        left = BallHold("bd_left", name="left")
        multiball = Multiball(balls=2, shoot_again=0, does_start_with_mode=False)
"""


@pytest.fixture
def game(tmp_path):
    def devices(config):
        config["switches"]["s_left"] = {"number": 60}
        config["coils"]["c_left"] = {"number": 20}
        config["ball_devices"]["bd_left"] = {
            "ball_switches": "s_left",
            "eject_coil": "c_left",
            "eject_timeouts": "1s",
        }

    files = {"modes/locks/mode.py": MODE}
    rig = GameRig(basic_machine(tmp_path, edit=devices, files=files))
    rig.start_game()
    rig.settle()
    yield rig
    rig.stop()


def _hold_one(game):
    game.switch("s_left", state="active")
    game.advance(1)
    expect(game.machine.ball_holds["left"].balls_held).to_equal(1)


def _waiting(game):
    return sum(len(device._requests) for device in game.machine.ball_devices.values())


def describe_a_multiball():
    def it_takes_a_held_ball_when_the_trough_has_none_left(game):
        _hold_one(game)
        trough = game.machine.trough()
        game.machine.playfield.add_ball(trough.available)
        game.advance(3)
        expect(trough.available).to_equal(0)

        game.mode("locks").multiball.start()
        game.advance(3)
        expect(game.machine.ball_holds["left"].balls_held).to_equal(0)
        expect(_waiting(game)).to_equal(0)

    def it_leaves_held_balls_alone_when_the_trough_has_enough(game):
        _hold_one(game)
        game.mode("locks").multiball.start()
        game.advance(1)
        expect(game.machine.ball_holds["left"].balls_held).to_equal(1)

    def it_is_over_with_the_ball_however_that_ended(game):
        multiball = game.mode("locks").multiball
        multiball.start()
        expect(multiball.balls_live_target).to_equal(2)
        game.machine.game.end_ball()          # a tilt, say: nothing drained
        game.advance(2)
        expect(multiball.balls_live_target).to_equal(0)


def describe_a_ball_that_never_came():
    def it_isnt_served_during_the_next_ball(game):
        game.machine.playfield.add_ball(game.machine.trough().available + 2)
        expect(_waiting(game)).to_equal(2)
        game.machine.game.end_ball()
        game.advance(2)
        expect(_waiting(game)).to_equal(1)    # the next ball's own: the rest are still out


def describe_held_balls_as_the_ball_ends():
    def it_stops_the_modes_before_it_waits_for_them(game):
        _hold_one(game)
        game.machine.game.end_ball()
        game.advance(1)
        expect(game).to_have_posted("mode_locks_stopped")
        expect(game).not_to_have_posted("ball_ended")


def describe_the_bonus():
    BONUS = """
        from vukery.modes import Bonus, Entry


        class LapsBonus(Bonus):
            entries = (Entry("bonus_laps", 1000),)
    """

    SHORT = """
        from vukery import Mode


        class Locks(Mode):
            start_on = "ball_starting"
    """

    def it_runs_once_the_balls_modes_have_stopped(tmp_path):
        def with_bonus(config):
            config["modes"] = ["bonus"]

        files = {"modes/locks/mode.py": SHORT, "modes/bonus/mode.py": BONUS}
        game = GameRig(basic_machine(tmp_path, edit=with_bonus, files=files))
        game.start_game()
        game.machine.game.end_ball()
        game.advance(0.1)
        expect(game).to_have_posted("bonus_start")
        expect(game.mode("bonus")).to_be_running()
        expect(game.mode("locks")).to_be_stopped()
        game.stop()
