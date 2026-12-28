"""The storm: the right sling strikes lightning over the score, for a second.

Lightning is drawn, not a picture: lines, a flash and their timing, built in scenes.py.
"""

from vukery import Mode

from .scenes import lightning


class Storm(Mode):
    priority = 150               # over the score (100), under the hurry-up (200)
    start_on = "s_right_sling_active"
    scenes = (lightning,)

    def cue(self, cue):
        cue.start_game()
        cue.switch("s_right_sling")

    def mode_start(self):
        # an overlay: drawn over whatever scene the display shows, the score here
        self.show_scene(lightning, is_overlay=True)
        self.stop(after=1)
