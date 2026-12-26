"""A whole game, played with balls on a table, as vuk me plays it: the table built from what the
dashboard's told, fed the game's state, and its switch changes sent to the game."""

from pathlib import Path

import pytest

from vukery.table.play import from_layout
from vukery.testing import GameRig, expect

EXAMPLES = Path(__file__).parents[2] / "examples"
FRAME = 1 / 60


@pytest.fixture
def played():
    rig, play = _played()
    yield rig, play
    rig.stop()


def _played(example="lanes"):
    rig = GameRig(EXAMPLES / example, has_dashboard=True)
    play = from_layout(rig.dashboard.layout)
    _on(rig, play, 0.2)               # vuk me's frames run from the start
    return rig, play


def _on(rig, play, seconds):
    """vuk me's frames, for ``seconds``."""
    for _ in range(round(seconds / FRAME)):
        play.update(rig.dashboard.devices)
        for message in play.step(FRAME):
            rig.machine.set_switch(message["name"], message["state"])
        rig.advance(FRAME)


def _press(rig, play, switch, state):
    message = {"type": "switch", "name": switch, "state": state}
    play.heard(message)
    rig.machine.set_switch(switch, state)


def describe_a_game_with_balls():
    def it_puts_the_troughs_ball_on_the_table_as_a_game_starts(played):
        rig, play = played
        rig.start_game()
        _on(rig, play, 1.5)
        expect(len(play.table.balls)).to_equal(1)

    def it_flips_while_the_game_has_the_flippers_on(played):
        rig, play = played
        _press(rig, play, "s_left_flipper", 1)
        _on(rig, play, 0.2)
        expect(play.table.flippers[0].is_up).to_be_false()

        rig.start_game()
        _on(rig, play, 0.5)
        _press(rig, play, "s_left_flipper", 0)
        _press(rig, play, "s_left_flipper", 1)
        _on(rig, play, 0.1)
        expect([f.is_up for f in play.table.flippers]).to_equal([True, False])

    def it_serves_a_ball_again_that_drained_having_hit_nothing(played):
        rig, play = played
        rig.start_game()
        _on(rig, play, 8)
        expect(rig.machine.game.player.ball).to_equal(1)

    def it_ends_the_ball_when_one_that_went_through_a_lane_drains(played):
        rig, play = played
        rig.start_game()
        _on(rig, play, 1.0)
        _through_a_lane(play)
        _on(rig, play, 8)
        expect(rig.machine.game.player.ball).to_equal(2)

    def it_plays_to_game_over_with_nobody_flipping(played):
        rig, play = played
        rig.start_game()
        plunged = []          # the balls themselves: a freed ball's id() is used again
        for _ in range(3 * 20):
            if play.table.balls and not any(b is play.table.balls[0] for b in plunged):
                plunged.append(play.table.balls[0])
                _through_a_lane(play)
            _on(rig, play, 0.5)
        expect(rig.machine.game).to_be_none()

    def it_closes_the_lanes_a_ball_rolls_through(played):
        rig, play = played
        rig.start_game()
        _on(rig, play, 1.0)
        _through_a_lane(play)
        _on(rig, play, 0.5)
        expect(rig.machine.game.player.score).to_be_greater_than(0)


def _through_a_lane(play):
    """The ball, put down above the middle lane: a good plunge."""
    ball = play.table.balls[0]
    ball.x, ball.y, ball.vx, ball.vy = 0.5, 1.95, 0.0, 0.0
