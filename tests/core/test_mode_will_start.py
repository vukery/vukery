"""mode_will_start (MPF's): a mode sets itself up before anything is sent to it."""

from tests.helpers import basic_machine
from vukery.testing import GameRig, expect

MODES = {
    "modes/lanes/mode.py": """
    from vukery import Mode, on


    class Lanes(Mode):
        start_on = "ball_started"
        priority = 300

        def mode_will_start(self):
            self.lit = ["left_ramp"]                  # ready before a mission's first event

        @on.event("set_lanes")
        def set_lanes(self):
            self.post(f"lanes_{self.lit[0]}")
""",
    "modes/mission/mode.py": """
    from vukery import Mode, on


    class Mission(Mode):
        start_on = "ball_started"

        @on.event("mode_lanes_started")
        def lanes_ready(self):
            self.post("set_lanes")                    # before the lanes' mode_start()
""",
}


def describe_mode_will_start():
    def it_runs_before_other_modes_hear_the_mode_has_started(tmp_path):
        game = GameRig(basic_machine(tmp_path, files=MODES))
        try:
            game.start_game()
            expect(game).to_have_posted("lanes_left_ramp", times=1)
        finally:
            game.stop()
