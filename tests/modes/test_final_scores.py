"""Final scores: as a game ends, its scores stay up before attract starts."""

import pytest

from tests.helpers import basic_machine
from vukery.modes import FinalScores
from vukery.testing import GameRig, expect


@pytest.fixture
def game(tmp_path):
    rig = GameRig(basic_machine(tmp_path))
    yield rig
    rig.stop()


def _game_over(game):
    game.start_game()
    game.play_out()                           # every ball home, as a real game ends


def describe_final_scores():
    def it_keeps_attract_off_the_scores_for_10_seconds(game):
        _game_over(game)
        expect(game.mode("final_scores")).to_be_running()
        expect(game.mode("attract")).to_be_stopped()

        game.advance(8)              # play_out returns a second or two past the game's end
        expect(game.mode("attract")).to_be_stopped()

        game.advance(2)
        expect(game.mode("final_scores")).to_be_stopped()
        expect(game.mode("attract")).to_be_running()
        expect(game).to_have_posted("final_scores_ended", times=1)

    def it_isnt_there_at_power_on(game):
        expect(game.mode("attract")).to_be_running()
        expect(game.mode("final_scores")).to_be_stopped()

    def it_starts_a_game_from_start_meanwhile(game):
        _game_over(game)

        game.switch("s_start", state="active")
        game.switch("s_start", state="inactive")
        game.advance(10)

        expect(game.game).not_to_be_none()
        expect(game.mode("final_scores")).to_be_stopped()
        expect(game.mode("attract")).to_be_stopped()            # nor once the 10 s are up
        expect(game).not_to_have_posted("final_scores_ended")

    def it_gives_way_to_maintenance_and_attract_comes_back_after(game):
        _game_over(game)

        game.post("service_mode_entered")
        game.advance(11)
        expect(game.mode("final_scores")).to_be_stopped()
        expect(game.mode("attract")).to_be_stopped()

        game.post("service_mode_exited")
        expect(game.mode("attract")).to_be_running()

    def it_keeps_them_up_for_as_long_as_a_game_says(tmp_path):
        files = {
            "modes/final_scores/mode.py": (
                "from vukery.modes import FinalScores\n\n\n"
                "class LongerScores(FinalScores):\n"
                "    scores_for = 30.0\n"
            ),
        }
        game = GameRig(basic_machine(tmp_path, files=files))
        _game_over(game)

        game.advance(28)
        expect(game.mode("attract")).to_be_stopped()

        game.advance(2)
        expect(game.mode("attract")).to_be_running()
        game.stop()

    def it_is_vukerys_own(game):
        expect(type(game.machine.modes["final_scores"]).built_in_class).to_be(FinalScores)


def describe_the_last_games_scores():  # MPF: the player<n>_score machine variables
    def it_keeps_each_players_score_in_a_machine_variable(game):
        game.start_game(players=2)
        game.game.players[0].score = 1200
        game.game.players[1].score = 3400
        game.play_out()
        variables = game.machine.variables
        expect(variables.get("player1_score")).to_equal(1200)
        expect(variables.get("player2_score")).to_equal(3400)
        expect(variables.get("player3_score")).to_be_none()

    def it_takes_away_those_of_players_past_the_last_game(game):
        game.start_game(players=2)
        game.play_out()
        game.advance(10)
        game.start_game()
        game.play_out()
        expect("player2_score" in game.machine.variables).to_be_false()
        expect("player1_score" in game.machine.variables).to_be_true()
