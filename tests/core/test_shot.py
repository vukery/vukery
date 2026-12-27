"""Shots: lit, then hit while they're lit, for a while or until they are."""

import pytest

from tests.helpers import basic_machine
from vukery.testing import GameRig, expect

MODE = """
    from vukery import Mode, Score, Shot
    from vukery.shows import flash


    class Hurry(Mode):
        start_on = "ball_started"
        scoring = {{"s_target": 100, "jackpot_hit": Score(5000)}}

        jackpot = Shot("s_target", lit_on="light_it"{options})
"""


def _rig(tmp_path, options=""):
    files = {"modes/hurry/mode.py": MODE.format(options=options)}
    return GameRig(basic_machine(tmp_path, files=files))


def _game(tmp_path, options="", players=1):
    rig = _rig(tmp_path, options)
    rig.start_game(players=players)
    return rig


@pytest.fixture
def game(tmp_path):
    rig = _game(tmp_path)
    yield rig
    rig.stop()


def _jackpot(game):
    return game.mode("hurry").jackpot


def describe_a_shot():
    def it_is_hit_only_while_lit(game):
        game.switch("s_target")
        expect(game).not_to_have_posted("jackpot_hit")
        unlit = game.player.score

        game.post("light_it")
        expect(game).to_have_posted("jackpot_lit")
        game.switch("s_target")
        expect(game).to_have_posted("jackpot_hit")
        expect(game.player.score - unlit).to_equal(unlit + 5000)    # the jackpot, on top
        expect(_jackpot(game).is_lit).to_be_false()

    def it_stays_lit_until_its_hit(game):
        game.post("light_it")
        game.advance(60)
        expect(_jackpot(game).is_lit).to_be_true()

    def it_goes_out_with_the_ball(game):
        game.post("light_it")
        game.drain()
        expect(_jackpot(game).is_lit).to_be_false()


def describe_its_options():
    def it_lasts_so_long_then_is_missed(tmp_path):
        game = _game(tmp_path, ", lasts=5")
        game.post("light_it")
        game.advance(5.1)
        expect(_jackpot(game).is_lit).to_be_false()
        expect(game).to_have_posted("jackpot_missed")
        game.stop()

    def it_is_missed_on_an_unlit_on_event(tmp_path):
        game = _game(tmp_path, ', unlit_on="too_late"')
        game.post("light_it")
        game.post("too_late")
        expect(game).to_have_posted("jackpot_missed")
        game.switch("s_target")
        expect(game).not_to_have_posted("jackpot_hit")
        game.stop()

    def it_plays_its_show_while_lit(tmp_path):
        game = _game(tmp_path, ', show=flash("l_frenzy", "ff0000")')
        game.post("light_it")
        game.advance(0.1)
        expect(game.lights("l_frenzy")).to_have_color((255, 0, 0))

        game.switch("s_target")
        game.advance(0.1)
        expect(game.lights("l_frenzy")).to_be_off()
        game.stop()

    def it_blocks_the_switchs_own_score(tmp_path):
        game = _game(tmp_path, ", will_block=True")
        game.post("light_it")
        game.switch("s_target")
        expect(game.player.score).to_equal(5000)        # not the 100 under it
        game.stop()

    def it_keeps_it_lit_for_its_player(tmp_path):
        game = _game(tmp_path, ", is_persistent=True", players=2)
        game.post("light_it")
        game.drain()                                    # player 2's turn
        expect(_jackpot(game).is_lit).to_be_false()

        game.drain()                                    # player 1's again
        expect(_jackpot(game).is_lit).to_be_true()
        expect(game.player.jackpot_lit).to_equal(1)
        game.stop()

    def it_stays_out_while_disabled(game):
        _jackpot(game).disable()
        game.post("light_it")
        expect(_jackpot(game).is_lit).to_be_false()

        _jackpot(game).enable()
        expect(_jackpot(game).light()).to_be_true()
