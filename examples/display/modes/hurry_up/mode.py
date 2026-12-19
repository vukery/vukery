"""The hurry-up: the left sling lights it, worth 20,000 and falling to 2,000 over 10 seconds.
The target collects what it's worth by then.

A hurry-up's worth counts down on the display with count_from, which publishes it for the scene
as it goes and says what it's at when the shot's made.
"""

from vukery import Mode, on

from .scenes import hurry_up

WORTH = 20_000
LEAST = 2_000                    # what it's worth as the time runs out
LASTS = 10


class HurryUp(Mode):
    priority = 200               # its scene covers the score (100)
    start_on = "s_left_sling_active"
    scenes = (hurry_up,)

    def cue(self, cue):          # how a player gets here: vuk me's mode list, game.cue("hurry_up")
        cue.start_game()
        cue.switch("s_left_sling")

    def mode_start(self):
        # {hurry_up.worth}: 20,000 down to 2,000, in tens, every tenth of a second
        self.worth = self.count_from("worth", WORTH, to=LEAST, seconds=LASTS)
        self.show_scene(hurry_up)
        self.stop(after=LASTS)   # run out

    @on.switch("s_target")
    def collected(self):
        self.score(self.worth.value)        # what it's worth now
        self.stop()
