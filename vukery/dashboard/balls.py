"""Balls on vuk me's playfield: the table (``vukery.table``) played against the game, drawn over the
playfield picture, and played with the mouse and keys.

- **The mouse:** drag a ball anywhere (it's thrown as it's let go); shift-click puts a new one
  down, held. A click with no ball near goes to the playfield as before (a switch's spot).
- **Keys:** :mod:`vukery.dashboard.table_keys`.

Only on the simulated platforms: watching a real machine (``vuk me --from``), there are no balls.
"""

import time
from collections.abc import Callable
from typing import Any

from vukery.core.errors import ConfigError
from vukery.core.log import get_logger
from vukery.core.yaml_values import mapping
from vukery.dashboard import layout as lay
from vukery.dashboard.keys import MOD_SHIFT
from vukery.dashboard.state import DashboardState
from vukery.dashboard.table_sprites import Shown
from vukery.table.ball import Ball
from vukery.table.play import Play, from_layout

SLOWEST_FRAME = 0.05          # seconds: a slow frame plays the table on no further than this

log = get_logger("dashboard.balls")


class Balls:
    def __init__(
        self,
        state: DashboardState,
        send: Callable[[dict[str, Any]], None],
        now: Callable[[], float] = time.monotonic,
        sprites: Callable[[dict[str, Any]], Any] | None = None,
    ):
        """``sprites`` makes what draws the table, from what the engine said of it (by default,
        pyglet's sprites)."""
        self.state, self.send, self.now = state, send, now
        self.sprites = sprites or _pyglets
        self.play: Play | None = None
        # the layout, and the switches' places, the table was made with
        self.version, self.placed_version, self.dragged_at = -1, 0, 0.0
        self.held: Ball | None = None
        # the level whose map is shown (F2); as it's painted, not tinted (F5)
        self.showing: str | None = None
        self.is_painted_map = False
        # F4 hides the plastics; the mouths and portals are shown while the table's edited
        self.has_plastics, self.has_spots = True, False
        self.framed_at = now()
        self.drawn: Any = None        # the sprites, made on the first frame: they need pyglet

    def tell(self, message: dict[str, Any]) -> None:
        """Send ``message`` to the game, the flippers hearing it first."""
        if self.play is not None:
            self.play.heard(message)
        self.send(message)

    def frame(self, area: lay.Rect) -> None:
        """The table played on since the last frame, its switch changes sent, and drawn in
        ``area``."""
        now = self.now()
        seconds, self.framed_at = now - self.framed_at, now
        self._sync()
        if self.play is None:
            return
        self.play.update(self.state.devices)
        self._keep_held_still(seconds)
        for message in self.play.step(min(seconds, SLOWEST_FRAME) * self.play.setup.pace):
            self.send(message)
        self._draw(area)

    def placed(self, positions: dict[str, Any], version: int) -> None:
        """Switches dragged to new places: the table made again with them (its mouths, rubbers,
        spinners and drop targets follow), its balls where they were."""
        if version == self.placed_version:
            return
        self.placed_version = version
        self.state.layout = {**self.state.layout, "positions": positions}
        self._remade()

    def edited(self, section: dict[str, Any]) -> None:
        """The table's section, as F3 saved it: what it's made from from now on."""
        described = mapping(self.state.layout.get("table"))
        self.state.layout["table"] = {**described, "section": section, "is_vukerys": False}

    # --- the mouse

    def press(self, x: float, y: float, modifiers: int, area: lay.Rect) -> bool:
        """A press on the playfield: a ball grabbed, or put down; False if it's not for a ball."""
        if self.play is None or not area.contains(x, y):
            return False
        tx, ty = self._on_table(x, y, area)
        if modifiers & MOD_SHIFT:
            self.play.table.add(tx, ty)
        self.held = self.play.table.grab(tx, ty)
        self.dragged_at = self.now()
        return self.held is not None

    def drag(self, x: float, y: float, area: lay.Rect) -> bool:
        if self.held is None or self.play is None:
            return False
        now = self.now()
        self.held.drag(*self._on_table(x, y, area), now - self.dragged_at)
        self.dragged_at = now
        return True

    def release(self) -> bool:
        if self.held is None:
            return False
        self.held.let_go()
        self.held = None
        return True

    # --- inside

    def _sync(self) -> None:
        """A new layout: a new table, if it has one and its switches can be pressed."""
        if self.version == self.state.layout_version:
            return
        self.version, self.held, self.drawn = self.state.layout_version, None, None
        self.play = _played(self.state.layout)

    def _remade(self) -> None:
        old, self.play = self.play, _played(self.state.layout)
        if old is not None and self.play is not None:
            self.play.table.balls = old.table.balls
            self.play.table.inside, self.play.table.leaving = old.table.inside, old.table.leaving

    def _keep_held_still(self, seconds: float) -> None:
        """A held ball the mouse hasn't moved this frame: still, so it drops as it's let go."""
        if self.held is not None and self.held.held_at and self.now() - self.dragged_at > seconds:
            self.held.drag(*self.held.held_at, seconds)

    def _on_table(self, x: float, y: float, area: lay.Rect) -> tuple[float, float]:
        assert self.play is not None
        fx, fy = area.fraction(x, y)
        return fx, fy * self.play.setup.length

    def _draw(self, area: lay.Rect) -> None:
        if self.play is None:
            return
        if self.drawn is None:
            self.drawn = self.sprites(mapping(self.state.layout.get("table")))
        spots = self.has_spots or self.showing is not None
        shown = Shown(self.showing, self.has_plastics, spots, self.is_painted_map)
        self.drawn.draw(self.play, area, shown)


def _pyglets(described: dict[str, Any]) -> Any:
    from vukery.dashboard.table_sprites import TableSprites

    return TableSprites(described)


def _played(layout: dict[str, Any]) -> Play | None:
    """The layout's table, if it has one and its switches can be pressed (not watching a real
    machine)."""
    if not lay.has_balls(layout):
        return None
    try:
        return from_layout(layout)
    except (ConfigError, OSError) as error:
        log.warning("vuk me: no balls on the playfield: %s", error)
        return None
