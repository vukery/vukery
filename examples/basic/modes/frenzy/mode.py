"""Frenzy: lit by every third target, for 10 seconds.

Shows priority and scoring blocks. Frenzy (priority 200) runs above Base (100):
- the target scores 5000 *instead of* Base's 1000 (does_block=True);
- slingshots score 100 *as well as* Base's 10 (no block): 110.

Its light (l_frenzy) is on while it runs.
"""

from vukery import Mode, Score

FRENZY_SECONDS = 10


class Frenzy(Mode):
    # above Base (100): Frenzy's scoring runs first, and can block Base's
    priority = 200
    start_on = "frenzy_lit"     # Base posts this on every third target

    scoring = {
        # does_block=True: lower-priority modes don't score this hit (MPF's |block).
        # Only their scoring is blocked; Base's other handlers for the target still run.
        "s_target": Score(5000, does_block=True),
        # No block: Base's 10 is added too, for 110.
        "s_left_sling": 100,
        "s_right_sling": 100,
    }

    # how to get here: what vuk me's mode list runs when Frenzy is clicked, and game.cue("frenzy")
    # in specs. Without one, a mode's cue starts a game and then starts the mode by itself.
    def cue(self, cue):
        cue.start_game()
        cue.switch("s_target", times=3)        # the way a player lights it

    def mode_start(self):       # called once the mode has started
        # Stop after 10 seconds. Delays are cancelled automatically if the mode stops
        # first (e.g. the ball drains: a game mode ends with the ball).
        self.delay("over", FRENZY_SECONDS, self.stop)

        self.light("l_frenzy")   # until the mode stops. Lights come from config: lights:
