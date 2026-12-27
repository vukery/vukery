"""examples/comets: Comet Chasers' rules, played with switches."""

import pytest

from vukery.testing import expect


@pytest.fixture
def game(game):   # vukery's own `game`, with ball 1 under way
    game.start_game()
    game.plunge()
    return game


def _knock_down_the_meteors(game):
    game.switch("s_meteor_1", "s_meteor_2", "s_meteor_3", state="active")


def describe_base():
    def it_scores_what_a_ball_hits(game):
        game.switch("s_left_sling", "s_pop_top", "s_spinner", "s_left_inlane")
        expect(game.player.score).to_equal(10 + 100 + 100 + 500)

    def it_scores_the_star(game):
        game.switch("s_star")
        expect(game.player.score).to_equal(2500)

    def it_scores_all_three_lanes(game):
        game.switch("s_lane_1", "s_lane_2", "s_lane_3")
        expect(game.player.score).to_equal(3 * 1000 + 10_000)
        expect(game.player.lanes).to_equal("...")


def describe_meteors():
    def it_lights_a_meteor_while_its_down(game):
        game.switch("s_meteor_2", state="active")
        game.advance(1)
        expect(game.lights("l_meteor_2")).to_be_on()
        expect(game.lights("l_meteor_1")).to_be_off()

    def it_lights_the_comet_when_all_three_are_down(game):
        _knock_down_the_meteors(game)
        game.advance(1)
        expect(game.player.comet).to_equal("lit")
        expect(game.lights("l_comet")).to_have_color("orange")

    def it_opens_the_scopes_shutter_while_the_comets_lit(game):
        expect(game.coils("c_shutter").is_enabled).to_be_false()
        _knock_down_the_meteors(game)
        expect(game.coils("c_shutter").is_enabled).to_be_true()
        game.switch("s_saucer", state="active")              # caught: open till it's out
        expect(game.coils("c_shutter").is_enabled).to_be_true()
        game.switch("s_saucer", state="inactive")
        game.advance(1.5)
        expect(game.coils("c_shutter").is_enabled).to_be_false()

    def it_raises_the_meteors_a_second_later(game):
        _knock_down_the_meteors(game)
        game.advance(1.5)
        expect(game.coils("c_meteor_reset").pulses).to_equal(1)


def describe_comet_storm():
    def it_starts_when_the_scope_catches_the_ball_with_the_comet_lit(game):
        _knock_down_the_meteors(game)
        game.advance(1)
        game.switch("s_saucer", state="active")
        game.advance(1)
        expect(game.mode("comet_storm")).to_be_running()
        expect(game.player.comet).to_equal("storming")
        expect(game).to_be_flashing("l_comet")

    def it_doesnt_start_with_the_comet_unlit(game):
        game.switch("s_saucer", state="active")
        game.advance(1)
        expect(game.mode("comet_storm")).to_be_stopped()

    def it_makes_every_ramp_a_jackpot(game):
        game.cue("comet_storm")
        score = game.player.score
        game.switch("s_ramp_made")
        expect(game.player.score - score).to_equal(25_000 + 5000)

    def it_makes_the_star_a_jackpot_instead(game):
        game.cue("comet_storm")
        score = game.player.score
        game.switch("s_star")
        expect(game.player.score - score).to_equal(10_000)


def describe_the_comet():
    def _storm(game):
        _knock_down_the_meteors(game)
        game.advance(1)
        game.switch("s_saucer", state="active")
        game.advance(1)
        game.switch("s_saucer", state="inactive")               # kicked back out

    def it_goes_dark_when_the_storm_is_over(game):
        _storm(game)
        game.machine.modes["comet_storm"].stop()
        game.advance(1)
        expect(game.player.comet).to_equal("dark")
        expect(game.lights("l_comet")).to_be_off()

    def it_adds_a_ball_when_the_meteors_go_down_in_the_storm(game):
        _storm(game)
        game.switch("s_meteor_1", "s_meteor_2", "s_meteor_3", state="inactive")
        game.advance(2)                                          # the bank's back up
        _knock_down_the_meteors(game)
        game.advance(1)
        expect(game).to_have_posted("multiball_comet_storm_ball_added")
        expect(game.player.comet).to_equal("storming")         # still: it doesn't light again

    def it_starts_the_next_ball_dark_after_a_storm(game):
        _storm(game)
        game.plunge()                                            # the storm's second ball
        game.advance(11)                                         # its shoot again is over
        game.drain(2)
        game.advance(5)
        expect(game.player.ball).to_equal(2)
        expect(game.player.comet).to_equal("dark")


def describe_the_observatory():
    def it_lights_an_arrow_for_each_ramp(game):
        game.switch("s_ramp_made", times=2)
        expect(game.player.ramps).to_equal(2)
        expect(game.lights("l_ramp_2")).to_have_color("cyan")
        expect(game.lights("l_ramp_3")).to_be_off()

    def it_starts_super_spinner_on_the_ramp_after_all_three(game):
        game.switch("s_ramp_made", times=4)
        expect(game.mode("super_spinner")).to_be_running()
        expect(game.player.ramps).to_equal(0)


def describe_super_spinner():
    def it_scores_a_thousand_a_spin(game):
        game.cue("super_spinner")
        score = game.player.score
        game.switch("s_spinner", times=3)
        expect(game.player.score - score).to_equal(3000)

    def it_lasts_twenty_seconds(game):
        game.cue("super_spinner")
        game.advance(21)
        expect(game.mode("super_spinner")).to_be_stopped()
