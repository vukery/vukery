"""vukery's built-in modes. A game changes one with a subclass: its settings, its look and its
public steps."""

from vukery.modes.attract import Attract
from vukery.modes.bonus import Bonus, Entry
from vukery.modes.built_in import BuiltIn
from vukery.modes.credits import Coin, Credits
from vukery.modes.final_scores import FinalScores
from vukery.modes.game import Game
from vukery.modes.high_score import HighScore
from vukery.modes.info_lights import InfoLights
from vukery.modes.maintenance import Maintenance, MenuItem
from vukery.modes.match import Match
from vukery.modes.replay import Replay
from vukery.modes.tilt import Moment, Tilt

__all__ = [
    "Attract",
    "Bonus",
    "BuiltIn",
    "Coin",
    "Credits",
    "Entry",
    "FinalScores",
    "Game",
    "HighScore",
    "InfoLights",
    "Maintenance",
    "Match",
    "MenuItem",
    "Moment",
    "Replay",
    "Tilt",
]
