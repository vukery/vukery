"""examples/lanes: a bank of lanes with lane change, a ladder, and a switch group."""

from pathlib import Path

import pytest

from vukery.testing import GameRig, expect

GAME = Path(__file__).parents[1]  # the game folder (the one with config/ and modes/)


@pytest.fixture
def game(game):   # vukery's own `game`, with ball 1 under way
    game.start_game()
    return game


def describe_lanes():
    def it_lights_a_lane_when_the_ball_rolls_through(game):
        game.switch("s_lane_b")
        expect(game.player.lanes).to_equal(".x.")
        expect(game.lights("l_lane_a")).to_be_off()
        expect(game.lights("l_lane_b")).to_be_on()      # lit by the bank, in white
        expect(game.lights("l_lane_c")).to_be_off()

    def it_scores_every_lane_through_the_banks_events(game):
        game.switch("s_lane_a")
        game.switch("s_lane_a")                    # already lit: still a hit
        expect(game.player.score).to_equal(200)
        expect(game.last_posted("lanes_hit")).to_equal(
            {"index": 0, "switch": "s_lane_a", "lit": False}
        )

    def it_moves_the_lit_lanes_with_the_flipper_buttons(game):
        game.switch("s_lane_a")
        game.switch("s_right_flipper")
        expect(game.player.lanes).to_equal(".x.")
        game.switch("s_left_flipper", times=2)     # wraps around
        expect(game.player.lanes).to_equal("..x")

    def it_completes_when_all_three_are_lit_then_starts_over(game):
        game.switch("s_lane_a")
        game.switch("s_lane_b")
        game.switch("s_lane_c")
        expect(game).to_have_posted("lanes_complete", times=1)
        expect(game.player.score).to_equal(3 * 100 + 5000)
        expect(game.player.lanes).to_equal("...")

    def it_keeps_each_players_lanes_for_their_next_ball(tmp_path):
        rig = GameRig(GAME)
        try:
            rig.start_game(players=2)
            rig.switch("s_lane_c")
            rig.drain()                            # player 2's turn
            expect(rig.player.number).to_equal(2)
            expect(rig.lights("l_lane_c")).to_be_off()   # player 2 hasn't lit it
            rig.drain()                            # player 1 again
            expect(rig.player.lanes).to_equal("..x")
            expect(rig.lights("l_lane_c")).to_be_on()
        finally:
            rig.stop()


def describe_bonus_x():
    def _complete_lanes(game):
        game.switch("s_lane_a", "s_lane_b", "s_lane_c")

    def it_goes_up_a_step_for_each_lanes_completed(game):
        _complete_lanes(game)
        expect(game.player.bonus_x).to_equal(1)
        expect(game.lights("l_2x")).to_have_color("orange")
        expect(game.lights("l_3x")).to_be_off()
        expect(game.last_posted("bonus_x_advanced")).to_equal({"step": 1, "left": 3})

    def it_stops_at_the_top(game):
        for _ in range(5):
            _complete_lanes(game)
        expect(game.player.bonus_x).to_equal(4)
        expect(game).to_have_posted("bonus_x_complete", times=1)


def describe_the_switch_group():
    def it_runs_a_handler_for_any_of_its_switches_told_which(game):
        game.switch("s_lane_c")
        expect(game.player.last_lane).to_equal(2)
        expect(game.player.lane_hits).to_equal(1)
