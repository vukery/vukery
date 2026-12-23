"""The game loop: players, extra balls, and modes that only run in a game."""

import pytest

from tests.helpers import basic_machine
from vukery.testing import GameRig, expect


@pytest.fixture
def game(tmp_path):
    def edit(config):
        config["player_vars"] = {"lanes": {"initial_value": 2}, "bonus_x": {}, "nickname": "ACE"}

    rig = GameRig(basic_machine(tmp_path, edit=edit))
    yield rig
    rig.stop()


def describe_the_game():
    def it_logs_every_players_final_score(game, caplog):   # kept if the display goes black
        caplog.set_level("INFO")
        game.start_game(players=2)
        game.player.score = 12_340
        started = game.game.id
        game.game.end()
        game.advance(1)
        expect(caplog.text).to_contain(f"Game {started} over. player 1: 12,340, player 2: 0")

    def it_logs_the_games_start_with_its_id(game, caplog):
        caplog.set_level("INFO")
        game.start_game()
        expect(game.game.id).to_match(r"^\d{4}-\d\d-\d\d-\d{6}$")
        expect(caplog.text).to_contain(f"Game {game.game.id} started")

    def it_logs_each_player_added_and_whose_ball_it_is(game, caplog):
        caplog.set_level("INFO")
        game.start_game(players=2)
        game.drain()
        game.advance(1)

        expect(caplog.text).to_contain("Player 2 added")
        expect(caplog.text).to_contain("Player 1, ball 1")
        expect(caplog.text).to_contain("Player 2, ball 1")

    def it_says_when_a_ball_is_an_extra_ball(game, caplog):
        caplog.set_level("INFO")
        game.start_game()
        game.player.extra_balls = 1
        game.drain()
        game.advance(1)

        expect(caplog.text).to_contain("Player 1, ball 1 (extra ball)")

    def describe_the_start_button():
        def it_starts_a_game_as_its_let_go(game):
            game.switch("s_start", state="active")
            expect(game.game).to_be_none()

            game.switch("s_start", state="inactive")
            expect(game.game).not_to_be_none()

        def it_adds_a_player_as_its_let_go(game):
            game.start_game()

            game.switch("s_start", state="active")
            expect(len(game.game.players)).to_equal(1)

            game.switch("s_start", state="inactive")
            game.advance(1)
            expect(len(game.game.players)).to_equal(2)

        def it_adds_no_player_for_the_press_that_started_the_game(game):
            game.switch("s_start", state="active")
            game.switch("s_start", state="inactive")
            game.advance(1)
            expect(len(game.game.players)).to_equal(1)

    def describe_the_ball():
        def it_is_in_play_from_its_start_until_it_ends(game):
            seen = []

            def ending(**_):
                seen.append((game.game.is_ball_ending, game.game.is_ball_in_play))

            game.machine.events.add_handler("ball_will_end", ending)
            game.start_game()
            expect(game.game.is_ball_in_play).to_be_true()
            expect(game.game.is_ball_ending).to_be_false()

            game.drain()
            expect(seen).to_equal([(True, False)])            # a handler of ball_will_end knows
            expect(game.game.is_ball_ending).to_be_false()     # ball 2 is under way
            expect(game.game.is_ball_in_play).to_be_true()

        def it_keeps_the_game_until_its_modes_have_stopped(game):
            game.machine.modes["base"].will_stop_on_ball_end = False    # it lasts the game
            game.start_game()
            had_game = []
            game.machine.events.add_handler(
                "mode_base_stopped",
                lambda **_: had_game.append(game.machine.game is not None),
            )

            game.play_out()

            expect(had_game).to_equal([True])           # what hears it stop still has the game
            expect(game.game).to_be_none()

        def it_is_ending_once_the_game_is_abandoned(game):
            game.start_game()
            game.game.abandon()
            expect(game.game.is_ball_in_play).to_be_false()

    def describe_player_variables():
        # MPF: player_vars: initial_value:
        def it_starts_each_player_with_the_configured_values(game):
            game.start_game()
            expect((game.player.lanes, game.player.bonus_x, game.player.nickname)).to_equal(
                (2, 0, "ACE")
            )

    def describe_extra_balls():
        def it_plays_an_extra_ball_before_the_next_ball(game):
            game.start_game()
            game.player.extra_balls = 1
            game.drain()
            expect(game.player.ball).to_equal(1)            # the same ball again
            expect(game).to_have_posted("ball_started", times=2)
            game.drain()
            expect(game.player.ball).to_equal(2)

        def it_tells_modes_which_ball_is_an_extra_ball(game):
            game.start_game()
            game.player.extra_balls = 1
            game.drain()
            started = [kwargs for event, kwargs in game.posted if event == "ball_started"]
            expect([s["is_extra_ball"] for s in started]).to_equal([False, True])

    def describe_game_modes():
        def it_doesnt_start_a_game_mode_without_a_game(game):
            game.mode("frenzy").start()
            game.advance()
            expect(game.mode("frenzy")).to_be_stopped()

        def it_ignores_a_second_start_and_stop(game):
            game.start_game()
            game.mode("frenzy").start()
            game.mode("frenzy").start()
            game.advance()
            expect(game.times_posted("mode_frenzy_started")).to_equal(1)
            game.mode("frenzy").stop()
            game.mode("frenzy").stop()
            game.advance()
            expect(game.times_posted("mode_frenzy_stopped")).to_equal(1)
