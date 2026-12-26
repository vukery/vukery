"""Extra balls: lit, then collected, so many a game, each player's own."""

import pytest

from tests.helpers import basic_machine
from vukery.testing import GameRig, expect

MODE = """
    from vukery import ExtraBall, Mode


    class Lanes(Mode):
        start_on = "ball_started"

        extra_ball = ExtraBall(lit_on="light_it", collected_by="s_target"{options})
"""


def _rig(tmp_path, options=""):
    files = {"modes/lanes/mode.py": MODE.format(options=options)}
    return GameRig(basic_machine(tmp_path, files=files))


@pytest.fixture
def game(tmp_path):
    rig = _rig(tmp_path)
    rig.start_game(players=2)
    yield rig
    rig.stop()


def _extra_ball(game):
    return game.mode("lanes").extra_ball


def describe_an_extra_ball():
    def it_is_collected_once_lit(game):
        game.switch("s_target")
        expect(game.game.player.extra_balls).to_equal(0)
        game.post("light_it")
        expect(_extra_ball(game).is_lit).to_be_true()
        expect(game).to_have_posted("extra_ball_extra_ball_lit")
        game.switch("s_target")
        expect(game.game.player.extra_balls).to_equal(1)
        expect(_extra_ball(game).is_lit).to_be_false()
        expect(game).to_have_posted("extra_ball_extra_ball_awarded")
        expect(game).to_have_posted("extra_ball_awarded")

    def it_is_one_a_game(game):
        game.post("light_it")
        game.switch("s_target")
        game.post("light_it")
        expect(_extra_ball(game).is_lit).to_be_false()
        expect(_extra_ball(game).award()).to_be_false()
        expect(game).to_have_posted("extra_ball_extra_ball_award_disabled")
        expect(game.game.player.extra_balls).to_equal(1)

    def it_stays_lit_for_its_player(game):
        game.post("light_it")
        game.drain()                                    # player 2's turn
        expect(_extra_ball(game).is_lit).to_be_false()
        game.drain()                                    # player 1's again
        expect(_extra_ball(game).is_lit).to_be_true()

    def it_can_be_awarded_without_being_lit(game):
        expect(_extra_ball(game).award()).to_be_true()
        expect(game.game.player.extra_balls).to_equal(1)
        expect(_extra_ball(game).awarded).to_equal(1)

    def it_keeps_its_count_in_player_variables(game):
        game.post("light_it")
        expect(game.game.player.get("extra_ball_lit")).to_equal(1)
        game.switch("s_target")
        expect(game.game.player.get("extra_ball_awarded")).to_equal(1)


def describe_max_per_game():
    def it_takes_any_number_with_0(tmp_path):
        rig = _rig(tmp_path, options=", max_per_game=0")
        try:
            rig.start_game()
            for _ in range(3):
                rig.post("light_it")
                rig.switch("s_target")
            expect(rig.game.player.extra_balls).to_equal(3)
        finally:
            rig.stop()

    def it_takes_more_than_one(tmp_path):
        rig = _rig(tmp_path, options=", max_per_game=2")
        try:
            rig.start_game()
            for _ in range(3):
                rig.mode("lanes").extra_ball.award()
            expect(rig.game.player.extra_balls).to_equal(2)
        finally:
            rig.stop()
