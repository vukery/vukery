"""The recipes on docs/modes/rules.md that no game runs yet, on the lanes example's switches."""

import pytest

from tests.helpers import basic_machine
from vukery.testing import GameRig, expect

ORBITS = """
    from vukery import Bank, Mode, on

    class Base(Mode):
        start_on = "ball_started"

        orbit = Bank("lanes", "l_lanes", is_in_order=True, name="orbit")
        scoring = {"orbit_complete": 25_000}

        @on.event("orbit_hit")
        def hit(self, lit):
            if lit:                                       # the next one, in order
                self.delay("orbit", 3, self.orbit.reset)
"""

COMBOS = """
    from vukery import Mode, on

    class Base(Mode):
        start_on = "ball_started"

        def mode_start(self):
            self.is_combo_on = False

        @on.switch("s_lane_a")
        def left_ramp(self):
            self.is_combo_on = True
            self.delay("combo", 4, self.over)

        @on.switch("s_lane_c")
        def right_ramp(self):
            if self.is_combo_on:
                self.score(50_000)
                self.post("ramps_combo")
            self.over()

        def over(self):
            self.is_combo_on = False
"""

SPINS = """
    from vukery import Counter, Mode, on

    class Base(Mode):
        start_on = "ball_started"

        scoring = {"s_lane_b": 100}
        spins = Counter(3)

        @on.switch("s_lane_b")
        def spun(self):
            self.spins.advance()

        @on.event("spins_complete")
        def counted(self):
            self.spins.reset()
            self.post("luxury_step")
"""


@pytest.fixture
def play(tmp_path):
    """A game of the lanes example with ``mode`` as its base mode, stopped after the spec."""
    rigs = []

    def started(mode):
        files = {"modes/base/mode.py": mode}
        rig = GameRig(basic_machine(tmp_path, example="lanes", files=files))
        rigs.append(rig)
        rig.start_game()
        return rig

    yield started
    for rig in rigs:
        rig.stop()


def describe_shots_in_a_row():
    def it_completes_them_in_order_in_time(play):
        game = play(ORBITS)
        game.switch("s_lane_a")
        game.advance(1)
        game.switch("s_lane_b")
        game.advance(1)
        game.switch("s_lane_c")
        expect(game).to_have_posted("orbit_complete")
        expect(game.player.score).to_equal(25_000)

    def it_starts_over_when_the_next_is_late(play):
        game = play(ORBITS)
        game.switch("s_lane_a")
        game.advance(4)
        game.switch("s_lane_b", "s_lane_c")
        expect(game).not_to_have_posted("orbit_complete")
        expect(game.player.orbit).to_equal("...")       # out of order: they light nothing


def describe_combos():
    def it_scores_the_second_shot_in_time(play):
        game = play(COMBOS)
        game.switch("s_lane_a")
        game.advance(2)
        game.switch("s_lane_c")
        expect(game).to_have_posted("ramps_combo")

    def it_doesnt_once_its_over(play):
        game = play(COMBOS)
        game.switch("s_lane_a")
        game.advance(5)
        game.switch("s_lane_c")
        expect(game).not_to_have_posted("ramps_combo")


def describe_spinners():
    def it_counts_spins_and_starts_over(play):
        game = play(SPINS)
        game.switch("s_lane_b", times=7)
        expect(game).to_have_posted("luxury_step", times=2)
        expect(game.player.score).to_equal(700)
