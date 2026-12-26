"""Super Spinner: for 20 seconds, the telescope's spinner scores 1,000 a spin instead of 100.
Started by the ramp, with the observatory's three arrows lit.
"""

from vukery import Mode, Score

LASTS = 20


class SuperSpinner(Mode):
    priority = 200
    start_on = "super_spinner_lit"
    stop_after = LASTS

    scoring = {"s_spinner": Score(1000, will_block=True)}

    def cue(self, cue):
        cue.start_game()
        cue.post("super_spinner_lit")
