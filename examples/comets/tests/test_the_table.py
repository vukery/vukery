"""Comet Chasers' table, played as vuk me plays it: balls on its maps, from the plunger, up the
observatory, into the meteors and the scope, and down the drain."""

from pathlib import Path

import pytest

from vukery.table.play import from_layout
from vukery.testing import GameRig, expect

GAME = Path(__file__).parents[1]
FRAME = 1 / 60


class Played:
    """The game, and its table played against it, a frame at a time."""

    def __init__(self):
        self.rig = GameRig(GAME, has_dashboard=True)
        self.play = from_layout(self.rig.dashboard.layout)
        self.active = []                # every switch the table made active, in order

    def on(self, seconds):
        for _ in range(round(seconds / FRAME)):
            self.play.update(self.rig.dashboard.devices)
            for message in self.play.step(FRAME):
                self.rig.machine.set_switch(message["name"], message["state"])
                if message["state"]:
                    self.active.append(message["name"])
            self.rig.advance(FRAME)

    def ball(self, x, y, vx=0.0, vy=0.0, level="playfield"):
        """A ball at (x, y): fractions of the playfield, as the dashboard's places are."""
        ball = self.play.table.add(x, y * self.play.setup.length, level)
        ball.vx, ball.vy = vx, vy
        self.play.table.leaving.discard(id(ball))
        return ball


@pytest.fixture
def played():
    played = Played()
    played.on(0.2)
    yield played
    played.rig.stop()


def describe_the_table():
    def it_shoots_a_ball_round_the_top_with_a_full_plunge(played):
        played.rig.start_game()
        played.on(1.5)
        expect(len(played.play.table.balls)).to_equal(1)

        played.play.plunge(1.0)
        played.on(2.0)
        top = {"s_lane_1", "s_lane_2", "s_lane_3", "s_pop_left", "s_pop_right", "s_pop_top"}
        expect(top & set(played.active)).not_to_equal(set())

    def it_takes_a_ramp_shot_up_over_the_top_and_out_on_the_right(played):
        ball = played.ball(0.16, 0.45, vy=4.0)
        played.on(0.6)
        expect(played.active).to_contain("s_ramp_made")
        for _ in range(60):             # down the far side, and off it
            if ball.level == "playfield":
                break
            played.on(FRAME)
        expect((ball.level, round(ball.x, 2))).to_equal(("playfield", 0.77))

    def it_brings_a_weak_ramp_shot_back_down(played):
        ball = played.ball(0.16, 0.45, vy=2.0)
        played.on(2.0)
        expect((ball.level, "s_ramp_made" in played.active)).to_equal(("playfield", False))

    def it_knocks_down_a_meteor(played):
        played.ball(0.65, 0.40, vy=2.0)
        played.on(0.3)
        expect(played.active).to_contain("s_meteor_2")

    def it_closes_a_top_lanes_rollover_for_a_ball_rolling_through(played):
        played.ball(0.45, 0.86, vy=-0.5)
        played.on(0.5)
        expect(played.active).to_contain("s_lane_2")
        expect(played.active).not_to_contain("s_lane_1")

    def it_keeps_a_ball_out_of_the_scope_while_its_shutter_is_shut(played):
        played.ball(0.45, 0.40, vy=1.2)
        played.on(1.0)
        expect(played.active).not_to_contain("s_saucer")

    def it_lets_a_ball_into_the_scope_while_its_shutter_is_open(played):
        played.rig.machine.coils["c_shutter"].enable()
        played.ball(0.45, 0.40, vy=1.2)
        played.on(1.0)
        expect(played.active).to_contain("s_saucer")

    def it_closes_the_star_for_a_ball_that_hits_it(played):
        played.ball(0.40, 0.51, vx=-1.5)
        played.on(0.4)
        expect(played.active).to_contain("s_star")

    def it_kicks_a_ball_off_a_pop_bumper_while_the_game_has_it_on(played):
        played.rig.start_game()
        played.on(1.5)
        played.ball(0.33, 0.78, vy=-1.0)
        played.on(0.5)
        expect(played.active).to_contain("s_pop_left")

    def it_turns_a_ball_off_the_arch_away_from_the_shooter_lane(played):
        ball = played.ball(0.95, 0.88, vy=-0.5)
        played.on(2.0)
        expect(ball.x).to_be_less_than(0.86)

    def it_lets_a_plunged_ball_up_through_the_gate(played):
        ball = played.ball(0.93, 0.70, vy=3.0)
        played.on(0.3)
        expect(ball.y / played.play.setup.length).to_be_greater_than(0.82)

    def it_catches_a_ball_in_the_scope_and_kicks_it_out(played):
        played.rig.start_game()
        played.on(1.5)
        played.play.plunge(1.0)
        played.on(1.0)
        played.ball(0.45, 0.50, vy=1.5)
        played.on(0.4)
        expect(played.active).to_contain("s_saucer")
        played.on(3.0)
        expect(played.rig.dashboard.devices["ball_devices"]["bd_saucer"][0]).to_equal(0)

    @pytest.mark.parametrize("x", [0.1, 0.25, 0.4, 0.55, 0.7, 0.82])
    def it_drains_a_ball_dropped_anywhere(played, x):
        played.ball(x, 0.6)
        played.on(25.0)
        expect(played.play.table.balls).to_equal([])


def describe_the_spinner():
    def _spins(vy, seconds):
        played = Played()
        played.on(0.2)
        played.ball(0.45, 0.51, vy=vy)        # over the shutter, under the blade
        played.on(seconds)
        played.rig.stop()
        return played.active.count("s_spinner")

    def it_spins_many_times_for_a_hard_shot_up_the_scope():
        expect(_spins(4.0, 2.0)).to_be_greater_than(10)

    def it_spins_once_for_a_soft_one():
        expect(_spins(0.8, 0.5)).to_equal(1)
