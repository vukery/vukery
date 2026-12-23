"""Attract: runs between games and starts one when a start button is let go.

Like MPF's attract mode, a switch tagged ``start`` asks to start a game, here as it's let go: start
held with both flippers opens maintenance instead, whatever order the three went down in. The
``request_to_start_game`` boolean event lets anything refuse (for example, when not every ball is
home), then ``game_start`` starts the game. While maintenance is open, attract waits: it starts
again as maintenance closes. After a game, it starts once the final scores have been up
(``final_scores_ended``: see ``vukery.modes.final_scores``).
"""

from typing import Any

from vukery.core.modes import on
from vukery.modes.built_in import BuiltInMode
from vukery.modes.maintenance import Maintenance


class Attract(BuiltInMode, built_in=True):
    """Core: a game can't replace it, only change it with a subclass."""

    priority = 10
    start_on = ("reset_complete", "final_scores_ended", "service_mode_exited")
    stop_on = ("game_start", "service_mode_entered")
    is_game = False

    def __init__(self, machine: Any):
        super().__init__(machine)
        self._is_start_down = False        # start went down here, so letting it go asks

    def start(self, **kwargs: Any) -> None:
        """Not while maintenance is open (a game it abandons ends as it opens)."""
        maintenance = self.machine.modes.modes.get("maintenance")
        if isinstance(maintenance, Maintenance) and maintenance.is_in_use:
            return

        super().start(**kwargs)

    def mode_start(self, **_: Any) -> None:
        self._is_start_down = False        # held from before: a game's last press, say

    @on.event("sw_start")
    def start_pressed(self, **_: Any) -> None:
        """Step: the start button goes down. Nothing starts until it's let go."""
        self._is_start_down = True

    @on.event("sw_start_inactive")
    def start_released(self, **_: Any) -> None:
        """Step: the start button, let go, asks to start a game (``request_to_start_game``, which
        anything can refuse), then posts ``game_start``."""
        if not self._is_start_down:
            return

        self._is_start_down = False
        self.events.post_boolean("request_to_start_game", callback=self._may_start)

    def _may_start(self, ev_result: bool = True, **_: Any) -> None:
        if ev_result:
            self.events.post("game_start")
        else:
            self.info_log("A game can't start right now")
