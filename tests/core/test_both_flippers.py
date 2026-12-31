"""flipper_cancel: both flipper buttons down, with the side pressed second."""

from tests.helpers import basic_machine
from vukery.testing import GameRig, expect

SIDES = """
    from vukery import Mode, on


    class Sides(Mode):
        start_on = "ball_started"

        @on.event("flipper_cancel")
        def both(self, side):
            self.post(f"second_{side}")
"""


def describe_flipper_cancel():
    def it_says_which_flipper_made_it_both(tmp_path):
        game = GameRig(basic_machine(tmp_path, files={"modes/sides/mode.py": SIDES}))
        try:
            game.start_game()
            game.switch("s_left_flipper", state="active")
            game.switch("s_right_flipper", state="active")
            expect(game).to_have_posted("second_right", times=1)
            game.switch("s_right_flipper", state="inactive")
            game.switch("s_left_flipper", state="inactive")
            game.switch("s_right_flipper", state="active")
            game.switch("s_left_flipper", state="active")
            expect(game).to_have_posted("second_left", times=1)
        finally:
            game.stop()
