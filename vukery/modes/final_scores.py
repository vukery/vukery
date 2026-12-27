"""Final scores: as a game ends, its scores stay on the displays before attract starts.

For ``scores_for`` seconds (10) after ``game_ended``, nothing that starts with attract goes over
the last game's scores: what shows them (a game's score displays, say) keeps them up. Start
still starts a game, as in attract, and the maintenance combo still opens maintenance. Then it
posts ``final_scores_ended``, and attract starts.
"""

from typing import Any, ClassVar

from vukery.modes.attract import Attract


class FinalScores(Attract, built_in=True):
    """Core: a game can't replace it, only change it with a subclass (``scores_for``)."""

    start_on = "game_ended"
    stop_on = ("game_start", "service_mode_entered")
    scores_for: ClassVar[float] = 10.0
    """Seconds the scores stay on the displays as a game ends."""

    def mode_start(self, **kwargs: Any) -> None:
        super().mode_start(**kwargs)
        self.delay("shown", self.scores_for, self.shown)

    def shown(self) -> None:
        """Step: the scores have been up long enough: attract starts (``final_scores_ended``)."""
        self.stop()
        self.events.post("final_scores_ended")
