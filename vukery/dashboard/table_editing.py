"""Editing the table in vuk me: F3 starts and stops it. While it's on, the flippers' and ejects'
handles are drawn on the playfield, dragging one edits the table (:mod:`vukery.table.editor`),
and letting go saves it to ``config/dashboard.yaml``'s ``table:`` section."""

from typing import Any

from vukery.dashboard import layout as lay
from vukery.dashboard.balls import Balls
from vukery.dashboard.keys import MOD_SHIFT
from vukery.table.editor import Editor, Handle
from vukery.table.play import table_section

KEY = "f3"
HINT = ("Editing the table (F3: done). Drag a flipper's pivot to move it, its tip to aim it at "
        "rest, shift and its tip to aim it up; drag an eject's arrow to aim it; drag a gate's "
        "dot to the painted gate its coil opens.")
COLORS = {"pivot": (250, 200, 40), "rest": (240, 70, 200), "up": (90, 200, 250),
          "eject": (90, 230, 120), "gate": (255, 255, 255)}
DOT = 6                       # pixels: a handle's radius


class TableEditing:
    def __init__(self, balls: Balls, view: Any):
        self.balls, self.view = balls, view
        self.editor: Editor | None = None

    def key_press(self, name: str) -> bool:
        """F3: editing started, or stopped. True if it was the key."""
        if name != KEY or self.balls.play is None:
            return False
        self.editor = None if self.editor else Editor(self.balls.play, self._section())
        self.balls.has_spots = self.editor is not None
        return True

    def press(self, x: float, y: float, modifiers: int) -> bool:
        if self.editor is None or self.balls.play is None:
            return False
        tx, ty = self._on_table(x, y)
        return self.editor.grab(tx, ty, is_shift=bool(modifiers & MOD_SHIFT))

    def drag(self, x: float, y: float) -> bool:
        if self.editor is None or self.editor.taken is None:
            return False
        self.editor.move(*self._on_table(x, y))
        return True

    def release(self) -> bool:
        if self.editor is None or not self.editor.let_go():
            return False
        self.view.save(table=self.editor.section)
        self.balls.edited(self.editor.section)
        return True

    def draw(self) -> None:
        """The handles, and what to do with them, while editing."""
        if self.editor is None or self.balls.play is None:
            return
        import pyglet

        area, batch = self._area(), pyglet.graphics.Batch()
        shapes = [_handle(h, area, self.balls.play.setup.length, batch)
                  for h in self.editor.handles()]
        label = pyglet.text.Label(HINT, x=area.x + 4, y=area.y + area.h - 4, anchor_y="top",
                                  width=int(area.w - 8), multiline=True, font_size=9, batch=batch)
        batch.draw()
        del shapes, label

    def _section(self) -> dict[str, Any]:
        """The table's section as it was played from (vukery's flippers, if it placed none)."""
        return table_section(self.balls.state.layout)

    def _area(self) -> lay.Rect:
        return self.view.area("playfield")

    def _on_table(self, x: float, y: float) -> tuple[float, float]:
        assert self.balls.play is not None
        fx, fy = self._area().fraction(x, y)
        return fx, fy * self.balls.play.setup.length


def _handle(handle: Handle, area: lay.Rect, length: float, batch: Any) -> tuple[Any, Any]:
    """A handle's dot, and a line to it from what it turns about."""
    import pyglet

    (x, y), (ax, ay) = (_screen(xy, area, length) for xy in (handle.at, handle.about))
    color = COLORS[handle.what]
    line = pyglet.shapes.Line(ax, ay, x, y, thickness=2, color=color, batch=batch)
    return pyglet.shapes.Circle(x, y, DOT, color=color, batch=batch), line


def _screen(xy: tuple[float, float], area: lay.Rect, length: float) -> tuple[float, float]:
    return area.x + xy[0] * area.w, area.y + xy[1] / length * area.h
