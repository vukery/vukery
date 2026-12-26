"""Skill shots: lit off the ball's launch, or a window before it, for a few seconds."""

from tests.helpers import basic_machine
from vukery.testing import GameRig, expect

MODE = """
    from vukery import Mode, Score, SkillShot


    class Skill(Mode):
        start_on = "ball_started"
        priority = 500
        scoring = {{"skill_shot_hit": 25000, "s_star": Score(10)}}

        skill_shot = SkillShot({hit_by!r}, lasts=5{options})
"""


def _game(tmp_path, hit_by="s_lane_1", options=""):
    files = {"modes/skill/mode.py": MODE.format(hit_by=hit_by, options=options)}
    game = GameRig(basic_machine(tmp_path, example="comets", files=files))
    game.start_game()
    game.settle()
    return game


def _shot(game):
    return game.mode("skill").skill_shot


def describe_a_skill_shot():
    def it_is_lit_by_the_balls_launch(tmp_path):
        game = _game(tmp_path)
        try:
            expect(_shot(game).is_lit).to_be_false()
            game.plunge()
            game.advance(1)
            expect(_shot(game).is_lit).to_be_true()
        finally:
            game.stop()

    def it_pays_for_its_shot_while_lit(tmp_path):
        game = _game(tmp_path)
        try:
            game.plunge()
            game.advance(1)
            game.switch("s_lane_1")
            expect(game).to_have_posted("skill_shot_hit", times=1)
            expect(_shot(game).is_lit).to_be_false()
        finally:
            game.stop()

    def it_is_missed_once_its_time_is_up(tmp_path):
        game = _game(tmp_path)
        try:
            game.plunge()
            game.advance(6)
            expect(game).to_have_posted("skill_shot_missed", times=1)
            game.switch("s_lane_1")
            expect(game).not_to_have_posted("skill_shot_hit")
        finally:
            game.stop()

    def it_is_only_for_the_launch(tmp_path):   # not a save's ball, or a multiball's
        game = _game(tmp_path)
        try:
            game.plunge()
            game.advance(6)
            game.machine.playfield.add_ball(player_controlled=True)
            game.advance(3)
            game.plunge()
            game.advance(1)
            expect(_shot(game).is_lit).to_be_false()
        finally:
            game.stop()

    def it_waits_for_a_launch_that_rolled_back(tmp_path):
        game = _game(tmp_path)
        try:
            game.plunge()
            game.advance(1)
            game.switch("s_plunger", state="active")       # it never made it out
            game.advance(0.5)
            expect(_shot(game).is_lit).to_be_false()
            game.plunge()
            game.advance(1)
            expect(_shot(game).is_lit).to_be_true()
        finally:
            game.stop()

    def it_can_block_its_switchs_other_points(tmp_path):
        game = _game(tmp_path, "s_star", ", will_block=True")    # base scores it too
        try:
            game.plunge()
            game.advance(1)
            before = game.player.score
            game.switch("s_star")
            expect(game.player.score - before).to_equal(25000)
        finally:
            game.stop()

    def it_stays_out_while_disabled(tmp_path):
        game = _game(tmp_path)
        try:
            _shot(game).disable()
            game.plunge()
            game.advance(1)
            expect(_shot(game).is_lit).to_be_false()
        finally:
            game.stop()



def describe_another_switch_first():
    def it_is_missed(tmp_path):
        game = _game(tmp_path)
        try:
            game.plunge()
            game.advance(1)
            game.switch("s_spinner")
            expect(game).to_have_posted("skill_shot_missed", times=1)
            game.switch("s_lane_1")
            expect(game).not_to_have_posted("skill_shot_hit")
        finally:
            game.stop()

    def it_can_allow_some(tmp_path):
        game = _game(tmp_path, options=", hits_before=1")
        try:
            game.plunge()
            game.advance(1)
            game.switch("s_spinner")
            game.switch("s_lane_1")
            expect(game).to_have_posted("skill_shot_hit", times=1)
        finally:
            game.stop()

    def it_is_missed_past_them(tmp_path):
        game = _game(tmp_path, options=", hits_before=1")
        try:
            game.plunge()
            game.advance(1)
            game.switch("s_spinner")
            game.switch("s_ramp_made")
            expect(game).to_have_posted("skill_shot_missed", times=1)
        finally:
            game.stop()

def describe_a_window_before_the_launch():
    def it_pays_for_a_plunge_while_its_open(tmp_path):
        game = _game(tmp_path, "ball_plunged", ', lit_on="go"')
        try:
            game.post("go")
            game.plunge()
            game.advance(1)
            expect(game).to_have_posted("skill_shot_hit", times=1)
        finally:
            game.stop()

    def it_isnt_lit_by_the_launch(tmp_path):
        game = _game(tmp_path, "ball_plunged", ', lit_on="go"')
        try:
            game.plunge()
            game.advance(1)
            expect(game).not_to_have_posted("skill_shot_hit")
        finally:
            game.stop()

    def it_doesnt_open_once_the_ball_is_launched(tmp_path):
        game = _game(tmp_path, "ball_plunged", ', lit_on="go"')
        try:
            game.plunge()
            game.advance(1)
            game.post("go")
            expect(_shot(game).is_lit).to_be_false()
        finally:
            game.stop()
