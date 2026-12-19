"""A number a mode publishes as it counts: a hurry-up's worth, a bonus counting up."""

import pytest

from tests.helpers import basic_machine
from vukery.testing import GameRig, expect

BASE = """
from vukery import Mode, on


class Base(Mode):
    start_on = "ball_started"

    @on.event("hurry_up")
    def hurry_up(self):
        self.worth = self.count_from("worth", 50_000, to=5_000, seconds=30)

    @on.event("collect")
    def collect(self):
        self.score(self.worth.value)

    @on.event("bonus")
    def bonus(self):
        self.total = self.count_from("total", 0, to=12_345, seconds=0.5, every=0.05, step=1)

    @on.event("hurried")
    def hurried(self):
        self.total.finish()

    @on.event("ran_out")
    def ran_out(self):
        self.worth.stop()
        self.publish(worth="")
"""


@pytest.fixture
def game(tmp_path):
    rig = GameRig(basic_machine(tmp_path, example="display", files={"modes/base/mode.py": BASE}))
    rig.start_game()
    yield rig
    rig.stop()


def _shown(game, name):
    return game.machine.media.values["base"][name]


def describe_count_from():
    def it_publishes_where_it_starts(game):
        game.post("hurry_up")
        expect(_shown(game, "worth")).to_equal("50,000")

    def it_counts_down_as_time_goes(game):
        game.post("hurry_up")

        game.advance(10)

        expect(_shown(game, "worth")).to_equal("35,000")

    def it_stops_at_the_end(game):
        game.post("hurry_up")

        game.advance(40)

        expect(_shown(game, "worth")).to_equal("5,000")
        expect(game.mode("base").worth.is_done).to_be_true()

    def it_says_what_its_worth_now(game):
        game.post("hurry_up")
        game.advance(3)
        before = game.player.score

        game.post("collect")

        expect(game.player.score - before).to_equal(45_500)

    def it_counts_in_steps(game):
        game.post("hurry_up")
        game.advance(0.33)
        expect(game.mode("base").worth.value).to_equal(49_500)  # 49,505, in tens

    def it_counts_up_too(game):
        game.post("bonus")

        game.advance(0.6)

        expect(_shown(game, "total")).to_equal("12,345")

    def it_jumps_to_the_end_when_hurried(game):
        game.post("bonus")
        game.advance(0.1)

        game.post("hurried")

        expect(_shown(game, "total")).to_equal("12,345")

    def it_starts_over_when_counted_again(game):
        game.post("hurry_up")
        game.advance(20)

        game.post("hurry_up")

        expect(_shown(game, "worth")).to_equal("50,000")

    def it_publishes_no_more_once_stopped(game):
        game.post("hurry_up")
        game.advance(5)

        game.post("ran_out")
        game.advance(5)

        expect(_shown(game, "worth")).to_equal("")
