"""The base mode: scores the playfield and shows the score.

A mode is a folder: this file holds the class and what configures it (its
settings, its scoring table), and the files next to it hold its bigger parts
(scenes.py). A small mode can also be one file, as in examples/basic.
"""

from vukery import Mode

from .scenes import score  # a file next to this one, in the same mode folder


class Base(Mode):
    priority = 100
    start_on = "ball_started"
    scoring = {                 # what this mode scores (MPF: variable_player)
        "s_target": 1000,
        "slingshots": 10,       # a switch group: each of its switches scores 10
    }
    # What a switch or an event sounds like (MPF: sound_player). Every file in assets/sounds/
    # is a sound, named by its file name: target_hit.wav is "target_hit". A higher mode's entry
    # for the same switch plays instead (None: nothing).
    sounds = {
        "s_target": "target_hit",
    }
    scenes = (score,)           # the scenes it can show (scenes.py)

    def mode_start(self):
        # A scene's priority is the mode's (100 here), so it covers the start screen (10).
        self.show_scene(score)
