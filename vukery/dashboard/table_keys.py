"""The table's keys in vuk me (the ``table:`` section's ``keys``):

- **The plunger** (enter), held: the longer, the harder the shot.
- **The nudges** (the arrow keys): every ball shoved; two within a second swing the tilt bob.
- **The flippers** (left and right shift), for the flipper buttons the game's ``keyboard:``
  gives no key.
- **F2:** each level's map over the picture in turn, then none; with the mouths and portals.
- **F4:** the plastics hidden, or shown again: to line things up with the picture under them.
- **F5:** each level's map as it's painted, half see-through over the picture, in turn, then
  none: to drag each switch onto its paint (the switches are drawn over it).
"""

from vukery.dashboard.balls import Balls
from vukery.table.parts import switch
from vukery.table.play import Play

PULL = 0.8                    # seconds to pull the plunger all the way back
NUDGES = {"nudge_left": (-1.0, 0.0), "nudge_right": (1.0, 0.0), "nudge_up": (0.0, 1.0)}
MAP_KEY = "f2"
PLASTICS_KEY = "f4"
PAINTED_KEY = "f5"


class TableKeys:
    def __init__(self, balls: Balls):
        self.balls = balls
        self.pulled_at: float | None = None

    def press(self, name: str) -> bool:
        """A key that's the table's, pressed: True if it was."""
        action = self._action(name)
        if action in ("map", "painted", "plastics"):
            self._show(action)
        elif action == "plunger":
            self.pulled_at = self.balls.now()
        elif action in NUDGES:
            self._nudge(NUDGES[action])
        elif action:
            self._flip(action, 1)
        return action is not None

    def release(self, name: str) -> bool:
        """A key that's the table's, let go: True if it was."""
        action = self._action(name)
        if action == "plunger" and self.balls.play and self.pulled_at is not None:
            self.balls.play.plunge((self.balls.now() - self.pulled_at) / PULL)
            self.pulled_at = None
        elif action and action.startswith("flip"):
            self._flip(action, 0)
        return action in ("plunger", "flip_left", "flip_right")

    def _action(self, name: str) -> str | None:
        """What the key called ``name`` does on the table, if anything. A flip key is matched
        whatever's held with it (shift is, pressing shift)."""
        play = self.balls.play
        if play is None:
            return None
        keys = {**play.setup.keys, "map": MAP_KEY, "painted": PAINTED_KEY,
                "plastics": PLASTICS_KEY}
        keys = {what: key for what, key in keys.items()
                if not what.startswith("flip") or what in play.setup.flips}
        bare = name.rsplit("+", 1)[-1]
        return next((what for what, key in keys.items()
                     if key in (name, bare if what.startswith("flip") else name)), None)

    def _show(self, action: str) -> None:
        """F2: the next level's map; F5: the next as it's painted (or the one F2 shows); F4:
        the plastics hidden, or shown."""
        if action == "plastics":
            self.balls.has_plastics = not self.balls.has_plastics
            return
        is_painted = action == "painted"
        if self.balls.showing is None or self.balls.is_painted_map == is_painted:
            self.balls.showing = _next_map(self.balls.play, self.balls.showing)
        self.balls.is_painted_map = is_painted

    def _nudge(self, way: tuple[float, float]) -> None:
        assert self.balls.play is not None
        for message in self.balls.play.nudge(*way):
            self.balls.send(message)

    def _flip(self, action: str, state: int) -> None:
        assert self.balls.play is not None
        self.balls.tell(switch(self.balls.play.setup.flips[action], state))


def _next_map(play: Play | None, showing: str | None) -> str | None:
    """The level whose map F2 shows next: each from the bottom up, then none."""
    turns: list[str | None] = [*(play.table.levels if play else {}), None]
    return turns[(turns.index(showing) + 1) % len(turns)]
