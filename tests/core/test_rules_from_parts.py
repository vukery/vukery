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


HURRY = """
    from vukery import Mode, on

    TICKS, MORE = 30, 10


    class Hurry(Mode):
        start_on = "hurry_start"                  # MPF's start_running control event

        def mode_start(self):
            self.left = TICKS
            self.every("tick", 1, self.tick)

        def tick(self):
            self.left -= 1
            self.post("timer_hurry_tick", ticks_remaining=self.left)
            if self.left <= 0:
                self.post("timer_hurry_complete")
                self.stop()

        @on.event("hurry_add")                    # add, as MPF's add control event
        def add(self):
            self.left += MORE

        @on.event("hurry_pause")                  # stop, without ending it
        def pause(self):
            self.cancel_delay("tick")

        @on.event("hurry_resume")
        def resume(self):
            self.every("tick", 1, self.tick)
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


@pytest.fixture
def timer(tmp_path):
    """The lanes example with the hurry-up timer's mode in it."""
    rig = GameRig(basic_machine(tmp_path, example="lanes", files={"modes/hurry/mode.py": HURRY}))
    rig.start_game()
    yield rig
    rig.stop()


def describe_mpfs_timer_with_its_control_events():
    def it_ticks_and_ends(timer):
        timer.post("hurry_start")
        timer.advance(3)
        expect(timer.last_posted("timer_hurry_tick")).to_equal({"ticks_remaining": 27})
        timer.advance(27)
        expect(timer).to_have_posted("timer_hurry_complete")
        expect(timer.mode("hurry")).to_be_stopped()

    def it_pauses_and_takes_more_time(timer):
        timer.post("hurry_start")
        timer.advance(5)
        timer.post("hurry_pause")
        timer.advance(10)
        timer.post("hurry_add")
        timer.post("hurry_resume")
        timer.advance(1)
        expect(timer.last_posted("timer_hurry_tick")).to_equal({"ticks_remaining": 34})
