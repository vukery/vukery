"""Comet Storm: a two-ball multiball, started by the scope while the comet's lit.

A drained ball comes back for the first 10 seconds, and knocking the meteors down again adds a
ball. Every ramp is a 25,000 jackpot, the star
target a 10,000 one instead of 2,500, and the pop bumpers score 1,000 instead of 100, until one
ball's left.
"""

from vukery import AddABall, Mode, Multiball, Score


class CometStorm(Mode):
    priority = 200
    start_on = "comet_storm_lit"

    multiball = Multiball(
        balls=2,
        shoot_again=10,
        add_a_ball=AddABall(on="drop_target_bank_meteors_down"),   # only while it's running
    )

    scoring = {
        "s_ramp_made": 25_000,
        "pops": Score(1000, will_block=True),
        "s_star": Score(10_000, will_block=True),
    }

    def cue(self, cue):
        cue.start_game()
        cue.post("comet_storm_lit")
