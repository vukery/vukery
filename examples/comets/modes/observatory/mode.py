"""The observatory: the ramp, up and over the top of the playfield.

Each ramp scores 5,000 and lights the next of its three arrows. With all three lit, the next
ramp starts Super Spinner, and the arrows start over.
"""

from vukery import Ladder, Mode, on


class Observatory(Mode):
    start_on = "ball_started"

    scoring = {"s_ramp_made": 5000}

    ramps = Ladder("l_ramps", color="cyan")

    @on.switch("s_ramp_made")
    def climb(self):
        if self.ramps.is_complete:
            self.ramps.reset()
            self.post("super_spinner_lit")
        else:
            self.ramps.advance()
