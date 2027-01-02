"""What the Events page says a mode's handlers can do: block, change a relay, stop a boolean."""

from tests.helpers import basic_machine
from vukery.testing import GameRig, expect

MODES = {
    "modes/high/mode.py": """
from vukery import BLOCK, Mode, on


class High(Mode):
    priority = 200
    start_on = "ball_started"

    @on.event("boom")
    def boom(self):
        return BLOCK

    @on.event("tally")
    def tally(self, count):
        return {"count": count + 1}

    @on.event("may_i")
    def may_i(self):
        return False
""",
    "modes/low/mode.py": """
from vukery import Mode, on


class Low(Mode):
    priority = 100
    start_on = "ball_started"

    @on.event("boom", "may_i")
    def heard(self, event):
        self.post(f"low_heard_{event}")

    @on.event("tally")
    def tally(self, count):
        self.post("low_counted", count=count)
""",
}


def _game(tmp_path):
    game = GameRig(basic_machine(tmp_path, files=MODES))
    game.start_game()
    game.settle()
    return game


def describe_a_modes_handlers():
    def it_blocks_lower_modes_with_BLOCK(tmp_path):
        game = _game(tmp_path)
        game.post("boom")
        expect(game).not_to_have_posted("low_heard_boom")
        game.stop()

    def it_changes_a_relays_arguments_for_later_handlers(tmp_path):
        game = _game(tmp_path)
        told = []
        game.machine.events.post_relay(
            "tally",
            callback=lambda **told_as: told.append(told_as["count"]),
            count=1,
        )
        game.advance()
        expect(game.last_posted("low_counted")["count"]).to_equal(2)
        expect(told).to_equal([2])
        game.stop()

    def it_stops_a_boolean_event_by_returning_False(tmp_path):
        game = _game(tmp_path)
        told = []
        game.machine.events.post_boolean("may_i", callback=lambda ev_result: told.append(ev_result))
        game.advance()
        expect(game).not_to_have_posted("low_heard_may_i")
        expect(told).to_equal([False])
        game.stop()
